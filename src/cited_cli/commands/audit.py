"""`cited audit`: free_audit, draft_questions, quote_audit, run_audit, get_audit,
compare_audits and schedule_recheck."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Any

import typer
from rich.console import Console

from cited_cli.output.formatter import OutputContext, print_result
from cited_cli.output.tables import render_kv, render_table
from cited_cli.utils.client import default_business
from cited_cli.utils.interactive import can_prompt
from cited_cli.utils.reports import (
    ReportRequest,
    fetch_report,
    print_downloads,
    report_request,
    save_pdf,
    show_report,
)
from cited_cli.utils.saving import check_target
from cited_cli.utils.tools import as_commands, call, clean, fail, poll, render, run

audit_app = typer.Typer(help="Free and paid AI visibility audits.", no_args_is_help=True)

_RUNNING = ("pending", "processing", "queued", "running", "drafting")

BusinessOpt = Annotated[
    str | None,
    typer.Option("--business", "-b", help="Business id (optional with one business)"),
]


def _next(data: dict[str, Any], console: Console) -> None:
    for key in ("message", "next_step"):
        if isinstance(data.get(key), str):
            console.print(f"→ {as_commands(data[key])}", markup=False)


# ---------------------------------------------------------------------------
# free
# ---------------------------------------------------------------------------


def _score_text(score: Any) -> str | None:
    if not isinstance(score, dict) or score.get("score") is None:
        return None
    band = (score.get("band") or {}).get("label")
    return f"{score['score']}/100" + (f" ({band})" if band else "")


def _finding(data: dict[str, Any], console: Console) -> None:
    """A finished report opens with its finding: how many AI answers cited the
    site and the question it was most left out of."""
    finding = data.get("finding")
    if not isinstance(finding, dict):
        return
    text = finding.get("text") or finding.get("headline")
    if text:
        console.print(str(text), markup=False)


def _top_fixes(data: dict[str, Any], console: Console) -> None:
    """Cited's own fixes from the site check, access blockers first."""
    fixes = [f for f in data.get("top_fixes") or [] if isinstance(f, dict) and f.get("fix")]
    if not fixes:
        return
    console.print("[bold]Cited's top fixes for the site[/bold]")
    for number, fix in enumerate(fixes, start=1):
        label = f"{fix['label']}: " if fix.get("label") else ""
        console.print(f"  {number}. {label}{fix['fix']}", markup=False)


def _checked_text(data: dict[str, Any]) -> str | None:
    """"Checked Oct 27, 15:57", or a cached-result note when the audit was reused."""
    raw = data.get("completed_at")
    if not raw:
        return None
    try:
        checked = datetime.fromisoformat(str(raw)).astimezone()
    except ValueError:
        return None
    when = f"{checked:%b} {checked.day}, {checked:%H:%M}"
    if not data.get("reused"):
        return f"Checked {when}."
    hours = data.get("cache_hours") or 24
    return f"Cached result from {when}: free audits of a site are cached for {hours} hours."


def _focus(data: dict[str, Any], console: Console) -> None:
    """What the questions were drafted around, and a focus that was not used."""
    if data.get("question_focus"):
        console.print(f"Questions focused on: {data['question_focus']}", markup=False)
    if data.get("focus_not_applied"):
        console.print(
            "This voucher already started an audit of this site, so the focus "
            f"'{data['focus_not_applied']}' was not used (a voucher never pays twice).",
            markup=False,
        )


def _report_hint(data: dict[str, Any], console: Console, types: tuple[str, ...]) -> None:
    """How to read a finished token audit's report types, and their PDFs."""
    token = data.get("report_token")
    if token and data.get("status") == "completed":
        console.print(
            f"Reports: cited audit check {token} --report {'|'.join(types)} "
            "(add --format pdf for the PDF)",
            markup=False,
        )
    print_downloads(data, console)


def _free(data: dict[str, Any], console: Console) -> None:
    status = data.get("status")
    _focus(data, console)
    if status in _RUNNING:
        console.print(
            f"Free audit {status}: check again with "
            f"cited audit free --token {data.get('report_token')}",
            markup=False,
        )
        return
    if status != "completed":
        console.print(f"Free audit {status}: {data.get('error') or 'it did not finish.'}",
                      markup=False)
        return
    _finding(data, console)
    summary = data.get("executive_summary")
    if isinstance(summary, dict):
        if summary.get("headline"):
            console.print(summary["headline"], markup=False)
        for point in summary.get("points") or []:
            console.print(f"  • {point}", markup=False)
    checked = _checked_text(data)
    if checked:
        console.print(checked, style="dim", markup=False)
    render_kv(
        f"Free audit: {data.get('domain')}",
        {"score": _score_text(data.get("score")), **(data.get("summary") or {})},
        console,
    )
    blocked = [
        b for b in ((data.get("site_check") or {}).get("bot_access") or {}).get("bots") or []
        if b.get("status") != "pass"
    ]
    if blocked:
        render_table(
            "AI bots your site turns away",
            ["bot", "engine", "fix"],
            [[b.get("bot"), b.get("engine"), b.get("fix") or b.get("reason")] for b in blocked],
            console,
        )
    others = data.get("most_cited_other_domains") or []
    if others:
        render_table(
            "Cited instead",
            ["domain", "questions"],
            [[o.get("domain"), o.get("questions")] for o in others],
            console,
        )
    questions = data.get("questions") or []
    if questions:
        render_table(
            "Questions",
            ["question", "risk", "cited"],
            [[q.get("question"), q.get("risk_level"), "yes" if q.get("brand_cited") else "no"]
             for q in questions],
            console,
        )
    _top_fixes(data, console)
    if data.get("share_url"):
        console.print(f"Report: {data['share_url']}", markup=False)
    if data.get("pdf_url"):
        console.print(f"PDF: {data['pdf_url']}", markup=False)
    _report_hint(data, console, ("executive",))
    console.print(
        "A paid audit asks more engines and models, and adds recommendations and fixes: "
        "cited status",
        markup=False,
    )


@audit_app.command("free")
def free(
    ctx: typer.Context,
    url: Annotated[str | None, typer.Argument(help="Website to audit, e.g. example.com")] = None,
    token: Annotated[
        str | None, typer.Option("--token", help="Check an audit already started")
    ] = None,
    focus: Annotated[
        str | None,
        typer.Option("--focus", help="What the questions are about, e.g. 'uniform rentals'"),
    ] = None,
    wait: Annotated[
        bool, typer.Option("--wait/--no-wait", help="Wait for the report (2-4 minutes)")
    ] = True,
) -> None:
    """Free check of how AI answers 5 buyer questions about a site. No account needed."""
    if not url and not token:
        raise typer.BadParameter("Pass a website, or --token for an audit already started")
    args = clean({"url": url, "report_token": token, "focus": focus if url else None})
    if not wait:
        run(ctx, "free_audit", args, _free)
        return
    result, out = poll(
        ctx,
        "free_audit",
        args,
        done=lambda r: r.get("status") not in _RUNNING,
        next_args=lambda r: {"report_token": r.get("report_token")},
        # Each check waits on the server (up to 20s) while the audit runs
        interval=2.0,
    )
    print_result(result, out, human_formatter=_free)


# ---------------------------------------------------------------------------
# questions
# ---------------------------------------------------------------------------


def _drafting(business: str | None, add: bool) -> Callable[[dict[str, Any], Console], None]:
    """``_questions``, with the options that finish the draft the way it was
    started: without --add the drafted questions replace the saved ones."""

    def _human(data: dict[str, Any], console: Console) -> None:
        if data.get("status") != "drafting":
            _questions(data, console)
            return
        finish = f"cited audit questions --job {data.get('job_id')}"
        if add:
            finish += " --add"
        if business:
            finish += f" --business {business}"
        console.print(
            f"Drafting questions (job {data.get('job_id')}). Finish with: {finish}",
            markup=False,
        )

    return _human


def _questions(data: dict[str, Any], console: Console) -> None:
    questions = (data.get("question_set") or {}).get("questions") or []
    console.print(f"[bold]{len(questions)} questions[/bold]")
    for i, q in enumerate(questions, 1):
        console.print(f"  {i}. {q}", markup=False)
    console.print("Replace them with: cited audit questions -q '...' -q '...'")
    console.print("Then: cited audit quote, cited audit run")


@audit_app.command("questions")
def questions(
    ctx: typer.Context,
    business: BusinessOpt = None,
    question: Annotated[
        list[str] | None,
        typer.Option("--question", "-q", help="Replace the set with these (repeat)"),
    ] = None,
    regenerate: Annotated[bool, typer.Option("--regenerate", help="Draft a new set")] = False,
    add: Annotated[bool, typer.Option("--add", help="Draft more and add them")] = False,
    count: Annotated[int | None, typer.Option("--count", help="How many to draft")] = None,
    focus: Annotated[str | None, typer.Option("--focus", help="Steer the drafting")] = None,
    job: Annotated[str | None, typer.Option("--job", help="Finish a draft started earlier")] = None,
    wait: Annotated[bool, typer.Option("--wait/--no-wait", help="Wait for drafting")] = True,
) -> None:
    """Show, draft or replace the buyer questions the audit asks AI."""
    business = default_business(ctx, business)
    human = _drafting(business, add)
    args = clean(
        {
            "business_id": business,
            "questions": question,
            "regenerate": regenerate,
            "add": add,
            "count": count,
            "focus": focus,
            "job_id": job,
        }
    )
    if not wait:
        run(ctx, "draft_questions", args, human)
        return
    result, out = poll(
        ctx,
        "draft_questions",
        args,
        done=lambda r: r.get("status") != "drafting",
        next_args=lambda r: clean(
            {"business_id": business or r.get("business_id"), "job_id": r.get("job_id"),
             "add": add}
        ),
        interval=10.0,
    )
    print_result(result, out, human_formatter=human)


# ---------------------------------------------------------------------------
# quote / run
# ---------------------------------------------------------------------------


def _quote(data: dict[str, Any], console: Console) -> None:
    render_kv(
        "Audit price",
        {k: data.get(k) for k in ("credits", "balance", "question_count", "models")
         if data.get(k) is not None},
        console,
    )
    if data.get("available_models"):
        console.print(f"Models: {', '.join(data['available_models'])}", markup=False)
    _next(data, console)


@audit_app.command("quote")
def quote(
    ctx: typer.Context,
    business: BusinessOpt = None,
    model: Annotated[list[str] | None, typer.Option("--model", "-m", help="Repeat")] = None,
) -> None:
    """What an audit of the question set costs, and the models it can use."""
    business = default_business(ctx, business)
    run(ctx, "quote_audit", clean({"business_id": business, "models": model}), _quote)


def _confirm_and_rerun(
    ctx: typer.Context,
    name: str,
    args: dict[str, Any],
    yes: bool,
    *,
    price_limit: bool = False,
) -> tuple[dict[str, Any], OutputContext]:
    """Spending tools return a price first; ask, then call again with confirm.

    With ``price_limit`` the confirming call carries ``max_credits``, the price
    the person was shown, so the audit can't cost more than they said yes to:
    if the price has changed since, nothing is charged and the new price comes
    back. A ``max_credits`` already in ``args`` (--max-credits) is kept.
    """
    if yes:
        return call(ctx, name, {**args, "confirm": True})
    result, out = call(ctx, name, args)
    if not result.get("confirmation_required"):
        return result, out
    if out.json_mode or not can_prompt(out):
        # Leave the decision to the caller: the price is the result.
        return result, out
    out.prompt_console.print(as_commands(str(result.get("message") or "")), markup=False)
    typer.confirm("Go ahead?", abort=True)
    confirmed = {**args, "confirm": True}
    shown = result.get("credits")
    if price_limit and isinstance(shown, int) and not isinstance(shown, bool):
        limit = confirmed.get("max_credits")
        confirmed["max_credits"] = min(shown, limit) if isinstance(limit, int) else shown
    return call(ctx, name, confirmed)


def _voucher(data: dict[str, Any], console: Console) -> None:
    """An audit a voucher paid for (``cited audit run --site ... --voucher ...``)."""
    domain = data.get("domain")
    code = (data.get("voucher") or {}).get("code")
    _focus(data, console)
    if data.get("in_account"):
        console.print(
            f"Voucher {code} paid for a full audit of {domain}. It is in your account "
            "and takes 5 to 10 minutes.",
            markup=False,
        )
        render_kv(
            "Audit",
            {k: data.get(k) for k in ("audit_id", "status", "credits_charged", "balance")
             if data.get(k) is not None},
            console,
        )
        console.print(f"→ cited audit get {data.get('audit_id')} --wait", markup=False)
        return

    if data.get("status") == "completed":
        _finding(data, console)
        summary = data.get("executive_summary")
        if isinstance(summary, dict):
            if summary.get("headline"):
                console.print(summary["headline"], markup=False)
            for point in summary.get("points") or []:
                console.print(f"  • {point}", markup=False)
        score = _score_text(data.get("score"))
        if score:
            console.print(f"Score: {score}", markup=False)
        _top_fixes(data, console)
    else:
        paid_by = f"Voucher {code}" if code else "A voucher"
        console.print(
            f"{paid_by} paid for a full audit of {domain}. It takes 5 to 10 minutes; "
            "the report page fills in as it runs.",
            markup=False,
        )
    if data.get("share_url"):
        console.print(f"Report: {data['share_url']}", markup=False)
    if data.get("pdf_url"):
        console.print(f"PDF: {data['pdf_url']}", markup=False)
    if data.get("status") == "completed":
        _report_hint(data, console, ("executive", "plan", "advanced"))
    account = data.get("account")
    if isinstance(account, dict) and account.get("claim_url"):
        until = f" before {account['expires_at']}" if account.get("expires_at") else ""
        console.print(
            f"Keep this audit: open {account['claim_url']}{until}, sign in or create a "
            f"free account, and enter the code {account.get('claim_code')}: the "
            "business and its audit move into your account.",
            markup=False,
        )
    if data.get("status") != "completed" or isinstance(data.get("next_step"), str):
        token = data.get("report_token")
        if token:
            # A read: it never charges and needs no login
            with_code = f" --voucher {code}" if code else ""
            check = f"cited audit check {token}{with_code} --wait"
        else:
            check = f"cited audit run --site {domain} --voucher {code}"
        console.print(f"→ Check on it: {check}", markup=False)


# The three report types (YouCited/cited plan 2026-12-19): get_audit and
# check_audit take report, format, part and revision (utils/reports.py)
ReportOpt = Annotated[
    str | None,
    typer.Option(
        "--report",
        help="executive, plan (the Action Plan) or advanced (everything in one file). "
        "A free audit has executive only.",
    ),
]
FormatOpt = Annotated[
    str,
    typer.Option(
        "--format",
        help="With --report: markdown (default, the whole report), fields, or pdf "
        "(saved to a file)",
    ),
]
SaveOpt = Annotated[
    str | None,
    typer.Option(
        "--save",
        help="With --report: write it to this file (a PDF goes to cited-<report>-<id>.pdf "
        "without one)",
    ),
]
PartOpt = Annotated[
    int | None,
    typer.Option(
        "--part",
        min=1,
        help="With --report: only this part of a long Markdown report "
        "(without it, every part is read and joined)",
    ),
]
RevisionOpt = Annotated[
    str | None,
    typer.Option("--revision", help="With --part 2 or later: the revision part 1 gave"),
]


def _report(
    ctx: typer.Context,
    tool: str,
    ids: dict[str, Any],
    req: ReportRequest,
    save: str | None,
    command: str,
) -> None:
    """Read one report type and print or save it."""
    check_target(save)
    if req.fmt == "pdf":
        save_pdf(ctx, ids, req, save)
        return
    data, out = fetch_report(ctx, tool, ids, req)

    def _next_part(number: int, revision: str) -> str:
        return f"{command} --report {req.report} --part {number} --revision {revision}"

    show_report(data, out, req, save, _next_part)


def _by_token(data: dict[str, Any], console: Console) -> None:
    """``cited audit check``: a voucher's full audit, or a free one."""
    (_voucher if data.get("audit_type") == "full" else _free)(data, console)


@audit_app.command("run")
def run_audit(
    ctx: typer.Context,
    business: BusinessOpt = None,
    model: Annotated[list[str] | None, typer.Option("--model", "-m", help="Repeat")] = None,
    engine: Annotated[
        list[str] | None, typer.Option("--engine", help="Citation engine (repeat)")
    ] = None,
    country: Annotated[str | None, typer.Option("--country")] = None,
    site: Annotated[
        str | None,
        typer.Option("--site", help="Website to audit with --voucher, e.g. example.com"),
    ] = None,
    voucher: Annotated[
        str | None,
        typer.Option("--voucher", help="Voucher code that pays for a full audit of --site"),
    ] = None,
    focus: Annotated[
        str | None,
        typer.Option(
            "--focus",
            help="With --voucher: what the questions are about, e.g. 'uniform rentals'",
        ),
    ] = None,
    max_credits: Annotated[
        int | None,
        typer.Option(
            "--max-credits",
            min=0,
            help="The most credits this audit may spend; if it costs more, nothing is charged",
        ),
    ] = None,
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Spend without asking")] = False,
) -> None:
    """Run a paid audit of the question set. Asks before spending unless --yes.

    The audit never costs more than the price you said yes to. With --yes
    nothing is shown first, so set the limit yourself with --max-credits: if
    the audit costs more, nothing is charged and the price comes back.

    With --site and --voucher the voucher pays for a full audit of that website
    in one step, with or without an account; --focus steers its questions.
    """
    if max_credits is not None and (voucher or site):
        raise typer.BadParameter(
            "--max-credits is for an audit your credits pay for; a voucher pays for its own"
        )
    if focus and not voucher:
        raise typer.BadParameter(
            "--focus goes with --site and --voucher. To steer your own question set, "
            "run: cited audit questions --regenerate --focus ..."
        )
    if voucher or site:
        if not (voucher and site):
            raise typer.BadParameter("--site and --voucher go together")
        result, out = _confirm_and_rerun(
            ctx, "run_audit", clean({"url": site, "voucher": voucher, "focus": focus}), yes
        )
        formatter = render if result.get("confirmation_required") else _voucher
        print_result(result, out, human_formatter=formatter)
        return
    business = default_business(ctx, business)
    args = clean(
        {
            "business_id": business,
            "models": model,
            "engines": engine,
            "country": country,
            "max_credits": max_credits,
        }
    )
    result, out = _confirm_and_rerun(ctx, "run_audit", args, yes, price_limit=True)
    print_result(result, out, human_formatter=render)


# ---------------------------------------------------------------------------
# get / compare / schedule
# ---------------------------------------------------------------------------


def _get(data: dict[str, Any], console: Console) -> None:
    if "audits" in data:
        render_table(
            "Audits",
            ["audit_id", "business_name", "status", "created_at", "question_count"],
            [[a.get("audit_id"), a.get("business_name"), a.get("status"), a.get("created_at"),
              a.get("question_count")] for a in data["audits"]],
            console,
        )
        return
    if isinstance(data.get("question"), dict):
        _one_question(data["question"], console)
        return
    if data.get("status") != "completed" and "summary" not in data:
        render(data, console)
        return
    _finding(data, console)
    if isinstance(data.get("summary"), str):
        console.print(data["summary"], markup=False)
    elif isinstance(data.get("summary"), dict):
        render_kv("Summary", data["summary"], console)
    questions = [q for q in data.get("questions") or [] if isinstance(q, dict)]
    if questions:
        render_table(
            "Questions",
            ["#", "question", "status", "cited by"],
            [[q.get("number", n), q.get("question"), q.get("status"),
              f"{q.get('models_citing', 0)} of {q.get('models_answered', 0)}"]
             for n, q in enumerate(questions, start=1)],
            console,
        )
        console.print("One question's answers: cited audit get <audit_id> --question <#>")
    _top_fixes(data, console)
    audit_id = data.get("audit_id") or data.get("job_id") or "<audit_id>"
    types = (data.get("reports") or {}).get("types") if isinstance(
        data.get("reports"), dict
    ) else None
    names = "|".join(t for t in types or ("executive", "plan", "advanced") if isinstance(t, str))
    console.print(
        f"Reports: cited audit get {audit_id} --report {names} "
        "(add --format pdf for the PDF)",
        markup=False,
    )
    print_downloads(data, console)
    recs = data.get("recommendations") or {}
    if recs.get("next_step"):
        console.print(f"→ {as_commands(recs['next_step'])}", markup=False)


def _one_question(question: dict[str, Any], console: Console) -> None:
    console.print(f"{question.get('number', '')}. {question.get('question', '')}", markup=False)
    for model in question.get("models") or []:
        if model.get("cited") is None:
            outcome = "no answer"
        elif model.get("cited"):
            outcome = "cited"
        else:
            outcome = "named" if model.get("visible") else "left out"
        console.print(f"\n{model.get('name') or model.get('id')}: {outcome}", markup=False)
        if model.get("answer"):
            console.print(str(model["answer"]), markup=False)
        if model.get("cited_instead"):
            console.print("Cited instead: " + ", ".join(model["cited_instead"]), markup=False)


@audit_app.command("check")
def check(
    ctx: typer.Context,
    report_token: Annotated[
        str,
        typer.Argument(help="The report token of a voucher audit or a free audit"),
    ],
    voucher: Annotated[
        str | None,
        typer.Option("--voucher", help="The voucher that paid, to get the code to keep it"),
    ] = None,
    wait: Annotated[bool, typer.Option("--wait", help="Wait until it finishes")] = False,
    report: ReportOpt = None,
    fmt: FormatOpt = "markdown",
    save: SaveOpt = None,
    part: PartOpt = None,
    revision: RevisionOpt = None,
) -> None:
    """Follow an audit that has no account, by its report token. No login needed.

    The token comes from `cited audit run --site ... --voucher ...` or
    `cited audit free`. It only reads: nothing starts and nothing is charged.
    With --report, a finished audit's Executive Report, Action Plan or
    Advanced Report (a free audit has the Executive Report only), as the whole
    Markdown file, as fields, or as a PDF.
    """
    args = clean({"report_token": report_token, "voucher": voucher})
    wanted = report_request(report, fmt, part, revision)
    command = f"cited audit check {report_token}"
    if wanted and not wait:
        _report(ctx, "check_audit", {"report_token": report_token}, wanted, save, command)
        return
    if not wait:
        run(ctx, "check_audit", args, _by_token)
        return
    result, out = poll(
        ctx, "check_audit", args,
        done=lambda r: r.get("status") not in _RUNNING,
        next_args=lambda r: args,
        # Each check waits on the server (up to 20s) while the audit runs
        interval=2.0,
        timeout=1800.0,
    )
    if wanted and result.get("status") == "completed":
        _report(ctx, "check_audit", {"report_token": report_token}, wanted, save, command)
        return
    print_result(result, out, human_formatter=_by_token)


def _newest_finished(ctx: typer.Context, business: str | None) -> str:
    """The newest finished audit (of --business), for --report with no id."""
    business = default_business(ctx, business)
    listed, out = call(ctx, "get_audit", clean({"business_id": business}))
    for audit in listed.get("audits") or []:
        if isinstance(audit, dict) and audit.get("status") == "completed":
            return str(audit["audit_id"])
    fail(
        {"error": "No finished audit yet. Run one with: cited audit run",
         "error_type": "no_audit"},
        404,
        out,
    )
    raise AssertionError("unreachable")  # fail() exits


@audit_app.command("get")
def get(
    ctx: typer.Context,
    audit_id: Annotated[str | None, typer.Argument(help="Omit to list audits")] = None,
    business: BusinessOpt = None,
    question: Annotated[
        str | None,
        typer.Option("--question", "-q", help="One question's answers: its number or id"),
    ] = None,
    answers: Annotated[bool, typer.Option("--answers", help="Full AI answers")] = False,
    wait: Annotated[bool, typer.Option("--wait", help="Wait until it finishes")] = False,
    limit: Annotated[int | None, typer.Option("--limit")] = None,
    report: ReportOpt = None,
    fmt: FormatOpt = "markdown",
    save: SaveOpt = None,
    part: PartOpt = None,
    revision: RevisionOpt = None,
) -> None:
    """List audits, or one audit's status and report.

    With --report, a finished audit's Executive Report, Action Plan or Advanced
    Report (of the newest finished audit when no id is given): the whole
    Markdown file (a long report is read in parts and joined), fields, or a
    PDF (`--report advanced --format pdf`).
    """
    wanted = report_request(report, fmt, part, revision)
    if wanted:
        if not audit_id:
            audit_id = _newest_finished(ctx, business)
        if wait:
            poll(
                ctx, "get_audit", {"audit_id": audit_id},
                done=lambda r: r.get("status") not in _RUNNING,
                next_args=lambda r: {"audit_id": audit_id},
                interval=30.0,
                timeout=1800.0,
            )
        _report(
            ctx, "get_audit", {"audit_id": audit_id}, wanted, save,
            f"cited audit get {audit_id}",
        )
        return
    args = clean(
        {"audit_id": audit_id, "business_id": business, "question": question,
         "include_answers": answers, "limit": limit}
    )
    if wait and audit_id:
        result, out = poll(
            ctx, "get_audit", args,
            done=lambda r: r.get("status") not in _RUNNING,
            next_args=lambda r: args,
            interval=30.0,
            timeout=1800.0,
        )
        print_result(result, out, human_formatter=_get)
        return
    run(ctx, "get_audit", args, _get)


@audit_app.command("compare")
def compare(
    ctx: typer.Context,
    audit_id: Annotated[str, typer.Argument(help="The newer audit")],
    baseline: Annotated[
        str | None, typer.Option("--baseline", help="Default: the previous audit")
    ] = None,
) -> None:
    """Citations won and lost between two audits."""
    run(ctx, "compare_audits", clean({"audit_id": audit_id, "baseline_audit_id": baseline}))


@audit_app.command("schedule")
def schedule(
    ctx: typer.Context,
    business: BusinessOpt = None,
    every: Annotated[
        int | None, typer.Option("--every", help="Days between re-checks (7-90)")
    ] = None,
    off: Annotated[bool, typer.Option("--off", help="Stop re-checking")] = False,
    email: Annotated[
        bool | None, typer.Option("--email/--no-email", help="Email alerts")
    ] = None,
    webhook: Annotated[
        str | None, typer.Option("--webhook", help="Alert webhook URL ('' clears it)")
    ] = None,
) -> None:
    """Re-run the audit on a schedule (charged per run) and set alerts.

    --email, --no-email and --webhook alone change the alerts and leave the
    schedule as it is.
    """
    business = default_business(ctx, business)
    args = clean({"business_id": business, "every_days": every, "off": off})
    if email is not None:
        args["email_alerts"] = email
    if webhook is not None:
        args["webhook_url"] = webhook
    run(ctx, "schedule_recheck", args)
