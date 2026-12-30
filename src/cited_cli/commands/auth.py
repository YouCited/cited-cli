from __future__ import annotations

import sys
from typing import Annotated

import typer

from cited_cli.commands.account import status as account_status
from cited_cli.output.formatter import OutputContext, print_error, print_success
from cited_cli.utils.errors import ExitCode
from cited_cli.utils.interactive import is_interactive
from cited_core.api import endpoints
from cited_core.auth.store import TokenStore
from cited_core.config.manager import ConfigManager

auth_app = typer.Typer(name="auth", help="Authentication commands.")

_VALID_PROVIDERS = ("google",)


def _get_ctx(ctx: typer.Context) -> tuple[OutputContext, ConfigManager, str]:
    obj = ctx.obj or {}
    out = obj.get("output", OutputContext())
    cfg = obj.get("config", ConfigManager())
    env = cfg.get_environment(
        profile=obj.get("profile", "default"),
        override=obj.get("env_override"),
    )
    return out, cfg, env


def _get_api_url(ctx: typer.Context, cfg: ConfigManager) -> str:
    obj = ctx.obj or {}
    return cfg.get_api_url(
        profile=obj.get("profile", "default"),
        env_override=obj.get("env_override"),
    )


def _refuse_password(ctx: typer.Context, command: str) -> None:
    """--email, --name and --password still parse, so an old script gets told."""
    out, _, _ = _get_ctx(ctx)
    print_error(
        "Cited no longer takes a password in the terminal. "
        f"Run `cited {command}` with no options to use your browser. "
        "A script or an agent can use an agent key: `cited agent signup`, "
        "or CITED_AGENT_API_KEY.",
        out,
    )
    raise typer.Exit(ExitCode.VALIDATION_ERROR)


def _browser_auth(
    out: OutputContext, api_url: str, env: str, provider: str | None = None,
    *, mode: str = "login",
) -> None:
    import webbrowser
    from urllib.parse import urlencode

    from cited_core.auth.oauth_server import OAuthCallbackServer

    callback_server = OAuthCallbackServer(timeout=120)
    callback_server.start()

    try:
        # Build the authorize-app URL — the backend handles login/consent/redirect
        params: dict[str, str] = {
            **callback_server.authorize_params(),
            "app_name": "cited-cli",
        }
        if provider:
            params["provider"] = provider
        if mode == "register":
            params["mode"] = "register"

        auth_url = f"{api_url}{endpoints.AUTHORIZE_APP}?{urlencode(params)}"

        action = "registration" if mode == "register" else "login"
        label = f"{provider} {action}" if provider else action
        out.console.print(f"Opening browser for {label}...")
        if not webbrowser.open(auth_url):
            out.console.print(
                f"\nCould not open browser. Visit this URL manually:\n{auth_url}"
            )
        out.console.print("[dim]Waiting for authentication...[/dim]")

        token = callback_server.wait_for_token()
        if not token:
            # Paste fallback for environments where localhost callback fails
            if is_interactive():
                out.console.print(
                    "\n[yellow]Browser callback timed out.[/yellow]\n"
                    "If you completed login in the browser, copy the token shown\n"
                    "on the success page and paste it below.\n"
                )
                pasted = typer.prompt("Paste token (or press Enter to cancel)", default="")
                if pasted.strip():
                    token = pasted.strip()
                else:
                    print_error("Authentication cancelled.", out)
                    raise typer.Exit(ExitCode.AUTH_ERROR)
            else:
                print_error("Authentication timed out. Please try again.", out)
                raise typer.Exit(ExitCode.AUTH_ERROR)

        store = TokenStore()
        store.save_token(env, token)
        via = f" via {provider}" if provider else ""
        success_msg = "Registered" if mode == "register" else "Logged in"
        print_success(f"{success_msg} on {env}{via}", out)
    finally:
        callback_server.shutdown()


def do_login(
    ctx: typer.Context,
    email: str | None = None,
    password: str | None = None,
    provider: str | None = None,
) -> None:
    """Shared login logic for both `cited login` and `cited auth login`."""
    if email or password:
        _refuse_password(ctx, "login")
    out, cfg, env = _get_ctx(ctx)
    api_url = _get_api_url(ctx, cfg)

    if provider and provider not in _VALID_PROVIDERS:
        print_error(
            f"Invalid provider '{provider}'. "
            f"Must be one of: {', '.join(_VALID_PROVIDERS)}",
            out,
        )
        raise typer.Exit(ExitCode.VALIDATION_ERROR)

    # Browser login: works in both TTY and non-TTY contexts. The browser opens
    # independently and the localhost callback server receives the token
    # without needing stdin.
    _browser_auth(out, api_url, env, provider, mode="login")


def do_logout(ctx: typer.Context) -> None:
    """Shared logout logic for both `cited logout` and `cited auth logout`."""
    out, cfg, env = _get_ctx(ctx)
    store = TokenStore()

    if store.has_token(env):
        store.delete_token(env)
        print_success(f"Logged out of {env}", out)
        return

    # An agent signed up with `cited agent signup` "logs out" by forgetting its key.
    if store.get_agent_key(env):
        store.delete_agent_key(env)
        print_success(f"Removed the saved agent key for {env}", out)
        return

    print_error(f"Not logged in to {env}", out)
    raise typer.Exit(ExitCode.ERROR)


def do_register(
    ctx: typer.Context,
    email: str | None = None,
    name: str | None = None,
    password: str | None = None,
    provider: str | None = None,
) -> None:
    """Shared register logic for both `cited register` and `cited auth register`."""
    if email or name or password:
        _refuse_password(ctx, "register")
    out, cfg, env = _get_ctx(ctx)
    api_url = _get_api_url(ctx, cfg)

    if provider and provider not in _VALID_PROVIDERS:
        print_error(
            f"Invalid provider '{provider}'. "
            f"Must be one of: {', '.join(_VALID_PROVIDERS)}",
            out,
        )
        raise typer.Exit(ExitCode.VALIDATION_ERROR)

    _browser_auth(out, api_url, env, provider, mode="register")


@auth_app.command()
def login(
    ctx: typer.Context,
    email: Annotated[str | None, typer.Option(hidden=True)] = None,
    password: Annotated[str | None, typer.Option(hidden=True)] = None,
    provider: Annotated[
        str | None,
        typer.Option(help="Sign-in provider: google"),
    ] = None,
) -> None:
    """Log in to Cited in your browser."""
    do_login(ctx, email, password, provider)


@auth_app.command()
def logout(ctx: typer.Context) -> None:
    """Log out and clear stored credentials."""
    do_logout(ctx)


@auth_app.command()
def register(
    ctx: typer.Context,
    email: Annotated[str | None, typer.Option(hidden=True)] = None,
    name: Annotated[str | None, typer.Option(hidden=True)] = None,
    password: Annotated[str | None, typer.Option(hidden=True)] = None,
    provider: Annotated[
        str | None,
        typer.Option(help="Sign-in provider: google"),
    ] = None,
) -> None:
    """Create a Cited account in your browser."""
    do_register(ctx, email, name, password, provider)


auth_app.command("status")(account_status)


@auth_app.command()
def token(ctx: typer.Context) -> None:
    """Print the raw JWT token (for piping to other tools)."""
    out, cfg, env = _get_ctx(ctx)
    store = TokenStore()
    t = store.get_token(env)

    if not t:
        print_error(f"Not logged in to {env}", out)
        raise typer.Exit(ExitCode.AUTH_ERROR)

    # Always print raw token to stdout, even in JSON mode
    sys.stdout.write(t + "\n")
