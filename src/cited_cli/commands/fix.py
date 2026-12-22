"""`cited fix`: generate_fixes, get_fixes and update_fix."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Any

import typer
from rich.console import Console
from rich.markdown import Markdown
from rich.markup import escape

from cited_cli.output.formatter import OutputContext, print_result, print_success
from cited_cli.output.tables import render_table
from cited_cli.utils.client import default_business
from cited_cli.utils.interactive import can_prompt
from cited_cli.utils.saving import saving_to
from cited_cli.utils.tools import call, clean, render, run

fix_app = typer.Typer(help="Fix files for recommendations, and checking them live.",
                      no_args_is_help=True)

AuditOpt = Annotated[
    str | None, typer.Option("--audit", "-a", help="Audit id (default: the newest)")
]


def _credits(count: int) -> str:
    return f"{count} credit{'' if count == 1 else 's'}"


def _quoted_credits(result: dict[str, Any]) -> int | None:
    price = result.get("price")
    credits = price.get("credits") if isinstance(price, dict) else None
    return credits if isinstance(credits, int) and not isinstance(credits, bool) else None


def _show_price(result: dict[str, Any], console: Console) -> None:
    """What a yes would buy: each fix and its price, then the total."""
    raw = result.get("price")
    price: dict[str, Any] = raw if isinstance(raw, dict) else {}
    for item in price.get("items") or []:
        if not isinstance(item, dict):
            continue
        cost = item.get("credits")
        cost_text = _credits(cost) if isinstance(cost, int) and cost else "free"
        why = f", {item['why']}" if item.get("why") else ""
        console.print(
            f"  {item.get('title') or item.get('item_key')}: {item.get('what')} "
            f"({cost_text}{why})",
            markup=False,
        )
    checks = price.get("checks")
    if isinstance(checks, list) and checks:
        console.print(
            f"  One fix for {len(checks)} site checks: {', '.join(map(str, checks))}",
            markup=False,
        )
    console.print(f"Total: {_credits(_quoted_credits(result) or 0)}", markup=False)


def _generate(
    ctx: typer.Context,
    args: dict[str, Any],
    *,
    yes: bool,
    max_credits: int | None,
    approval: str | None,
) -> tuple[dict[str, Any], OutputContext]:
    """Fixes that cost credits are made only for a quote someone said yes to.

    The first call makes the free fixes, or returns the price with an
    ``approval`` code for exactly the fixes it would make. The confirming call
    sends both back, so it can't cost more or make other fixes: if either
    changed in between, nothing is charged and the new quote comes back.
    """
    if approval is not None:
        # A quote the caller already showed someone (--json, then this)
        if max_credits is None:
            raise typer.BadParameter("--approval goes with --max-credits, the price it was for.")
        return call(
            ctx,
            "generate_fixes",
            {**args, "confirm": True, "max_credits": max_credits, "approval": approval},
        )
    result, out = call(ctx, "generate_fixes", args)
    if not result.get("confirmation_required"):
        return result, out
    credits = _quoted_credits(result)
    code = result.get("approval")
    if credits is None or not isinstance(code, str) or not code:
        # Nothing this command can say yes to: the answer is the result
        return result, out
    over = max_credits is not None and credits > max_credits
    if not yes and (out.json_mode or not can_prompt(out)):
        # Leave the decision to the caller: the price and its approval code
        # are the result
        return result, out
    if not out.json_mode:
        _show_price(result, out.console if yes else out.prompt_console)
    if over:
        if out.json_mode:
            return result, out
        out.prompt_console.print(
            f"That is more than --max-credits {max_credits}. Nothing was started.",
            markup=False,
        )
        raise typer.Exit(1)
    if not yes:
        typer.confirm("Go ahead?", abort=True)
    return call(
        ctx,
        "generate_fixes",
        {**args, "confirm": True, "max_credits": credits, "approval": code},
    )


@fix_app.command("generate")
def generate(
    ctx: typer.Context,
    item_keys: Annotated[
        list[str] | None, typer.Argument(help="Recommendation item keys (up to 10)")
    ] = None,
    all_items: Annotated[bool, typer.Option("--all", help="Every open item")] = False,
    site_checks: Annotated[
        bool,
        typer.Option(
            "--site-checks",
            help="One fix for every site check that doesn't pass (one price for the batch)",
        ),
    ] = False,
    regenerate: Annotated[
        bool,
        typer.Option(
            "--regenerate",
            help="Make a new fix for an item that already has one (1 credit each)",
        ),
    ] = False,
    audit: AuditOpt = None,
    business: Annotated[
        str | None,
        typer.Option("--business", "-b", help="Use this business's newest audit"),
    ] = None,
    yes: Annotated[
        bool, typer.Option("--yes", "-y", help="Spend the quoted price without asking")
    ] = False,
    max_credits: Annotated[
        int | None,
        typer.Option("--max-credits", min=0, help="Never spend more than this many credits"),
    ] = None,
    approval: Annotated[
        str | None,
        typer.Option(
            "--approval",
            help="Confirm an earlier quote: its approval code, with --max-credits",
        ),
    ] = None,
) -> None:
    """Write the fix files and steps for recommendations. Asks before spending."""
    if not audit:
        business = default_business(ctx, business)
    args = clean(
        {
            "item_keys": item_keys,
            "all": all_items,
            "site_checks": site_checks,
            "regenerate": regenerate,
            "audit_id": audit,
            "business_id": business,
        }
    )
    result, out = _generate(ctx, args, yes=yes, max_credits=max_credits, approval=approval)
    print_result(result, out, human_formatter=render)


def _list(data: dict[str, Any], console: Console) -> None:
    render_table(
        "Fixes",
        ["fix_id", "state", "item", "files", "created_at"],
        [[f.get("fix_id"), f.get("state"), f.get("item"), f.get("files"), f.get("created_at")]
         for f in data.get("fixes") or []],
        console,
    )
    console.print("Files and steps: cited fix get FIX_ID")


@fix_app.command("list")
def list_fixes(
    ctx: typer.Context,
    audit: AuditOpt = None,
    business: Annotated[str | None, typer.Option("--business", "-b")] = None,
    state: Annotated[
        str | None,
        typer.Option("--state", help="generating, ready, done, verified, working, failed"),
    ] = None,
) -> None:
    """Fixes and their state."""
    run(ctx, "get_fixes", clean({"audit_id": audit, "business_id": business, "state": state}),
        _list)


def _outcome(outcome: Any, console: Console) -> None:
    """A done fix's three results, apart: on the site, what AI answers did
    afterwards, and how far the one explains the other."""
    if not isinstance(outcome, dict):
        return
    done = outcome.get("implementation") or {}
    change = outcome.get("citation_change") or {}
    sure = outcome.get("confidence") or {}
    console.print()
    if done.get("says"):
        console.print(f"On your site: {done['says']}", markup=False)
    if change.get("says"):
        console.print(f"AI answers since: {change['says']}", markup=False)
    if sure.get("level"):
        level = str(sure["level"]).replace("_", " ")
        console.print(f"Did this change cause it? {level}", markup=False)
        for reason in sure.get("reasons") or []:
            console.print(f"  - {reason}", markup=False)


def _fix(data: dict[str, Any], console: Console) -> None:
    kinds = {"page": "page draft", "site_check": "site check fix"}
    kind = kinds.get(str(data.get("kind")))
    state = f"{kind}, {data.get('state')}" if kind else data.get("state")
    console.print(f"[bold]{escape(str(data.get('item')))}[/bold] ({state})")
    steps = data.get("steps")
    if isinstance(steps, dict):
        for key in ("summary", "overview", "instructions"):
            if isinstance(steps.get(key), str):
                console.print(Markdown(steps[key]))
    for f in data.get("files") or []:
        target = escape(f" -> {f['target_page']}") if f.get("target_page") else ""
        name = escape(str(f.get("path") or f.get("file_name")))
        console.print(f"\n[bold]{name}[/bold]{target}")
        if f.get("description"):
            console.print(str(f["description"]), markup=False)
    missing = [
        str(i.get("title")) for i in data.get("items") or [] if i.get("status") == "failed"
    ]
    if missing:
        console.print(
            f"\n[yellow]Partial:[/yellow] no file was made for "
            f"{escape(', '.join(missing))}.",
        )
        console.print("Make only those again, free: cited fix retry FIX_ID")
    _outcome(data.get("outcome"), console)
    console.print("\nSave the files: cited fix get FIX_ID --save DIR")
    console.print("When it's live: cited fix done FIX_ID, then cited fix verify FIX_ID")


def _save_path(folder: Path, file: dict[str, Any], taken: list[str]) -> Path:
    """Where one fix file is written. A fix can hold two files of one name
    (each site check row has its own guide), so a file goes under its `path`
    (`<item>/<file>`, the one the download uses). The path comes from the
    API: anything that would leave the folder is reduced to the file name.
    A name already written in this save gets a number, never overwritten."""
    name = Path(str(file["file_name"])).name
    relative = Path(name)
    parts = [p for p in str(file.get("path") or "").replace("\\", "/").split("/") if p]
    if parts and all(p not in (".", "..") and ":" not in p for p in parts):
        relative = Path(*parts)
    path = folder / relative
    count = 1
    while str(path) in taken:
        count += 1
        path = folder / relative.with_name(f"{relative.stem}-{count}{relative.suffix}")
    return path


@fix_app.command("get")
def get(
    ctx: typer.Context,
    fix_id: Annotated[str, typer.Argument(help="From cited fix list")],
    save: Annotated[
        Path | None, typer.Option("--save", help="Write the fix files to this folder")
    ] = None,
) -> None:
    """A fix's files, where each goes, and the steps."""
    result, out = call(ctx, "get_fixes", {"fix_id": fix_id})
    if save is not None:
        written: list[str] = []
        with saving_to(save):
            save.mkdir(parents=True, exist_ok=True)
            for f in result.get("files") or []:
                if f.get("content") is None or not f.get("file_name"):
                    continue
                path = _save_path(save, f, written)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(str(f["content"]), encoding="utf-8")
                written.append(str(path))
        result["saved"] = written
        if not out.json_mode:
            print_success(f"Saved {len(written)} files to {save}", out)
    print_result(result, out, human_formatter=_fix)


def _update(action: str) -> Any:
    def command(
        ctx: typer.Context,
        fix_id: Annotated[str, typer.Argument(help="From cited fix list")],
    ) -> None:
        run(ctx, "update_fix", {"fix_id": fix_id, "action": action})

    return command


fix_app.command("done", help="Mark a fix as put on the site.")(_update("done"))
fix_app.command("undo", help="Move a fix back to ready.")(_update("undo"))
fix_app.command("verify", help="Re-check the live site for a fix (free).")(_update("verify"))
fix_app.command(
    "retry", help="Make a partial fix's missing items again (free)."
)(_update("retry_missing"))
