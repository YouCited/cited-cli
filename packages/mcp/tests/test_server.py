"""cited-mcp: tool surface, docs counts and the login flow."""

from __future__ import annotations

import re
from pathlib import Path

import httpx
import respx

from cited_core.api.client import CitedClient
from cited_core.tools import bundled_manifest, tool_names
from cited_mcp.server import CitedSession, build_session, call, tool_list

_PKG = Path(__file__).resolve().parent.parent
API = "http://localhost:8000"


def _session(store) -> CitedSession:
    return CitedSession(
        client=CitedClient(API), env="local", api_url=API, manifest=bundled_manifest(), store=store
    )


def test_tool_surface_is_the_manifest_plus_login_and_logout(store):
    names = [t.name for t in tool_list(_session(store))]
    assert names == [*tool_names(), "login", "logout"]


def test_docs_name_the_live_tool_count(store):
    """README and SKILL.md must not advertise a stale tool count."""
    live = len(tool_list(_session(store)))
    for doc in ("README.md", "SKILL.md"):
        counts = {int(n) for n in re.findall(r"\b(\d{1,3}) tools\b", (_PKG / doc).read_text())}
        assert counts <= {live}, f"{doc} mentions {counts} tools; the server has {live}"


@respx.mock
def test_build_session_falls_back_to_the_bundled_manifest(store, monkeypatch):
    monkeypatch.setenv("CITED_ENV", "local")
    monkeypatch.delenv("CITED_TOKEN", raising=False)
    monkeypatch.delenv("CITED_AGENT_API_KEY", raising=False)
    respx.get(f"{API}/agent/tools").mock(return_value=httpx.Response(503))
    session = build_session()
    try:
        assert tool_names(session.manifest) == tool_names()
        assert session.env == "local"
    finally:
        session.client.close()


def test_login_with_force_drops_the_old_session(store):
    session = _session(store)
    store.save_token("local", "old")
    session.client.set_token("old")
    result = call(session, "login", {"force": True}).structured_content
    assert result["action_required"] is True
    assert store.get_token("local") is None
    assert session.client.token is None


@respx.mock
def test_setup_business_proposes_first_like_the_hosted_server(store):
    """Cited saves at once for a `cited` client that sends no confirm (older
    releases), so this one always says: the agent gets the proposal first."""
    import json

    sent: list[dict] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"confirmation_required": True, "proposal": {}})

    respx.post(f"{API}/agent/tools/setup_business").mock(side_effect=_handler)
    session = _session(store)
    call(session, "setup_business", {"website": "acme.com"})
    call(session, "setup_business", {"website": "acme.com", "confirm": True})
    assert sent == [
        {"website": "acme.com", "confirm": False},
        {"website": "acme.com", "confirm": True},
    ]
