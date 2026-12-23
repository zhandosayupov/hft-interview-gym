"""The ping-only server for the voice test: a real MCP client, and nothing but ping."""
import asyncio
import json
import threading
import urllib.error
import urllib.request

import pytest

from gym import voicetest

pytest.importorskip("mcp")


@pytest.fixture
def srv():
    s = voicetest.PingServer(0)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield s
    s.shutdown()
    s.server_close()


def post(s, body, path="/mcp"):
    req = urllib.request.Request(f"http://127.0.0.1:{s.server_address[1]}{path}", body)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def test_real_client_calls_ping(srv, capsys):
    from mcp import ClientSession
    try:
        from mcp.client.streamable_http import streamable_http_client as connect
    except ImportError:
        from mcp.client.streamable_http import streamablehttp_client as connect

    async def go():
        async with connect(f"http://127.0.0.1:{srv.server_address[1]}/mcp") as streams:
            async with ClientSession(*streams[:2]) as c:
                await c.initialize()
                names = [t.name for t in (await c.list_tools()).tools]
                return names, (await c.call_tool("ping", {})).content[0].text

    names, text = asyncio.run(go())
    assert names == ["ping"] and srv.code in text and srv.calls == 1
    assert "PING CALLED" in capsys.readouterr().out


def test_nothing_else_is_served(srv):
    assert srv.server_address[0] == "127.0.0.1"
    call = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "read_file"}}
    assert json.loads(post(srv, json.dumps(call).encode())[1])["error"]["code"] == -32601
    assert post(srv, b"{}", "/api/sessions")[0] == 404
    for bad in (b"", b"x", b"\xff", b"[]", b"{}", b'{"method": 1}', b'{"method": "a", "params": [1]}'):
        assert post(srv, bad)[0] == 400
    assert srv.calls == 0
