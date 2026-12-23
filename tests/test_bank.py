"""Problem bank, own problems and own tests. `python -m gym prove` builds every reference
and mutant (CI runs it for both compilers); here are the fast checks and one real build."""
import random
import re
import shutil

import pytest

from gym import __main__ as cli
from gym import bank, build, session, tools
from gym.workspace import PolicyError, Workspace

from .conftest import REPO

ALL = bank.list_problems(Workspace(REPO))
CODING = [p.slug for p in ALL if p.track not in session.NO_TESTS_TRACKS]
SECTIONS = ("Problem", "Requirements", "Constraints", "Interface", "Examples",
            "Complexity target", "Edge cases to consider", "Out of scope")
ADD = "#pragma once\ninline int add(int a, int b) { return a + b; }\n"


@pytest.fixture
def bws(ws):
    shutil.copytree(REPO / "problems", ws.root / "problems")
    return ws


# ---- content of the bank -----------------------------------------------------------
def test_every_track_and_difficulty_is_covered():
    assert {p.track for p in ALL} == set(session.TRACKS)
    assert {p.difficulty for p in ALL} == set(session.DIFFICULTIES)


@pytest.mark.parametrize("p", ALL, ids=lambda p: p.slug)
def test_problem_is_complete(p):
    d = REPO / "problems" / p.slug
    md = (d / "problem.md").read_text()
    assert re.findall(r"^## (.+)$", md, re.M) == list(SECTIONS)
    assert md.startswith(f"# {p.title}\n") and len(p.followups) >= 3
    if p.slug not in CODING:
        assert not (d / "tests").exists()
        return
    assert "solution.hpp" in (d / "tests" / "test_solution.cpp").read_text()
    assert bank.starter(md).startswith("#pragma once\n// Your solution")
    passing = [v for v in bank.variants(Workspace(REPO), p.slug) if v[3]]
    assert len(bank.variants(Workspace(REPO), p.slug)) >= len(passing) + 3, "needs 3 mutants"
    if p.track == "concurrency":
        assert "tsan" in p.presets


# ---- sessions from the bank --------------------------------------------------------
def test_start_from_bank_is_ready_at_once(bws):
    r = tools.start_from_bank("spinlock")
    snap = tools.session_snapshot(r["gym_session"])
    assert snap["scaffold_verified"] and snap["has_real_tests"]
    assert "class SpinLock" in snap["files"]["solution/solution.hpp"]
    assert "warning" not in tools.set_session_status("latest", "discussion")
    assert r["followups"] and "Spinlock" in r["problem_md"]
    assert next(p for p in tools.list_problems() if p["slug"] == "spinlock")["done_before"]


def test_changed_tests_are_not_called_proven(bws):
    sid = tools.start_from_bank("spinlock")["gym_session"]
    ws = bws.interviewer_write(sid, "tests/more.cpp", "TEST(A, B) {}\n")
    assert ws.exists() and not tools.session_snapshot(sid)["scaffold_verified"]


def test_pick_prefers_new_problems(bws):
    names = {p.slug for p in bank.list_problems(bws, "cpp")}
    for _ in names:
        bank.start(bws, track="cpp", rng=random.Random(1))
    assert bank.used_slugs(bws) == names
    assert bank.pick(bws, "cpp").slug in names  # all used: repeats instead of failing


@pytest.mark.parametrize("args", [("nope",), ("../template",), ("", "nope"), ("", "", "nope"),
                                  ("", "systems", "easy")])
def test_bad_choice_is_refused(bws, args):
    with pytest.raises((ValueError, FileNotFoundError)):
        bank.start(bws, *args)
    assert session.list_sessions(bws) == []


def test_design_problem_needs_no_tests(bws):
    sid = tools.start_from_bank("design-feed-handler")["gym_session"]
    assert "warning" not in tools.set_session_status(sid, "discussion")


def test_reference_is_never_served(bws):
    with pytest.raises(PolicyError):
        tools.read_file("problems/spinlock/reference.b64")
    ref = bank.unpack(bws, "spinlock")["reference"]
    assert ref not in repr(tools.start_from_bank("spinlock"))


# ---- own problems and own tests ----------------------------------------------------
def test_prepare_test_adds_only_missing_includes():
    t = bank.prepare_test("\ufeffTEST(A, B) {}\r\n")
    assert t == '#include <gtest/gtest.h>\n#include "solution.hpp"\n\nTEST(A, B) {}\n'
    assert bank.prepare_test(t) == t
    for bad in ("", "int main() {}", "// TEST(A, B)"):
        with pytest.raises(ValueError):
            bank.prepare_test(bad)


def test_own_test_names_and_no_overwrite(ws, session_id):
    assert bank.add_my_test(ws, session_id, "edge.cc", "TEST(A, B) {}") == "my_tests/edge.cpp"
    with pytest.raises(FileExistsError):
        bank.add_my_test(ws, session_id, "edge.cpp", "TEST(A, C) {}")
    for bad in ("../x.cpp", "a/b.cpp", "x.sh", ".x.cpp", "", "a b.cpp", "x.cpp\n"):
        with pytest.raises(PolicyError):
            bank.add_my_test(ws, session_id, bad, "TEST(A, B) {}")
    with pytest.raises(PolicyError):
        ws.interviewer_write(session_id, "my_tests/x.cpp", "x")


def test_own_problem(ws):
    md = "# S\n\n## Interface\n```cpp\nint add(int a, int b);\n```\n"
    st = bank.start_custom(ws, "Моя задача / Sum!", md, {"a.cpp": "TEST(A, B) {}", "b.cpp": "TEST(C, D) {}"})
    d = ws.session_dir(st.id)
    assert st.id.endswith("-sum") and st.title == "Моя задача / Sum!"
    assert sorted(p.name for p in (d / "tests").iterdir()) == ["b.cpp", "test_solution.cpp"]
    assert "int add(int a, int b);" in (d / "solution/solution.hpp").read_text()
    session.set_status(ws, st.id, "discussion")


@pytest.mark.parametrize("title,md,tests", [
    ("", "x", {"a.cpp": "TEST(A, B) {}"}), ("T", " ", {"a.cpp": "TEST(A, B) {}"}), ("T", "x", {}),
    ("T", "x", {"a.cpp": "int x;"}), ("T", "x", {"a.cpp": "TEST(A, B) {}", "a.cc": "TEST(A, C) {}"})])
def test_bad_own_problem_leaves_nothing_behind(ws, title, md, tests):
    with pytest.raises(ValueError):
        bank.start_custom(ws, title, md, tests)
    assert session.list_sessions(ws) == []


def test_cli(bws, tmp_path, capsys):
    assert cli.main(["new", "price-parser"]) == 0
    (tmp_path / "t.cpp").write_text("TEST(A, B) {}")
    assert cli.main(["add-test", str(tmp_path / "t.cpp")]) == 0
    assert cli.main(["brief", "start"]) == 0
    assert "Fixed-Point Price Parser" in capsys.readouterr().out
    assert cli.main(["problems", "--track", "cpp"]) == 0
    assert "spinlock" not in capsys.readouterr().out
    assert cli.main(["new", "nope"]) == 2 and cli.main(["new", "--title", "x"]) == 2
    assert "error:" in capsys.readouterr().err


@pytest.mark.cpp
@pytest.mark.skipif(bool(build.require_tools()), reason="cmake/ninja not installed")
def test_own_tests_are_reported_apart(ws):
    st = bank.start_custom(ws, "Sum", "# S", {"a.cpp": "TEST(Add, One) { EXPECT_EQ(add(1, 1), 2); }"})
    sol = ws.session_dir(st.id) / "solution/solution.hpp"
    sol.write_text(ADD)
    bank.add_my_test(ws, st.id, "mine.cpp", "TEST(Add, Wrong) { EXPECT_EQ(add(1, 1), 3); }\n"
                                            "TEST(Add, Right) { EXPECT_EQ(add(1, 2), 3); }")
    d = build.build_and_test(ws, st.id, "asan").digest()
    assert d["ok"] and (d["tests_passed"], d["tests_total"]) == (1, 1)
    assert (d["my_tests"]["passed"], d["my_tests"]["total"], d["my_tests"]["ok"]) == (1, 2, False)
    # A broken own test must not hide the official result.
    ws.candidate_write(st.id, "my_tests/mine.cpp", bank.prepare_test("TEST(Add, Broken) { nonsense; }"))
    d = build.build_and_test(ws, st.id, "asan").digest()
    assert d["ok"] and d["tests_total"] == 1
    assert d["my_tests"]["total"] is None and "nonsense" in d["my_tests"]["first_errors"][0]
    # Nor may a broken official build stop them from running.
    ws.interviewer_write(st.id, "tests/test_solution.cpp", "TEST(X, Y) { oops; }", overwrite=True)
    ws.candidate_write(st.id, "my_tests/mine.cpp", bank.prepare_test("TEST(Add, R) { EXPECT_EQ(add(1, 2), 3); }"))
    d = build.build_and_test(ws, st.id, "asan").digest()
    assert not d["ok"] and d["my_tests"]["ok"]
