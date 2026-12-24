"""MCP over HTTP: a real client with the key, nothing without it, no way to send code."""
import asyncio
import http.client
import json
import shutil
import stat
import threading

import pytest

pytest.importorskip("mcp")
from gym import remote, session  # noqa: E402

from .conftest import REPO  # noqa: E402

KEY = "k" * 43


@pytest.fixture
def srv(ws):
    shutil.copytree(REPO / "problems", ws.root / "problems")
    s = remote.RemoteServer(KEY, 0)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield s
    s.shutdown()
    s.server_close()


def post(s, body, auth=f"Bearer {KEY}", path="/mcp", method="POST"):
    c = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=20)
    c.request(method, path, body, {"Authorization": auth} if auth else {})
    r = c.getresponse()
    data = r.read()
    c.close()
    return r.status, json.loads(data) if data else None


def rpc(s, method, **params):
    return post(s, json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}))[1]


def call(s, name, **arguments):
    return rpc(s, "tools/call", name=name, arguments=arguments)["result"]


def test_real_client(srv):
    from mcp import ClientSession
    url, headers = f"http://127.0.0.1:{srv.server_address[1]}/mcp", {"Authorization": f"Bearer {KEY}"}
    try:
        from mcp.client.streamable_http import streamable_http_client
        import inspect
        if "http_client" not in inspect.signature(streamable_http_client).parameters:
            raise ImportError
        from mcp.shared._httpx_utils import create_mcp_http_client
        streams_cm = streamable_http_client(url, http_client=create_mcp_http_client(headers=headers))
    except ImportError:
        from mcp.client.streamable_http import streamablehttp_client
        streams_cm = streamablehttp_client(url, headers=headers)

    async def go():
        async with streams_cm as streams, ClientSession(*streams[:2]) as c:
            await c.initialize()
            names = {t.name for t in (await c.list_tools()).tools}
            r = await c.call_tool("start_from_bank", {"slug": "spinlock"})
            return names, json.loads(r.content[0].text)

    names, started = asyncio.run(go())
    assert {"begin_interview", "build_and_test", "save_report"} <= names
    assert not names & {"write_scaffold_file", "verify_scaffold", "start_session"}
    assert started["gym_session"].endswith("-spinlock")


@pytest.mark.parametrize("auth", [None, "", KEY, "Bearer ", f"Bearer {KEY}x", f"bearer {KEY}", "Bearer \xff"])
def test_no_key_no_answer(srv, auth):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert post(srv, body, auth) == (401, None)


def test_code_cannot_be_sent(srv, ws):
    call(srv, "start_from_bank", slug="spinlock")
    for name in ("write_scaffold_file", "verify_scaffold", "start_session", "logged", "__class__"):
        assert rpc(srv, "tools/call", name=name, arguments={})["error"]["code"] == -32601
    remote.load_key(ws.root)
    for secret in (".gym/remote_key", "../x", "problems/spinlock/reference.b64"):
        r = call(srv, "read_file", path=secret)
        assert r["isError"] and "PolicyError" in r["content"][0]["text"]


def test_bad_requests(srv):
    for bad in ("", "x", "[]", "{}", '{"method": 1}', '{"id": 1, "method": "tools/call", "params": {"arguments": [1]}}'):
        assert post(srv, bad)[0] == 400
    assert post(srv, "{}", path="/api/sessions")[0] == 404
    assert post(srv, None, method="GET")[0] == 405
    assert post(srv, '{"method": "notifications/initialized"}') == (202, None)
    r = call(srv, "set_session_status", gym_session="latest")
    assert r["isError"] and "status" in r["content"][0]["text"]
    assert call(srv, "gym_ping", surprise=1)["isError"]


def test_lists_sent_as_text(srv, ws):
    call(srv, "start_from_bank", slug="spinlock")
    r = call(srv, "save_transcript", gym_session="latest", candidate_answers='["um, a lock"]', append="true")
    assert not r["isError"], r
    sid = session.latest_session(ws).id
    assert json.loads((ws.session_dir(sid) / "transcript.json").read_text())["candidate_answers"] == ["um, a lock"]


def test_key_is_kept_private(tmp_path):
    key = remote.load_key(tmp_path)
    path = tmp_path / ".gym" / "remote_key"
    assert len(key) >= 43 and remote.load_key(tmp_path) == key
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    path.write_text("")
    with pytest.raises(ValueError):
        remote.load_key(tmp_path)


def test_command_starts_pad_and_server(ws):
    """The real command: prints the key, serves the pad locally, stops on Ctrl+C."""
    import os
    import signal
    import socket
    import subprocess
    import sys
    import urllib.request
    ports = []
    for _ in range(2):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            ports.append(s.getsockname()[1])
    p = subprocess.Popen([sys.executable, "-u", "-m", "gym", "remote", "--port", str(ports[0]),
                          "--pad-port", str(ports[1])], stdout=subprocess.PIPE, text=True,
                         env={**os.environ, "GYM_ROOT": str(ws.root), "PYTHONPATH": str(REPO)})
    try:
        out = ""
        for line in p.stdout:
            out += line
            if "appear below" in line:
                break
        assert remote.load_key(ws.root) in out and f"http://127.0.0.1:{ports[0]}" in out
        with urllib.request.urlopen(f"http://127.0.0.1:{ports[1]}/api/sessions", timeout=10) as r:
            assert r.status == 200
        p.send_signal(signal.SIGINT)
        assert "Stopped" in p.communicate(timeout=10)[0] and p.returncode == 0
    finally:
        p.kill()


def test_busy_port_is_explained(srv, ws):
    with pytest.raises(OSError, match="is busy: another 'gym remote'"):
        remote.run(ws, srv.server_address[1], 0)


def test_readme_has_the_start_message():
    assert remote.START_MESSAGE in (REPO / "README.md").read_text(encoding="utf-8")
