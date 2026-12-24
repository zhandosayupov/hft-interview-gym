import json
import multiprocessing
from datetime import datetime, timezone

import pytest

from gym import session
from gym.workspace import PolicyError, Workspace

from .conftest import PROBLEM, REAL_TESTS

T = datetime(2026, 11, 18, 9, 30, tzinfo=timezone.utc)


def test_create_session_layout(ws):
    st = session.create_session(ws, "spsc-queue", "SPSC", "concurrency", "hard", PROBLEM, now=T)
    assert st.id == "20261118-0930-spsc-queue"
    d = ws.root / "sessions" / st.id
    for f in ("problem.md", "CMakeLists.txt", "CMakePresets.json", "solution/solution.hpp",
              "tests/test_solution.cpp", "session.json"):
        assert (d / f).is_file(), f
    assert (d / "problem.md").read_text().startswith("# Sum")
    assert session.load_state(ws, st.id).status == "setup"


def test_duplicate_session_rejected(ws):
    session.create_session(ws, "x", "X", "dsa", "easy", PROBLEM, now=T)
    with pytest.raises(FileExistsError):
        session.create_session(ws, "x", "X", "dsa", "easy", PROBLEM, now=T)


@pytest.mark.parametrize("slug", ["", "Bad", "a b", "../x", "-x", "a" * 49])
def test_bad_slug(ws, slug):
    with pytest.raises(PolicyError):
        session.create_session(ws, slug, "X", "dsa", "easy", PROBLEM)


def test_bad_track_difficulty_problem(ws):
    with pytest.raises(ValueError):
        session.create_session(ws, "x", "X", "web", "easy", PROBLEM)
    with pytest.raises(ValueError):
        session.create_session(ws, "x", "X", "dsa", "insane", PROBLEM)
    with pytest.raises(ValueError):
        session.create_session(ws, "x", "X", "dsa", "easy", "   ")


def test_status_and_listing(ws):
    a = session.create_session(ws, "a", "A", "dsa", "easy", PROBLEM, now=T)
    b = session.create_session(ws, "b", "B", "cpp", "medium", PROBLEM,
                               now=T.replace(hour=10))
    ws.interviewer_write(a.id, "tests/test_solution.cpp", REAL_TESTS, overwrite=True)
    session.set_status(ws, a.id, "coding")
    assert [s.id for s in session.list_sessions(ws)] == [a.id, b.id]
    assert session.latest_session(ws).id == b.id
    assert session.load_state(ws, a.id).status == "coding"
    with pytest.raises(ValueError):
        session.set_status(ws, a.id, "bogus")


def test_no_sessions(ws):
    assert session.list_sessions(ws) == []
    assert session.latest_session(ws) is None


@pytest.mark.parametrize("status", ["discussion", "coding"])
def test_interview_cannot_start_on_placeholder_tests(ws, session_id, status):
    with pytest.raises(ValueError, match="placeholder"):
        session.set_status(ws, session_id, status)
    ws.interviewer_write(session_id, "tests/test_solution.cpp", "// TEST(A, B) {}", overwrite=True)
    with pytest.raises(ValueError, match="placeholder"):
        session.set_status(ws, session_id, status)
    ws.interviewer_write(session_id, "tests/test_solution.cpp", REAL_TESTS, overwrite=True)
    assert session.set_status(ws, session_id, status).status == status


def test_system_design_needs_no_tests(ws):
    st = session.create_session(ws, "feed", "Feed", "system-design", "hard", PROBLEM)
    assert session.set_status(ws, st.id, "discussion").status == "discussion"


def test_phases_are_timestamped_once(ws, session_id):
    session.set_status(ws, session_id, "review")
    session.set_status(ws, session_id, "review")
    assert [p["status"] for p in session.load_state(ws, session_id).phases] == ["setup", "review"]


def test_old_and_newer_state_files_load(ws, session_id):
    path = ws.session_dir(session_id) / "session.json"
    data = json.loads(path.read_text())
    del data["phases"], data["scaffold_check"]      # written by v0.2
    data["from_the_future"] = 1
    path.write_text(json.dumps(data))
    st = session.load_state(ws, session_id)
    assert st.phases == [] and st.scaffold_check is None


def test_damaged_session_does_not_hide_the_others(ws, session_id):
    bad = ws.sessions_dir / "20260101-0000-bad"
    bad.mkdir()
    for content in ("{", "[]", '{"id": "x"}'):
        (bad / "session.json").write_text(content)
        assert [s.id for s in session.list_sessions(ws)] == [session_id]
        assert list(session.broken_sessions(ws)) == [bad.name]


def test_template_build_dir_is_not_copied(ws):
    cache = ws.root / "template" / "session" / "build" / "asan"
    cache.mkdir(parents=True)
    (cache / "CMakeCache.txt").write_text("CMAKE_HOME_DIRECTORY=/elsewhere")
    st = session.create_session(ws, "clean", "C", "dsa", "easy", PROBLEM)
    assert not (ws.session_dir(st.id) / "build").exists()


def _add_builds(root, sid, n):
    w = Workspace(root)
    for i in range(n):
        session.update_state(w, sid, lambda s: s.builds.append({"i": i}))


def test_concurrent_writers_lose_no_update(ws, session_id):
    procs = [multiprocessing.get_context("spawn").Process(
        target=_add_builds, args=(ws.root, session_id, 25)) for _ in range(4)]
    for p in procs:
        p.start()
    for p in procs:
        p.join(30)
    assert len(session.load_state(ws, session_id).builds) == 100


def test_resolve_latest(ws, session_id):
    assert session.resolve_id(ws, "latest") == session.resolve_id(ws, "") == session_id
    with pytest.raises(FileNotFoundError):
        session.resolve_id(ws, "nope")


def test_resolve_latest_without_sessions(ws):
    with pytest.raises(FileNotFoundError, match="start_session"):
        session.resolve_id(ws, "latest")


def test_latest_is_by_time_within_one_minute(ws):
    """Seen in a rehearsal: switching to 'spinlock' right after 'spsc-queue' kept the old one."""
    def start(slug, second):
        now = datetime(2026, 12, 24, 0, 14, second, tzinfo=timezone.utc)
        return session.create_session(ws, slug, slug, "concurrency", "easy", PROBLEM, now=now).id
    start("spsc-queue", 1)
    newer = start("spinlock", 5)
    assert session.resolve_id(ws, "latest") == newer
