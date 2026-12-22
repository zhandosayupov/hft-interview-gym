"""Command-line helpers: python -m gym {doctor,pad,build,history,sessions,calls,instructions,metrics,serve}."""
from __future__ import annotations

import argparse
import json
import sys

from . import build, calllog, report, session, tools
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


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="gym")
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="configure+build+test a session")
    b.add_argument("session", nargs="?", help="session id (default: latest)")
    b.add_argument("--preset", default="asan", choices=build.PRESETS)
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

    if a.cmd == "serve":
        from .server import main as serve
        serve()
        return 0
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
        sid = a.session or (session.latest_session(ws).id if session.latest_session(ws) else None)
        if not sid:
            print("no sessions", file=sys.stderr)
            return 2
        try:
            s = build.build_and_test(ws, sid, a.preset)
        except build.BuildBusy as e:
            print(e, file=sys.stderr)
            return 3
        for st in s.steps:
            print(f"== {st.step}: rc={st.returncode} {st.duration_s}s")
            if not st.ok:
                print(st.output_tail)
        print(json.dumps(s.brief(), indent=2))
        return 0 if s.ok else 1
    return 2


if __name__ == "__main__":
    sys.exit(main())
