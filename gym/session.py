"""Session lifecycle: create a session directory from the template and track state."""
from __future__ import annotations

import contextlib
import fcntl
import hashlib
import json
import os
import re
import shutil
from collections.abc import Callable, Iterator
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime, timezone
from pathlib import Path

from .workspace import MY_TESTS_DIR, PolicyError, Workspace

TRACKS = ("dsa", "cpp", "concurrency", "low-latency", "systems", "networking", "system-design")
DIFFICULTIES = ("easy", "medium", "hard")
STATUSES = ("setup", "discussion", "coding", "review", "done")
STATE_FILE = "session.json"
NO_TESTS_TRACKS = frozenset({"system-design"})  # discussion only, nothing to compile
_TEST_CASE = re.compile(r"^\s*(?:TYPED_)?TEST(?:_[FP])?\s*\(", re.MULTILINE)
_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,47}$")


@dataclass
class SessionState:
    id: str
    title: str
    track: str
    difficulty: str
    created_at: str
    status: str = "setup"
    builds: list[dict] = field(default_factory=list)
    phases: list[dict] = field(default_factory=list)   # [{"status", "at"}], in order
    scaffold_check: dict | None = None                 # last verify_scaffold result
    problem: str = ""                                  # slug in problems/, if from the bank

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2, ensure_ascii=False) + "\n"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def validate_slug(slug: str) -> str:
    if not _SLUG_RE.match(slug):
        raise PolicyError("slug must be lowercase [a-z0-9-], 1-48 chars, e.g. 'spsc-queue'")
    return slug


def create_session(ws: Workspace, slug: str, title: str, track: str, difficulty: str,
                   problem_md: str, now: datetime | None = None) -> SessionState:
    validate_slug(slug)
    if track not in TRACKS:
        raise ValueError(f"track must be one of {TRACKS}")
    if difficulty not in DIFFICULTIES:
        raise ValueError(f"difficulty must be one of {DIFFICULTIES}")
    if not problem_md.strip():
        raise ValueError("problem_md must not be empty")
    now = now or _now()
    session_id = f"{now:%Y%m%d-%H%M}-{slug}"
    template = ws.root / "template" / "session"
    if not template.is_dir():
        raise FileNotFoundError(f"template missing: {template}")
    ws.sessions_dir.mkdir(parents=True, exist_ok=True)
    dest = ws.sessions_dir / session_id
    if dest.exists():
        raise FileExistsError(f"session already exists: {session_id}")
    # A build/ left in the template (e.g. by an IDE) holds a CMake cache with foreign paths.
    shutil.copytree(template, dest, ignore=shutil.ignore_patterns("build"))
    (dest / "problem.md").write_text(problem_md.rstrip() + "\n", encoding="utf-8")
    created = now.isoformat(timespec="seconds")
    state = SessionState(session_id, title, track, difficulty, created,
                         phases=[{"status": "setup", "at": created}])
    save_state(ws, state)
    return state


@contextlib.contextmanager
def session_lock(ws: Workspace, session_id: str, name: str, blocking: bool = True) -> Iterator[None]:
    """Cross-process lock: the MCP server, the pad and the CLI share one session.

    The lock file lives in build/ (gitignored). Raises BlockingIOError when busy
    and blocking=False. The kernel drops the lock if the holder dies.
    """
    d = ws.session_dir(session_id) / "build"
    d.mkdir(exist_ok=True)
    with open(d / f".{name}.lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
        yield


def load_state(ws: Workspace, session_id: str) -> SessionState:
    path = ws.session_dir(session_id) / STATE_FILE
    data = json.loads(path.read_text(encoding="utf-8"))
    known = {f.name for f in fields(SessionState)}
    try:
        return SessionState(**{k: v for k, v in data.items() if k in known})
    except (TypeError, AttributeError) as e:
        raise ValueError(f"malformed {STATE_FILE} in {session_id}: {e}") from e


def save_state(ws: Workspace, state: SessionState) -> None:
    path = ws.sessions_dir / state.id / STATE_FILE
    # Atomic: a reader (the pad polls this file) never sees a half-written JSON.
    tmp = path.with_name(f".{STATE_FILE}.{os.getpid()}.tmp")
    tmp.write_text(state.to_json(), encoding="utf-8")
    os.replace(tmp, path)


def update_state(ws: Workspace, session_id: str,
                 change: Callable[[SessionState], None]) -> SessionState:
    """Read-modify-write under a lock, so concurrent writers don't lose updates."""
    with session_lock(ws, session_id, "state"):
        state = load_state(ws, session_id)
        change(state)
        save_state(ws, state)
    return state


def _digest(ws: Workspace, session_id: str, sub: str) -> str:
    base = ws.session_dir(session_id) / sub
    h = hashlib.sha256()
    for p in sorted(base.rglob("*")) if base.is_dir() else []:
        if p.is_file() and not p.name.startswith("."):  # skip editor swap files
            h.update(p.relative_to(base).as_posix().encode() + b"\0" + p.read_bytes() + b"\0")
    return h.hexdigest()[:16]


def solution_digest(ws: Workspace, session_id: str) -> str:
    """Identifies the candidate's current code; stored with every build."""
    return _digest(ws, session_id, "solution")


def tests_digest(ws: Workspace, session_id: str) -> str:
    return _digest(ws, session_id, "tests")


def has_real_tests(ws: Workspace, session_id: str) -> bool:
    """False while tests/ holds only the template placeholder."""
    placeholder = ws.root / "template" / "session" / "tests" / "test_solution.cpp"
    skip = placeholder.read_text(encoding="utf-8").strip() if placeholder.is_file() else None
    for p in sorted((ws.session_dir(session_id) / "tests").rglob("*.cpp")):
        text = p.read_text(encoding="utf-8", errors="replace")
        if text.strip() != skip and _TEST_CASE.search(text):
            return True
    return False


def has_my_tests(ws: Workspace, session_id: str) -> bool:
    """True if my_tests/ holds at least one GoogleTest case."""
    return any(_TEST_CASE.search(p.read_text(encoding="utf-8", errors="replace"))
               for p in (ws.session_dir(session_id) / MY_TESTS_DIR).glob("*.cpp"))


def set_status(ws: Workspace, session_id: str, status: str) -> SessionState:
    if status not in STATUSES:
        raise ValueError(f"status must be one of {STATUSES}")
    state = load_state(ws, session_id)
    if (status in {"discussion", "coding"} and state.track not in NO_TESTS_TRACKS
            and not has_real_tests(ws, session_id)):
        raise ValueError(
            f"cannot enter '{status}': tests/ still holds only the placeholder. Write "
            "tests/test_solution.cpp with write_scaffold_file(overwrite=true) and check it "
            "with verify_scaffold first")
    return update_state(ws, session_id, lambda s: _enter(s, status))


def _enter(state: SessionState, status: str) -> None:
    if not state.phases or state.phases[-1]["status"] != status:
        state.phases.append({"status": status, "at": _now().isoformat(timespec="seconds")})
    state.status = status


def _session_dirs(ws: Workspace) -> list[Path]:
    if not ws.sessions_dir.is_dir():
        return []
    return [d for d in sorted(ws.sessions_dir.iterdir()) if (d / STATE_FILE).is_file()]


def broken_sessions(ws: Workspace) -> dict[str, str]:
    """Sessions whose session.json cannot be read, with the reason."""
    out = {}
    for d in _session_dirs(ws):
        try:
            load_state(ws, d.name)
        except (ValueError, OSError) as e:
            out[d.name] = str(e)
    return out


def list_sessions(ws: Workspace) -> list[SessionState]:
    """Readable sessions, oldest first. One damaged file must not hide the others;
    broken_sessions() reports it."""
    broken = broken_sessions(ws)
    states = [load_state(ws, d.name) for d in _session_dirs(ws) if d.name not in broken]
    # By time, not by id: ids have minute precision, so two sessions started in the same
    # minute would sort by title and "latest" could be the older one.
    return sorted(states, key=lambda s: (str(s.created_at), s.id))


def resolve_id(ws: Workspace, session_id: str) -> str:
    """'' or 'latest' means the newest session: ids are hard to dictate by voice."""
    if session_id not in {"", "latest"}:
        ws.session_dir(session_id)
        return session_id
    s = latest_session(ws)
    if s is None:
        raise FileNotFoundError("no sessions yet; call start_session")
    return s.id


def minutes_since(iso: str, now: datetime | None = None) -> float:
    return round(((now or _now()) - datetime.fromisoformat(iso)).total_seconds() / 60, 1)


def latest_session(ws: Workspace) -> SessionState | None:
    sessions = list_sessions(ws)
    return sessions[-1] if sessions else None
