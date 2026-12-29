"""What a command must not do: call the wrong place, crash on outside text,
hide a price, print a key, save a file that isn't the report."""

from __future__ import annotations

import json
import re

import httpx
import pytest
import respx

from cited_core.api.client import CitedClient
from cited_core.config.manager import ConfigManager
from cited_core.errors import CitedAPIError, UnknownEnvironmentError
from cited_core.tools import run_tool

API = "http://localhost:8000"
TRICKY = "Acme [/b] [red] :smile: [link=https://x.example]"


def _said(result) -> str:
    """The output as plain words: no color codes, no box, no line breaks."""
    plain = re.sub(r"\x1b\[[0-9;]*m", "", result.output)
    return " ".join(plain.replace("│", " ").split())


@pytest.fixture
def api(creds, monkeypatch):
    """Every tool, answered from ``replies[name]``: one ``(status, body)``, or
    a list of them used in turn (the last one repeats)."""
    calls: list[tuple[str, dict, httpx.Headers]] = []
    replies: dict[str, object] = {}

    def _handler(request: httpx.Request) -> httpx.Response:
        name = request.url.path.rsplit("/", 1)[-1]
        calls.append((name, json.loads(request.content or b"{}"), request.headers))
        reply = replies.get(name, (200, {"ok": True}))
        if isinstance(reply, list):
            reply = reply.pop(0) if len(reply) > 1 else reply[0]
        if isinstance(reply, Exception):
            raise reply
        status, body = reply
        return httpx.Response(status, json=body)

    monkeypatch.setattr("time.sleep", lambda s: None)
    with respx.mock:
        respx.post(url__startswith=f"{API}/agent/tools/").mock(side_effect=_handler)
        yield calls, replies


def _text(runner, cli_app, *args, **kw):
    return runner.invoke(cli_app, ["--env", "local", "--text", *args], **kw)


@pytest.fixture
def at_a_terminal(monkeypatch):
    monkeypatch.setattr("cited_cli.utils.interactive.is_interactive", lambda: True)


# --- the environment ---------------------------------------------------------


@respx.mock
def test_an_unknown_environment_calls_nothing(runner, cli_app, creds):
    route = respx.route().mock(return_value=httpx.Response(200, json={}))
    result = runner.invoke(cli_app, ["--env", "staging", "audit", "run", "--yes"])
    assert result.exit_code == 2
    assert "Unknown environment 'staging'. Use one of: prod, local." in _said(result)
    assert not route.called


def test_an_unknown_environment_is_refused_by_the_shared_library(creds):
    with pytest.raises(UnknownEnvironmentError):
        ConfigManager().get_api_url(env_override="staging")


def test_cited_mcp_says_why_it_will_not_start(creds, monkeypatch):
    from cited_mcp.server import run_server

    monkeypatch.setenv("CITED_ENV", "staging")
    with pytest.raises(SystemExit, match="Unknown environment 'staging'.*CITED_ENV"):
        run_server()


# --- outside text is text ----------------------------------------------------


@pytest.mark.parametrize(
    ("argv", "tool", "body"),
    [
        (
            ["status"],
            "account_status",
            {"signed_in": True, "account": {"name": TRICKY}, "next_step": "x",
             "businesses": [{"id": "b1", "name": TRICKY, "website": "a.com"}]},
        ),
        (
            ["business", "get", "b1"],
            "get_business",
            {"business": {"name": TRICKY, "description": TRICKY},
             "personas": [{"id": "p", "name": TRICKY, "description": TRICKY}]},
        ),
        (["fix", "get", "f1"], "get_fixes",
         {"item": TRICKY, "state": "ready",
          "files": [{"file_name": TRICKY, "target_page": TRICKY}],
          "items": [{"title": TRICKY, "status": "failed"}]}),
        (["recommend", "list"], "get_recommendations",
         {"headline": TRICKY, "items": [{"item_key": "k", "title": TRICKY}]}),
        (["tools", "call", "get_audit"], "get_audit",
         {"message": TRICKY, "notes": [TRICKY], "rows": [{"name": TRICKY}],
          "more": {"name": TRICKY}, "name": TRICKY}),
    ],
)
def test_styling_in_outside_text_is_printed_as_it_is(runner, cli_app, api, argv, tool, body):
    _, replies = api
    replies[tool] = (200, body)
    result = _text(runner, cli_app, *argv)
    assert result.exit_code == 0, result.output
    assert "[/b]" in _said(result)


def test_styling_in_an_error_does_not_crash(runner, cli_app, api):
    _, replies = api
    replies["get_audit"] = (400, {"error": f"No audit {TRICKY}", "status_code": 400})
    result = _text(runner, cli_app, "audit", "get", "a1")
    assert result.exit_code == 1
    assert "[/b]" in _said(result)


# --- prices ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("argv", "tool", "quote", "price"),
    [
        (["audit", "run"], "run_audit",
         {"confirmation_required": True, "credits": 10, "message": "This spends 10 credits."},
         "This spends 10 credits."),
        (["credits", "buy", "pack_20"], "buy_credits",
         {"confirmation_required": True, "message": "This charges $20."}, "This charges $20."),
        (["fix", "generate", "k1"], "generate_fixes",
         {"confirmation_required": True, "approval": "ok-1",
          "price": {"credits": 3, "items": []}}, "Total: 3 credits"),
    ],
)
def test_quiet_still_shows_the_price_before_asking(
    runner, cli_app, api, at_a_terminal, argv, tool, quote, price, monkeypatch
):
    for module in ("audit", "account", "fix"):
        monkeypatch.setattr(f"cited_cli.commands.{module}.can_prompt", lambda out: True)
    calls, replies = api
    replies[tool] = (200, quote)
    result = runner.invoke(
        cli_app, ["--env", "local", "--text", "--quiet", *argv], input="n\n"
    )
    assert price in _said(result)
    assert result.exit_code == 1
    assert [c[1].get("confirm") for c in calls] == [None]


def test_the_same_pack_again_says_how_to_buy_one_more(runner, cli_app, api):
    calls, replies = api
    replies["buy_credits"] = (
        200,
        {"bought": True, "already_bought": True, "credits_added": 0, "balance": 20,
         "message": "call buy_credits again with confirm=true and buy_another=true."},
    )
    result = _text(runner, cli_app, "credits", "buy", "pack_20", "--yes")
    assert "nothing was charged" in _said(result) and "--another" in _said(result)
    assert "buy_another" not in calls[0][1]
    _text(runner, cli_app, "credits", "buy", "pack_20", "--yes", "--another")
    assert calls[1][1] == {"pack_id": "pack_20", "confirm": True, "buy_another": True}


# --- a saved sign-in that no longer works ------------------------------------


def _refuse_credentials(request: httpx.Request) -> httpx.Response:
    if "X-Agent-API-Key" in request.headers or "Cookie" in request.headers:
        return httpx.Response(401, json={"error": "Invalid key", "status_code": 401})
    if request.url.path.endswith("agent_signup"):
        return httpx.Response(200, json={"api_key": "cak_new", "next_steps": ["Store api_key"]})
    return httpx.Response(200, json={"status": "queued", "report_token": "t"})


@respx.mock
def test_a_dead_key_does_not_block_a_free_audit(creds):
    route = respx.post(url__startswith=f"{API}/agent/tools/").mock(
        side_effect=_refuse_credentials
    )
    with CitedClient(API, agent_api_key="cak_old") as client:
        result, status = run_tool(client, "local", "free_audit", {"url": "a.com"}, creds)
        assert status == 200 and result["report_token"] == "t"
        assert "no longer works" in result["notice"]
        # A tool that needs the account still says the sign-in is the problem
        _, status = run_tool(client, "local", "get_audit", {}, creds)
    assert status == 401
    assert route.call_count == 3


@respx.mock
def test_signup_replaces_a_login_that_no_longer_works(creds):
    respx.post(url__startswith=f"{API}/agent/tools/").mock(side_effect=_refuse_credentials)
    creds.save_token("local", "old")
    with CitedClient(API, token="old") as client:
        result, status = run_tool(client, "local", "agent_signup", {}, creds)
        assert status == 200 and result["api_key_saved"] and "notice" not in result
        assert client.token is None and client.agent_api_key == "cak_new"
    assert creds.get_token("local") is None
    assert creds.get_agent_key("local") == "cak_new"


@respx.mock
def test_signup_names_a_dead_key_that_comes_before_the_new_one(creds):
    respx.post(url__startswith=f"{API}/agent/tools/").mock(side_effect=_refuse_credentials)
    creds.save_token("local", "a-login-that-was-not-tried")
    with CitedClient(API, token="from-the-environment", agent_api_key="cak_env") as client:
        result, _ = run_tool(client, "local", "agent_signup", {}, creds)
    assert "CITED_TOKEN" in result["notice"]
    assert "CITED_AGENT_API_KEY" in result["notice"]
    assert "cak_" not in json.dumps(result)
    assert creds.get_token("local") == "a-login-that-was-not-tried"


# --- waiting -----------------------------------------------------------------


def test_waiting_sits_through_a_moment_without_answers(runner, cli_app, api):
    calls, replies = api
    replies["get_audit"] = [
        (200, {"status": "running"}),
        (503, {"error": "Busy", "status_code": 503}),
        httpx.ConnectError("reset"),
        (200, {"status": "running"}),
        (200, {"status": "completed", "summary": "Cited by 3 of 8."}),
    ]
    result = runner.invoke(
        cli_app, ["--env", "local", "--json", "audit", "get", "a1", "--wait"]
    )
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["status"] == "completed"
    assert len(calls) == 5


@pytest.mark.parametrize(("status", "asked"), [(503, 7), (404, 2)])
def test_waiting_still_ends_on_a_real_error(runner, cli_app, api, status, asked):
    calls, replies = api
    replies["get_audit"] = [
        (200, {"status": "running"}),
        (status, {"error": "No", "status_code": status}),
    ]
    result = _text(runner, cli_app, "audit", "get", "a1", "--wait")
    assert result.exit_code != 0
    assert len(calls) == asked


# --- files -------------------------------------------------------------------


@pytest.mark.parametrize("fmt", ["markdown", "fields"])
def test_a_running_audit_saves_no_report(runner, cli_app, api, tmp_path, fmt):
    _, replies = api
    replies["get_audit"] = (
        200, {"audit_id": "a1", "status": "running", "message": "Call get_audit again."}
    )
    target = tmp_path / "report.md"
    result = _text(
        runner, cli_app, "audit", "get", "a1", "--report", "plan", "--format", fmt,
        "--save", str(target),
    )
    assert result.exit_code == 1
    assert "running" in _said(result) and "cited audit get" in _said(result)
    assert not target.exists()


@pytest.mark.parametrize("where", ["missing/report.md", "."])
@pytest.mark.parametrize("fmt", ["markdown", "pdf"])
def test_a_save_path_that_cannot_work_is_refused_first(
    runner, cli_app, api, tmp_path, where, fmt
):
    calls, _ = api
    result = _text(
        runner, cli_app, "audit", "get", "a1", "--report", "plan", "--format", fmt,
        "--save", str(tmp_path / where),
    )
    assert result.exit_code == 2
    assert "--save" in _said(result)
    assert calls == []


def test_fix_files_to_a_path_that_is_a_file(runner, cli_app, api, tmp_path):
    _, replies = api
    replies["get_fixes"] = (200, {"files": [{"file_name": "a.md", "content": "x"}]})
    taken = tmp_path / "taken"
    taken.write_text("mine")
    result = _text(runner, cli_app, "fix", "get", "f1", "--save", str(taken))
    assert result.exit_code == 2
    assert "Can't write" in _said(result)
    assert taken.read_text() == "mine"


# --- the API can't be reached ------------------------------------------------


@respx.mock
@pytest.mark.parametrize(
    ("error", "says"),
    [(httpx.ReadTimeout("slow"), "did not answer in time"),
     (httpx.ConnectError("refused"), "Could not reach")],
)
def test_no_answer_is_an_error_not_a_crash(runner, cli_app, creds, error, says):
    respx.get(url__startswith=API).mock(side_effect=error)
    respx.post(url__startswith=API).mock(side_effect=error)
    for argv in (
        ["login", "--email", "a@example.com", "--password", "x"],
        ["audit", "get", "a1", "--report", "plan", "--format", "pdf"],
    ):
        result = _text(runner, cli_app, *argv)
        assert result.exit_code == 1
        assert says in _said(result)
        assert not isinstance(result.exception, httpx.HTTPError)


@respx.mock
def test_the_client_reports_no_answer_as_an_api_error():
    respx.get(f"{API}/x").mock(side_effect=httpx.ConnectError("refused"))
    with CitedClient(API) as client, pytest.raises(CitedAPIError) as caught:
        client.get("/x")
    assert (caught.value.status_code, caught.value.error_code) == (503, "api_unreachable")


# --- which business ----------------------------------------------------------


@pytest.mark.parametrize(
    ("argv", "tool", "sent"),
    [
        (["audit", "quote"], "quote_audit", "mine"),
        (["audit", "quote", "-b", "other"], "quote_audit", "other"),
        (["audit", "run"], "run_audit", "mine"),
        (["audit", "questions"], "draft_questions", "mine"),
        (["audit", "schedule"], "schedule_recheck", "mine"),
        (["audit", "run", "--site", "a.com", "--voucher", "V"], "run_audit", None),
        (["business", "brief"], "get_agent_brief", "mine"),
        (["business", "brief", "other"], "get_agent_brief", "other"),
        (["business", "brief", "-b", "other"], "get_agent_brief", "other"),
        (["recommend", "list"], "get_recommendations", "mine"),
        (["recommend", "list", "--audit", "a1"], "get_recommendations", None),
        (["fix", "generate", "--all"], "generate_fixes", "mine"),
        (["fix", "generate", "--all", "-b", "other"], "generate_fixes", "other"),
    ],
)
def test_the_default_business_is_used(runner, cli_app, api, argv, tool, sent):
    calls, _ = api
    ConfigManager().set("default_business_id", "mine")
    result = runner.invoke(cli_app, ["--env", "local", "--json", *argv])
    assert result.exit_code == 0, result.output
    assert calls[0][0] == tool
    assert calls[0][1].get("business_id") == sent


def test_the_brief_needs_no_id_with_one_business(runner, cli_app, api):
    calls, replies = api
    replies["get_business"] = (200, {"businesses": [{"id": "b1", "name": "Acme"}]})
    assert _text(runner, cli_app, "business", "brief").exit_code == 0
    assert calls[-1][:2] == ("get_agent_brief", {"business_id": "b1"})
    replies["get_business"] = (
        200, {"businesses": [{"id": "b1", "name": "Acme"}, {"id": "b2", "name": "Bolt"}]}
    )
    result = _text(runner, cli_app, "business", "brief")
    assert result.exit_code == 4
    assert "b1" in _said(result) and "b2" in _said(result)


# --- questions and alerts ----------------------------------------------------


def test_finishing_added_questions_keeps_the_add(runner, cli_app, api):
    _, replies = api
    replies["draft_questions"] = (200, {"status": "drafting", "job_id": "j1"})
    result = _text(runner, cli_app, "audit", "questions", "--add", "--no-wait", "-b", "b1")
    said = _said(result)
    assert "cited audit questions --job j1 --add --business b1" in said
    result = _text(runner, cli_app, "audit", "questions", "--regenerate", "--no-wait")
    assert "--add" not in _said(result)


def test_alerts_alone_send_no_schedule(runner, cli_app, api):
    calls, _ = api
    _text(runner, cli_app, "audit", "schedule", "--email")
    assert calls[0][1] == {"email_alerts": True}


# --- keys in another program's config ----------------------------------------


@pytest.mark.parametrize("as_json", [True, False])
def test_setup_never_prints_what_an_existing_entry_holds(
    runner, cli_app, creds, tmp_path, monkeypatch, as_json
):
    monkeypatch.setattr("cited_cli.commands.agent_setup._home", lambda: tmp_path)
    monkeypatch.setattr("cited_cli.commands.agent_setup._which", lambda name: None)
    (tmp_path / ".cursor").mkdir()
    (tmp_path / ".cursor" / "mcp.json").write_text(json.dumps({"mcpServers": {"cited": {
        "command": "npx --token SECRET1",
        "args": ["--header", "X-Agent-API-Key: SECRET2"],
        "env": {"CITED_AGENT_API_KEY": "SECRET3"},
        "url": "https://user:SECRET4@mcp.example.com/SECRET5?key=SECRET6",
    }}}))
    (tmp_path / ".codex").mkdir()
    (tmp_path / ".codex" / "config.toml").write_text(
        '[mcp_servers.cited]\ncommand = "cited-mcp"\n'
        '[mcp_servers.cited.env]\nCITED_TOKEN = "SECRET7"\n'
    )
    flag = ["--json"] if as_json else ["--text"]
    result = runner.invoke(cli_app, [*flag, "agent", "setup", "--yes"])
    assert "SECRET" not in result.output
    if as_json:
        entries = {r["client"]: r for r in json.loads(result.stdout)["results"]}
        assert entries["cursor"]["status"] == "conflict"
        assert entries["cursor"]["existing"] == {
            "url": "mcp.example.com", "command": "npx", "not_shown": ["args", "env"]
        }
        assert entries["codex"]["existing"] == {"command": "cited-mcp", "not_shown": ["env"]}


def test_the_buy_hints_name_commands_that_exist():
    """They sent people to `cited credits buy-audit`, which was never a command."""
    from cited_cli.commands.account import credits_app
    from cited_cli.utils.errors import _NEXT_STEPS

    commands = {command.name for command in credits_app.registered_commands}
    named = re.findall(r"cited credits ([a-z-]+)", " ".join(_NEXT_STEPS.values()))
    assert named and set(named) <= commands
