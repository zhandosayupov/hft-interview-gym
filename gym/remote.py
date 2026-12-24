"""The gym's MCP tools over HTTP, for Claude's voice mode.

    python -m gym remote

Voice mode does not see local (stdio) MCP servers, but it does call remote connectors
(tested on the author's machine, 2026-12-24). This server listens on 127.0.0.1; a tunnel
that the user starts gives it an HTTPS address. It also starts the pad, which stays local.

Security, because the address is public while the tunnel runs:
  * every request needs the key from .gym/remote_key (Authorization: Bearer ...);
  * tools that accept code or tests are not offered, so a leaked key cannot run foreign
    code. What it could do: read the gym's files, start sessions, save reports, build the
    candidate's own code;
  * the pad and everything else on this computer are not reachable through it.

Plain JSON-RPC with JSON answers on purpose: free quick tunnels carry no event streams.
"""
from __future__ import annotations

import asyncio
import hmac
import json
import os
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from pydantic import ValidationError, validate_call

from . import __version__, tools
from .server import EXPECTED, INSTRUCTIONS, build_server
from .workspace import Workspace

DEFAULT_PORT = 8766
# Without the tools Claude improvises an interview and may even write the solution
# (seen in a rehearsal, 2026-12-24), so the first message must make it stop instead.
START_MESSAGE = ("Call begin_interview from the HFT Gym connector and follow the guide it returns. "
                 "If you cannot call it, say \"no gym tools\" and stop: do not make up an interview.")
MAX_BODY = 2_000_000
NOT_REMOTE = (tools.start_session, tools.write_scaffold_file, tools.verify_scaffold)
REMOTE_TOOLS = tuple(f for f in tools.ALL_TOOLS if f not in NOT_REMOTE)


def load_key(root: Path) -> str:
    """The access key; created once, readable by the user only, never served by read_file."""
    path = root / ".gym" / "remote_key"
    path.parent.mkdir(exist_ok=True)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        key = path.read_text().strip()
        if len(key) < 32:
            raise ValueError(f"{path} is damaged: move it away and start again") from None
        return key
    with os.fdopen(fd, "w") as f:
        key = secrets.token_urlsafe(32)
        f.write(key + "\n")
    return key


def _parse_strings(args: dict, schema: dict) -> dict:
    """Some clients send lists and objects as JSON text; the schema tells which."""
    out = {}
    for k, v in args.items():
        prop = schema.get("properties", {}).get(k, {})
        types = {t.get("type") for t in prop.get("anyOf", [prop])}
        if isinstance(v, str) and types & {"object", "array", "boolean"} and "string" not in types:
            try:
                v = json.loads(v)
            except json.JSONDecodeError:
                pass  # validation reports it
        out[k] = v
    return out


class RemoteServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, key: str, port: int = DEFAULT_PORT):
        self.key = key.encode()
        listed = asyncio.run(build_server(REMOTE_TOOLS).list_tools())
        self.listed = [t.model_dump(by_alias=True, exclude_none=True, mode="json") for t in listed]
        for t in self.listed:
            t.pop("outputSchema", None)  # results are sent as text only
        self.schemas = {t["name"]: t["inputSchema"] for t in self.listed}
        self.functions = {f.__name__: validate_call(f) for f in REMOTE_TOOLS}
        super().__init__(("127.0.0.1", port), Handler)

    def call(self, name: str, args: dict) -> dict:
        try:
            result = tools.logged(self.functions[name], **_parse_strings(args, self.schemas[name]))
            text, failed = json.dumps(result, ensure_ascii=False), False
            if isinstance(result, str):
                text = result
        except ValidationError as e:
            text, failed = "bad arguments: " + "; ".join(
                f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()), True
        except EXPECTED as e:
            text, failed = f"{type(e).__name__}: {e}", True
        return {"content": [{"type": "text", "text": text}], "isError": failed}

    def answer(self, method: str, params: dict) -> dict | None:
        """The result for a JSON-RPC request; None means unknown method or tool."""
        if method == "initialize":
            return {"protocolVersion": params.get("protocolVersion", "2025-06-18"),
                    "capabilities": {"tools": {}}, "instructions": INSTRUCTIONS,
                    "serverInfo": {"name": "hft-gym", "version": __version__}}
        if method == "ping":
            return {}
        if method == "tools/list":
            return {"tools": self.listed}
        if method == "tools/call" and params.get("name") in self.functions:
            return self.call(params["name"], params.get("arguments") or {})
        return None


class Handler(BaseHTTPRequestHandler):
    server: RemoteServer
    server_version = "gym"
    sys_version = ""
    protocol_version = "HTTP/1.1"
    timeout = 60

    def log_message(self, *args) -> None:
        pass

    def _note(self, text: str) -> None:
        print(f"{time.strftime('%H:%M:%S')}  {text}", flush=True)

    def _reply(self, status: int, obj: dict | None = None) -> None:
        body = b"" if obj is None else json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(status)
        if body:
            self.send_header("Content-Type", "application/json")
        if status == 405:
            self.send_header("Allow", "POST")
        if status == 401:
            self.send_header("WWW-Authenticate", "Bearer")
        if self.close_connection:
            self.send_header("Connection", "close")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _refuse(self, status: int) -> None:
        self.close_connection = True  # the body, if any, was not read
        self._reply(status)

    def do_GET(self) -> None:  # noqa: N802
        self._refuse(405 if self.path == "/mcp" else 404)

    do_DELETE = do_GET

    def do_POST(self) -> None:  # noqa: N802
        if self.path != "/mcp":
            return self._refuse(404)
        given = self.headers.get("Authorization", "").encode("utf-8", "replace")
        if not hmac.compare_digest(given, b"Bearer " + self.server.key):
            self._note("refused: " + ("wrong key" if given else "no key"))
            return self._refuse(401)
        size = self.headers.get("Content-Length", "")
        if not size.isdecimal():
            return self._refuse(411)
        if int(size) > MAX_BODY:
            return self._refuse(413)
        try:
            msg = json.loads(self.rfile.read(int(size)))
            method, params = msg["method"], msg.get("params") or {}
            if not isinstance(method, str) or not isinstance(params, dict) or \
                    not isinstance(params.get("arguments") or {}, dict):
                raise TypeError
        except (ValueError, KeyError, TypeError):
            return self._reply(400, {"jsonrpc": "2.0", "id": None,
                                     "error": {"code": -32600, "message": "invalid request"}})
        if "id" not in msg:
            return self._reply(202)
        start = time.monotonic()
        result = self.server.answer(method, params)
        if method == "tools/call":
            state = "unknown tool" if result is None else "error" if result["isError"] else "ok"
            self._note(f"{ascii(params.get('name'))[1:-1][:40]}: {state}, {time.monotonic() - start:.1f} s")
        elif method == "tools/list":
            self._note("Claude connected and read the tool list")
        out: dict = {"jsonrpc": "2.0", "id": msg["id"]}
        if result is None:
            out["error"] = {"code": -32601, "message": "unknown method or tool"}
        else:
            out["result"] = result
        try:
            self._reply(200, out)
        except OSError:
            self._note("the client did not wait for the answer; the result is saved in the session")


def run(ws: Workspace, port: int, pad_port: int) -> int:
    from .pad import PadServer
    key = load_key(ws.root)
    try:
        srv = RemoteServer(key, port)
    except OSError as e:
        raise OSError(f"port {port} is busy: another 'gym remote' or 'gym voice-test' is still "
                      "running. Stop it with Ctrl+C in its window, then start again") from e
    with srv:
        try:
            pad = PadServer(ws, port=pad_port)
        except OSError:
            pad_line = f"port {pad_port} is busy (is the pad already running?)"
        else:
            threading.Thread(target=pad.serve_forever, daemon=True).start()
            pad_line = pad.url
        print(f"""
Pad:      {pad_line}
Key:      {key}

1. In a second terminal start a tunnel to port {port}, for example:
     ~/cloudflared tunnel --protocol http2 --url http://127.0.0.1:{port}
2. In Claude: Add custom connector -> <tunnel address>/mcp
     Sign-in method: API key -> paste the key -> Send as: Authorization: Bearer
3. In a new chat paste this as text, allow the tools, then turn voice on:
     {START_MESSAGE}

The key opens this server to anyone who has it: do not share it.
Ctrl+C stops everything. Calls from Claude appear below:""", flush=True)
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            print("\nStopped.")
    return 0
