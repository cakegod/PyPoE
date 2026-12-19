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

from pypoe.support.errors import InvalidValueTypeError
from pypoe.wiki.api import WikiAPI, WikiRefusalError
from pypoe.wiki.sites import SITES, Site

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
        raise ValueError("Expected a JSON object response")
    result: dict[str, object] = {}
    for key, item in value.items():
        if not isinstance(key, str):
            raise InvalidValueTypeError("Expected string JSON object keys")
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
            raise ValueError("Invalid wiki session handshake")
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
            raise InvalidValueTypeError("Invalid wiki image response")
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
            raise ValueError("Use the reviewed PNG upload operation.")
        packet = json.dumps([method, values], ensure_ascii=False).encode() + b"\n"
        if len(packet) > MAX_REQUEST:
            raise ValueError("Wiki request exceeds the session channel limit.")
        try:
            raw_reply = self._exchange(packet)
        except (OSError, ValueError, msgspec.DecodeError):
            raise ValueError(
                "Wiki session disconnected. Check the report before retrying."
            ) from None
        reply = _object_dict(raw_reply)
        if "refusal" in reply:
            code, info = reply.get("refusal"), reply.get("error")
            if not isinstance(code, str) or not isinstance(info, str):
                raise ValueError("Invalid wiki refusal response")
            raise WikiRefusalError(code, info)
        if "error" in reply:
            error = reply.get("error")
            raise ValueError(error if isinstance(error, str) else "Wiki session error")
        return _object_dict(reply.get("result"))

    def _exchange(self, packet: bytes) -> object:
        written = self._stream.write(packet)
        if written != len(packet):
            raise ValueError("Wiki session disconnected. Check the report before retrying.")
        self._stream.flush()
        return msgspec.json.decode(self._stream.readline(), type=object)
