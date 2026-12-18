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

from PyPoE.wiki.api import WikiAPI, WikiRefusal

CHANNEL = "PYPOE_WIKI_CHANNEL"
# Bound work submitted to the supervisor. Replies can contain large revision batches.
MAX_REQUEST = 32 * 1024 * 1024


class JobAPI(WikiAPI):
    """Use the same page parsing, preflight and save logic with a different transport."""

    def __init__(self, endpoint: str) -> None:
        self._reset_login()
        if sys.platform == "win32":
            sock = socket.fromshare(sys.stdin.buffer.read())
        else:
            sock = socket.socket(fileno=int(endpoint))
            sock.set_inheritable(False)
        with sock:
            self._stream = sock.makefile("rwb")
        atexit.register(self._stream.close)
        ready = self._send("session")
        from PyPoE.wiki.sites import SITES

        self.site = SITES[ready["game"]]
        self._reader = ready["account"]
        self.title_limit = ready["title_limit"]
        self.list_limit = self.title_limit * 10

    @classmethod
    def inherited(cls) -> "JobAPI | None":
        endpoint = os.environ.pop(CHANNEL, None)
        return cls(endpoint) if endpoint is not None else None

    def image_bytes(self, url: str, expected: str) -> bytes:
        self.request_stats["images"] = self.request_stats.get("images", 0) + 1
        result = self._send("image", url=url, expected=expected)
        return base64.b64decode(result["png"], validate=True)

    def upload_png(self, name: str, data: bytes, build: str) -> None:
        # The supervisor independently checks the confirmed file and sends the multipart request.
        self._request(
            "upload",
            filename=name,
            build=build,
            token=self.csrf,
            png=base64.b64encode(data).decode("ascii"),
        )

    def _send(self, method: str, upload: bytes | None = None, /, **values: str | int) -> dict:
        if upload is not None:
            msg = "Use the reviewed PNG upload operation."
            raise ValueError(msg)
        packet = json.dumps([method, values], ensure_ascii=False).encode() + b"\n"
        if len(packet) > MAX_REQUEST:
            msg = "Wiki request exceeds the session channel limit."
            raise ValueError(msg)
        try:
            self._stream.write(packet)
            self._stream.flush()
            reply = json.loads(self._stream.readline())
        except (OSError, ValueError):
            msg = "Wiki session disconnected. Check the report before retrying."
            raise ValueError(msg) from None
        if "refusal" in reply:
            raise WikiRefusal(reply["refusal"], reply["error"])
        if "error" in reply:
            raise ValueError(reply["error"])
        return reply["result"]
