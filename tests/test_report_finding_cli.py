"""Plain-text reports open with Cited's finding and end with Cited's own top
fixes, the two fields a finished report carries for an assistant to pass on;
`cited business setup` sends every field `setup_business` takes."""

from __future__ import annotations

import json
import re

import httpx
import pytest
import respx

API = "http://localhost:8000"

FINDING = {
    "headline": "2 of 25 AI answers cited acme.com.",
    "text": "2 of 25 AI answers cited acme.com. It was left out when buyers asked: "
    "\u201cBest plumber in Austin?\u201d",
    "cited_answers": 2,
    "answers": 25,
}
TOP_FIXES = [
    {"id": "gptbot", "label": "GPTBot is blocked", "fix": "Allow GPTBot in robots.txt."},
    {"id": "org", "label": "No Organization markup", "fix": "Add Organization JSON-LD."},
    {"id": "empty", "label": "Nothing to do"},
]


@pytest.fixture
def tool_calls(creds):
    calls: list[tuple[str, dict]] = []
    responses: dict[str, tuple[int, dict]] = {}

    def _handler(request: httpx.Request) -> httpx.Response:
        name = request.url.path.rsplit("/", 1)[-1]
        calls.append((name, json.loads(request.content or b"{}")))
        status, body = responses.get(name, (200, {"ok": True}))
        return httpx.Response(status, json=body)

    with respx.mock:
        respx.post(url__startswith=f"{API}/agent/tools/").mock(side_effect=_handler)
        yield calls, responses


def _text(runner, cli_app, *args):
    result = runner.invoke(cli_app, ["--env", "local", "--text", *args])
    assert result.exit_code == 0, result.output
    return _plain(result.output)


def _plain(output: str) -> str:
    """Rich wraps at the console width, which differs by OS, and colours
    where it can (CI does): read the words only."""
    return " ".join(re.sub(r"\x1b\[[0-9;]*m", "", output).split())


def _assert_finding_then_fixes(text: str) -> None:
    assert text.startswith("2 of 25 AI answers cited acme.com. It was left out")
    assert "Cited's top fixes for the site" in text
    assert "1. GPTBot is blocked: Allow GPTBot in robots.txt." in text
    assert "2. No Organization markup: Add Organization JSON-LD." in text
    # A row with no fix text is not a fix to pass on
    assert "Nothing to do" not in text


def test_free_audit_opens_with_the_finding_and_gives_cited_fixes(runner, cli_app, tool_calls):
    _, responses = tool_calls
    responses["free_audit"] = (
        200,
        {
            "status": "completed",
            "domain": "acme.com",
            "executive_summary": {"headline": "acme.com scores 12/100."},
            "finding": FINDING,
            "top_fixes": TOP_FIXES,
            "share_url": "https://youcited.com/share/tok",
            "report_token": "tok",
        },
    )
    text = _text(runner, cli_app, "audit", "free", "acme.com")
    _assert_finding_then_fixes(text)
    assert text.index("left out") < text.index("acme.com scores 12/100.")
    assert text.index("top fixes") < text.index("Report: https://youcited.com/share/tok")


def test_a_voucher_audit_and_a_saved_audit_show_them_too(runner, cli_app, tool_calls):
    _, responses = tool_calls
    responses["check_audit"] = (
        200,
        {
            "status": "completed",
            "audit_type": "full",
            "domain": "acme.com",
            "finding": FINDING,
            "top_fixes": TOP_FIXES,
            "report_token": "tok",
        },
    )
    _assert_finding_then_fixes(_text(runner, cli_app, "audit", "check", "tok"))

    responses["get_audit"] = (
        200,
        {
            "status": "completed",
            "audit_id": "a1",
            "summary": "acme.com is cited in 2 of 25 answers.",
            "finding": FINDING,
            "top_fixes": TOP_FIXES,
            "questions": [{"number": 1, "question": "Best plumber in Austin?"}],
        },
    )
    _assert_finding_then_fixes(_text(runner, cli_app, "audit", "get", "a1"))


def test_a_report_without_them_prints_as_before(runner, cli_app, tool_calls):
    _, responses = tool_calls
    responses["free_audit"] = (
        200,
        {"status": "completed", "domain": "acme.com", "top_fixes": [], "report_token": "tok"},
    )
    text = _text(runner, cli_app, "audit", "free", "acme.com")
    assert "top fixes" not in text


def test_business_setup_sends_discovery_success_and_location(runner, cli_app, tool_calls):
    calls, _ = tool_calls
    result = runner.invoke(
        cli_app,
        ["--env", "local", "--json", "business", "setup", "--id", "b1",
         "--discovery-channel", "Google Maps", "--discovery-channel", "referrals",
         "--success", "More booked calls", "--address", "1 Main St",
         "--city", "Austin", "--region", "TX"],
    )
    assert result.exit_code == 0, result.output
    assert calls == [
        (
            "setup_business",
            {
                "business_id": "b1",
                "discovery_channels": ["Google Maps", "referrals"],
                "success_definition": "More booked calls",
                "address": "1 Main St",
                "city": "Austin",
                "region": "TX",
                "confirm": False,
            },
        )
    ]


def test_business_location_needs_a_saved_business(runner, cli_app, tool_calls):
    calls, _ = tool_calls
    result = runner.invoke(
        cli_app,
        ["--env", "local", "business", "setup", "--website", "acme.com", "--city", "Austin"],
    )
    assert result.exit_code == 2
    assert "change a saved business" in _plain(result.output)
    assert calls == []
