"""Plain-Python tool implementations exposed over MCP by gym.server.

Kept free of MCP imports so they can be unit-tested directly.
There is deliberately NO tool that writes into a session's solution/ directory,
deletes files, or runs git commands that modify the repository.
"""
from __future__ import annotations

from dataclasses import asdict

from . import __version__, build, calllog, gitview, report, session
from .workspace import CANDIDATE_SUFFIXES, Workspace

GUIDE_PATH = "docs/interviewer.md"
MAX_SOLUTION_CHARS = 30_000


# MCP-facing tools take the session as `gym_session`, not `session_id`:
# Claude Desktop's chat bridge (mcp__remote-devices__*) drops an argument named
# `session_id` before it reaches the server (Stage 0, 2026-11-19), so every
# session tool failed with "session_id: Field required". Internal modules keep
# `session_id`; start_session returns both keys.


def _ws() -> Workspace:
    return Workspace.from_env()


def _sid(gym_session: str) -> str:
    return session.resolve_id(_ws(), gym_session)


def gym_ping() -> dict:
    """Health check ("gym ping"). Returns the workspace root and server version."""
    ws = _ws()
    return {"ok": True, "version": __version__, "root": str(ws.root),
            "missing_build_tools": build.require_tools()}


def begin_interview() -> dict:
    """Start here: call once at the beginning of every HFT mock interview chat.

    Returns the interviewer protocol to follow, progress so far (recurring
    weaknesses, least practised tracks) and unfinished sessions to resume.
    """
    return {"guide": get_interviewer_guide(), "progress": progress_history(),
            "missing_build_tools": build.require_tools()}


def get_interviewer_guide() -> str:
    """Return the interviewer protocol. Call this at the start of every session."""
    return _ws().read_text(GUIDE_PATH)


def list_sessions() -> list[dict]:
    """List all interview sessions (id, title, track, difficulty, status)."""
    return [{k: v for k, v in asdict(s).items() if k != "builds"} for s in session.list_sessions(_ws())]


def start_session(slug: str, title: str, track: str, difficulty: str, problem_md: str) -> dict:
    """Create sessions/<date>-<slug>/ from the template and write problem.md.

    track: dsa|cpp|concurrency|low-latency|systems|networking|system-design
    difficulty: easy|medium|hard. problem_md must NOT contain the solution or hints.
    """
    st = session.create_session(_ws(), slug, title, track, difficulty, problem_md)
    return {"gym_session": st.id, "session_id": st.id, "path": f"sessions/{st.id}",
            "candidate_writes": f"sessions/{st.id}/solution/",
            "next": "write tests with write_scaffold_file(gym_session, 'tests/test_solution.cpp', "
                    "..., overwrite=true), then prove them with verify_scaffold"}


def write_scaffold_file(gym_session: str, path: str, content: str, overwrite: bool = False) -> dict:
    """Write problem.md, notes.md, tests/** or bench/** inside a session.

    Writing to solution/** is refused: the candidate owns the solution.
    """
    p = _ws().interviewer_write(_sid(gym_session), path, content, overwrite)
    return {"written": p.relative_to(_ws().root).as_posix(), "bytes": len(content.encode())}


def verify_scaffold(gym_session: str, reference_solution: str, preset: str = "asan") -> dict:
    """Check that YOUR tests compile and pass, before the candidate sees the problem.

    reference_solution: full content of a private solution.hpp. It is built in a
    temporary directory and discarded; it is never saved. Never show it, quote it
    or mention it to the candidate. Use preset "tsan" as well for concurrency.
    """
    return build.verify_scaffold(_ws(), _sid(gym_session), reference_solution, preset)


def session_snapshot(gym_session: str = "latest") -> dict:
    """See what the candidate has right now: phase and elapsed minutes, the current
    solution/ code, recent builds (pad runs included) and whether the last build is
    stale. Use this for "look at my code" instead of several file reads.
    """
    ws, sid = _ws(), _sid(gym_session)
    st = session.load_state(ws, sid)
    base = ws.session_dir(sid)
    files, left = {}, MAX_SOLUTION_CHARS
    for p in sorted((base / "solution").rglob("*")):
        # Editors leave swap files and binaries here; show sources only.
        if p.is_file() and p.suffix.lower() in CANDIDATE_SUFFIXES and left > 0:
            text = ws.read_text(p.relative_to(ws.root).as_posix())
            files[p.relative_to(base).as_posix()] = build.tail(text, left)
            left -= len(text)
    last = st.builds[-1] if st.builds else None
    return {
        "gym_session": sid, "title": st.title, "track": st.track, "difficulty": st.difficulty,
        "status": st.status, "has_real_tests": session.has_real_tests(ws, sid),
        "scaffold_verified": bool(st.scaffold_check and st.scaffold_check["ok"] and
                                  st.scaffold_check["tests_sha"] == session.tests_digest(ws, sid)),
        "phases": [{**p, "minutes_ago": session.minutes_since(p["at"])} for p in st.phases],
        "solution": files, "builds": st.builds[-3:], "builds_total": len(st.builds),
        "changed_since_last_build": None if last is None else
            last.get("solution_sha") != session.solution_digest(ws, sid),
    }


def read_file(path: str) -> str:
    """Read a text file under the workspace root (workspace-relative path)."""
    return _ws().read_text(path)


def list_files(path: str = "sessions") -> list[str]:
    """List files under a workspace directory (build/ and .git/ are skipped)."""
    return _ws().list_files(path)


def git_status() -> str:
    """Read-only `git status --short --branch`."""
    return gitview.status(_ws())


def git_diff(path: str = "sessions", staged: bool = False) -> str:
    """Read-only git diff for a path, plus a list of untracked files."""
    return gitview.diff(_ws(), path, staged)


def build_and_test(gym_session: str = "latest", preset: str = "asan") -> dict:
    """Build the candidate's code and run the tests ("run the tests", "build it").

    preset: asan (default) | tsan | release | debug. Returns failed test names,
    first compiler errors, sanitizer reports and the log tail of the failed step.
    """
    return build.build_and_test(_ws(), _sid(gym_session), preset).digest()


def run_benchmark(gym_session: str = "latest", filter_regex: str = "") -> dict:
    """Build the release preset and run bench/ with Google Benchmark."""
    r = build.run_benchmark(_ws(), _sid(gym_session), filter_regex)
    return {"ok": r.ok, "returncode": r.returncode, "timed_out": r.timed_out,
            "duration_s": r.duration_s, "output": r.output_tail}


def set_session_status(gym_session: str, status: str) -> dict:
    """Update phase: setup|discussion|coding|review|done (timestamps are recorded).

    discussion/coding are refused while tests/ holds only the placeholder.
    """
    ws, sid = _ws(), _sid(gym_session)
    st = session.set_status(ws, sid, status)
    out = {"status": st.status}
    if status == "discussion" and st.track not in session.NO_TESTS_TRACKS:
        c = st.scaffold_check
        if not (c and c["ok"] and c["tests_sha"] == session.tests_digest(ws, sid)):
            out["warning"] = "the current tests were not proven with verify_scaffold"
    return out


def save_transcript(gym_session: str, candidate_answers: list[str],
                    interviewer_questions: list[str] | None = None,
                    append: bool = False) -> dict:
    """Save the candidate's answers VERBATIM (keep uh/um, repetitions, errors) and
    return deterministic text metrics (fillers, hedges, answer length).

    append=true adds to what is already saved: use it to save phase by phase.
    append=false replaces the whole transcript.
    """
    m = report.save_transcript(_ws(), _sid(gym_session), candidate_answers,
                               interviewer_questions, append)
    m.pop("per_answer")  # kept in metrics.json
    return m


def save_report(gym_session: str, approach: str, technical: dict, communication: dict,
                verdict: str, strengths: list[str], weaknesses: list[str],
                weakness_notes: list[str], recommendations: list[str],
                rewrites: list[dict] | None = None) -> dict:
    """Write report.json + report.md and mark the session done.

    technical keys: correctness, complexity_analysis, cpp_knowledge, memory_management,
      concurrency, performance, code_quality, edge_cases (int 1-10 or null if N/A)
    communication keys: clarity, structure, vocabulary, grammar, conciseness,
      tradeoff_explanation (int 1-10)
    verdict: strong_no_hire|no_hire|lean_no_hire|lean_hire|hire|strong_hire
    weaknesses: kebab-case tags reused across sessions, e.g. 'rambling-answers'
    rewrites: [{"weak": "...", "stronger": "...", "why": "..."}]; "weak" is a
      literal quote from the saved transcript
    Fix every returned warning if you can, then call again: the report is replaced.
    """
    r = report.Report(
        approach=approach, technical=technical, communication=communication, verdict=verdict,
        strengths=strengths, weaknesses=weaknesses, weakness_notes=weakness_notes,
        recommendations=recommendations,
        rewrites=[report.Rewrite(**x) for x in (rewrites or [])],
    )
    sid = _sid(gym_session)
    d = report.save_report(_ws(), sid, r)
    return {"saved": f"sessions/{sid}/report.md", "technical_mean": d["technical_mean"],
            "communication_mean": d["communication_mean"], "warnings": d["warnings"]}


def progress_history() -> dict:
    """All sessions with scores and recurring weakness tags (use to pick the next problem)."""
    return report.history(_ws())


READ_ONLY = (gym_ping, begin_interview, get_interviewer_guide, list_sessions, session_snapshot,
             read_file, list_files, git_status, git_diff, progress_history)
# These write session files or run builds, but none deletes anything.
WRITING = (start_session, write_scaffold_file, verify_scaffold, build_and_test, run_benchmark,
           set_session_status, save_transcript, save_report)
ALL_TOOLS = READ_ONLY + WRITING


def logged(fn, *args, **kwargs):
    """Run a tool and record the call (never its arguments) in .gym/calls.jsonl."""
    with calllog.record(_ws().root, fn.__name__, kwargs.get("gym_session")):
        return fn(*args, **kwargs)
