"""Texts for a voice interview without tools, and the import of the chat's review."""
import json

import pytest

from gym import brief, report, session


def review(sid, **changes):
    d = {"session": sid, "candidate_answers": ["um, I would, uh, add them"],
         "technical": {k: 6 for k in report.TECH_DIMENSIONS} | {"concurrency": None},
         "communication": {k: 5 for k in report.COMM_DIMENSIONS}, "strengths": ["fast"],
         "weaknesses": ["Filler words"], "weakness_notes": ["uh"], "recommendations": ["practise"],
         "rewrites": [{"weak": "I would, uh, add them", "stronger": "Add them. O(1)."}],
         "approach": "add", "verdict": "lean_hire"}
    return d | changes


def test_start_has_rules_and_problem_but_no_solution(ws, session_id):
    ws.candidate_write(session_id, "solution/solution.hpp", "// my secret draft")
    t = brief.text(ws, session_id, "start")
    assert "Never write or dictate my solution" in t and "Return a + b." in t
    assert "secret draft" not in t


def test_update_has_code_and_last_build(ws, session_id):
    ws.candidate_write(session_id, "solution/solution.hpp", "// v1")
    assert "none yet" in brief.text(ws, session_id, "update")
    session.update_state(ws, session_id, lambda s: s.builds.append(
        {"preset": "asan", "ok": False, "failed_step": "test", "tests_passed": 1, "tests_total": 2,
         "failed_tests": ["Add.X"], "solution_sha": "old",
         "my_tests": {"passed": 1, "total": 1}}))
    t = brief.text(ws, session_id, "update")
    assert "// v1" in t and "failed at test, 1/2 tests, failing: Add.X" in t
    assert "my own tests: 1/1" in t and "code changed since" in t


def test_review_request_shows_exactly_what_import_accepts(ws, session_id):
    t = brief.text(ws, session_id, "review")
    shape = json.loads(t.split("```json\n")[-1].split("\n```")[0])
    assert set(shape) == set(review(session_id))


@pytest.mark.parametrize("wrap", ["{}", "```json\n{}\n```", "Sure! Here it is:\n```\n{}\n```\nGood luck.",
                                  "Review: {} Bye"])
def test_import_accepts_what_people_copy(ws, session_id, wrap):
    d = brief.import_review(ws, session_id, wrap.replace("{}", json.dumps(review(session_id))))
    assert d["verdict"] == "lean_hire" and d["weaknesses"] == ["filler-words"]
    sdir = ws.session_dir(session_id)
    assert "Add them. O(1)." in (sdir / "report.md").read_text()
    assert json.loads((sdir / "metrics.json").read_text())
    assert session.load_state(ws, session_id).status == "done"


@pytest.mark.parametrize("changes", [
    {"session": "other"}, {"candidate_answers": "text"}, {"candidate_answers": []}, {"verdict": "yes"},
    {"technical": []}, {"technical": {}}, {"strengths": "x"}, {"rewrites": ["x"]}, {"approach": None},
    {"extra": 1}, {"technical": {k: 4 for k in report.TECH_DIMENSIONS}}])
def test_bad_review_writes_nothing(ws, session_id, changes):
    with pytest.raises(ValueError):
        brief.import_review(ws, session_id, json.dumps(review(session_id, **changes)))
    sdir = ws.session_dir(session_id)
    assert not (sdir / "report.md").exists() and not (sdir / "transcript.json").exists()


@pytest.mark.parametrize("text", ["", "no json", '{"session": "x"', "[1]"])
def test_no_json(ws, session_id, text):
    with pytest.raises(ValueError, match="no complete JSON"):
        brief.import_review(ws, session_id, text)
