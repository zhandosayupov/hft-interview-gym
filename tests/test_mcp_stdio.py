"""End-to-end: spawn the real MCP server over stdio and call tools as Claude Desktop would."""
import asyncio
import json
import os
import shutil
import sys

import pytest

mcp = pytest.importorskip("mcp")
from mcp import ClientSession, StdioServerParameters  # noqa: E402
from mcp.client.stdio import stdio_client  # noqa: E402

from .conftest import PROBLEM, REAL_TESTS, REPO  # noqa: E402


def _text(result) -> str:
    return "".join(getattr(c, "text", "") for c in result.content)


def _schema(tool) -> dict:
    """mcp 2.x: input_schema; mcp 1.x: inputSchema."""
    s = getattr(tool, "input_schema", None)
    return s if s is not None else tool.inputSchema


async def _run(root):
    params = StdioServerParameters(command=sys.executable, args=["-m", "gym.server"],
                                   env={**os.environ, "GYM_ROOT": str(root),
                                        "PYTHONPATH": str(REPO)})
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            listed = (await s.list_tools()).tools
            names = {t.name for t in listed}
            params = {t.name: set(_schema(t).get("properties", {})) for t in listed}
            ping = json.loads(_text(await s.call_tool("gym_ping", {})))
            started = json.loads(_text(await s.call_tool("start_session", {
                "slug": "e2e", "title": "E2E", "track": "dsa", "difficulty": "easy",
                "problem_md": PROBLEM})))
            denied = await s.call_tool("write_scaffold_file", {
                "gym_session": started["gym_session"], "path": "solution/solution.hpp",
                "content": "cheat", "overwrite": True})
            return names, params, ping, started, denied


def test_stdio_roundtrip(ws):
    names, params, ping, started, denied = asyncio.run(_run(ws.root))
    assert {"start_session", "build_and_test", "save_report", "git_diff"} <= names
    assert ping["root"] == str(ws.root)
    assert started["session_id"].endswith("-e2e")
    assert started["gym_session"] == started["session_id"]
    # Desktop's chat bridge strips an argument named session_id; never expose it.
    assert not [n for n, ps in params.items() if "session_id" in ps]
    assert "gym_session" in params["build_and_test"]
    is_error = getattr(denied, "is_error", None)
    if is_error is None:
        is_error = denied.isError
    assert is_error and "candidate" in _text(denied)


async def _with_server(root, fn):
    params = StdioServerParameters(command=sys.executable, args=["-m", "gym.server"],
                                   env={**os.environ, "GYM_ROOT": str(root),
                                        "PYTHONPATH": str(REPO)})
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            return await fn(s)


def test_annotations_and_prompt(ws):
    async def go(s):
        listed = (await s.list_tools()).tools
        ann = {t.name: t.annotations.model_dump(by_alias=True) for t in listed}
        prompts = [p.name for p in (await s.list_prompts()).prompts]
        got = await s.get_prompt("start_interview", {"track": "cpp"})
        return ann, prompts, got.messages[0].content.text

    ann, prompts, text = asyncio.run(_with_server(ws.root, go))
    assert ann["session_snapshot"]["readOnlyHint"] is True
    assert ann["build_and_test"]["readOnlyHint"] is False
    assert all(a["destructiveHint"] is False and a["title"] for a in ann.values())
    assert prompts == ["start_interview"] and "medium cpp interview" in text


def test_server_answers_while_a_tool_blocks(ws, session_id):
    """A long build must not freeze the server: hold the state lock, then ping."""
    from gym.session import session_lock
    ws.interviewer_write(session_id, "tests/test_solution.cpp", REAL_TESTS, overwrite=True)

    async def go(s):
        with session_lock(ws, session_id, "state"):
            blocked = asyncio.ensure_future(
                s.call_tool("set_session_status", {"gym_session": "latest", "status": "coding"}))
            await asyncio.sleep(0.3)
            ping = await asyncio.wait_for(s.call_tool("gym_ping", {}), 10)
            assert not blocked.done()
        return json.loads(_text(ping)), json.loads(_text(await blocked))

    ping, status = asyncio.run(_with_server(ws.root, go))
    assert ping["ok"] and status == {"status": "coding"}


def test_bank_over_stdio(ws):
    shutil.copytree(REPO / "problems", ws.root / "problems")

    async def go(s):
        async def tool(name, **args):
            return json.loads(_text(await s.call_tool(name, args)))
        started = await tool("start_from_bank", track="concurrency", difficulty="hard")
        await tool("set_session_status", gym_session="latest", status="discussion")
        return await tool("begin_interview"), started, await tool("session_snapshot")

    begin, started, snap = asyncio.run(_with_server(ws.root, go))
    assert started["gym_session"].endswith("-seqlock") and snap["scaffold_verified"]
    assert [p["slug"] for p in begin["problem_bank"] if p["done_before"]] == ["seqlock"]
