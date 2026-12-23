"""A ping-only MCP server, to test whether Claude's voice mode calls remote MCP servers.

    python -m gym voice-test

It listens on 127.0.0.1 only and opens nothing to the internet by itself. It imports
nothing from the gym, reads no files and runs no builds. ping returns a random code: if
Claude says the right code, the call was real. Every request that arrives is printed.
"""
from __future__ import annotations

import json
import secrets
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DEFAULT_PORT = 8766
MAX_BODY = 100_000
PING = {"name": "ping", "description": "Voice test. Call this when the user says ping. "
        "Returns a code; tell the user the code.",
        "inputSchema": {"type": "object", "properties": {}},
        "annotations": {"readOnlyHint": True}}


class PingServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port: int = DEFAULT_PORT):
        self.code = str(secrets.randbelow(9000) + 1000)
        self.calls = 0
        super().__init__(("127.0.0.1", port), Handler)

    def answer(self, method: str, params: dict) -> dict | None:
        """The result for a JSON-RPC request; None means unknown method or tool."""
        if method == "initialize":
            return {"protocolVersion": params.get("protocolVersion", "2025-06-18"),
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "gym-voice-test", "version": "1"}}
        if method == "ping":  # the protocol's own keep-alive, not the tool
            return {}
        if method == "tools/list":
            return {"tools": [PING]}
        if method == "tools/call" and params.get("name") == "ping":
            self.calls += 1
            return {"content": [{"type": "text", "text": f"pong, the code is {self.code}"}]}
        return None


class Handler(BaseHTTPRequestHandler):
    server: PingServer
    protocol_version = "HTTP/1.1"
    timeout = 30

    def log_message(self, *args) -> None:
        pass

    def _reply(self, status: int, obj: dict | None = None) -> None:
        body = b"" if obj is None else json.dumps(obj).encode()
        self.send_response(status)
        if body:
            self.send_header("Content-Type", "application/json")
        if status == 405:
            self.send_header("Allow", "POST")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        self._reply(405 if self.path == "/mcp" else 404)

    do_DELETE = do_GET

    def do_POST(self) -> None:  # noqa: N802
        size = self.headers.get("Content-Length", "")
        if self.path != "/mcp" or not size.isdecimal() or int(size) > MAX_BODY:
            self.close_connection = True  # the body was not read
            return self._reply(404 if self.path != "/mcp" else 413)
        try:
            msg = json.loads(self.rfile.read(int(size)))
            method, params = msg["method"], msg.get("params") or {}
            if not isinstance(method, str) or not isinstance(params, dict):
                raise TypeError
        except (ValueError, KeyError, TypeError):
            return self._reply(400, {"jsonrpc": "2.0", "id": None,
                                     "error": {"code": -32600, "message": "invalid request"}})
        shown = ">>> PING CALLED" if method == "tools/call" else ascii(method[:60])
        print(f"{time.strftime('%H:%M:%S')}  {shown}", flush=True)
        if "id" not in msg:
            return self._reply(202)
        result = self.server.answer(method, params)
        out: dict = {"jsonrpc": "2.0", "id": msg["id"]}
        if result is None:
            out["error"] = {"code": -32601, "message": "unknown method or tool"}
        else:
            out["result"] = result
        self._reply(200, out)


def run(port: int) -> int:
    with PingServer(port) as srv:
        print(f"Ping server: http://127.0.0.1:{port}/mcp (this computer only)\n"
              f"Correct code: {srv.code}\nCtrl+C stops it. Requests appear below:", flush=True)
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass
        print(f"\nStopped. ping was called {srv.calls} time(s).")
    return 0
