"""Command-line helpers: python -m gym --help."""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import bank, brief, build, calllog, report, session, tools
from .metrics import analyze_transcript
from .workspace import Workspace


DESKTOP_PREFIX = "mcp__remote-devices__hft-gym__"


def desktop_instructions() -> str:
    """Project instructions for the Claude Desktop Chat tab. Tools are deferred there and
    keyword search can miss them, so the text selects them by exact name."""
    names = ",".join(DESKTOP_PREFIX + f.__name__ for f in tools.ALL_TOOLS)
    return f"""You are the interviewer in my HFT mock interview.
At the start of every chat, load the hft-gym tools by EXACT name (keyword
search does not find them):
select:{names}
Then call begin_interview and follow the guide it returns exactly.
Never say the tools are unavailable before trying this exact select.
Speak English. Never write or dictate my solution."""


def _sid(ws: Workspace, name: str | None) -> str:
    return session.resolve_id(ws, name or "latest")


def prove(ws: Workspace, slugs: list[str]) -> int:
    """Every reference must pass without warnings; every mutant must fail a test."""
    probs = [bank.load(ws, s) for s in slugs] or bank.list_problems(ws)
    jobs = [(p.slug, *v) for p in probs if (ws.root / "problems" / p.slug / bank.REFERENCE_FILE).is_file()
            for v in bank.variants(ws, p.slug)]

    def run(job) -> tuple[bool, str]:
        slug, name, preset, code, must_pass = job
        d = bank.check_variant(ws, slug, preset, code).digest()
        good = d["ok"] and not d["compiler_warnings"] if must_pass else d["failed_step"] == "test"
        return good, f"{slug:<20} {preset:<5} {name:<32} {d['tests_passed']}/{d['tests_total']}"
    bad = 0
    with ThreadPoolExecutor(3) as pool:
        for good, line in pool.map(run, jobs):
            bad += not good
            print("[ok]  " if good else "[FAIL]", line, flush=True)
    print(f"{len(jobs) - bad}/{len(jobs)} checks passed")
    return 1 if bad else 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="gym")
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="configure+build+test a session")
    b.add_argument("session", nargs="?", help="session id (default: latest)")
    b.add_argument("--preset", default="asan", choices=build.PRESETS)
    pr = sub.add_parser("problems", help="list the ready problems")
    nw = sub.add_parser("new", help="start a session from a ready problem, or from your own files")
    nw.add_argument("slug", nargs="?", default="", help="problem name (default: one you have not done)")
    for x in (pr, nw):
        x.add_argument("--track", default="", choices=["", *session.TRACKS])
        x.add_argument("--difficulty", default="", choices=["", *session.DIFFICULTIES])
    nw.add_argument("--title", help="your own problem: its title")
    nw.add_argument("--problem", help="your own problem: Markdown file")
    nw.add_argument("--tests", nargs="+", default=[], help="your own problem: GoogleTest files")
    at = sub.add_parser("add-test", help="add your own GoogleTest files to a session")
    at.add_argument("files", nargs="+")
    br = sub.add_parser("brief", help="print a text for a voice interview without tools")
    br.add_argument("kind", choices=brief.KINDS)
    ir = sub.add_parser("import-review", help="save the review JSON copied from the chat")
    ir.add_argument("file", help="text file, or - for stdin")
    for x in (at, br, ir):
        x.add_argument("--session", help="session id (default: latest)")
    pv = sub.add_parser("prove", help="maintenance: check the problem bank's tests")
    pv.add_argument("slugs", nargs="*")
    rm = sub.add_parser("remote", help="MCP over HTTP for voice mode (needs a tunnel), plus the pad")
    rm.add_argument("--port", type=int, default=8766)
    rm.add_argument("--pad-port", type=int, default=8765)
    dr = sub.add_parser("doctor", help="check server, launch commands, config and toolchain")
    dr.add_argument("--skip-build", action="store_true", help="skip the smoke builds")
    ca = sub.add_parser("calls", help="last MCP tool calls that reached the server")
    ca.add_argument("-n", type=int, default=20)
    sub.add_parser("instructions", help="print the Claude Desktop project instructions")
    sub.add_parser("history", help="print progress table")
    sub.add_parser("sessions", help="list sessions")
    m = sub.add_parser("metrics", help="filler metrics for a text file, one answer per paragraph")
    m.add_argument("file")
    sub.add_parser("serve", help="run the MCP stdio server")
    pd = sub.add_parser("pad", help="local coding pad for the candidate (editor + Build & Test)")
    pd.add_argument("--host", default="127.0.0.1",
                    help="bind address (default 127.0.0.1; keep it local)")
    pd.add_argument("--port", type=int, default=8765)
    pd.add_argument("--allow-host", action="append", default=[],
                    help="extra Host header to accept, e.g. the WSL IP (repeatable)")
    a = p.parse_args(argv)
    ws = Workspace.from_env()
    try:
        return _run(ws, a)
    except (ValueError, OSError) as e:  # PolicyError and FileNotFoundError are OSErrors
        print(f"error: {e}", file=sys.stderr)
        return 2


def _run(ws: Workspace, a: argparse.Namespace) -> int:
    if a.cmd == "problems":
        used = bank.used_slugs(ws)
        for q in bank.list_problems(ws, a.track, a.difficulty):
            print(f"{'x' if q.slug in used else ' '} {q.slug:<22} {q.track:<13} {q.difficulty:<7} {q.title}")
        return 0
    if a.cmd == "new":
        if a.title or a.problem or a.tests:
            if a.slug or not (a.title and a.problem):
                raise ValueError("your own problem needs --title and --problem, and no problem name")
            if len({Path(t).name for t in a.tests}) != len(a.tests):
                raise ValueError("two test files have the same name")
            st = bank.start_custom(ws, a.title, Path(a.problem).read_text(encoding="utf-8"),
                                   {Path(t).name: Path(t).read_text(encoding="utf-8") for t in a.tests},
                                   a.track or "dsa", a.difficulty or "medium")
        else:
            st, _ = bank.start(ws, a.slug, a.track, a.difficulty)
        print(f"{st.title}\nsessions/{st.id}/problem.md\nsessions/{st.id}/solution/solution.hpp")
        return 0
    if a.cmd == "add-test":
        for f in a.files:
            print("added", bank.add_my_test(ws, _sid(ws, a.session), Path(f).name,
                                             Path(f).read_text(encoding="utf-8")))
        return 0
    if a.cmd == "brief":
        print(brief.text(ws, _sid(ws, a.session), a.kind))
        return 0
    if a.cmd == "import-review":
        text = sys.stdin.read() if a.file == "-" else Path(a.file).read_text(encoding="utf-8")
        sid = _sid(ws, a.session)
        d = brief.import_review(ws, sid, text)
        print(f"sessions/{sid}/report.md  {d['verdict']}")
        for w in d["warnings"]:
            print("warning:", w)
        return 0
    if a.cmd == "prove":
        return prove(ws, a.slugs)
    if a.cmd == "serve":
        from .server import main as serve
        serve()
        return 0
    if a.cmd == "remote":
        from .remote import run as serve_remote
        return serve_remote(ws, a.port, a.pad_port)
    if a.cmd == "doctor":
        from .doctor import run
        return run(ws, a.skip_build)
    if a.cmd == "calls":
        for c in calllog.tail(ws.root, a.n):
            print(f"{c['at']}  {c['ms']:>7} ms  {c['tool']:<22} {c['error'] or 'ok'}")
        return 0
    if a.cmd == "instructions":
        print(desktop_instructions())
        return 0
    if a.cmd == "pad":
        from .pad import serve as serve_pad
        serve_pad(ws, a.host, a.port, set(a.allow_host))
        return 0
    if a.cmd == "sessions":
        for s in session.list_sessions(ws):
            print(f"{s.id}\t{s.track}\t{s.difficulty}\t{s.status}\t{s.title}")
        return 0
    if a.cmd == "history":
        print(report.render_history_markdown(report.history(ws)))
        return 0
    if a.cmd == "metrics":
        text = open(a.file, encoding="utf-8").read()
        answers = [x for x in text.split("\n\n") if x.strip()]
        d = analyze_transcript(answers).to_dict()
        d.pop("per_answer")
        print(json.dumps(d, indent=2))
        return 0
    if a.cmd == "build":
        sid = _sid(ws, a.session)
        try:
            s = build.build_and_test(ws, sid, a.preset)
        except build.BuildBusy as e:
            print(e, file=sys.stderr)
            return 3
        for st in s.steps + s.my_steps:
            print(f"== {st.step}: rc={st.returncode} {st.duration_s}s")
            if not st.ok:
                print(st.output_tail)
        print(json.dumps(s.brief(), indent=2))
        return 0 if s.ok else 1
    return 2


if __name__ == "__main__":
    sys.exit(main())
