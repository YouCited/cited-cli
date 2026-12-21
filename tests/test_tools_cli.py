"""CLI commands: each one runs one tool with the right arguments."""

from __future__ import annotations

import json

import httpx
import pytest
import respx

API = "http://localhost:8000"


@pytest.fixture
def tool_calls(creds):
    """Mock every tool; record (name, arguments). Set responses via the dict."""
    calls: list[tuple[str, dict]] = []
    responses: dict[str, tuple[int, dict]] = {}

    def _handler(request: httpx.Request) -> httpx.Response:
        name = request.url.path.rsplit("/", 1)[-1]
        calls.append((name, json.loads(request.content or b"{}")))
        status, body = responses.get(name, (200, {"ok": True}))
        if callable(body):
            body = body(calls)
        return httpx.Response(status, json=body)

    with respx.mock:
        respx.post(url__startswith=f"{API}/agent/tools/").mock(side_effect=_handler)
        yield calls, responses


def _cli(runner, cli_app, *args):
    return runner.invoke(cli_app, ["--env", "local", "--json", *args])


@pytest.mark.parametrize(
    ("argv", "tool", "arguments"),
    [
        (["status"], "account_status", {}),
        (["auth", "status"], "account_status", {}),
        (["audit", "free", "acme.com", "--no-wait"], "free_audit", {"url": "acme.com"}),
        (
            ["audit", "free", "acme.com", "--focus", "uniform rentals", "--no-wait"],
            "free_audit",
            {"url": "acme.com", "focus": "uniform rentals"},
        ),
        (["agent", "signup", "--name", "Claude"], "agent_signup", {"agent_name": "Claude"}),
        (
            ["agent", "signup", "--free-audit", "instant_ab_cd"],
            "agent_signup",
            {"free_audit_token": "instant_ab_cd"},
        ),
        (["credits", "buy", "pack_20"], "buy_credits", {"pack_id": "pack_20"}),
        (["credits", "buy", "--one-audit"], "buy_credits", {"one_audit": True}),
        (["credits", "buy", "--voucher", "HELLO"], "buy_credits", {"voucher_code": "HELLO"}),
        (
            ["business", "setup", "-w", "acme.com", "--persona", "Ops lead: buys tools"],
            "setup_business",
            {"website": "acme.com",
             "personas": [{"name": "Ops lead", "description": "buys tools"}],
             "confirm": False},
        ),
        (
            ["business", "setup", "-w", "acme.com", "--no-read-site"],
            "setup_business",
            {"website": "acme.com", "read_site": False, "confirm": False},
        ),
        (
            ["business", "setup", "--id", "b1", "--remove-offering", "o1"],
            "setup_business",
            {"business_id": "b1", "offerings": [{"id": "o1", "remove": True}],
             "confirm": False},
        ),
        (["business", "get"], "get_business", {}),
        (["business", "get", "b1"], "get_business", {"business_id": "b1"}),
        (["business", "brief", "b1"], "get_agent_brief", {"business_id": "b1"}),
        (
            ["audit", "questions", "-q", "best widgets", "-q", "widget makers"],
            "draft_questions",
            {"questions": ["best widgets", "widget makers"]},
        ),
        (["audit", "quote", "-m", "gpt-5"], "quote_audit", {"models": ["gpt-5"]}),
        (["audit", "run", "--yes"], "run_audit", {"confirm": True}),
        (
            ["audit", "run", "--site", "acme.com", "--voucher", "CITED-AAAA"],
            "run_audit",
            {"url": "acme.com", "voucher": "CITED-AAAA"},
        ),
        (
            ["audit", "run", "--site", "acme.com", "--voucher", "CITED-AAAA",
             "--focus", "uniform rentals"],
            "run_audit",
            {"url": "acme.com", "voucher": "CITED-AAAA", "focus": "uniform rentals"},
        ),
        (["audit", "get"], "get_audit", {}),
        (
            ["audit", "check", "instant_ab", "--voucher", "CITED-AAAA"],
            "check_audit",
            {"report_token": "instant_ab", "voucher": "CITED-AAAA"},
        ),
        (["audit", "get", "a1", "--answers"], "get_audit",
         {"audit_id": "a1", "include_answers": True}),
        (["audit", "get", "a1", "--question", "3"], "get_audit",
         {"audit_id": "a1", "question": "3"}),
        (["audit", "compare", "a2", "--baseline", "a1"], "compare_audits",
         {"audit_id": "a2", "baseline_audit_id": "a1"}),
        (["audit", "schedule", "--every", "14", "--no-email"], "schedule_recheck",
         {"every_days": 14, "email_alerts": False}),
        (["recommend", "list", "--audit", "a1"], "get_recommendations", {"audit_id": "a1"}),
        (["recommend", "set", "k1", "done"], "update_recommendation",
         {"item_key": "k1", "status": "done"}),
        (["fix", "generate", "k1", "k2"], "generate_fixes", {"item_keys": ["k1", "k2"]}),
        (["fix", "generate", "--site-checks"], "generate_fixes", {"site_checks": True}),
        (["fix", "generate", "k1", "--regenerate"], "generate_fixes",
         {"item_keys": ["k1"], "regenerate": True}),
        (
            ["fix", "generate", "k1", "--max-credits", "1", "--approval", "fa_abc"],
            "generate_fixes",
            {"item_keys": ["k1"], "confirm": True, "max_credits": 1, "approval": "fa_abc"},
        ),
        (["fix", "list", "--state", "ready"], "get_fixes", {"state": "ready"}),
        (["fix", "get", "f1"], "get_fixes", {"fix_id": "f1"}),
        (["fix", "done", "f1"], "update_fix", {"fix_id": "f1", "action": "done"}),
        (["fix", "undo", "f1"], "update_fix", {"fix_id": "f1", "action": "undo"}),
        (["fix", "verify", "f1"], "update_fix", {"fix_id": "f1", "action": "verify"}),
        (
            ["fix", "retry", "f1"],
            "update_fix",
            {"fix_id": "f1", "action": "retry_missing"},
        ),
        (["docs", "search", "credits"], "search_docs", {"query": "credits", "limit": 5}),
        (["docs", "get", "billing/credits"], "search_docs", {"path": "billing/credits"}),
        (["tools", "call", "get_audit", '{"limit": 3}'], "get_audit", {"limit": 3}),
    ],
)
def test_command_runs_its_tool(runner, cli_app, tool_calls, argv, tool, arguments):
    calls, _ = tool_calls
    result = _cli(runner, cli_app, *argv)
    assert result.exit_code == 0, result.output
    assert calls == [(tool, arguments)]


def test_json_output_is_the_tool_result(runner, cli_app, tool_calls):
    _, responses = tool_calls
    responses["get_business"] = (200, {"businesses": [{"id": "b1", "name": "Acme"}]})
    result = _cli(runner, cli_app, "business", "get")
    assert json.loads(result.output) == {"businesses": [{"id": "b1", "name": "Acme"}]}


def test_tool_errors_set_the_exit_code(runner, cli_app, tool_calls):
    _, responses = tool_calls
    responses["run_audit"] = (
        402,
        {"error": "Not enough credits", "status_code": 402, "error_type": "insufficient_credits",
         "credits_needed": 8},
    )
    result = _cli(runner, cli_app, "audit", "run", "--yes")
    assert result.exit_code == 6
    responses["get_business"] = (
        401, {"error": "Sign in first", "status_code": 401, "error_type": "login_required"}
    )
    assert _cli(runner, cli_app, "business", "get").exit_code == 2


def test_spending_without_yes_in_json_mode_only_quotes(runner, cli_app, tool_calls):
    calls, responses = tool_calls
    responses["run_audit"] = (
        200, {"confirmation_required": True, "credits": 10, "message": "Ask the user"}
    )
    result = _cli(runner, cli_app, "audit", "run")
    assert result.exit_code == 0
    assert json.loads(result.output)["confirmation_required"] is True
    assert calls == [("run_audit", {})]


_FIX_QUOTE = {
    "confirmation_required": True,
    "price": {
        "fixes": 2,
        "included": 1,
        "credits": 1,
        "items": [
            {"item_key": "k1", "title": "Best plumber?", "credits": 0,
             "what": "new fix, free with the audit"},
            {"item_key": "k2", "title": "Emergency plumber?", "credits": 1,
             "what": "new fix", "why": "this item already had its free fix"},
        ],
    },
    "approval": "fa_quote1",
    "message": "2 fixes: 1 free with the audit, 1 credit for the rest.",
}


def _fix_tool(seen):
    """The generate_fixes tool: paid work needs confirm, a price and an approval."""
    sent = seen[-1][1]
    if sent.get("confirm") and "max_credits" in sent and sent.get("approval"):
        return {"queued": [{"item_key": "k2", "fix_id": "f2"}], "credits_charged": 1}
    return _FIX_QUOTE


def test_fix_generate_yes_spends_only_the_quote_it_was_given(runner, cli_app, tool_calls):
    """--yes is a yes to the quoted price for the quoted fixes, never a blank cheque:
    the price and the approval code from the quote go with the confirming call."""
    calls, responses = tool_calls
    responses["generate_fixes"] = (200, _fix_tool)
    result = _cli(runner, cli_app, "fix", "generate", "k1", "k2", "--yes")
    assert result.exit_code == 0, result.output
    assert calls == [
        ("generate_fixes", {"item_keys": ["k1", "k2"]}),
        (
            "generate_fixes",
            {"item_keys": ["k1", "k2"], "confirm": True, "max_credits": 1,
             "approval": "fa_quote1"},
        ),
    ]
    assert json.loads(result.output)["credits_charged"] == 1


def test_fix_generate_never_sends_a_bare_confirm(runner, cli_app, tool_calls):
    calls, responses = tool_calls
    responses["generate_fixes"] = (200, _fix_tool)
    for argv in (["k1", "--yes"], ["--all", "--yes"], ["--site-checks", "--yes"], ["k1"]):
        calls.clear()
        assert _cli(runner, cli_app, "fix", "generate", *argv).exit_code == 0
        for _, sent in calls:
            assert not sent.get("confirm") or (
                sent.get("approval") and "max_credits" in sent
            )


def test_fix_generate_in_json_mode_returns_the_quote_and_its_approval(
    runner, cli_app, tool_calls
):
    calls, responses = tool_calls
    responses["generate_fixes"] = (200, _fix_tool)
    result = _cli(runner, cli_app, "fix", "generate", "k1", "k2")
    assert result.exit_code == 0
    quote = json.loads(result.output)
    assert quote["confirmation_required"] is True and quote["approval"] == "fa_quote1"
    assert calls == [("generate_fixes", {"item_keys": ["k1", "k2"]})]

    # The caller shows it to someone, then confirms that quote and no other
    calls.clear()
    result = _cli(
        runner, cli_app, "fix", "generate", "k1", "k2",
        "--max-credits", "1", "--approval", "fa_quote1",
    )
    assert result.exit_code == 0, result.output
    assert calls == [
        (
            "generate_fixes",
            {"item_keys": ["k1", "k2"], "confirm": True, "max_credits": 1,
             "approval": "fa_quote1"},
        )
    ]


def test_fix_generate_approval_needs_its_price(runner, cli_app, tool_calls):
    calls, _ = tool_calls
    result = _cli(runner, cli_app, "fix", "generate", "k1", "--approval", "fa_quote1")
    assert result.exit_code == 2
    assert calls == []


def test_fix_generate_yes_stays_under_the_limit(runner, cli_app, tool_calls):
    calls, responses = tool_calls
    responses["generate_fixes"] = (200, _fix_tool)
    result = _cli(runner, cli_app, "fix", "generate", "k1", "k2", "--yes", "--max-credits", "0")
    assert result.exit_code == 0
    assert json.loads(result.output)["confirmation_required"] is True
    assert calls == [("generate_fixes", {"item_keys": ["k1", "k2"]})]

    calls.clear()
    result = runner.invoke(
        cli_app,
        ["--env", "local", "--text", "fix", "generate", "k1", "k2", "--yes",
         "--max-credits", "0"],
    )
    assert result.exit_code == 1
    assert "Nothing was started" in result.output
    assert calls == [("generate_fixes", {"item_keys": ["k1", "k2"]})]


def test_fix_generate_shows_each_fix_and_asks(runner, cli_app, tool_calls, monkeypatch):
    monkeypatch.setattr("cited_cli.utils.interactive.is_interactive", lambda: True)
    calls, responses = tool_calls
    responses["generate_fixes"] = (200, _fix_tool)
    result = runner.invoke(
        cli_app, ["--env", "local", "--text", "fix", "generate", "k1", "k2"], input="y\n"
    )
    assert result.exit_code == 0, result.output
    assert "Emergency plumber?: new fix (1 credit, this item already had its free fix)" in (
        " ".join(result.output.split())
    )
    assert "Total: 1 credit" in result.output
    assert calls[-1] == (
        "generate_fixes",
        {"item_keys": ["k1", "k2"], "confirm": True, "max_credits": 1, "approval": "fa_quote1"},
    )

    calls.clear()
    result = runner.invoke(
        cli_app, ["--env", "local", "--text", "fix", "generate", "k1", "k2"], input="n\n"
    )
    assert result.exit_code == 1
    assert calls == [("generate_fixes", {"item_keys": ["k1", "k2"]})]


def test_fix_generate_free_work_needs_no_second_call(runner, cli_app, tool_calls):
    calls, responses = tool_calls
    responses["generate_fixes"] = (200, {"queued": [{"item_key": "k1", "fix_id": "f1"}]})
    assert _cli(runner, cli_app, "fix", "generate", "k1", "--yes").exit_code == 0
    assert calls == [("generate_fixes", {"item_keys": ["k1"]})]


def test_audit_run_yes_sends_the_spend_limit(runner, cli_app, tool_calls):
    calls, _ = tool_calls
    assert _cli(runner, cli_app, "audit", "run", "--yes", "--max-credits", "12").exit_code == 0
    assert calls == [("run_audit", {"confirm": True, "max_credits": 12})]


def test_audit_run_confirms_at_the_price_shown(runner, cli_app, tool_calls, monkeypatch):
    """Saying yes to 10 credits sends max_credits=10, so a price change charges nothing."""
    monkeypatch.setattr("cited_cli.utils.interactive.is_interactive", lambda: True)
    calls, responses = tool_calls
    responses["run_audit"] = (
        200,
        lambda seen: {"status": "running", "audit_id": "a1"}
        if seen[-1][1].get("confirm")
        else {"confirmation_required": True, "credits": 10, "message": "This audit spends 10"},
    )
    result = runner.invoke(cli_app, ["--env", "local", "--text", "audit", "run"], input="y\n")
    assert result.exit_code == 0, result.output
    assert calls == [("run_audit", {}), ("run_audit", {"confirm": True, "max_credits": 10})]

    calls.clear()
    result = runner.invoke(
        cli_app, ["--env", "local", "--text", "audit", "run", "--max-credits", "8"], input="y\n"
    )
    assert result.exit_code == 0, result.output
    assert calls[-1] == ("run_audit", {"confirm": True, "max_credits": 8})

    calls.clear()
    result = runner.invoke(cli_app, ["--env", "local", "--text", "audit", "run"], input="n\n")
    assert result.exit_code == 1
    assert calls == [("run_audit", {})]


def test_a_spend_limit_is_not_for_a_voucher_audit(runner, cli_app, tool_calls):
    calls, _ = tool_calls
    result = _cli(
        runner, cli_app, "audit", "run", "--site", "acme.com", "--voucher", "CITED-AAAA",
        "--max-credits", "10",
    )
    assert result.exit_code == 2
    assert calls == []


def test_credits_buy_quotes_the_saved_card_in_json_mode(runner, cli_app, tool_calls):
    calls, responses = tool_calls
    responses["buy_credits"] = (
        200, {"confirmation_required": True, "price": {"card": "Visa ending 4242"}},
    )
    result = _cli(runner, cli_app, "credits", "buy", "pack_50")
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["confirmation_required"] is True
    assert calls == [("buy_credits", {"pack_id": "pack_50"})]


def test_credits_buy_yes_charges_and_link_skips_the_card(runner, cli_app, tool_calls):
    calls, responses = tool_calls
    responses["buy_credits"] = (200, {"bought": True, "credits_added": 55})
    assert _cli(runner, cli_app, "credits", "buy", "pack_50", "--yes").exit_code == 0
    assert _cli(runner, cli_app, "credits", "buy", "pack_50", "--link").exit_code == 0
    assert calls == [
        ("buy_credits", {"pack_id": "pack_50", "confirm": True}),
        ("buy_credits", {"pack_id": "pack_50", "use_saved_card": False}),
    ]


def test_voucher_audit_needs_both_the_site_and_the_code(runner, cli_app, tool_calls):
    calls, _ = tool_calls
    assert _cli(runner, cli_app, "audit", "run", "--voucher", "CITED-AAAA").exit_code == 2
    assert _cli(runner, cli_app, "audit", "run", "--site", "acme.com").exit_code == 2
    assert calls == []


def test_focus_goes_with_a_voucher(runner, cli_app, tool_calls):
    calls, _ = tool_calls
    result = _cli(runner, cli_app, "audit", "run", "--focus", "uniform rentals")
    assert result.exit_code == 2
    assert calls == []


def test_voucher_audit_shows_its_focus_and_a_focus_it_did_not_use(
    runner, cli_app, tool_calls
):
    _, responses = tool_calls
    responses["run_audit"] = (
        200,
        {
            "audit_type": "full",
            "in_account": False,
            "status": "processing",
            "domain": "acme.com",
            "report_token": "instant_ab",
            "question_focus": "uniform rentals",
            "focus_not_applied": "table linens",
            "voucher": {"code": "CITED-AAAA", "applied": True},
        },
    )
    result = runner.invoke(
        cli_app,
        ["--env", "local", "--text", "audit", "run", "--site", "acme.com",
         "--voucher", "CITED-AAAA", "--focus", "table linens"],
    )
    assert result.exit_code == 0, result.output
    text = " ".join(result.output.split())
    assert "Questions focused on: uniform rentals" in text
    assert "'table linens' was not used" in text


def test_voucher_audit_works_without_a_login(runner, cli_app, creds):
    """No saved login or key: the call goes out with no credentials."""
    seen: dict = {}

    def _handler(request: httpx.Request) -> httpx.Response:
        seen["headers"] = request.headers
        return httpx.Response(200, json={"status": "pending", "in_account": False})

    with respx.mock:
        respx.post(f"{API}/agent/tools/run_audit").mock(side_effect=_handler)
        result = _cli(
            runner, cli_app, "audit", "run", "--site", "acme.com", "--voucher", "CITED-AAAA"
        )
    assert result.exit_code == 0, result.output
    assert "cookie" not in seen["headers"]
    assert "x-agent-api-key" not in seen["headers"]


def test_voucher_audit_without_an_account_shows_the_claim_link_and_code(
    runner, cli_app, tool_calls
):
    _, responses = tool_calls
    responses["run_audit"] = (
        200,
        {
            "audit_type": "full",
            "in_account": False,
            "status": "processing",
            "domain": "acme.com",
            "share_url": "https://youcited.com/share/instant_ab",
            "voucher": {"code": "CITED-AAAA", "applied": True},
            "account": {
                "claim_url": "https://youcited.com/claim/tok",
                "claim_code": "123456",
                "expires_at": "2026-12-10T00:00:00+00:00",
            },
            "next_step": "Call run_audit again with the same url and voucher",
        },
    )
    result = runner.invoke(
        cli_app,
        ["--env", "local", "--text", "audit", "run", "--site", "acme.com",
         "--voucher", "CITED-AAAA"],
    )
    assert result.exit_code == 0, result.output
    text = " ".join(result.output.split())
    assert "https://youcited.com/share/instant_ab" in text
    assert "https://youcited.com/claim/tok" in text
    assert "123456" in text
    assert "cited audit run --site acme.com --voucher CITED-AAAA" in text


def test_voucher_audit_with_a_report_token_is_checked_with_audit_check(
    runner, cli_app, tool_calls
):
    """The check is a read: `audit check`, not a second `audit run`."""
    calls, responses = tool_calls
    running = {
        "audit_type": "full",
        "in_account": False,
        "status": "processing",
        "domain": "acme.com",
        "report_token": "instant_ab",
        "voucher": {"code": "CITED-AAAA", "applied": True},
    }
    responses["run_audit"] = (200, running)
    result = runner.invoke(
        cli_app,
        ["--env", "local", "--text", "audit", "run", "--site", "acme.com",
         "--voucher", "CITED-AAAA"],
    )
    assert result.exit_code == 0, result.output
    text = " ".join(result.output.split())
    assert "cited audit check instant_ab --voucher CITED-AAAA --wait" in text

    # No voucher on the read: the result names no code, and the hint leaves it out
    responses["check_audit"] = (200, {**running, "voucher": {"applied": True}})
    result = runner.invoke(
        cli_app, ["--env", "local", "--text", "audit", "check", "instant_ab"]
    )
    assert result.exit_code == 0, result.output
    text = " ".join(result.output.split())
    assert "A voucher paid for a full audit of acme.com" in text
    assert "cited audit check instant_ab --wait" in text
    assert calls[-1] == ("check_audit", {"report_token": "instant_ab"})


def test_audit_check_works_without_a_login(runner, cli_app, creds):
    """No saved login or key is read or sent: the report token is enough."""
    seen: dict = {}

    def _handler(request: httpx.Request) -> httpx.Response:
        seen["headers"] = request.headers
        return httpx.Response(200, json={"status": "processing", "audit_type": "full"})

    with respx.mock:
        respx.post(f"{API}/agent/tools/check_audit").mock(side_effect=_handler)
        result = _cli(runner, cli_app, "audit", "check", "instant_ab")
    assert result.exit_code == 0, result.output
    assert "cookie" not in seen["headers"]
    assert "x-agent-api-key" not in seen["headers"]


def test_voucher_audit_in_the_account_points_at_audit_get(runner, cli_app, tool_calls):
    _, responses = tool_calls
    responses["run_audit"] = (
        200,
        {
            "audit_type": "full",
            "in_account": True,
            "audit_id": "a1",
            "status": "pending",
            "domain": "acme.com",
            "credits_charged": 10,
            "balance": 5,
            "voucher": {"code": "CITED-AAAA", "applied": True},
        },
    )
    result = runner.invoke(
        cli_app,
        ["--env", "local", "--text", "audit", "run", "--site", "acme.com",
         "--voucher", "CITED-AAAA"],
    )
    assert result.exit_code == 0, result.output
    assert "cited audit get a1 --wait" in " ".join(result.output.split())


def test_voucher_already_in_the_account_asks_before_spending(runner, cli_app, tool_calls):
    calls, responses = tool_calls
    responses["run_audit"] = (
        200,
        {"confirmation_required": True, "credits": 10, "balance": 15, "enough": True,
         "message": "Ask the user to approve it"},
    )
    result = _cli(runner, cli_app, "audit", "run", "--site", "acme.com", "--voucher", "CITED-AAAA")
    assert result.exit_code == 0
    assert json.loads(result.output)["confirmation_required"] is True
    assert calls == [("run_audit", {"url": "acme.com", "voucher": "CITED-AAAA"})]

    calls.clear()
    _cli(runner, cli_app, "audit", "run", "--site", "acme.com", "--voucher", "CITED-AAAA", "--yes")
    assert calls == [("run_audit", {"url": "acme.com", "voucher": "CITED-AAAA", "confirm": True})]


def test_free_audit_waits_for_the_report(runner, cli_app, tool_calls, monkeypatch):
    calls, responses = tool_calls
    monkeypatch.setattr("cited_cli.utils.tools.time.sleep", lambda s: None)

    def _report(seen):
        if len(seen) == 1:
            return {"status": "pending", "report_token": "tok"}
        return {"status": "completed", "score": 42, "report_token": "tok"}

    responses["free_audit"] = (200, _report)
    result = _cli(runner, cli_app, "audit", "free", "acme.com")
    assert result.exit_code == 0, result.output
    assert calls == [("free_audit", {"url": "acme.com"}),
                     ("free_audit", {"report_token": "tok"})]
    assert json.loads(result.output)["score"] == 42


def test_fix_get_saves_files(runner, cli_app, tool_calls, tmp_path):
    _, responses = tool_calls
    responses["get_fixes"] = (
        200,
        {"fix_id": "f1", "files": [
            {"file_name": "faq.html", "content": "<p>hi</p>"},
            {"file_name": "../evil.txt", "content": "x"},
        ]},
    )
    out_dir = tmp_path / "fix"
    result = _cli(runner, cli_app, "fix", "get", "f1", "--save", str(out_dir))
    assert result.exit_code == 0, result.output
    assert (out_dir / "faq.html").read_text() == "<p>hi</p>"
    assert (out_dir / "evil.txt").exists()
    assert not (tmp_path / "evil.txt").exists()


def test_fix_get_saves_two_files_of_one_name_apart(runner, cli_app, tool_calls, tmp_path):
    """Prod run 2026-12-18: a site check fix's two guides were both
    implementation-guide.md; the second was written over the first and the
    CLI said two files were saved."""
    _, responses = tool_calls
    guide = "implementation-guide.md"
    responses["get_fixes"] = (
        200,
        {"fix_id": "f1", "files": [
            {"file_name": guide, "path": f"reviews/{guide}", "content": "reviews"},
            {"file_name": guide, "path": f"chatgpt_business_profile/{guide}",
             "content": "profile"},
            # An older API, or a path that tries to leave the folder
            {"file_name": guide, "content": "first"},
            {"file_name": guide, "path": f"../../{guide}", "content": "second"},
        ]},
    )
    out_dir = tmp_path / "fix"
    result = _cli(runner, cli_app, "fix", "get", "f1", "--save", str(out_dir))
    assert result.exit_code == 0, result.output
    saved = json.loads(result.output)["saved"]
    assert len(saved) == len(set(saved)) == 4
    assert (out_dir / "reviews" / guide).read_text() == "reviews"
    assert (out_dir / "chatgpt_business_profile" / guide).read_text() == "profile"
    assert (out_dir / guide).read_text() == "first"
    assert (out_dir / "implementation-guide-2.md").read_text() == "second"
    assert not (tmp_path / guide).exists()


def test_recommend_list_shows_site_check_watching_and_verdicts(runner, cli_app, tool_calls):
    _, responses = tool_calls
    responses["get_recommendations"] = (
        200,
        {
            "counts": {"open": 1, "waiting": 3},
            "items": [
                {"item_key": "k1", "title": "Best running shoes", "status": "open",
                 "verdict": "not_on_site"},
            ],
            "watching": [
                {"question": "Cheapest trail shoes", "reason": "Answers lean on review sites.",
                 "suggested_question": "Trail shoes for wide feet"},
            ],
            "site_check": {
                "score": 71, "passing": 9, "total": 12,
                "to_fix": [{"check": "llms_txt", "label": "llms.txt", "status": "fail"}],
            },
        },
    )
    result = runner.invoke(cli_app, ["--env", "local", "--text", "recommend", "list"])
    assert result.exit_code == 0, result.output
    out = " ".join(result.output.split())
    assert "not on site" in out
    assert "3 more waiting" in out
    assert "Watching: Cheapest trail shoes" in out
    assert "Trail shoes for wide feet" in out
    assert "Site check: 71 (9 of 12 checks pass)" in out
    assert "fail: llms.txt" in out
    assert "cited fix generate --site-checks" in out


def test_fix_get_says_what_kind_of_fix_it_is(runner, cli_app, tool_calls):
    _, responses = tool_calls
    responses["get_fixes"] = (
        200, {"fix_id": "f1", "kind": "page", "state": "ready", "item": "Best running shoes"}
    )
    result = runner.invoke(cli_app, ["--env", "local", "--text", "fix", "get", "f1"])
    assert result.exit_code == 0, result.output
    assert "(page draft, ready)" in result.output


def test_fix_get_names_a_partial_fixs_missing_item_and_the_free_retry(
    runner, cli_app, tool_calls
):
    _, responses = tool_calls
    responses["get_fixes"] = (
        200,
        {
            "fix_id": "f1",
            "kind": "site_check",
            "state": "ready",
            "item": "Site checks",
            "delivery": "partial",
            "items": [
                {"title": "FAQ data", "status": "delivered"},
                {"title": "One main heading", "status": "failed"},
            ],
        },
    )
    result = runner.invoke(cli_app, ["--env", "local", "--text", "fix", "get", "f1"])
    assert result.exit_code == 0, result.output
    assert "no file was made for One main heading" in result.output
    assert "cited fix retry FIX_ID" in result.output


def test_fix_get_reports_a_done_fixs_three_results_apart(runner, cli_app, tool_calls):
    _, responses = tool_calls
    responses["get_fixes"] = (
        200,
        {
            "fix_id": "f1",
            "kind": "site_check",
            "state": "done",
            "item": "Sitemap",
            "outcome": {
                "implementation": {"state": "marked_done", "says": "You marked this done"},
                "citation_change": {
                    "comparable": True,
                    "says": "Of the 3 AI answers both audits have, 1 cites you now, "
                    "down from 2.",
                },
                "confidence": {
                    "level": "no_gain",
                    "reasons": ["Citations fell on the answers we can compare."],
                },
            },
        },
    )
    result = runner.invoke(cli_app, ["--env", "local", "--text", "fix", "get", "f1"])
    assert result.exit_code == 0, result.output
    out = " ".join(result.output.split())
    assert "On your site: You marked this done" in out
    assert "AI answers since: Of the 3 AI answers both audits have, 1 cites you now" in out
    assert "Did this change cause it? no gain" in out
    assert "Citations fell on the answers we can compare." in out
    assert "Working" not in out


def test_signup_never_prints_the_key(runner, cli_app, tool_calls, creds):
    _, responses = tool_calls
    responses["agent_signup"] = (200, {"api_key": "cak_secret", "claim": {"code": "123456"}})
    result = _cli(runner, cli_app, "agent", "signup")
    assert result.exit_code == 0
    assert "cak_secret" not in result.output
    assert creds.get_agent_key("local") == "cak_secret"


def test_saved_agent_key_is_sent(runner, cli_app, creds):
    creds.save_agent_key("local", "cak_saved")
    with respx.mock:
        route = respx.post(f"{API}/agent/tools/account_status").mock(
            return_value=httpx.Response(200, json={"signed_in": True})
        )
        assert _cli(runner, cli_app, "status").exit_code == 0
    assert route.calls[0].request.headers["X-Agent-API-Key"] == "cak_saved"


def test_human_output_names_commands_not_tools(runner, cli_app, tool_calls):
    _, responses = tool_calls
    responses["setup_business"] = (
        200,
        {"created": True, "business": {"id": "b1", "name": "Acme"},
         "next_step": "Call draft_questions to draft the buyer questions to audit."},
    )
    result = runner.invoke(cli_app, ["--env", "local", "business", "setup", "-w", "acme.com"])
    assert result.exit_code == 0, result.output
    assert "cited audit questions" in result.output
    assert "draft_questions" not in result.output


_PROPOSAL = {
    "confirmation_required": True,
    "created": False,
    "proposal": {
        "website": "https://dempseylinen.com",
        "name": "Dempsey Linen",
        "industry": "home_services",
        "service_areas": "Chicago",
        "goals": ["Generate leads"],
        "offerings": [{"name": "Table linens"}],
        "personas": [{"name": "Restaurant owner"}],
    },
    "guessed": ["goals"],
    "site_read": "site",
    "review_url": "https://youcited.com/app/businesses?add=https%3A%2F%2Fdempseylinen.com",
    "next_step": "Nothing is saved yet.",
}


def _propose_then_add(calls):
    if calls[-1][1].get("confirm") is True:
        return {"created": True, "business": {"id": "b1", "name": "Dempsey Linen"},
                "next_step": "Added. Call draft_questions to draft the buyer questions."}
    return _PROPOSAL


def test_business_setup_shows_the_answers_and_asks_before_adding(
    runner, cli_app, tool_calls, monkeypatch
):
    calls, responses = tool_calls
    monkeypatch.setattr("cited_cli.utils.interactive.is_interactive", lambda: True)
    responses["setup_business"] = (200, _propose_then_add)
    result = runner.invoke(
        cli_app, ["--env", "local", "business", "setup", "-w", "dempseylinen.com"], input="y\n"
    )
    assert result.exit_code == 0, result.output
    assert "Goals (guess)" in result.output and "Table linens" in result.output
    assert "Add it?" in result.output and "Added Dempsey Linen" in result.output
    first, second = calls
    assert first[1] == {"website": "dempseylinen.com", "confirm": False}
    # The answers shown are saved as shown, with no second read of the site
    assert second[1]["confirm"] is True and second[1]["read_site"] is False
    assert second[1]["name"] == "Dempsey Linen"
    assert second[1]["offerings"] == [{"name": "Table linens"}]


def test_business_setup_no_adds_nothing(runner, cli_app, tool_calls, monkeypatch):
    calls, responses = tool_calls
    monkeypatch.setattr("cited_cli.utils.interactive.is_interactive", lambda: True)
    responses["setup_business"] = (200, _propose_then_add)
    result = runner.invoke(
        cli_app, ["--env", "local", "business", "setup", "-w", "dempseylinen.com"], input="n\n"
    )
    assert result.exit_code == 1
    assert len(calls) == 1


def test_business_setup_yes_adds_at_once_and_json_shows_the_proposal(
    runner, cli_app, tool_calls
):
    calls, responses = tool_calls
    responses["setup_business"] = (200, _propose_then_add)
    result = runner.invoke(
        cli_app, ["--env", "local", "business", "setup", "-w", "dempseylinen.com", "--yes"]
    )
    assert result.exit_code == 0, result.output
    assert calls[-1][1]["confirm"] is True and len(calls) == 1
    calls.clear()
    result = _cli(runner, cli_app, "business", "setup", "-w", "dempseylinen.com")
    assert result.exit_code == 0
    assert json.loads(result.output)["confirmation_required"] is True
    assert len(calls) == 1


def test_business_setup_confirms_a_filled_in_business_by_its_id(
    runner, cli_app, tool_calls, monkeypatch
):
    calls, responses = tool_calls
    monkeypatch.setattr("cited_cli.utils.interactive.is_interactive", lambda: True)

    def _respond(calls):
        if calls[-1][1].get("confirm") is True:
            return {"confirmed": True, "business": {"id": "b9", "name": "Dempsey Linen"},
                    "next_step": "Confirmed."}
        return {**_PROPOSAL, "business_id": "b9",
                "proposal": {**_PROPOSAL["proposal"], "business_id": "b9"}}

    responses["setup_business"] = (200, _respond)
    result = runner.invoke(
        cli_app, ["--env", "local", "business", "setup", "--id", "b9"], input="y\n"
    )
    assert result.exit_code == 0, result.output
    assert "Confirm these answers?" in result.output
    assert "Confirmed Dempsey Linen" in result.output
    final = calls[-1][1]
    assert final["business_id"] == "b9" and "website" not in final


def test_business_setup_says_what_came_from_the_website(runner, cli_app, tool_calls):
    _, responses = tool_calls
    responses["setup_business"] = (
        200,
        {"created": True, "business": {"id": "b1", "name": "Dempsey Linen"},
         "prefilled_from_site": ["industry", "personas"],
         "next_step": "Call draft_questions to draft the buyer questions to audit."},
    )
    result = runner.invoke(cli_app, ["--env", "local", "business", "setup", "-w", "acme.com"])
    assert result.exit_code == 0, result.output
    assert "From the website: industry, personas" in result.output


def test_expired_login_says_to_sign_in_again(runner, cli_app, tool_calls):
    _, responses = tool_calls
    responses["account_status"] = (401, {"detail": "Invalid session"})
    result = runner.invoke(cli_app, ["--env", "local", "status"])
    assert result.exit_code == 2
    assert "Invalid session" in result.output
    assert "cited login" in result.output


def test_free_audit_says_when_a_result_is_cached(runner, cli_app, tool_calls):
    _, responses = tool_calls
    report = {
        "status": "completed",
        "domain": "acme.com",
        "completed_at": "2026-10-27T12:00:00+00:00",
        "cache_hours": 24,
        "reused": True,
        "report_token": "tok",
    }
    responses["free_audit"] = (200, report)
    result = runner.invoke(cli_app, ["--env", "local", "audit", "free", "acme.com"])
    assert result.exit_code == 0, result.output
    # Rich wraps at the console width, which differs by OS.
    text = " ".join(result.output.split())
    assert "Cached result from Oct 27" in text
    assert "cached for 24 hours" in text

    responses["free_audit"] = (200, {**report, "reused": False})
    result = runner.invoke(cli_app, ["--env", "local", "audit", "free", "acme.com"])
    assert "Checked Oct 27" in result.output
    assert "Cached" not in result.output


def test_audit_get_lists_the_questions_and_shows_one_on_request(runner, cli_app, tool_calls):
    _, responses = tool_calls
    responses["get_audit"] = (
        200,
        {
            "audit_id": "a1",
            "status": "completed",
            "summary": {"headline": "Cited in 2 of 8 answers."},
            "questions": [
                {
                    "number": 1,
                    "question": "Who roasts the best coffee?",
                    "status": "cited",
                    "models_answered": 8,
                    "models_citing": 2,
                    "cited_by": ["ChatGPT · gpt-6-astra"],
                }
            ],
            "recommendations": {"next_step": "Call get_recommendations with this audit_id."},
        },
    )
    result = runner.invoke(cli_app, ["--env", "local", "--text", "audit", "get", "a1"])
    assert result.exit_code == 0, result.output
    text = " ".join(result.output.split())
    assert "Who roasts the best coffee?" in text
    assert "2 of 8" in text
    assert "cited audit get <audit_id> --question <#>" in text

    responses["get_audit"] = (
        200,
        {
            "audit_id": "a1",
            "status": "completed",
            "question": {
                "number": 1,
                "question": "Who roasts the best coffee?",
                "models": [
                    {"name": "ChatGPT · gpt-6-astra", "cited": True, "visible": True,
                     "answer": "Acme Roasters is one option.",
                     "cited_instead": ["rival-one.com"]},
                    {"name": "Google AI Mode", "cited": None, "visible": None, "answer": None},
                ],
            },
        },
    )
    result = runner.invoke(
        cli_app, ["--env", "local", "--text", "audit", "get", "a1", "--question", "1"]
    )
    assert result.exit_code == 0, result.output
    text = " ".join(result.output.split())
    assert "ChatGPT · gpt-6-astra: cited" in text
    assert "Acme Roasters is one option." in text
    assert "Cited instead: rival-one.com" in text
    assert "Google AI Mode: no answer" in text
