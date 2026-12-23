import subprocess

import pytest

from gym import calllog, session, tools
from gym.workspace import PolicyError

from .conftest import PROBLEM, REAL_TESTS


def git(root, *args):
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


def test_ping_and_guide(ws):
    p = tools.gym_ping()
    assert p["ok"] and p["root"] == str(ws.root)
    assert "Never write" in tools.get_interviewer_guide()


def test_start_session_and_scaffold(ws):
    r = tools.start_session("two-sum", "Two Sum", "dsa", "easy", PROBLEM)
    sid = r["session_id"]
    assert tools.list_sessions()[0]["id"] == sid
    tools.write_scaffold_file(sid, "tests/test_solution.cpp", REAL_TESTS, overwrite=True)
    with pytest.raises(PolicyError):
        tools.write_scaffold_file(sid, "solution/solution.hpp", "// cheat", overwrite=True)
    assert tools.read_file(f"sessions/{sid}/tests/test_solution.cpp") == REAL_TESTS
    assert f"sessions/{sid}/problem.md" in tools.list_files()
    assert tools.set_session_status(sid, "coding") == {"status": "coding"}


def test_begin_interview_bundles_guide_and_progress(ws, session_id):
    d = tools.begin_interview()
    assert "Never write" in d["guide"] and d["progress"]["unfinished"] == [session_id]


# Fields, verdicts and C++ names that the guide also puts in backticks.
NOT_TOOLS = {"gym_session", "problem_md", "least_practised_tracks", "scaffold_verified",
             "changed_since_last_build", "problem_bank", "done_before", "edge_cases", "my_tests",
             "lean_no_hire", "memory_order", "small_vector", "static_vector"}


def test_guide_mentions_only_existing_tools(ws):
    import re
    names = {f.__name__ for f in tools.ALL_TOOLS}
    called = set(re.findall(r"`([a-z]+(?:_[a-z]+)+)(?:\(|`)", tools.get_interviewer_guide()))
    assert called - names - NOT_TOOLS == set()
    assert {"begin_interview", "verify_scaffold", "session_snapshot"} <= called


def test_snapshot(ws, session_id):
    sol = ws.session_dir(session_id) / "solution"
    (sol / "solution.hpp").write_text("int add(int a, int b);")
    (sol / ".solution.hpp.swp").write_bytes(b"\x00\xff")
    s = tools.session_snapshot()
    assert s["gym_session"] == session_id and s["status"] == "setup"
    assert s["files"] == {"solution/solution.hpp": "int add(int a, int b);"}
    assert s["changed_since_last_build"] is None and not s["has_real_tests"]
    session.update_state(ws, session_id, lambda st: st.builds.append(
        {"solution_sha": session.solution_digest(ws, session_id)}))
    (sol / ".other.swp").write_bytes(b"x")
    assert tools.session_snapshot()["changed_since_last_build"] is False
    (sol / "solution.hpp").write_text("int add(int a, int b) { return a + b; }")
    assert tools.session_snapshot()["changed_since_last_build"] is True


def test_discussion_warns_until_tests_are_proven(ws, session_id):
    tools.write_scaffold_file(session_id, "tests/test_solution.cpp", REAL_TESTS, overwrite=True)
    assert "warning" in tools.set_session_status("latest", "discussion")
    check = {"ok": True, "tests_sha": session.tests_digest(ws, session_id)}
    session.update_state(ws, session_id, lambda s: setattr(s, "scaffold_check", check))
    assert "warning" not in tools.set_session_status("latest", "discussion")
    tools.write_scaffold_file(session_id, "tests/more.cpp", "// changed later")
    assert "warning" in tools.set_session_status("latest", "discussion")


def test_call_log_has_no_arguments(ws, session_id):
    with pytest.raises(PolicyError):
        tools.logged(tools.write_scaffold_file, gym_session=session_id,
                     path="solution/x.hpp", content="TOPSECRET")
    tools.logged(tools.gym_ping)
    entries = calllog.tail(ws.root)
    assert [(e["tool"], e["error"]) for e in entries] == [
        ("write_scaffold_file", "PolicyError"), ("gym_ping", None)]
    assert "TOPSECRET" not in (ws.root / calllog.LOG).read_text()


def test_call_log_rotates(ws, monkeypatch):
    monkeypatch.setattr(calllog, "MAX_BYTES", 10)
    for _ in range(3):
        tools.logged(tools.gym_ping)
    assert len(calllog.tail(ws.root)) == 1


def test_no_tool_can_write_solution_or_delete():
    names = {f.__name__ for f in tools.ALL_TOOLS}
    assert not any(w in n for n in names for w in ("delete", "remove", "commit", "push", "edit_solution"))


def test_git_views(ws):
    git(ws.root, "init", "-q")
    git(ws.root, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "init")
    assert tools.git_diff() == "(no changes)"
    sid = tools.start_session("g", "G", "dsa", "easy", PROBLEM)["session_id"]
    git(ws.root, "add", "-A")
    git(ws.root, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "-m", "s")
    (ws.session_dir(sid) / "solution" / "solution.hpp").write_text("#pragma once\nint f();\n")
    (ws.session_dir(sid) / "solution" / "new.cpp").write_text("int f(){return 1;}\n")
    d = tools.git_diff(f"sessions/{sid}")
    assert "+int f();" in d and "untracked" in d and "new.cpp" in d
    assert "##" in tools.git_status()
    with pytest.raises(PolicyError):
        tools.git_diff("../")


def test_gitview_refuses_mutating_subcommands(ws):
    from gym import gitview
    for sub in ("commit", "push", "reset", "checkout", "clean"):
        with pytest.raises(PermissionError):
            gitview._git(ws, sub)
