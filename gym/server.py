"""MCP stdio server. Run: python -m gym.server  (GYM_ROOT=<repo root> optional)."""
from __future__ import annotations

import functools

import anyio.to_thread
from mcp.types import ToolAnnotations

from . import tools

try:  # mcp >= 2.0
    from mcp.server.mcpserver import MCPServer as _Server
    from mcp.server.mcpserver.exceptions import ToolError
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP as _Server
    from mcp.server.fastmcp.exceptions import ToolError

# Clients that defer tools search these words, so name the tasks people ask for.
INSTRUCTIONS = (
    "hft-gym: run a mock technical interview for HFT / C++ roles on the user's machine: pick a "
    "problem, write and verify tests, look at the candidate's code, build and test with "
    "sanitizers, save the transcript and a scored report. Call begin_interview first and follow "
    "the guide it returns. Pass 'latest' as gym_session for the newest session. The candidate "
    "writes solution/ alone: no tool can, and you must not dictate it."
)

# Expected failures: surface the message to the model instead of a generic error.
EXPECTED = (PermissionError, ValueError, FileNotFoundError, FileExistsError,
            NotADirectoryError, RuntimeError, TypeError)


def _as_tool(fn):
    # A worker thread keeps the server answering (pings, other reads) during a long build;
    # mcp 1.x would otherwise run a sync tool on the event loop.
    @functools.wraps(fn)
    async def wrapper(*args, **kwargs):
        try:
            return await anyio.to_thread.run_sync(
                functools.partial(tools.logged, fn, *args, **kwargs))
        except EXPECTED as e:
            raise ToolError(f"{type(e).__name__}: {e}") from e
    return wrapper


def _annotations(fn) -> ToolAnnotations:
    return ToolAnnotations.model_validate({
        "title": fn.__name__.replace("_", " ").capitalize(),
        "readOnlyHint": fn in tools.READ_ONLY,
        "destructiveHint": False,
        "openWorldHint": False,
    })


def start_interview(track: str = "", difficulty: str = "medium") -> str:
    """Start a mock interview. track: dsa, cpp, concurrency, low-latency, systems, networking, system-design."""
    what = f"a {difficulty} {track} interview" if track else (
        f"a {difficulty} interview on a track I have practised least")
    return (f"Start {what}. Call the hft-gym tool begin_interview, follow the guide it returns "
            "exactly, and stay in the interviewer role until the report is saved.")


def build_server(functions=tools.ALL_TOOLS):
    server = _Server(name="hft-gym", instructions=INSTRUCTIONS)
    for fn in functions:
        server.tool(annotations=_annotations(fn))(_as_tool(fn))
    server.prompt()(start_interview)
    return server


def main() -> None:
    build_server().run()


if __name__ == "__main__":
    main()
