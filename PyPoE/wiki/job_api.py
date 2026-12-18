"""Child end of a private, single-job connection to the TUI's Wiki session.

No listener, cookie file or credentials in the environment. The ordinary CLI
has no inherited endpoint and continues to use its own WikiAPI.
"""

import atexit
import base64
import json
import os
import socket
import sys
from typing import Protocol, TypeGuard

import msgspec
from typing_extensions import override

from PyPoE.wiki.api import WikiAPI, WikiRefusal
from PyPoE.wiki.sites import SITES, Site

CHANNEL = "PYPOE_WIKI_CHANNEL"
# Bound work submitted to the supervisor. Replies can contain large revision batches.
MAX_REQUEST = 32 * 1024 * 1024


class _Stream(Protocol):
    def write(self, data: bytes, /) -> int: ...
    def flush(self) -> None: ...
    def readline(self) -> bytes: ...
    def close(self) -> None: ...


def _is_dict(value: object) -> TypeGuard[dict[object, object]]:
    return isinstance(value, dict)


def _object_dict(value: object) -> dict[str, object]:
    if not _is_dict(value):
        msg = "Expected a JSON object response"
        raise ValueError(msg)
    result: dict[str, object] = {}
    for key, item in value.items():
        if not isinstance(key, str):
            msg = "Expected string JSON object keys"
            raise ValueError(msg)
        result[key] = item
    return result


class JobAPI(WikiAPI):
    """Use the same page parsing, preflight and save logic with a different transport."""

    _stream: _Stream
    _reader: str
    title_limit: int
    list_limit: int
    site: Site

    def __init__(self, endpoint: str) -> None:
        super().__init__()
        if sys.platform == "win32":
            sock = socket.fromshare(sys.stdin.buffer.read())
        else:
            sock = socket.socket(fileno=int(endpoint))
            sock.set_inheritable(False)
        with sock:
            self._stream = sock.makefile("rwb")
        registered = atexit.register(self._stream.close)
        del registered
        ready = self._send("session")
        game = ready.get("game")
        account = ready.get("account")
        title_limit = ready.get("title_limit")
        if type(game) is not int or not isinstance(account, str) or type(title_limit) is not int:
            msg = "Invalid wiki session handshake"
            raise ValueError(msg)
        self.site = SITES[game]
        self._reader = account
        self.title_limit = title_limit
        self.list_limit = title_limit * 10

    @classmethod
    def inherited(cls) -> "JobAPI | None":
        endpoint = os.environ.pop(CHANNEL, None)
        return cls(endpoint) if endpoint is not None else None

    @override
    def image_bytes(self, url: str, expected: str) -> bytes:
        self.request_stats["images"] = self.request_stats.get("images", 0) + 1
        result = self._send("image", url=url, expected=expected)
        image = result.get("png")
        if not isinstance(image, str):
            msg = "Invalid wiki image response"
            raise ValueError(msg)
        return base64.b64decode(image, validate=True)

    @override
    def upload_png(self, name: str, data: bytes, build: str) -> None:
        # The supervisor independently checks the confirmed file and sends the multipart request.
        response = self._request(
            "upload",
            filename=name,
            build=build,
            token=self.csrf,
            png=base64.b64encode(data).decode("ascii"),
        )
        del response

    @override
    def _send(
        self, method: str, upload: bytes | None = None, /, **values: str | int
    ) -> dict[str, object]:
        if upload is not None:
            msg = "Use the reviewed PNG upload operation."
            raise ValueError(msg)
        packet = json.dumps([method, values], ensure_ascii=False).encode() + b"\n"
        if len(packet) > MAX_REQUEST:
            msg = "Wiki request exceeds the session channel limit."
            raise ValueError(msg)
        try:
            written = self._stream.write(packet)
            if written != len(packet):
                msg = "Wiki session disconnected. Check the report before retrying."
                raise ValueError(msg)
            self._stream.flush()
            raw_reply: object = msgspec.json.decode(self._stream.readline(), type=object)
        except (OSError, ValueError, msgspec.DecodeError):
            msg = "Wiki session disconnected. Check the report before retrying."
            raise ValueError(msg) from None
        reply = _object_dict(raw_reply)
        if "refusal" in reply:
            code, info = reply.get("refusal"), reply.get("error")
            if not isinstance(code, str) or not isinstance(info, str):
                msg = "Invalid wiki refusal response"
                raise ValueError(msg)
            raise WikiRefusal(code, info)
        if "error" in reply:
            error = reply.get("error")
            msg = error if isinstance(error, str) else "Wiki session error"
            raise ValueError(msg)
        return _object_dict(reply.get("result"))
