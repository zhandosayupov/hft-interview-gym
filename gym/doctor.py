"""`python -m gym doctor`: check the whole chain the way Claude uses it.

Read-only for the workspace and for Windows: it starts the MCP server over stdio,
calls gym_ping, builds a throwaway session in a temp directory and looks for the
hft-gym entry in Claude Desktop's config. It prints nothing else from that config.
"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import sys
import tempfile
from importlib.metadata import version
from pathlib import Path

from . import __version__, build, session, tools
from .workspace import Workspace

HANDSHAKE_TIMEOUT = 60
CONFIG_GLOBS = (
    "*/AppData/Roaming/Claude/claude_desktop_config.json",
    "*/AppData/Local/Packages/AnthropicPBC.Claude_*/LocalCache/Roaming/Claude/"
    "claude_desktop_config.json",
)
SMOKE_TEST = """#include <gtest/gtest.h>
#include "solution.hpp"
TEST(Smoke, Runs) { EXPECT_EQ(answer(), 42); }
"""


class Checks:
    def __init__(self) -> None:
        self.failed = 0

    def ok(self, msg: str) -> None:
        print(f"  [ok]   {msg}")

    def fail(self, msg: str) -> None:
        self.failed += 1
        print(f"  [FAIL] {msg}")

    def note(self, msg: str) -> None:
        print(f"  [note] {msg}")


async def _handshake(command: str, args: list[str]) -> tuple[int, dict]:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    # Like Desktop: no repo on the path, no useful working directory.
    params = StdioServerParameters(command=command, args=args, cwd=tempfile.gettempdir())
    async with stdio_client(params) as (r, w), ClientSession(r, w) as s:
        await s.initialize()
        listed = (await s.list_tools()).tools
        res = await s.call_tool("gym_ping", {})
        return len(listed), json.loads("".join(getattr(c, "text", "") for c in res.content))


def check_server(c: Checks, label: str, command: str, args: list[str], root: Path) -> None:
    try:
        n, ping = asyncio.run(asyncio.wait_for(_handshake(command, args), HANDSHAKE_TIMEOUT))
    except Exception as e:  # noqa: BLE001 - any failure here is the finding
        while isinstance(e, BaseExceptionGroup) if sys.version_info >= (3, 11) else False:
            e = e.exceptions[0]
        c.fail(f"{label}: {type(e).__name__}: {e}")
        return
    if n != len(tools.ALL_TOOLS) or ping.get("version") != __version__:
        c.fail(f"{label}: got {n} tools, version {ping.get('version')}; expected "
               f"{len(tools.ALL_TOOLS)} and {__version__} (old install? re-run pip install -e .)")
    elif Path(ping["root"]) != root:
        c.fail(f"{label}: server uses another workspace: {ping['root']}")
    else:
        c.ok(f"{label}: {n} tools, version {__version__}")


def check_build(c: Checks, ws: Workspace) -> None:
    missing = build.require_tools()
    if missing:
        c.fail(f"missing on PATH: {', '.join(missing)} (scripts/setup-wsl.sh)")
        return
    with tempfile.TemporaryDirectory(prefix="gym-doctor-") as tmp:
        for d in ("cmake", "template"):
            shutil.copytree(ws.root / d, Path(tmp) / d, ignore=shutil.ignore_patterns("build"))
        t = Workspace(Path(tmp))
        sid = session.create_session(t, "smoke", "Smoke", "dsa", "easy", "# Smoke").id
        t.interviewer_write(sid, "tests/test_solution.cpp", SMOKE_TEST, overwrite=True)
        t.candidate_write(sid, "solution/solution.hpp",
                          "#pragma once\ninline int answer() { return 42; }\n")
        for preset in ("asan", "tsan"):
            d = build.build_and_test(t, sid, preset, record=False).digest()
            if d["ok"]:
                c.ok(f"{preset}: build and test in {d['duration_s']} s")
            else:
                c.fail(f"{preset}: failed at {d['failed_step']}\n{d.get('output_tail', '')}")


def desktop_entries(users: Path) -> list[tuple[Path, dict | None, str | None]]:
    """(config path, hft-gym entry or None, error or None) for every config found."""
    out = []
    for g in CONFIG_GLOBS:
        try:
            paths = sorted(users.glob(g))
        except OSError:
            continue
        for p in paths:
            try:
                cfg = json.loads(p.read_text(encoding="utf-8-sig"))
                out.append((p, cfg.get("mcpServers", {}).get("hft-gym"), None))
            except (OSError, ValueError, AttributeError) as e:
                out.append((p, None, f"{type(e).__name__}: {e}"))
    return out


def check_desktop(c: Checks, ws: Workspace, users: Path = Path("/mnt/c/Users")) -> None:
    if not users.is_dir():
        c.note("no /mnt/c/Users: not in WSL, Claude Desktop config not checked")
        return
    entries = desktop_entries(users)
    if not entries:
        c.note("no claude_desktop_config.json found (only needed for the Desktop Chat tab)")
    for path, entry, err in entries:
        if err:
            c.fail(f"{path}: unreadable: {err}")
        elif entry is None:
            c.fail(f"{path}: no hft-gym entry (scripts/print-desktop-config.sh)")
        elif not any(str(a).startswith(f"{ws.root}/") for a in entry.get("args", [])):
            c.fail(f"{path}: hft-gym points to another folder, not {ws.root}")
        else:
            c.ok(f"{path}: hft-gym entry points here")


def run(ws: Workspace, skip_build: bool = False) -> int:
    c = Checks()
    print("== Package")
    c.ok(f"gym {__version__}, mcp {version('mcp')}, Python {sys.version.split()[0]}")
    print("== MCP server")
    args = ["-m", "gym.server"]
    if Path(sys.prefix) == ws.root / ".venv":
        check_server(c, "started like Claude Desktop, inside Linux", sys.executable, args, ws.root)
    else:
        c.fail(f"run this with {ws.root}/.venv/bin/python (now: {sys.executable})")
    check_server(c, "started like Claude Code (.mcp.json)", "bash",
                 [str(ws.root / "scripts" / "run-server.sh")], ws.root)
    distro = os.environ.get("WSL_DISTRO_NAME")
    if distro and shutil.which("wsl.exe"):
        check_server(c, "started through wsl.exe", "wsl.exe",
                     ["-d", distro, "--exec", sys.executable, *args], ws.root)
    else:
        c.note("wsl.exe not available here: the Windows side of the launch is not checked")
    print("== Claude Desktop config")
    check_desktop(c, ws)
    print("== Sessions")
    broken = session.broken_sessions(ws)
    for sid, why in broken.items():
        c.fail(f"{sid}: {why}")
    c.ok(f"{len(session.list_sessions(ws))} readable sessions")
    if not skip_build:
        print("== Build")
        check_build(c, ws)
    print(f"\n{'all checks passed' if not c.failed else f'{c.failed} check(s) failed'}")
    return 1 if c.failed else 0
