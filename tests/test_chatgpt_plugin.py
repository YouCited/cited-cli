"""The ChatGPT directory package (chatgpt-plugin/) says what the server does.

OpenAI reviews the package against the live server: the sign-in block must be
there and match the server's own settings, the review needs exactly five
positive and three negative cases, and the listing must not claim engines an
audit does not ask.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parent.parent / "chatgpt-plugin"
TOOLS = Path(__file__).resolve().parent.parent / "packages/core/src/cited_core/tools.json"
# Tools that answer at the ChatGPT address with no sign-in
NO_SIGN_IN = {"free_audit", "check_audit", "search_docs", "account_status"}
# Hidden at the ChatGPT address (no purchases in ChatGPT)
HIDDEN = {"buy_credits", "agent_signup"}


@pytest.fixture(scope="module")
def plugin() -> dict:
    return json.loads((PACKAGE / "plugin.json").read_text())["extensions"]["com.openai"]


@pytest.fixture(scope="module")
def server() -> dict:
    return json.loads((PACKAGE / "mcp.json").read_text())["mcpServers"]["cited"]


def _tool_names() -> set[str]:
    manifest = json.loads(TOOLS.read_text())
    return {tool["name"] for tool in manifest["tools"]}


def test_sign_in_is_declared_as_mixed_with_every_required_field(server):
    """The address answers some tools with no sign-in and asks for one on the
    rest. OpenAI requires the endpoints here even with discovery metadata."""
    assert server["url"] == "https://mcp.youcited.com/mcp/chatgpt"
    assert "headers" not in server
    auth = server["extensions"]["com.openai"]["auth"]
    assert auth["type"] == "mixed"
    assert auth["client"] == {"mode": "dcr"}
    for key in ("authorizationUrl", "tokenUrl", "registrationUrl"):
        assert auth[key].startswith("https://mcp.youcited.com/oauth/"), key


def test_review_has_five_positive_and_three_negative_cases(plugin):
    cases = plugin["review"]["test_cases"]
    assert len(cases["positive"]) == 5
    assert len(cases["negative"]) == 3
    for case in cases["positive"]:
        assert set(case) >= {"description", "prompt", "tools_triggered", "expected_behavior"}
    for case in cases["negative"]:
        # No field for it, so the description says what should happen
        assert set(case) == {"description", "prompt"}
        assert ":" in case["description"]


def test_review_cases_name_real_tools_and_start_with_no_sign_in(plugin):
    names = _tool_names()
    positive = plugin["review"]["test_cases"]["positive"]
    for case in positive:
        tools = {name.strip() for name in case["tools_triggered"].split(",")}
        assert tools <= names, tools - names
        assert not tools & HIDDEN
    # A reviewer's first two tries need no account
    for case in positive[:2]:
        tools = {name.strip() for name in case["tools_triggered"].split(",")}
        assert tools <= NO_SIGN_IN
        assert "no sign-in" in case["expected_behavior"]


def test_the_listing_claims_only_what_each_audit_asks(plugin):
    """The quick check asks ChatGPT only (prod: LIGHT_AUDIT_CITATION_PROVIDERS
    is openai). The listing once said it asked four engines."""
    copy = plugin["interface"]["longDescription"]
    quick = copy[copy.index("quick check") : copy.index("With a Cited account")]
    assert "ChatGPT" in quick
    for engine in ("Gemini", "Claude", "Google AI Mode"):
        assert engine not in quick
    assert plugin["review"]["commerce"] is False
    # No prices in the listing (OpenAI's guidelines, 5.1)
    assert "$" not in json.dumps(plugin["interface"])


def test_the_onboarding_skill_follows_an_audit_with_the_read_only_check():
    skill = (PACKAGE / "skills/get-started/SKILL.md").read_text()
    assert "`check_audit`" in skill
    assert "Never call `free_audit` again" in skill
