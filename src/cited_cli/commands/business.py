"""`cited business`: setup_business, get_business and get_agent_brief."""

from __future__ import annotations

from typing import Annotated, Any

import typer
from rich.console import Console

from cited_cli.output.formatter import print_result
from cited_cli.output.tables import render_kv, render_table
from cited_cli.utils.client import default_business
from cited_cli.utils.interactive import can_prompt
from cited_cli.utils.tools import as_commands, call, clean, fail, run

business_app = typer.Typer(help="Add and describe your business.", no_args_is_help=True)


def _people(values: list[str] | None, removals: list[str] | None) -> list[Any]:
    """``"Name: description"`` adds one; ``--remove-* ID`` removes one."""
    items: list[dict[str, Any]] = []
    for value in values or []:
        name, _, description = value.partition(":")
        item: dict[str, Any] = {"name": name.strip()}
        if description.strip():
            item["description"] = description.strip()
        items.append(item)
    items.extend({"id": i, "remove": True} for i in removals or [])
    return items


# Proposal answers, in the order they are shown, with their labels.
_PROPOSAL_ROWS = (
    ("name", "Name"),
    ("website", "Website"),
    ("industry", "Industry"),
    ("offering_type", "Sells"),
    ("one_line_description", "One-liner"),
    ("primary_customer", "Main customer"),
    ("problem_solved", "Problem solved"),
    ("primary_market", "Market"),
    ("service_areas", "Service areas"),
    ("headquarters_country", "Country"),
    ("goals", "Goals"),
    ("discovery_channels", "Found through"),
    ("success_definition", "Success in 6 months"),
)


def _proposal(data: dict[str, Any], console: Console) -> None:
    """What Cited would save, before anything is saved."""
    proposal = data.get("proposal") or {}
    guessed = set(data.get("guessed") or [])
    rows: dict[str, Any] = {}
    for key, label in _PROPOSAL_ROWS:
        value = proposal.get(key)
        if value in (None, "", []):
            continue
        shown = ", ".join(map(str, value)) if isinstance(value, list) else str(value)
        rows[f"{label} (guess)" if key in guessed else label] = shown
    title = "Check these answers" if proposal.get("business_id") else "Not added yet"
    render_kv(title, rows, console)
    for kind, label in (("offerings", "Offering"), ("personas", "Persona")):
        for item in proposal.get(kind) or []:
            console.print(f"  {label}: {item.get('name')}", markup=False)
    if data.get("site_read") in ("none", "page_tags"):
        console.print("  Cited couldn't read much of the website.", markup=False)
    if data.get("review_url"):
        console.print(f"  Review on the web: {data['review_url']}", markup=False)


def _setup(data: dict[str, Any], console: Console) -> None:
    if data.get("confirmation_required"):
        _proposal(data, console)
        console.print("→ Run the same command with --yes to save it.", markup=False)
        return
    existing = data.get("existing_business")
    if existing:
        console.print(
            f"Already added: {existing.get('name')} ({existing.get('id')})", markup=False
        )
        console.print(f"→ {as_commands(str(data.get('next_step') or ''))}", markup=False)
        return
    business = data.get("business") or {}
    verb = (
        "Added"
        if data.get("created")
        else "Confirmed"
        if data.get("confirmed")
        else "Updated"
    )
    console.print(f"{verb} {business.get('name')} ({business.get('id')})", markup=False)
    filled = data.get("prefilled_from_site") or []
    if filled:
        console.print(f"  From the website: {', '.join(filled)}", markup=False)
    for kind in ("personas", "offerings"):
        for item in data.get(kind) or []:
            what = "removed" if item.get("removed") else "saved"
            label = item.get("name") or item.get("id")
            console.print(f"  {kind[:-1]} {what}: {label}", markup=False)
    console.print(f"→ {as_commands(str(data.get('next_step') or ''))}", markup=False)


@business_app.command("setup")
def setup(
    ctx: typer.Context,
    website: Annotated[str | None, typer.Option("--website", "-w", help="Add a business")] = None,
    business_id: Annotated[
        str | None, typer.Option("--id", help="Update this business instead")
    ] = None,
    name: Annotated[str | None, typer.Option("--name")] = None,
    industry: Annotated[str | None, typer.Option("--industry")] = None,
    description: Annotated[
        str | None, typer.Option("--description", help="What it does (10+ words)")
    ] = None,
    tagline: Annotated[
        str | None, typer.Option("--tagline", help="One-line description, max 140 characters")
    ] = None,
    customer: Annotated[str | None, typer.Option("--customer", help="Primary customer")] = None,
    problem: Annotated[str | None, typer.Option("--problem", help="Problem it solves")] = None,
    offering_type: Annotated[str | None, typer.Option("--offering-type")] = None,
    market: Annotated[str | None, typer.Option("--market", help="Primary market")] = None,
    service_areas: Annotated[str | None, typer.Option("--service-areas")] = None,
    country: Annotated[
        str | None, typer.Option("--country", help="Headquarters country (two letters)")
    ] = None,
    goal: Annotated[list[str] | None, typer.Option("--goal", help="Repeat for several")] = None,
    discovery_channel: Annotated[
        list[str] | None,
        typer.Option("--discovery-channel", help="How buyers find it; repeat for several"),
    ] = None,
    success: Annotated[
        str | None, typer.Option("--success", help="What success looks like for the business")
    ] = None,
    address: Annotated[
        str | None, typer.Option("--address", help="With --id: street address")
    ] = None,
    city: Annotated[str | None, typer.Option("--city", help="With --id: city")] = None,
    region: Annotated[
        str | None, typer.Option("--region", help="With --id: state or region")
    ] = None,
    persona: Annotated[
        list[str] | None, typer.Option("--persona", help="Add one: 'Name: description'")
    ] = None,
    offering: Annotated[
        list[str] | None, typer.Option("--offering", help="Add one: 'Name: description'")
    ] = None,
    remove_persona: Annotated[list[str] | None, typer.Option("--remove-persona")] = None,
    remove_offering: Annotated[list[str] | None, typer.Option("--remove-offering")] = None,
    read_site: Annotated[
        bool | None,
        typer.Option(
            "--read-site/--no-read-site",
            help="Adding: fill in what you don't pass from the website (default on)",
        ),
    ] = None,
    yes: Annotated[
        bool, typer.Option("--yes", "-y", help="Save without showing the answers first")
    ] = False,
) -> None:
    """Add a business from its website, or update one with --id.

    Adding shows what Cited read from the website and asks before saving
    (--yes saves at once). So does --id on a business a free or voucher audit
    filled in that nobody has checked yet.
    """
    if business_id is None and (address or city or region):
        raise typer.BadParameter(
            "--address, --city and --region change a saved business: add --id."
        )
    args = clean(
        {
            "website": website,
            "business_id": business_id,
            "name": name,
            "industry": industry,
            "description": description,
            "one_line_description": tagline,
            "primary_customer": customer,
            "problem_solved": problem,
            "offering_type": offering_type,
            "primary_market": market,
            "service_areas": service_areas,
            "headquarters_country": country,
            "goals": goal,
            "discovery_channels": discovery_channel,
            "success_definition": success,
            "address": address,
            "city": city,
            "region": region,
            "personas": _people(persona, remove_persona),
            "offerings": _people(offering, remove_offering),
        }
    )
    if read_site is False:  # clean() drops False
        args["read_site"] = False
    # Always say: Cited saves at once for a `cited` client that sends no confirm
    # (older releases), and proposes first otherwise.
    result, out = call(ctx, "setup_business", {**args, "confirm": yes})
    if result.get("confirmation_required") and not out.json_mode and can_prompt(out):
        _proposal(result, out.prompt_console)
        proposal = result.get("proposal") or {}
        typer.confirm(
            "Confirm these answers?" if proposal.get("business_id") else "Add it?",
            abort=True,
        )
        result, out = call(ctx, "setup_business", _confirmed(args, proposal))
    print_result(result, out, human_formatter=_setup)


def _confirmed(args: dict[str, Any], proposal: dict[str, Any]) -> dict[str, Any]:
    """The answers the person said yes to, saved as shown (no second read)."""
    keep = {k: v for k, v in proposal.items() if v not in (None, "", [])}
    if keep.get("business_id"):
        keep.pop("website", None)
    for kind in ("offerings", "personas"):
        # Removals the person asked for (--remove-*) ride along
        keep[kind] = list(proposal.get(kind) or []) + [
            item for item in args.get(kind) or [] if item.get("remove")
        ]
    return {**keep, "confirm": True, "read_site": False}


def _get(data: dict[str, Any], console: Console) -> None:
    if "businesses" in data:
        render_table(
            "Businesses",
            ["id", "name", "website", "industry"],
            [[b.get("id"), b.get("name"), b.get("website"), b.get("industry")]
             for b in data["businesses"]],
            console,
        )
        return
    business = data.get("business") or {}
    render_kv(
        business.get("name") or "Business",
        {k: business.get(k) for k in ("id", "website", "industry", "description")
         if business.get(k)},
        console,
    )
    for kind in ("personas", "offerings"):
        items = data.get(kind) or []
        if items:
            render_table(
                kind.title(),
                ["id", "name", "description"],
                [[i.get("id"), i.get("name"), i.get("description") or ""] for i in items],
                console,
            )
    question_set = data.get("question_set")
    if question_set:
        console.print("[bold]Questions[/bold]")
        for q in question_set.get("questions") or []:
            console.print(f"  • {q}", markup=False)
        schedule = question_set.get("schedule") or {}
        if schedule.get("enabled"):
            console.print(f"  Re-checked every {schedule.get('every_days')} days", markup=False)
    else:
        console.print("No questions yet: cited audit questions")
    audits = data.get("recent_audits") or []
    if audits:
        render_table(
            "Recent audits",
            ["audit_id", "status", "created_at", "avg_cited_kpi"],
            [[a.get("audit_id"), a.get("status"), a.get("created_at"), a.get("avg_cited_kpi")]
             for a in audits],
            console,
        )


@business_app.command("get")
def get(
    ctx: typer.Context,
    business_id: Annotated[
        str | None, typer.Argument(help="Omit to list your businesses")
    ] = None,
) -> None:
    """List your businesses, or show one: profile, personas, questions and audits."""
    run(ctx, "get_business", clean({"business_id": business_id}), _get)


@business_app.command("brief")
def brief(
    ctx: typer.Context,
    business_id: Annotated[
        str | None, typer.Argument(help="Optional with one business")
    ] = None,
    business: Annotated[
        str | None, typer.Option("--business", "-b", help="The same, as an option")
    ] = None,
) -> None:
    """What to focus on next: top recommendations, quick wins and recent movement."""
    chosen = default_business(ctx, business_id or business) or _only_business(ctx)
    run(ctx, "get_agent_brief", {"business_id": chosen})


def _only_business(ctx: typer.Context) -> str:
    """The account's one business; with none or several, say what to pass."""
    listed, out = call(ctx, "get_business", {})
    businesses = [b for b in listed.get("businesses") or [] if isinstance(b, dict)]
    if len(businesses) == 1:
        return str(businesses[0].get("id"))
    if not businesses:
        message = "No business yet. Add one with: cited business setup --website example.com"
    else:
        names = ", ".join(f"{b.get('name')} ({b.get('id')})" for b in businesses)
        message = f"Which business? Pass its id: cited business brief ID. Yours: {names}"
    fail({"error": message, "error_type": "business_required"}, 422, out)
    raise AssertionError("unreachable")  # fail() exits
