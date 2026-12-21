"""Prod smoke tests: the CLI and cited-mcp against api.youcited.com.

Nothing here spends credits: spending tools are only called without
``confirm``, which returns the price. Run with ``pytest tests/live --live``.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import pytest

from cited_core.tools import bundled_manifest

pytestmark = pytest.mark.live

PROD = "https://api.youcited.com"
# Free audits of a domain are cached for 24 hours, so a nightly run starts at
# most one real audit a day.
FREE_AUDIT_DOMAIN = "youcited.com"


def cited(runner, cli_app, *args: str) -> dict:
    result = runner.invoke(cli_app, ["--env", "prod", "--json", *args])
    assert result.exit_code == 0, result.output
    data: dict = json.loads(result.stdout)
    return data


def test_bundled_tool_list_matches_prod():
    live = httpx.get(f"{PROD}/agent/tools", timeout=30).raise_for_status().json()
    bundled = bundled_manifest()
    assert [t["name"] for t in live["tools"]] == [t["name"] for t in bundled["tools"]]
    assert live == bundled, (
        "The API's tools changed. Run: python scripts/sync_tools_manifest.py, "
        "then update the CLI commands if a tool was added or its arguments changed."
    )


def test_tools_list_reads_prod(runner, cli_app):
    data = cited(runner, cli_app, "tools", "list")
    assert len(data["tools"]) == len(bundled_manifest()["tools"])


def test_status_without_login(runner, cli_app):
    data = cited(runner, cli_app, "status")
    assert data["signed_in"] is False
    assert data["prices"]["credit_value_usd"] == 1


def test_free_audit(runner, cli_app):
    data = cited(runner, cli_app, "audit", "free", FREE_AUDIT_DOMAIN)
    assert data["status"] == "completed"
    assert data["domain"] == FREE_AUDIT_DOMAIN
    assert data["share_url"].startswith("https://")
    assert data["cache_hours"] == 24
    assert data["questions"]


def test_free_audit_executive_report_in_every_format(runner, cli_app, tmp_path):
    """A free audit has the Executive Report: as Markdown, fields and a PDF,
    by its report token with no login. The other two need a paid audit."""
    token = cited(runner, cli_app, "audit", "free", FREE_AUDIT_DOMAIN)["report_token"]
    markdown = cited(runner, cli_app, "audit", "check", token, "--report", "executive")
    assert markdown["markdown"].lstrip().startswith("#")
    assert markdown["revision"]
    assert [d["type"] for d in markdown["downloads"]] == ["executive"]
    fields = cited(
        runner, cli_app, "audit", "check", token, "--report", "executive", "--format", "fields"
    )
    assert fields["report"]["type"] == "executive"
    pdf = tmp_path / "executive.pdf"
    saved = cited(
        runner, cli_app, "audit", "check", token, "--report", "executive",
        "--format", "pdf", "--save", str(pdf),
    )
    assert saved["bytes"] > 1000 and pdf.read_bytes().startswith(b"%PDF")
    for report in ("plan", "advanced"):
        refused = runner.invoke(
            cli_app, ["--env", "prod", "--json", "audit", "check", token, "--report", report]
        )
        assert refused.exit_code != 0
        assert "paid audit" in refused.stderr


def test_docs_search(runner, cli_app):
    data = cited(runner, cli_app, "docs", "search", "credits")
    assert any(r["path"] == "getting-started/credits-and-pricing" for r in data["results"])


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
async def test_cited_mcp_over_stdio(anyio_backend, tmp_path):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    here = Path(sys.executable).parent
    command = next(
        (str(p) for p in (here / "cited-mcp", here / "cited-mcp.exe") if p.exists()),
        shutil.which("cited-mcp"),
    )
    assert command, "cited-mcp is not installed"
    env = {
        **os.environ,
        "HOME": str(tmp_path),
        "USERPROFILE": str(tmp_path),
        "CITED_ENV": "prod",
    }
    env.pop("CITED_AGENT_API_KEY", None)
    params = StdioServerParameters(command=command, env=env)
    async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        tools = {t.name: t for t in (await session.list_tools()).tools}
        assert "free_audit" in tools and "login" in tools
        # Long reports come in parts on one revision (YouCited/cited #638, #640)
        for name in ("get_audit", "check_audit"):
            properties = tools[name].input_schema["properties"]
            assert {"report", "format", "part", "revision"} <= set(properties)
        result = await session.call_tool("search_docs", {"query": "credits"})
        assert not result.is_error
        assert result.structured_content["results"]


# With the test account's agent key (CITED_SMOKE_AGENT_KEY). Read-only, or
# spending tools without confirm.


def test_status_signed_in(runner, cli_app, agent_key):
    data = cited(runner, cli_app, "status")
    assert data["signed_in"] is True


def test_business_and_audits(runner, cli_app, smoke_business):
    cited(runner, cli_app, "business", "get", smoke_business)
    cited(runner, cli_app, "audit", "get", "--business", smoke_business)
    # Recommendations and fixes come from the newest finished audit. Until the
    # account has one they answer 404 no_audit, and while that audit has no
    # recommendations, 404 no_recommendations. Both are right answers here; the
    # weekly paid check is the test that needs real recommendations.
    for args in (("recommend", "list"), ("fix", "list")):
        result = runner.invoke(
            cli_app, ["--env", "prod", "--json", *args, "--business", smoke_business]
        )
        if result.exit_code != 0:
            error_code = json.loads(result.stderr).get("error_code")
            assert error_code in {"no_audit", "no_recommendations"}, result.output


# get_audit returns a Markdown report longer than this in parts
REPORT_PART_CHARS = 30_000


def test_three_reports_of_a_paid_audit(runner, cli_app, smoke_business, tmp_path):
    """The test account's newest finished audit: each report type as the whole
    Markdown file (a long one read in parts and joined), as fields and as a PDF."""
    audits = cited(runner, cli_app, "audit", "get", "--business", smoke_business)["audits"]
    done = [a for a in audits if a.get("status") == "completed"]
    if not done:
        pytest.skip("The test account has no finished audit yet")
    audit_id = str(done[0]["audit_id"])
    whole: dict[str, str] = {}
    for report in ("executive", "plan", "advanced"):
        markdown = cited(runner, cli_app, "audit", "get", audit_id, "--report", report)
        text = markdown["markdown"]
        assert text.strip(), report
        assert "part" not in markdown and markdown["revision"]
        if len(text) > REPORT_PART_CHARS:
            assert markdown["parts"] > 1
        whole[report] = text
        fields = cited(
            runner, cli_app, "audit", "get", audit_id, "--report", report, "--format", "fields"
        )
        assert fields["report"]["type"] == report
        pdf = tmp_path / f"{report}.pdf"
        cited(
            runner, cli_app, "audit", "get", audit_id, "--report", report,
            "--format", "pdf", "--save", str(pdf),
        )
        assert pdf.read_bytes().startswith(b"%PDF"), report
    first = cited(
        runner, cli_app, "audit", "get", audit_id, "--report", "advanced", "--part", "1"
    )
    assert whole["advanced"].startswith(first["markdown"])
    if first.get("parts", 1) > 1:
        later = runner.invoke(
            cli_app,
            ["--env", "prod", "--json", "audit", "get", audit_id, "--report", "advanced",
             "--part", "2", "--revision", "not-the-revision"],
        )
        assert later.exit_code != 0 and "changed" in later.stderr


def test_audit_run_only_quotes_without_confirm(runner, cli_app, smoke_business):
    data = cited(runner, cli_app, "audit", "run", "--business", smoke_business)
    assert data["confirmation_required"] is True


HOSTED_MCP = "https://mcp.youcited.com/mcp"
PLUGIN_SKILLS = Path(__file__).resolve().parents[2] / "cited-plugins" / "skills"


def _hosted_mcp(agent_key: str, method: str, params: dict | None = None) -> dict:
    """One 2026-07-28 request to the hosted MCP server, signed in with the key."""
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": method,
        "params": {
            **(params or {}),
            "_meta": {
                "io.modelcontextprotocol/protocolVersion": "2026-07-28",
                "io.modelcontextprotocol/clientCapabilities": {},
                "io.modelcontextprotocol/clientInfo": {"name": "cited-ci", "version": "1"},
            },
        },
    }
    headers = {
        "Authorization": f"Bearer {agent_key}",
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": "2026-07-28",
        "Mcp-Method": method,
        "User-Agent": "cited-ci",
    }
    if method == "resources/read":  # 2026-07-28 routing header, must equal the uri
        headers["Mcp-Name"] = params["uri"] if params else ""
    response = httpx.post(HOSTED_MCP, json=body, headers=headers, timeout=30)
    assert response.status_code == 200, response.text
    data = response.json()
    assert "error" not in data, data
    return data["result"]


def test_hosted_mcp_serves_the_plugin_skills(agent_key):
    """mcp.youcited.com serves the same skills, byte for byte, as cited-plugins."""
    import hashlib

    discovered = _hosted_mcp(agent_key, "server/discover")
    assert "io.modelcontextprotocol/skills" in discovered["capabilities"]["extensions"]

    served = {e["frontmatter"]["name"]: e for e in _hosted_mcp(agent_key, "skills/list")["skills"]}
    local = {p.parent.name: p.read_bytes() for p in PLUGIN_SKILLS.glob("*/SKILL.md")}
    assert set(served) == set(local)
    for name, raw in local.items():
        entry = next(r for r in served[name]["resources"] if r["uri"].endswith("/SKILL.md"))
        assert entry["digest"] == "sha256:" + hashlib.sha256(raw).hexdigest(), (
            f"{name}: cited-plugins and the backend's services/agent_skills differ"
        )

    read = _hosted_mcp(agent_key, "resources/read", {"uri": served["geo-audit"]["uri"]})
    assert read["contents"][0]["text"].encode("utf-8") == local["geo-audit"]


def test_chatgpt_package_sign_in_settings_match_the_server():
    """OpenAI reads the sign-in endpoints from the package (chatgpt-plugin/mcp.json),
    not from discovery, so they must be the server's own."""
    package = Path(__file__).resolve().parents[2] / "chatgpt-plugin" / "mcp.json"
    server = json.loads(package.read_text())["mcpServers"]["cited"]
    auth = server["extensions"]["com.openai"]["auth"]
    url = urlsplit(server["url"])

    resource = httpx.get(
        f"{url.scheme}://{url.netloc}/.well-known/oauth-protected-resource{url.path}",
        timeout=30,
    ).json()
    assert resource["resource"] == server["url"]
    (issuer,) = resource["authorization_servers"]
    published = httpx.get(f"{issuer}/.well-known/oauth-authorization-server", timeout=30).json()

    assert auth["authorizationUrl"] == published["authorization_endpoint"]
    assert auth["tokenUrl"] == published["token_endpoint"]
    assert auth["registrationUrl"] == published["registration_endpoint"]
    assert auth["client"]["mode"] == "dcr"
