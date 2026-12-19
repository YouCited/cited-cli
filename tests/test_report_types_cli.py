"""`cited audit get|check --report`: the Executive Report, Action Plan or
Advanced Report of a finished audit (YouCited/cited plan 2026-12-19)."""

from __future__ import annotations

import json

import httpx
import pytest
import respx

API = "http://localhost:8000"
MARKDOWN = "# Advanced Report: Acme\n\n## Start here\n\nA1: Let AI read your site\n"


@pytest.fixture
def tool_calls(creds):
    calls: list[tuple[str, dict]] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        name = request.url.path.rsplit("/", 1)[-1]
        args = json.loads(request.content or b"{}")
        calls.append((name, args))
        if args.get("report") and args.get("format") == "markdown":
            return httpx.Response(
                200, json={"report_type": args["report"], "format": "markdown",
                           "markdown": MARKDOWN},
            )
        if args.get("report"):
            return httpx.Response(
                200, json={"report_type": args["report"], "report": {"start_here": "x"}}
            )
        return httpx.Response(200, json={"status": "completed"})

    with respx.mock:
        respx.post(url__startswith=f"{API}/agent/tools/").mock(side_effect=_handler)
        yield calls


def test_get_prints_the_report_as_markdown(runner, cli_app, tool_calls):
    result = runner.invoke(
        cli_app, ["--env", "local", "--text", "audit", "get", "job-1", "--report", "advanced"]
    )
    assert result.exit_code == 0, result.output
    assert tool_calls == [
        ("get_audit", {"audit_id": "job-1", "report": "advanced", "format": "markdown"})
    ]
    assert "# Advanced Report: Acme" in result.output


def test_get_saves_the_report_to_a_file(runner, cli_app, tool_calls, tmp_path):
    path = tmp_path / "report.md"
    result = runner.invoke(
        cli_app,
        ["--env", "local", "--text", "audit", "get", "job-1", "--report", "plan",
         "--save", str(path)],
    )
    assert result.exit_code == 0, result.output
    assert path.read_text(encoding="utf-8") == MARKDOWN
    assert "Saved the plan report" in " ".join(result.output.split())


def test_json_prints_the_fields_unchanged(runner, cli_app, tool_calls):
    result = runner.invoke(
        cli_app,
        ["--env", "local", "--json", "audit", "get", "job-1", "--report", "executive",
         "--format", "fields"],
    )
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["report"] == {"start_here": "x"}


def test_check_reads_a_report_by_token(runner, cli_app, tool_calls):
    result = runner.invoke(
        cli_app,
        ["--env", "local", "--text", "audit", "check", "tok", "--report", "executive"],
    )
    assert result.exit_code == 0, result.output
    assert tool_calls == [
        ("check_audit",
         {"report_token": "tok", "report": "executive", "format": "markdown"})
    ]


def test_a_bad_report_type_is_refused_before_any_call(runner, cli_app, tool_calls):
    result = runner.invoke(
        cli_app, ["--env", "local", "audit", "get", "job-1", "--report", "summary"]
    )
    assert result.exit_code != 0
    assert tool_calls == []
