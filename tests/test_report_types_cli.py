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
    assert "Saved the Action Plan to" in " ".join(result.output.split())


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


# ---------------------------------------------------------------------------
# Reports in parts, one revision (YouCited/cited #638, #640)
# ---------------------------------------------------------------------------

PARTS = ["# Advanced Report: Acme\n\n## Q1\n" + "a" * 50, "\n## Q2\n" + "b" * 50,
         "\n## Q3\n" + "c" * 50]


class PartedReport:
    """get_audit / check_audit serving a report in parts the way the backend
    does: part 2 or later needs the revision, a changed report answers 409."""

    def __init__(self, parts: list[str], revision: str = "rev-1") -> None:
        self.parts = parts
        self.revision = revision
        self.calls: list[dict] = []
        # Changes the report (a new revision) right after this many calls
        self.change_after: int | None = None
        self.next_revisions: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        args = json.loads(request.content or b"{}")
        self.calls.append(args)
        if self.change_after is not None and len(self.calls) > self.change_after:
            self.revision = self.next_revisions.pop(0) if self.next_revisions else "rev-x"
            self.change_after = None if not self.next_revisions else len(self.calls)
        number = args.get("part") or 1
        if number > 1:
            if not args.get("revision"):
                return httpx.Response(
                    400, json={"error": "Pass revision", "error_type": "revision_required"}
                )
            if args["revision"] != self.revision:
                return httpx.Response(
                    409,
                    json={"error": "The report changed after part 1 was read",
                          "error_type": "report_changed", "revision": self.revision},
                )
        last = number == len(self.parts)
        return httpx.Response(
            200,
            json={
                "audit_id": args.get("audit_id"),
                "report_type": args["report"],
                "format": "markdown",
                "part": number,
                "parts": len(self.parts),
                "revision": self.revision,
                "markdown": self.parts[number - 1],
                "downloads": [{"type": "advanced", "title": "Advanced Report",
                               "pdf": "https://youcited.com/r/x?type=advanced&format=pdf",
                               "markdown": "https://youcited.com/r/x?type=advanced"}],
                "next_step": "That was the last part." if last else "Call again",
                "instructions": f"This is part {number} of {len(self.parts)}",
            },
        )


@pytest.fixture
def parted(creds):
    server = PartedReport(PARTS)
    with respx.mock:
        respx.post(f"{API}/agent/tools/get_audit").mock(side_effect=server)
        respx.post(f"{API}/agent/tools/check_audit").mock(side_effect=server)
        yield server


def test_every_part_is_read_and_joined(runner, cli_app, parted):
    result = runner.invoke(
        cli_app, ["--env", "local", "--json", "audit", "get", "job-1", "--report", "advanced"]
    )
    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)
    assert data["markdown"] == "".join(PARTS)
    assert data["parts"] == 3 and data["revision"] == "rev-1"
    assert "part" not in data and "next_step" not in data
    assert "joined in order from 3 parts" in data["instructions"]
    assert data["downloads"][0]["type"] == "advanced"
    assert [c.get("part") for c in parted.calls] == [None, 2, 3]
    assert [c.get("revision") for c in parted.calls] == [None, "rev-1", "rev-1"]


def test_text_prints_the_whole_report(runner, cli_app, parted):
    result = runner.invoke(
        cli_app, ["--env", "local", "--text", "audit", "check", "tok", "--report", "advanced"]
    )
    assert result.exit_code == 0, result.output
    assert "a" * 50 in result.stdout and "c" * 50 in result.stdout
    assert parted.calls[0] == {"report_token": "tok", "report": "advanced",
                               "format": "markdown"}


def test_save_writes_the_joined_file_exactly(runner, cli_app, parted, tmp_path):
    path = tmp_path / "advanced.md"
    result = runner.invoke(
        cli_app,
        ["--env", "local", "--text", "audit", "get", "job-1", "--report", "advanced",
         "--save", str(path)],
    )
    assert result.exit_code == 0, result.output
    assert path.read_bytes().decode("utf-8") == "".join(PARTS)
    said = " ".join(result.stdout.split())
    assert "Saved the Advanced Report (3 parts joined) to" in said
    assert "Advanced Report (PDF): https://youcited.com/r/x" in said


def test_json_with_save_writes_the_file_and_leaves_the_markdown_out(
    runner, cli_app, parted, tmp_path
):
    path = tmp_path / "advanced.md"
    result = runner.invoke(
        cli_app,
        ["--env", "local", "--json", "audit", "get", "job-1", "--report", "advanced",
         "--save", str(path)],
    )
    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)
    assert data["saved"] == str(path) and "markdown" not in data
    assert path.read_text(encoding="utf-8") == "".join(PARTS)


def test_a_report_that_changes_is_read_again_from_part_1(runner, cli_app, parted):
    parted.change_after = 2  # part 3 sees a new revision
    parted.next_revisions = ["rev-2"]
    result = runner.invoke(
        cli_app, ["--env", "local", "--json", "audit", "get", "job-1", "--report", "advanced"]
    )
    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)
    assert data["revision"] == "rev-2"
    assert data["markdown"] == "".join(PARTS)
    assert [(c.get("part"), c.get("revision")) for c in parted.calls] == [
        (None, None), (2, "rev-1"), (3, "rev-1"),  # refused: the report changed
        (None, None), (2, "rev-2"), (3, "rev-2"),
    ]


def test_a_report_that_keeps_changing_gives_up(runner, cli_app, parted):
    from cited_cli.utils.reports import RESTARTS

    parted.change_after = 1
    parted.next_revisions = [f"rev-{n}" for n in range(2, 20)]
    result = runner.invoke(
        cli_app, ["--env", "local", "--json", "audit", "get", "job-1", "--report", "advanced"]
    )
    assert result.exit_code == 1
    assert "kept changing" in result.stderr
    assert sum(1 for c in parted.calls if not c.get("part")) == RESTARTS + 1


def test_part_reads_one_part_unchanged(runner, cli_app, parted):
    result = runner.invoke(
        cli_app,
        ["--env", "local", "--json", "audit", "get", "job-1", "--report", "advanced",
         "--part", "2", "--revision", "rev-1"],
    )
    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)
    assert data["part"] == 2 and data["markdown"] == PARTS[1]
    assert parted.calls == [{"audit_id": "job-1", "report": "advanced",
                             "format": "markdown", "part": 2, "revision": "rev-1"}]


def test_part_one_says_how_to_read_the_next(runner, cli_app, parted):
    result = runner.invoke(
        cli_app,
        ["--env", "local", "--text", "audit", "check", "tok", "--report", "advanced",
         "--part", "1"],
    )
    assert result.exit_code == 0, result.output
    assert result.stdout.strip() == PARTS[0].strip()
    hint = " ".join(result.stderr.split())
    assert ("Part 1 of 3. Next: cited audit check tok --report advanced --part 2 "
            "--revision rev-1") in hint


def test_a_part_with_a_stale_revision_exits_with_the_conflict(runner, cli_app, parted):
    result = runner.invoke(
        cli_app,
        ["--env", "local", "--json", "audit", "get", "job-1", "--report", "advanced",
         "--part", "2", "--revision", "old"],
    )
    assert result.exit_code != 0
    assert "changed" in result.stderr


@pytest.mark.parametrize(
    "args",
    [
        ["--part", "2"],  # no --report
        ["--format", "fields"],  # no --report
        ["--report", "advanced", "--format", "fields", "--part", "2"],
        ["--report", "advanced", "--format", "pdf", "--part", "1"],
        ["--report", "advanced", "--revision", "rev-1"],  # no --part
        ["--report", "advanced", "--format", "docx"],
        ["--report", "advanced", "--part", "0"],
    ],
)
def test_bad_part_options_are_refused_before_any_call(runner, cli_app, parted, args):
    result = runner.invoke(cli_app, ["--env", "local", "audit", "get", "job-1", *args])
    assert result.exit_code != 0
    assert parted.calls == []


# ---------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------

PDF = b"%PDF-1.7\n" + b"x" * 2048


def test_pdf_of_an_owner_audit_is_saved(runner, cli_app, creds, tmp_path):
    path = tmp_path / "plan.pdf"
    with respx.mock:
        route = respx.get(f"{API}/audit/job-1/report").mock(
            return_value=httpx.Response(200, content=PDF,
                                        headers={"content-type": "application/pdf"})
        )
        result = runner.invoke(
            cli_app,
            ["--env", "local", "--json", "audit", "get", "job-1", "--report", "plan",
             "--format", "pdf", "--save", str(path)],
        )
    assert result.exit_code == 0, result.output
    assert dict(route.calls.last.request.url.params) == {"type": "plan", "format": "pdf"}
    assert path.read_bytes() == PDF
    data = json.loads(result.stdout)
    assert data == {"audit_id": "job-1", "report_type": "plan", "format": "pdf",
                    "saved": str(path), "bytes": len(PDF)}


def test_pdf_by_token_needs_no_login_and_has_a_default_name(
    runner, cli_app, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    with respx.mock:
        route = respx.get(f"{API}/free-audit/report/tok_123/document").mock(
            return_value=httpx.Response(200, content=PDF,
                                        headers={"content-type": "application/pdf"})
        )
        result = runner.invoke(
            cli_app,
            ["--env", "local", "--text", "audit", "check", "tok_123", "--report",
             "executive", "--format", "pdf"],
        )
    assert result.exit_code == 0, result.output
    request = route.calls.last.request
    assert "advgeo_session" not in request.headers.get("cookie", "")
    assert "x-agent-api-key" not in request.headers
    assert (tmp_path / "cited-executive-tok123.pdf").read_bytes() == PDF
    assert "Saved the Executive Report (PDF, 2 KB)" in " ".join(result.stdout.split())


def test_pdf_a_free_audit_lacks_is_an_error(runner, cli_app, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with respx.mock:
        respx.get(f"{API}/free-audit/report/tok/document").mock(
            return_value=httpx.Response(
                403, json={"detail": "A free audit has the Executive Report only"}
            )
        )
        result = runner.invoke(
            cli_app,
            ["--env", "local", "--json", "audit", "check", "tok", "--report", "plan",
             "--format", "pdf"],
        )
    assert result.exit_code != 0
    assert "Executive Report only" in result.stderr
    assert not list(tmp_path.glob("*.pdf"))


def test_a_reply_that_is_not_a_pdf_is_not_saved(runner, cli_app, creds, tmp_path):
    path = tmp_path / "x.pdf"
    with respx.mock:
        respx.get(f"{API}/audit/job-1/report").mock(
            return_value=httpx.Response(200, text="<html>sign in</html>")
        )
        result = runner.invoke(
            cli_app,
            ["--env", "local", "--json", "audit", "get", "job-1", "--report", "advanced",
             "--format", "pdf", "--save", str(path)],
        )
    assert result.exit_code != 0
    assert not path.exists()


@pytest.mark.parametrize("report", ["executive", "plan", "advanced"])
@pytest.mark.parametrize("fmt", ["markdown", "fields"])
def test_every_report_type_in_every_tool_format(runner, cli_app, tool_calls, report, fmt):
    for command in (["get", "job-1"], ["check", "tok"]):
        result = runner.invoke(
            cli_app,
            ["--env", "local", "--json", "audit", *command, "--report", report,
             "--format", fmt],
        )
        assert result.exit_code == 0, result.output
        assert json.loads(result.stdout)["report_type"] == report
    assert [args for _, args in tool_calls] == [
        {"audit_id": "job-1", "report": report, "format": fmt},
        {"report_token": "tok", "report": report, "format": fmt},
    ]


def test_report_with_no_id_reads_the_newest_finished_audit(runner, cli_app, creds):
    calls: list[dict] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        args = json.loads(request.content or b"{}")
        calls.append(args)
        if "audit_id" not in args:
            return httpx.Response(200, json={"audits": [
                {"audit_id": "running-1", "status": "processing"},
                {"audit_id": "done-2", "status": "completed"},
                {"audit_id": "done-1", "status": "completed"},
            ]})
        return httpx.Response(200, json={"report_type": args["report"], "format": "markdown",
                                         "markdown": MARKDOWN})

    with respx.mock:
        respx.post(f"{API}/agent/tools/get_audit").mock(side_effect=_handler)
        result = runner.invoke(
            cli_app, ["--env", "local", "--text", "audit", "get", "--report", "plan",
                      "-b", "biz-1"]
        )
    assert result.exit_code == 0, result.output
    assert calls == [
        {"business_id": "biz-1"},
        {"audit_id": "done-2", "report": "plan", "format": "markdown"},
    ]


def test_report_with_no_finished_audit_says_so(runner, cli_app, creds):
    with respx.mock:
        respx.post(f"{API}/agent/tools/get_audit").mock(
            return_value=httpx.Response(200, json={"audits": []})
        )
        result = runner.invoke(
            cli_app, ["--env", "local", "--json", "audit", "get", "--report", "executive"]
        )
    assert result.exit_code == 3
    assert "No finished audit yet" in result.stderr


def test_parts_from_a_server_without_revisions_still_join(runner, cli_app, creds):
    """A server from between #638 and #640 sent parts with no revision."""
    calls: list[dict] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        args = json.loads(request.content or b"{}")
        calls.append(args)
        number = args.get("part") or 1
        return httpx.Response(200, json={"report_type": "advanced", "format": "markdown",
                                         "part": number, "parts": 2,
                                         "markdown": PARTS[number - 1]})

    with respx.mock:
        respx.post(f"{API}/agent/tools/get_audit").mock(side_effect=_handler)
        result = runner.invoke(
            cli_app, ["--env", "local", "--json", "audit", "get", "job-1", "--report", "advanced"]
        )
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["markdown"] == PARTS[0] + PARTS[1]
    assert "revision" not in calls[1]


def test_pdf_still_being_made_is_waited_for(runner, cli_app, creds, tmp_path, monkeypatch):
    """A long report's PDF is made in the background: 202 + Retry-After
    until it is ready (YouCited/cited pdf_store)."""
    slept: list[float] = []
    monkeypatch.setattr("cited_cli.utils.reports.time.sleep", slept.append)
    path = tmp_path / "advanced.pdf"
    with respx.mock:
        route = respx.get(f"{API}/audit/job-1/report").mock(
            side_effect=[
                httpx.Response(202, json={"status": "preparing"}, headers={"Retry-After": "5"}),
                httpx.Response(202, json={"status": "preparing"}, headers={"Retry-After": "5"}),
                httpx.Response(200, content=PDF, headers={"content-type": "application/pdf"}),
            ]
        )
        result = runner.invoke(
            cli_app,
            ["--env", "local", "--text", "audit", "get", "job-1", "--report", "advanced",
             "--format", "pdf", "--save", str(path)],
        )
    assert result.exit_code == 0, result.output
    assert route.call_count == 3 and slept == [5.0, 5.0]
    assert path.read_bytes() == PDF
    assert "making the Advanced Report PDF" in result.stderr


def test_pdf_that_never_gets_ready_gives_up(runner, cli_app, creds, tmp_path, monkeypatch):
    clock = iter(range(0, 10_000, 100))
    monkeypatch.setattr("cited_cli.utils.reports.time.monotonic", lambda: next(clock))
    monkeypatch.setattr("cited_cli.utils.reports.time.sleep", lambda s: None)
    with respx.mock:
        respx.get(f"{API}/audit/job-1/report").mock(
            return_value=httpx.Response(202, json={"status": "preparing"})
        )
        result = runner.invoke(
            cli_app,
            ["--env", "local", "--json", "audit", "get", "job-1", "--report", "plan",
             "--format", "pdf", "--save", str(tmp_path / "p.pdf")],
        )
    assert result.exit_code != 0
    assert "still being made" in result.stderr
    assert not (tmp_path / "p.pdf").exists()
