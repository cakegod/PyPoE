"""Serve one isolated CLI job over an inherited socket, never a listening port."""

import asyncio
import base64
import json
import socket
import sys
from contextlib import suppress
from hashlib import sha256
from threading import Event
from typing import NamedTuple, NoReturn, Protocol, TypeGuard, cast, final
lazy from collections.abc import Mapping
lazy from pathlib import Path

import msgspec

from pypoe.tui.calls import require_scheduled
from pypoe.tui.session import PublisherLogin, ReaderLogin
from pypoe.wiki.api import WikiRefusalError, read_stop
from pypoe.wiki.job_api import CHANNEL, MAX_REQUEST
from pypoe.wiki.wikitext import content_digest
lazy from pypoe.wiki.contract import ReleasePublication

_PACKET_SIZE = 2


def _invalid_parameters() -> NoReturn:
    raise ValueError("Invalid Wiki parameters.")


def _is_dict(value: object) -> TypeGuard[dict[str, object]]:
    return isinstance(value, dict)


def _is_list(value: object) -> TypeGuard[list[object]]:
    return isinstance(value, list)


def _is_target(value: object) -> TypeGuard[str | int]:
    return isinstance(value, (str, int))


class _ShareSocket(Protocol):
    def share(self, pid: int) -> bytes: ...


class _ProcessSpec(NamedTuple):
    args: tuple[str, ...]
    env: dict[str, str]
    cwd: Path
    stdin: int
    stdout: int
    stderr: int


@final
class WikiChannel:
    def __init__(self, reader: ReaderLogin) -> None:
        if reader.closed or not bool(reader.api) or not bool(reader.api.reader_name):
            raise ValueError("Wiki session ended. Sign in again in Settings → Wiki account.")
        if reader.api.site.game != reader.game:
            raise ValueError("This account belongs to a different wiki.")
        self.reader = reader
        self.account = reader.api.reader_name
        self.publisher: PublisherLogin | None = None
        self.publishing = False
        self.remaining = 0
        self._approved: dict[tuple[str | int, int, str], str] = {}
        self._uploads: dict[str, str] = {}
        self._build = ""
        self._token = ""

    @classmethod
    def reviewed(cls, reader: ReaderLogin, request: ReleasePublication) -> WikiChannel:
        """Independently pin targets even if the worker is interrupted.

        Returns:
            The computed value.

        Raises:
            ValueError: Raised for invalid or unsupported input.
        """
        from pypoe.wiki.release.approval import read_approval

        channel = cls(reader)
        approval = read_approval(request.approval, request.digest)
        selection = approval.selection
        if (
            reader.game != selection.site.game
            or request.game != reader.game
            or request.directory.parent != approval.path.parent.parent
            or request.limit != approval.limit
        ):
            msg = "This review is for a different site, build or write limit."
            raise ValueError(msg)
        channel.publisher = PublisherLogin.resolve(
            reader, create=bool(approval.creates), upload=bool(selection.uploads)
        )
        channel.remaining = request.limit
        channel._approved = {
            (e.page_id or title, e.revision, e.after): e.model
            for title, e in selection.pending.items()
            if e.before != e.after
        }
        build = approval.report["build"]
        if type(build) is not str:
            msg = "Invalid approved build."
            raise ValueError(msg)
        channel._build = build
        channel._uploads = {name: file.sha256 for name, file in selection.uploads.items()}
        channel.publishing = True
        return channel

    def _authorize_edit(self, values: Mapping[str, object]) -> None:
        text = values.get("text")
        armed = bool(self._token and self.remaining)
        claims = (
            values.get("token") == "job"
            and values.get("assert") == "user"
            and values.get("assertuser") == self.account
        )
        if not armed or not claims or not isinstance(text, str):
            msg = "This Wiki edit was not approved."
            raise ValueError(msg)
        fields = {
            "action",
            "text",
            "summary",
            "starttimestamp",
            "maxlag",
            "token",
            "assert",
            "assertuser",
            "bot",
        }
        after = content_digest(text)
        if values.get("nocreate") == 1 and "title" not in values and "createonly" not in values:
            fields.update(("pageid", "baserevid", "nocreate"))
            target, revision = values.get("pageid"), values.get("baserevid")
        elif values.get("createonly") == 1 and "pageid" not in values and "nocreate" not in values:
            fields.update(("title", "createonly", "contentmodel"))
            target, revision = values.get("title"), 0
        else:
            msg = "Expected a revision-pinned edit or an approved creation."
            raise ValueError(msg)
        if not _is_target(target) or type(revision) is not int:
            msg = "Invalid target or base revision."
            raise ValueError(msg)
        key = (target, revision, after)
        if (
            bool(values.keys() - fields)
            or key not in self._approved
            or (not bool(key[1]) and values.get("contentmodel") != self._approved[key])
        ):
            msg = "This change does not match the confirmed review."
            raise ValueError(msg)
        del self._approved[key]
        self.remaining -= 1

    def _session_reply(self, values: Mapping[str, object]) -> dict[str, object]:
        del values
        return {
            "account": self.account,
            "title_limit": self.reader.title_limit,
            "game": self.reader.game,
        }

    def exchange(self, method: str, values: Mapping[str, object]) -> dict[str, object]:
        if self.reader.closed:
            raise ValueError("Wiki session ended. Sign in again in Settings → Wiki account.")
        handlers = {
            "session": self._session_reply,
            "image": self._image_reply,
            "upload": self._upload_reply,
            "GET": self._get_reply,
            "POST": self._post_reply,
        }
        handler = handlers.get(method)
        if handler is not None:
            reply = handler(values)
            if reply is not None:
                return reply
        raise ValueError("This Wiki request was not approved for this task.")

    def _image_reply(self, values: Mapping[str, object]) -> dict[str, object] | None:
        if set(values) != {"url", "expected"}:
            return None
        url, expected = values.get("url"), values.get("expected")
        if not isinstance(url, str) or not isinstance(expected, str):
            return None
        with self.reader.asset_session() as api:
            data = api.image_bytes(url, expected)
        return {"png": base64.b64encode(data).decode("ascii")}

    def _upload_reply(self, values: Mapping[str, object]) -> dict[str, object] | None:
        if not (bool(self.publishing and bool(self._token) and self.remaining)):
            return None
        name = values.get("filename")
        png = values.get("png")
        if not (
            isinstance(name, str)
            and name in self._uploads
            and values.get("build") == self._build
            and values.get("token") == "job"
            and isinstance(png, str)
        ):
            raise ValueError("This file does not match the confirmed review.")
        data = base64.b64decode(png, validate=True)
        if sha256(data).hexdigest() != self._uploads[name]:
            raise ValueError("This file does not match the confirmed review.")
        del self._uploads[name]
        self.remaining -= 1
        with self.reader.asset_session() as api:
            if api.reader_name != self.account:
                raise ValueError("Wiki account changed. Confirm again.")
            if api.account != self.account or api.csrf != self._token:
                raise ValueError("Wiki session changed. Confirm again.")
            api.upload_png(name, data, self._build)
        return {}

    def _get_reply(self, values: Mapping[str, object]) -> dict[str, object] | None:
        action = values.get("action")
        if action not in {"query", "cargoquery", "parse", "expandtemplates"}:
            return None
        if "meta" not in values:
            return self.reader.request("GET", values, publishing=self.publishing)
        if not self.publishing or values != {
            "action": "query",
            "meta": "tokens|userinfo",
            "uiprop": "rights|ratelimits",
            "assert": "user",
        }:
            return None
        # Only the confirmed writer's enable_edits step can arm this channel.
        # Arm the same session that sends multipart uploads. The child
        # receives only the job placeholder, never the real token.
        with self.reader.asset_session() as api:
            if api.reader_name != self.account:
                raise ValueError("Wiki account changed. Confirm again.")
            api.enable_edits()
            self._token = api.csrf
        return {"query": {"userinfo": {"name": self.account}, "tokens": {"csrftoken": "job"}}}

    def _post_reply(self, values: Mapping[str, object]) -> dict[str, object] | None:
        action = values.get("action")
        oldid = values.get("oldid")
        if action == "parse" and (
            self.publishing
            or (
                type(oldid) is int
                and oldid > 0
                and values.keys() <= {"action", "oldid", "disableeditsection", "prop"}
            )
        ):
            return self.reader.request("POST", values, publishing=self.publishing)
        if self.publishing and action == "edit":
            self._authorize_edit(values)
            return self.reader.request("POST", {**values, "token": self._token}, publishing=True)
        return None

    @staticmethod
    def _decode_request(packet: bytes) -> tuple[str, dict[str, object]]:
        raw = msgspec.json.decode(packet, type=object)
        if not _is_list(raw) or len(raw) != _PACKET_SIZE:
            _invalid_parameters()
        method, raw_values = raw
        if not isinstance(method, str) or not _is_dict(raw_values):
            _invalid_parameters()
        values: dict[str, object] = {}
        for key, value in raw_values.items():
            if not isinstance(value, (str, int)) or isinstance(value, bool):
                _invalid_parameters()
            values[key] = value
        return method, values

    def _reply(self, packet: bytes) -> bytes:
        try:
            method, values = self._decode_request(packet)
            reply = {"result": self.exchange(method, values)}
        except WikiRefusalError as exc:
            reply = {"refusal": exc.code, "error": exc.info}
        except ValueError as exc:
            reply = {"error": str(exc)}
        except KeyError, TypeError, OSError:
            reply = {"error": "Unexpected Wiki session response."}
        return json.dumps(reply, ensure_ascii=False).encode() + b"\n"

    async def serve(self, sock: socket.socket) -> None:
        stream, writer = await asyncio.open_connection(sock=sock, limit=MAX_REQUEST)
        stop = Event()
        token = None if self.publishing else read_stop.set(stop)
        try:
            while bool(packet := await stream.readline()):
                # Keep network waits and large revision encodes off the UI loop.
                writer.write(await asyncio.to_thread(self._reply, packet))
                await writer.drain()
        except OSError, ValueError:
            # A stopped job can close the socket at any point in a frame.
            pass
        finally:
            if token is not None:
                read_stop.reset(token)
            stop.set()
            writer.close()
            with suppress(OSError):
                await writer.wait_closed()

    @staticmethod
    async def _cleanup_failed_process(process: asyncio.subprocess.Process) -> None:
        with suppress(ProcessLookupError):
            process.kill()
        require_scheduled(await process.communicate(), "process cleanup")

    async def _attach_windows_channel(
        self, process: asyncio.subprocess.Process, child: _ShareSocket
    ) -> None:
        stdin = process.stdin
        if stdin is None:
            await self._cleanup_failed_process(process)
            raise RuntimeError("Missing Wiki job bootstrap pipe.")
        try:
            stdin.write(child.share(process.pid))
            stdin.close()
        except Exception:
            await self._cleanup_failed_process(process)
            raise

    async def _start_process(
        self, child: socket.socket, spec: _ProcessSpec
    ) -> asyncio.subprocess.Process:
        with child:
            if sys.platform == "win32":
                # Windows socket duplication needs the destination process id.
                spec.env[CHANNEL] = "shared"
                process = await asyncio.create_subprocess_exec(
                    *spec.args,
                    env=spec.env,
                    cwd=spec.cwd,
                    stdin=asyncio.subprocess.PIPE,
                    stdout=spec.stdout,
                    stderr=spec.stderr,
                )
                await self._attach_windows_channel(
                    process, cast("_ShareSocket", cast("object", child))
                )  # cast: socket.share exists only on Windows.
            else:
                spec.env[CHANNEL] = str(child.fileno())
                process = await asyncio.create_subprocess_exec(
                    *spec.args,
                    env=spec.env,
                    cwd=spec.cwd,
                    stdin=spec.stdin,
                    stdout=spec.stdout,
                    stderr=spec.stderr,
                    pass_fds=(child.fileno(),),
                )
            return process

    async def spawn(
        self,
        *args: str,
        env: dict[str, str],
        cwd: Path,
        stdin: int,
        stdout: int,
        stderr: int,
    ) -> tuple[asyncio.subprocess.Process, asyncio.Task[None]]:
        parent, child = socket.socketpair()
        spec = _ProcessSpec(args=args, env=env, cwd=cwd, stdin=stdin, stdout=stdout, stderr=stderr)
        try:
            process = await self._start_process(child, spec)
            return process, asyncio.create_task(self.serve(parent))
        except BaseException:
            parent.close()
            raise
