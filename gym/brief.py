"""Texts to paste into any Claude chat, so that a voice interview needs no tools.

Claude's chat keeps its context when you switch between text and voice. So the
candidate pastes the brief as text, turns voice on, and pastes code updates when
wanted. At the end the chat prints one JSON block, which import_review() checks and
saves exactly like the MCP tools do.
"""
from __future__ import annotations

import json
import re

from . import bank, build, report, session
from .workspace import CANDIDATE_SUFFIXES, MY_TESTS_DIR, Workspace

KINDS = ("start", "update", "review")
MAX_CODE_CHARS = 30_000

_RULES = """You are a senior engineer at a high-frequency trading firm. Run a realistic technical
interview with me, by voice, in English. I will switch this chat to voice mode after this message.
You need no tools: everything you need is here, and I will paste my code when it is ready.

Rules
- Speak in at most three short sentences and ask one question at a time. Never read code or lists aloud.
- You are an interviewer, not a tutor. Give no hints unless I say the word "hint".
- Never write or dictate my solution, not even as pseudo-code. Describe a defect, I fix it.
- Let me think. Do not finish my sentences. If an answer is vague, ask me to be specific. If it
  is long and unstructured, say: "Give me the one-sentence version first."
- English only. If I switch language, ask me to continue in English.

Plan
1. Introduction, 5 minutes: two questions about my background and one hard project.
2. Clarification, 10 minutes: I ask questions, then state my approach and its complexity before
   coding. Challenge it.
3. Coding, {minutes} minutes in total for the problem: stay mostly quiet. When I paste a code update,
   ask one probing question about it.
4. Follow-ups, 5 to 10 minutes: go deep on correctness, hardware effects and trade-offs.
5. When I say "let's finish", stop asking and tell me to paste the review request.
Do not score me before the review request.

Reply to this message with one short sentence only: "Ready. Switch to voice when you are."
"""

_REVIEW = """The interview is over. Evaluate me strictly at the bar of a top HFT firm. Do not inflate.
5-6 is borderline, 7-8 is hire, 9-10 is exceptional. Use null for a technical dimension that did not come up.

Answer with exactly one ```json code block and nothing else, in this form:
```json
{{
  "session": "{sid}",
  "candidate_answers": ["every spoken answer of mine in this chat, word for word as transcribed, including um, uh, repetitions and mistakes"],
  "technical": {{{tech}}},
  "communication": {{{comm}}},
  "strengths": ["..."],
  "weaknesses": ["short tags, chosen from: {tags}"],
  "weakness_notes": ["the same weaknesses in one sentence each, with evidence"],
  "rewrites": [{{"weak": "literal quote of a weak answer of mine", "stronger": "how a strong candidate says it", "why": "..."}}],
  "recommendations": ["..."],
  "approach": "my approach in two sentences",
  "verdict": "{verdicts}"
}}
```
Each score is an integer from 1 to 10. Give at least 3 rewrites. If the technical mean is below 6, the
verdict is at most lean_no_hire. Last recorded build: {build}.
"""

TAGS = ("no-clarifying-questions no-complexity-upfront missed-edge-cases memory-order-unclear "
        "ub-in-code hot-path-allocation weak-testing rambling-answers filler-words hedging "
        "article-errors tense-errors vague-tradeoffs conclusion-not-first")


def _sources(ws: Workspace, sid: str, sub: str) -> dict[str, str]:
    base = ws.session_dir(sid)
    return {p.relative_to(base).as_posix(): p.read_text(encoding="utf-8", errors="replace")
            for p in sorted((base / sub).rglob("*"))
            if p.is_file() and p.suffix.lower() in CANDIDATE_SUFFIXES and not p.name.startswith(".")}


def build_line(ws: Workspace, st: session.SessionState) -> str:
    if not st.builds:
        return "none yet"
    b = st.builds[-1]
    line = f"{b['preset']}: " + ("passed" if b["ok"] else f"failed at {b['failed_step']}")
    if b.get("tests_total"):
        line += f", {b['tests_passed']}/{b['tests_total']} tests"
    if b.get("failed_tests"):
        line += ", failing: " + ", ".join(b["failed_tests"][:8])
    if my := b.get("my_tests"):
        line += f"; my own tests: {my['passed']}/{my['total']}" if my.get("total") else \
            "; my own tests: did not build"
    if b.get("solution_sha") != session.solution_digest(ws, st.id):
        line += " (code changed since)"
    return line


def text(ws: Workspace, sid: str, kind: str) -> str:
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {KINDS}")
    st = session.load_state(ws, sid)
    if kind == "start":
        p = None
        if st.problem:
            try:
                p = bank.load(ws, st.problem)
            except FileNotFoundError:
                pass  # the session outlives a problem removed from the bank
        problem = ws.session_dir(sid) / "problem.md"
        md = problem.read_text(encoding="utf-8") if problem.is_file() else "(no statement)"
        out = _RULES.format(minutes=p.minutes if p else 45)
        if p and p.followups:
            out += "\nFollow-up ideas, for you only:\n" + "".join(f"- {q}\n" for q in p.followups)
        return out + f"\nThe problem ({st.track}, {st.difficulty}). I can see it on my screen.\n\n{md}"
    if kind == "update":
        code = "\n\n".join(f"// ===== {n} =====\n{t}" for n, t in _sources(ws, sid, "solution").items())
        return ("Code update. Do not read it aloud. Ask me one probing question about it.\n"
                f"Last build: {build_line(ws, st)}\n\n```cpp\n{build.tail(code, MAX_CODE_CHARS)}\n```\n")
    return _REVIEW.format(
        sid=sid, tags=TAGS.replace(" ", ", "), verdicts=" | ".join(report.VERDICTS),
        tech=", ".join(f'"{d}": 0' for d in report.TECH_DIMENSIONS),
        comm=", ".join(f'"{d}": 0' for d in report.COMM_DIMENSIONS), build=build_line(ws, st))


def _extract_json(reply: str) -> dict:
    """The JSON object in a pasted chat reply, with or without a code fence."""
    fenced = re.findall(r"```(?:json)?\s*\n(.*?)```", reply, re.DOTALL)
    start = reply.find("{")
    for candidate in [*reversed(fenced), reply[start:reply.rfind("}") + 1] if start >= 0 else ""]:
        try:
            data = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict):
            return data
    raise ValueError("no complete JSON object found: copy the whole code block from the chat")


def import_review(ws: Workspace, sid: str, reply: str) -> dict:
    """Save the transcript and the report from the chat's JSON reply."""
    data = _extract_json(reply)
    if (other := data.pop("session", sid)) != sid:
        raise ValueError(f"this review belongs to session {other}, not {sid}")
    answers = data.pop("candidate_answers", None)
    if not isinstance(answers, list) or not all(isinstance(a, str) for a in answers):
        raise ValueError("candidate_answers must be a list of strings")
    r = report.from_dict(data)  # validate everything before the first write
    report.save_transcript(ws, sid, answers)
    return report.save_report(ws, sid, r)
