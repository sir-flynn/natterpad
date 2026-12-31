"""`natterpad mcp`: the Model Context Protocol over standard input and output, for the AI apps on this computer.

It opens no network connection. It speaks revision 2026-07-28, in which every request says its version, and the older
ones that begin with a handshake. 2025-03-26 is left out, as it needs several messages in one line.
"""
import json
import sys
from typing import BinaryIO

from .agent_tools import INSTRUCTIONS, TOOLS, call, describe
from .version import VERSION

_MODERN = "2026-07-28"
_HANDSHAKE = ("2025-11-25", "2025-06-18", "2024-11-05")  # the newest first
_PREFIX = "io.modelcontextprotocol/"
_SERVER = {"name": "natterpad", "title": "Natterpad", "version": VERSION}
_LONGEST_LINE = 64 * 1024  # bytes; a real request is far shorter
_CACHED = {"ttlMs": 3_600_000, "cacheScope": "public"}  # the tools only change with the version
_PARSE_ERROR, _INVALID_REQUEST, _NO_METHOD, _INVALID_PARAMS, _OTHER_VERSION = -32700, -32600, -32601, -32602, -32022


class _Refused(Exception):
    def __init__(self, code: int, message: str, data: dict | None = None) -> None:
        self.error = {"code": code, "message": message, **({"data": data} if data else {})}


def serve() -> None:
    """Until the app closes the input."""
    try:
        talk(sys.stdin.buffer, sys.stdout.buffer)
    except (KeyboardInterrupt, BrokenPipeError):
        pass


def talk(source: BinaryIO, target: BinaryIO) -> None:
    server = Server()
    while line := source.readline(_LONGEST_LINE + 1):
        too_long = len(line) > _LONGEST_LINE
        while too_long and not line.endswith(b"\n") and (line := source.readline(_LONGEST_LINE)):
            pass
        answer = _failure(None, _Refused(_INVALID_REQUEST, "Message too long")) if too_long else server.answer(line)
        if answer:
            target.write(json.dumps(answer).encode() + b"\n")
            target.flush()


class Server:
    def __init__(self) -> None:
        self._shaken = False  # an older app has begun with its handshake

    def answer(self, line: bytes) -> dict | None:
        """None for what needs no answer."""
        if not line.strip():
            return None
        try:
            message = json.loads(line)
        except (ValueError, RecursionError):
            return _failure(None, _Refused(_PARSE_ERROR, "Parse error"))
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
            return _failure(None, _Refused(_INVALID_REQUEST, "Invalid request"))
        if "id" not in message or "method" not in message and ("result" in message or "error" in message):
            return None  # a notification, or an answer to something that was never asked
        number, method = message["id"], message.get("method")
        if type(number) not in (int, str) or not isinstance(method, str):
            return _failure(None, _Refused(_INVALID_REQUEST, "Invalid request"))
        try:
            return {"jsonrpc": "2.0", "id": number, "result": self._result(method, message.get("params", {}))}
        except _Refused as refused:
            return _failure(number, refused)

    def _result(self, method: str, params: object) -> dict:
        if not isinstance(params, dict):
            raise _Refused(_INVALID_PARAMS, "params must be an object")
        about = params.get("_meta")
        if isinstance(about, dict) and _PREFIX + "protocolVersion" in about:
            return self._modern(method, params, about)
        if method == "initialize":
            return self._shake_hands(params)
        if method == "ping":
            return {}
        if not self._shaken:
            raise _Refused(_INVALID_PARAMS, f"Say your protocol version in _meta ({_MODERN}), or begin with initialize "
                                            f"({', '.join(_HANDSHAKE)})")
        if method == "tools/list":
            return {"tools": describe()}
        if method == "tools/call":
            return _call(params)
        raise _Refused(_NO_METHOD, "Method not found")

    def _shake_hands(self, params: dict) -> dict:
        wanted = params.get("protocolVersion")
        if not isinstance(wanted, str):
            raise _Refused(_INVALID_PARAMS, "protocolVersion is missing")
        self._shaken = True
        return {"protocolVersion": wanted if wanted in _HANDSHAKE else _HANDSHAKE[0], "capabilities": {"tools": {}},
                "serverInfo": _SERVER, "instructions": INSTRUCTIONS}

    @staticmethod
    def _modern(method: str, params: dict, about: dict) -> dict:
        version = about[_PREFIX + "protocolVersion"]
        if not isinstance(version, str) or not isinstance(about.get(_PREFIX + "clientCapabilities"), dict):
            raise _Refused(_INVALID_PARAMS, "_meta needs a protocolVersion and clientCapabilities")
        if version != _MODERN:
            raise _Refused(_OTHER_VERSION, "Unsupported protocol version",
                           {"supported": [_MODERN], "requested": version})
        if method == "server/discover":
            result = {"supportedVersions": [_MODERN], "capabilities": {"tools": {}}, "instructions": INSTRUCTIONS,
                      **_CACHED}
        elif method == "tools/list":
            result = {"tools": describe(), **_CACHED}
        elif method == "tools/call":
            result = _call(params)
        else:
            raise _Refused(_NO_METHOD, "Method not found")
        return {"resultType": "complete", **result, "_meta": {_PREFIX + "serverInfo": _SERVER}}


def _call(params: dict) -> dict:
    name, arguments = params.get("name"), params.get("arguments", {})
    if not isinstance(name, str) or name not in TOOLS:
        raise _Refused(_INVALID_PARAMS, "Unknown tool")
    if not isinstance(arguments, dict):
        raise _Refused(_INVALID_PARAMS, "arguments must be an object")
    text, worked = call(name, arguments)
    return {"content": [{"type": "text", "text": text}], "isError": not worked}


def _failure(number: int | str | None, refused: _Refused) -> dict:
    return {"jsonrpc": "2.0", "id": number, "error": refused.error}
