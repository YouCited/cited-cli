from __future__ import annotations

import json
import threading
import urllib.request

import httpx
import pytest
import respx


def _setup_tmp_config(tmp_path, monkeypatch):
    config_dir = tmp_path / ".cited"
    config_file = config_dir / "config.toml"
    creds_file = config_dir / "credentials.json"
    monkeypatch.setattr("cited_core.config.constants.CONFIG_DIR", config_dir)
    monkeypatch.setattr("cited_core.config.constants.CONFIG_FILE", config_file)
    monkeypatch.setattr("cited_core.config.constants.CREDENTIALS_FILE", creds_file)
    # Also patch the already-imported references in store.py
    monkeypatch.setattr("cited_core.auth.store.CONFIG_DIR", config_dir)
    monkeypatch.setattr("cited_core.auth.store.CREDENTIALS_FILE", creds_file)
    # Force file-based credential storage (no keyring) so we can verify
    monkeypatch.setattr("cited_core.auth.store.TokenStore._has_keyring", lambda self: False)
    return config_dir, creds_file


@respx.mock
def test_auth_status_not_logged_in(runner, cli_app, tmp_path, monkeypatch):
    _setup_tmp_config(tmp_path, monkeypatch)
    monkeypatch.delenv("CITED_AGENT_API_KEY", raising=False)
    route = respx.post("https://api.youcited.com/agent/tools/account_status").mock(
        return_value=httpx.Response(200, json={"signed_in": False, "next_step": "Run free_audit"})
    )
    result = runner.invoke(cli_app, ["auth", "status"])
    assert result.exit_code == 0
    assert "Not signed in" in result.output
    assert "cited audit free" in result.output
    assert "Cookie" not in route.calls[0].request.headers


def test_auth_logout_not_logged_in(runner, cli_app, tmp_path, monkeypatch):
    _setup_tmp_config(tmp_path, monkeypatch)
    result = runner.invoke(cli_app, ["auth", "logout"])
    assert result.exit_code != 0


def test_auth_token_not_logged_in(runner, cli_app, tmp_path, monkeypatch):
    _setup_tmp_config(tmp_path, monkeypatch)
    result = runner.invoke(cli_app, ["auth", "token"])
    assert result.exit_code != 0


def test_login_browser_flow(runner, cli_app, tmp_path, monkeypatch):
    """Browser login opens /auth/authorize-app URL, receives token via callback."""
    _, creds_file = _setup_tmp_config(tmp_path, monkeypatch)

    # Mock webbrowser.open to extract the callback URI from the authorize-app URL
    # and send a token directly to the localhost callback server
    def fake_browser_open(url):
        from urllib.parse import parse_qs, urlparse

        assert "/auth/authorize-app" in url
        parsed = urlparse(url)
        params = parse_qs(parsed.query)
        assert "google" in params.get("provider", [""])[0]
        callback_uri = params["callback"][0]
        state = params["state"][0]

        def send_callback():
            callback_url = f"{callback_uri}?token=browser-jwt-token&state={state}"
            urllib.request.urlopen(callback_url, timeout=5)  # noqa: S310

        threading.Thread(target=send_callback, daemon=True).start()
        return True

    monkeypatch.setattr("webbrowser.open", fake_browser_open)

    result = runner.invoke(
        cli_app,
        ["--env", "prod", "auth", "login", "--provider", "google"],
        input=None,
    )
    assert result.exit_code == 0
    assert "Logged in" in result.output
    assert "google" in result.output

    creds = json.loads(creds_file.read_text())
    assert creds["prod"] == "browser-jwt-token"


def test_login_invalid_provider(runner, cli_app, tmp_path, monkeypatch):
    """Invalid provider name should exit with validation error."""
    _setup_tmp_config(tmp_path, monkeypatch)

    result = runner.invoke(
        cli_app,
        ["auth", "login", "--provider", "facebook"],
    )
    assert result.exit_code != 0
    assert "Invalid provider" in result.output


# --- Top-level login/logout tests ---


@respx.mock
def test_top_level_logout(runner, cli_app, tmp_path, monkeypatch):
    """Top-level `cited logout` clears stored token."""
    config_dir, creds_file = _setup_tmp_config(tmp_path, monkeypatch)

    # Pre-store a token
    config_dir.mkdir(parents=True, exist_ok=True)
    creds_file.write_text(json.dumps({"prod": "some-token"}))

    result = runner.invoke(cli_app, ["--env", "prod", "logout"])
    assert result.exit_code == 0
    assert "Logged out" in result.output

    creds = json.loads(creds_file.read_text())
    assert "prod" not in creds


# --- Register tests ---


_FAKE_USER = {
    "id": "user-123",
    "name": "Test User",
    "email": "new@example.com",
    "auth_provider": "email",
    "email_verified": True,
    "has_password": True,
    "created_at": "2026-01-01T00:00:00Z",
    "avatar_url": None,
    "business_name": None,
    "business_website": None,
    "industry": None,
    "business_description": None,
    "onboarding_completed": False,
    "credits_balance": 0,
    "unclaimed": False,
    "role": "user",
    "is_impersonating": False,
    "impersonating_user_id": None,
    "impersonating_user_email": None,
    "impersonating_user_name": None,
    "real_admin_id": None,
}


def test_register_browser_flow(runner, cli_app, tmp_path, monkeypatch):
    """Browser registration passes mode=register in authorize-app URL."""
    _, creds_file = _setup_tmp_config(tmp_path, monkeypatch)

    captured_url = {}

    def fake_browser_open(url):
        from urllib.parse import parse_qs, urlparse

        captured_url["url"] = url
        parsed = urlparse(url)
        params = parse_qs(parsed.query)
        callback_uri = params["callback"][0]
        state = params["state"][0]

        def send_callback():
            callback_url = f"{callback_uri}?token=register-browser-jwt&state={state}"
            urllib.request.urlopen(callback_url, timeout=5)  # noqa: S310

        threading.Thread(target=send_callback, daemon=True).start()
        return True

    monkeypatch.setattr("webbrowser.open", fake_browser_open)

    result = runner.invoke(
        cli_app,
        ["--env", "prod", "auth", "register", "--provider", "google"],
        input=None,
    )
    assert result.exit_code == 0
    assert "Registered" in result.output

    # Verify mode=register was passed in the authorize-app URL
    from urllib.parse import parse_qs, urlparse

    parsed = urlparse(captured_url["url"])
    params = parse_qs(parsed.query)
    assert params.get("mode") == ["register"]

    creds = json.loads(creds_file.read_text())
    assert creds["prod"] == "register-browser-jwt"


def test_register_invalid_provider(runner, cli_app, tmp_path, monkeypatch):
    """Invalid provider name should exit with validation error."""
    _setup_tmp_config(tmp_path, monkeypatch)

    result = runner.invoke(
        cli_app,
        ["auth", "register", "--provider", "facebook"],
    )
    assert result.exit_code != 0
    assert "Invalid provider" in result.output


def test_paste_fallback(runner, cli_app, tmp_path, monkeypatch):
    """When browser callback times out, user can paste token manually."""
    _, creds_file = _setup_tmp_config(tmp_path, monkeypatch)

    # Mock webbrowser.open to do nothing (simulates browser opening but no callback)
    monkeypatch.setattr("webbrowser.open", lambda url: True)

    # Mock OAuthCallbackServer.wait_for_token to return None (timeout)
    monkeypatch.setattr(
        "cited_core.auth.oauth_server.OAuthCallbackServer.wait_for_token",
        lambda self: None,
    )

    # CliRunner replaces sys.stdin, so patch the helper used by auth.py
    monkeypatch.setattr("cited_cli.commands.auth.is_interactive", lambda: True)

    result = runner.invoke(
        cli_app,
        ["--env", "prod", "login", "--provider", "google"],
        input="pasted-jwt-token\n",
    )
    assert result.exit_code == 0
    assert "Logged in" in result.output

    creds = json.loads(creds_file.read_text())
    assert creds["prod"] == "pasted-jwt-token"


@pytest.mark.parametrize(
    "argv",
    [
        ["login", "--email", "a@example.com", "--password", "x"],
        ["auth", "login", "--email", "a@example.com"],
        ["register", "--email", "a@example.com", "--name", "A", "--password", "x"],
        ["auth", "register", "--password", "x"],
    ],
)
def test_a_password_in_the_terminal_points_to_the_browser(
    runner, cli_app, tmp_path, monkeypatch, argv
):
    """The site checks that a person is signing in; a terminal can't show that
    check, so the API refuses a password sent from one."""
    _setup_tmp_config(tmp_path, monkeypatch)
    monkeypatch.setattr("webbrowser.open", lambda url: pytest.fail("opened a browser"))

    result = runner.invoke(cli_app, argv)

    assert result.exit_code == 4
    said = " ".join(result.output.split())
    assert f"Run `cited {'register' if 'register' in argv else 'login'}`" in said
    assert "agent key" in said
