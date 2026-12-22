"""Append-only log of MCP tool calls: .gym/calls.jsonl.

Claude Desktop does not log tool calls made from a chat, so this file is the way
to tell whether a call (e.g. from a voice conversation) reached the server.
Arguments are never logged: they can hold a reference solution or a transcript.
"""
from __future__ import annotations

import contextlib
import json
import os
import time
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path

LOG = Path(".gym") / "calls.jsonl"
MAX_BYTES = 1_000_000


@contextlib.contextmanager
def record(root: Path, tool: str, gym_session: str | None = None) -> Iterator[None]:
    start = time.monotonic()
    error = None
    try:
        yield
    except BaseException as e:
        error = type(e).__name__
        raise
    finally:
        _append(root, {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                       "tool": tool, "gym_session": gym_session, "error": error,
                       "ms": round((time.monotonic() - start) * 1000)})


def _append(root: Path, entry: dict) -> None:
    # A full disk or read-only checkout must not break the interview.
    with contextlib.suppress(OSError):
        path = root / LOG
        path.parent.mkdir(exist_ok=True)
        if path.is_file() and path.stat().st_size > MAX_BYTES:
            os.replace(path, path.with_suffix(".old.jsonl"))
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")


def tail(root: Path, n: int = 20) -> list[dict]:
    path = root / LOG
    if not path.is_file():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()[-n:]]
