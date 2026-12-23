"""Problem bank: problems/<slug>/ holds ready interviews with proven tests.

    meta.json        title, track, difficulty, minutes, presets, followups
    problem.md       the statement; its "## Interface" code block is the starter file
    tests/*.cpp      GoogleTest suite
    reference.b64    optional: packed reference solution and broken variants (mutants)

reference.b64 is encoded only so that nobody reads a solution by accident. It lets
CI prove that every suite accepts a correct solution and rejects each known bug.
No tool returns it.
"""
from __future__ import annotations

import base64
import json
import random
import re
import shutil
import tempfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path

from . import build, session
from .workspace import MAX_WRITE_BYTES, MY_TESTS_DIR, Workspace, check_test_name

REFERENCE_FILE = "reference.b64"
_SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
_INTERFACE = re.compile(r"^## Interface\b.*?^```cpp\n(.*?)^```", re.MULTILINE | re.DOTALL)
STARTER_NOTE = "// Your solution. The tests include this file; keep the signatures below.\n"


@dataclass
class Problem:
    slug: str
    title: str
    track: str
    difficulty: str
    minutes: int = 45
    presets: list[str] = field(default_factory=lambda: ["asan"])
    followups: list[str] = field(default_factory=list)


def _dir(ws: Workspace) -> Path:
    return ws.root / "problems"


def load(ws: Workspace, slug: str) -> Problem:
    if not _SLUG.fullmatch(slug):
        raise ValueError(f"bad problem name: {slug!r}")
    path = _dir(ws) / slug / "meta.json"
    if not path.is_file():
        raise FileNotFoundError(f"no such problem: {slug} (see list_problems)")
    p = Problem(slug=slug, **json.loads(path.read_text(encoding="utf-8")))
    if p.track not in session.TRACKS or p.difficulty not in session.DIFFICULTIES:
        raise ValueError(f"{slug}: unknown track or difficulty in meta.json")
    if not p.presets or set(p.presets) - set(build.PRESETS):
        raise ValueError(f"{slug}: presets must be a non-empty subset of {build.PRESETS}")
    return p


def list_problems(ws: Workspace, track: str = "", difficulty: str = "") -> list[Problem]:
    if track and track not in session.TRACKS:
        raise ValueError(f"track must be one of {session.TRACKS}")
    if difficulty and difficulty not in session.DIFFICULTIES:
        raise ValueError(f"difficulty must be one of {session.DIFFICULTIES}")
    slugs = sorted(p.parent.name for p in _dir(ws).glob("*/meta.json"))
    found = [load(ws, s) for s in slugs]
    return [p for p in found if track in ("", p.track) and difficulty in ("", p.difficulty)]


def used_slugs(ws: Workspace) -> set[str]:
    return {s.problem for s in session.list_sessions(ws) if s.problem}


def starter(problem_md: str) -> str:
    """The Interface block as a starting solution.hpp, or '' if there is none."""
    m = _INTERFACE.search(problem_md)
    if not m:
        return ""
    head, sep, rest = m.group(1).partition("#pragma once\n")
    return f"#pragma once\n{STARTER_NOTE}{rest}" if sep and not head.strip().startswith("#") else \
        f"#pragma once\n{STARTER_NOTE}{m.group(1)}"


def pick(ws: Workspace, track: str = "", difficulty: str = "",
         rng: random.Random | None = None) -> Problem:
    """A random problem, preferring ones without a session."""
    found = list_problems(ws, track, difficulty)
    if not found:
        raise ValueError(f"no {difficulty} {track} problem in the bank".replace("  ", " "))
    used = used_slugs(ws)
    return (rng or random.Random()).choice([p for p in found if p.slug not in used] or found)


def start(ws: Workspace, slug: str = "", track: str = "", difficulty: str = "",
          rng: random.Random | None = None) -> tuple[session.SessionState, Problem]:
    """Create a session from the bank. Its tests are already proven."""
    p = load(ws, slug) if slug else pick(ws, track, difficulty, rng)
    src = _dir(ws) / p.slug
    md = (src / "problem.md").read_text(encoding="utf-8")
    state = session.create_session(ws, p.slug, p.title, p.track, p.difficulty, md)
    _install(ws, state.id, src / "tests", md)

    def change(s: session.SessionState) -> None:
        s.problem = p.slug
        if (src / REFERENCE_FILE).is_file():
            s.scaffold_check = {"ok": True, "preset": "+".join(p.presets), "source": "bank",
                                "tests_sha": session.tests_digest(ws, state.id)}
    return session.update_state(ws, state.id, change), p


def _install(ws: Workspace, sid: str, tests: Path | None, problem_md: str) -> None:
    sdir = ws.session_dir(sid)
    if tests is not None and tests.is_dir():
        for t in sorted(tests.glob("*.cpp")):
            shutil.copyfile(t, sdir / "tests" / t.name)
    if code := starter(problem_md):
        (sdir / "solution" / "solution.hpp").write_text(code, encoding="utf-8")


def start_custom(ws: Workspace, title: str, problem_md: str, tests: dict[str, str],
                 track: str = "dsa", difficulty: str = "medium") -> session.SessionState:
    """Create a session from the candidate's own statement and tests."""
    if not title.strip():
        raise ValueError("title must not be empty")
    if not problem_md.strip():
        raise ValueError("the problem statement must not be empty")
    if not tests and track not in session.NO_TESTS_TRACKS:
        raise ValueError("add at least one test file")
    ready = {check_test_name(n): prepare_test(t) for n, t in tests.items()}  # before any write
    if len(ready) != len(tests):
        raise ValueError("two test files have the same name")
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40].strip("-") or "custom"
    state = session.create_session(ws, slug, title.strip(), track, difficulty, problem_md)
    sdir = ws.session_dir(state.id)
    for i, (name, text) in enumerate(ready.items()):
        # The first file replaces the template's placeholder.
        (sdir / "tests" / ("test_solution.cpp" if i == 0 else name)).write_text(text, encoding="utf-8")
    _install(ws, state.id, None, problem_md)
    return state


def add_my_test(ws: Workspace, sid: str, name: str, text: str) -> str:
    """Add the candidate's own test file as my_tests/<name>; never overwrites."""
    rel = f"{MY_TESTS_DIR}/{check_test_name(name)}"
    text = prepare_test(text)
    if ws.check_candidate_write(sid, rel).exists():
        raise FileExistsError(f"{rel} already exists; choose another name")
    ws.candidate_write(sid, rel, text)
    return rel


_TEST = re.compile(r"^\s*(?:TYPED_)?TEST(?:_[FP])?\s*\(", re.MULTILINE)


def prepare_test(text: str) -> str:
    """Check a user's test file and add the two includes when they are missing."""
    text = text.lstrip("\ufeff").replace("\r\n", "\n")
    if len(text.encode()) > MAX_WRITE_BYTES:
        raise ValueError(f"test file too large (> {MAX_WRITE_BYTES} bytes)")
    if not _TEST.search(text):
        raise ValueError('no test found: write GoogleTest cases, e.g. '
                         'TEST(Mine, Empty) { EXPECT_EQ(f(0), 0); }')
    head = "".join(f"#include {h}\n" for h in ("<gtest/gtest.h>", '"solution.hpp"')
                   if not re.search(rf"^\s*#\s*include\s*{re.escape(h)}", text, re.MULTILINE))
    return head + ("\n" if head else "") + text.rstrip("\n") + "\n"


# ---- maintenance: pack and prove -----------------------------------------------------
def pack(ws: Workspace, slug: str, reference: str, mutants: list[list[str]]) -> Path:
    """Store a reference and its mutants [name, preset, old, new]; `old` must occur once."""
    for name, preset, old, _ in mutants:
        if reference.count(old) != 1 or preset not in build.PRESETS:
            raise ValueError(f"{slug}: mutant {name!r} does not apply exactly once")
    raw = json.dumps({"reference": reference, "mutants": mutants}).encode()
    path = _dir(ws) / slug / REFERENCE_FILE
    b64 = base64.b64encode(zlib.compress(raw, 9)).decode()
    path.write_text("\n".join(b64[i:i + 100] for i in range(0, len(b64), 100)) + "\n")
    return path


def unpack(ws: Workspace, slug: str) -> dict:
    return json.loads(zlib.decompress(base64.b64decode((_dir(ws) / slug / REFERENCE_FILE).read_text())))


def variants(ws: Workspace, slug: str) -> list[tuple[str, str, str, bool]]:
    """(name, preset, code, must_pass) for the reference and every mutant."""
    p, d = load(ws, slug), unpack(ws, slug)
    out = [("reference", preset, d["reference"], True) for preset in p.presets]
    return out + [(f"mutant: {name}", preset, d["reference"].replace(old, new), False)
                  for name, preset, old, new in d["mutants"]]


def check_variant(ws: Workspace, slug: str, preset: str, code: str) -> build.RunSummary:
    """Build one variant in a temporary copy; nothing is written to the workspace."""
    with tempfile.TemporaryDirectory(prefix="gym-bank-") as tmp:
        for d in ("cmake", "template"):
            shutil.copytree(ws.root / d, Path(tmp) / d, ignore=shutil.ignore_patterns("build"))
        t = Workspace(Path(tmp))
        shutil.copytree(_dir(ws) / slug, _dir(t) / slug)
        state, _ = start(t, slug)
        (t.session_dir(state.id) / "solution" / "solution.hpp").write_text(code, encoding="utf-8")
        return build.build_and_test(t, state.id, preset, record=False)
