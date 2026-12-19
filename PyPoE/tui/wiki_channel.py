"""Serve one isolated CLI job over an inherited socket, never a listening port."""

import asyncio
import base64
import json
import socket
import sys
from collections.abc import Mapping
from contextlib import suppress
from hashlib import sha256
from pathlib import Path
from threading import Event
from typing import NoReturn, TypeGuard, final

import msgspec

from PyPoE.tui.calls import require_scheduled
from PyPoE.tui.errors import raise_error
from PyPoE.tui.session import PublisherLogin, ReaderLogin
from PyPoE.wiki.api import WikiRefusal, read_stop
from PyPoE.wiki.contract import ReleasePublication
from PyPoE.wiki.job_api import CHANNEL, MAX_REQUEST
from PyPoE.wiki.wikitext import content_digest

_PACKET_SIZE = 2


def _invalid_parameters() -> NoReturn:
    msg = "Invalid Wiki parameters."
    raise ValueError(msg)


def _is_dict(value: object) -> TypeGuard[dict[str, object]]:
    return isinstance(value, dict)


def _is_list(value: object) -> TypeGuard[list[object]]:
    return isinstance(value, list)


@final
class WikiChannel:
    def __init__(self, reader: ReaderLogin) -> None:
        if reader.closed or not reader.api or not reader.api.reader_name:
            msg = "Wiki session ended. Sign in again in Settings → Wiki account."
            raise ValueError(msg)
        if reader.api.site.game != reader.game:
            msg = "This account belongs to a different wiki."
            raise ValueError(msg)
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
    def reviewed(cls, reader: ReaderLogin, request: ReleasePublication) -> "WikiChannel":
        """Independently pin targets even if the worker is interrupted.

        Returns:
            The computed value.

        Raises:
            ValueError: Raised for invalid or unsupported input.
        """
        from PyPoE.wiki.release.approval import read_approval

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
        if not isinstance(build, str):
            msg = "Invalid approved build."
            raise_error(ValueError(msg))
        channel._build = build
        channel._uploads = {name: file.sha256 for name, file in selection.uploads.items()}
        channel.publishing = True
        return channel

    def _authorize_edit(self, values: Mapping[str, object]) -> None:
        text = values.get("text")
        if (
            not self._token
            or not self.remaining
            or values.get("token") != "job"
            or values.get("assert") != "user"
            or values.get("assertuser") != self.account
            or not isinstance(text, str)
        ):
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
        if not isinstance(target, (str, int)) or not isinstance(revision, int):
            msg = "Invalid target or base revision."
            raise_error(ValueError(msg))
        key = (target, revision, after)
        if (
            values.keys() - fields
            or key not in self._approved
            or (not key[1] and values.get("contentmodel") != self._approved[key])
        ):
            msg = "This change does not match the confirmed review."
            raise ValueError(msg)
        del self._approved[key]
        self.remaining -= 1

    def exchange(self, method: str, values: Mapping[str, object]) -> dict[str, object]:
        if self.reader.closed:
            msg = "Wiki session ended. Sign in again in Settings → Wiki account."
            raise ValueError(msg)
        if method == "session":
            return {
                "account": self.account,
                "title_limit": self.reader.title_limit,
                "game": self.reader.game,
            }
        url, expected = values.get("url"), values.get("expected")
        if (
            method == "image"
            and set(values) == {"url", "expected"}
            and isinstance(url, str)
            and isinstance(expected, str)
        ):
            with self.reader.asset_session() as api:
                data = api.image_bytes(url, expected)
            return {"png": base64.b64encode(data).decode("ascii")}
        if method == "upload" and self.publishing and self._token and self.remaining:
            name = values.get("filename")
            png = values.get("png")
            if (
                isinstance(name, str)
                and name in self._uploads
                and values.get("build") == self._build
                and values.get("token") == "job"
                and isinstance(png, str)
            ):
                data = base64.b64decode(png, validate=True)
                if sha256(data).hexdigest() == self._uploads[name]:
                    del self._uploads[name]
                    self.remaining -= 1
                    with self.reader.asset_session() as api:
                        if api.reader_name != self.account:
                            msg = "Wiki account changed. Confirm again."
                            raise ValueError(msg)
                        if api.account != self.account or api.csrf != self._token:
                            msg = "Wiki session changed. Confirm again."
                            raise ValueError(msg)
                        api.upload_png(name, data, self._build)
                    return {}
            msg = "This file does not match the confirmed review."
            raise ValueError(msg)
        action = values.get("action")
        if method == "GET" and action in {"query", "cargoquery", "parse", "expandtemplates"}:
            if "meta" not in values:
                return self.reader.request(method, values, publishing=self.publishing)
            if self.publishing and values == {
                "action": "query",
                "meta": "tokens|userinfo",
                "uiprop": "rights|ratelimits",
                "assert": "user",
            }:
                # Only the confirmed writer's enable_edits step can arm this channel.
                # Arm the same session that sends multipart uploads. The child
                # receives only the job placeholder, never the real token.
                with self.reader.asset_session() as api:
                    if api.reader_name != self.account:
                        msg = "Wiki account changed. Confirm again."
                        raise ValueError(msg)
                    api.enable_edits()
                    self._token = api.csrf
                return {
                    "query": {"userinfo": {"name": self.account}, "tokens": {"csrftoken": "job"}}
                }
        elif method == "POST":
            # A reader can verify a stored revision, never submit preview text or edits.
            oldid = values.get("oldid")
            if action == "parse" and (
                self.publishing
                or (
                    type(oldid) is int
                    and oldid > 0
                    and values.keys() <= {"action", "oldid", "disableeditsection", "prop"}
                )
            ):
                return self.reader.request(method, values, publishing=self.publishing)
            if self.publishing and action == "edit":
                self._authorize_edit(values)
                return self.reader.request(
                    method, {**values, "token": self._token}, publishing=True
                )
        msg = "This Wiki request was not approved for this task."
        raise ValueError(msg)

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
        except WikiRefusal as exc:
            reply = {"refusal": exc.code, "error": exc.info}
        except ValueError as exc:
            reply = {"error": str(exc)}
        except (KeyError, TypeError, OSError):
            reply = {"error": "Unexpected Wiki session response."}
        return json.dumps(reply, ensure_ascii=False).encode() + b"\n"

    async def serve(self, sock: socket.socket) -> None:
        stream, writer = await asyncio.open_connection(sock=sock, limit=MAX_REQUEST)
        stop = Event()
        token = None if self.publishing else read_stop.set(stop)
        try:
            while packet := await stream.readline():
                # Keep network waits and large revision encodes off the UI loop.
                writer.write(await asyncio.to_thread(self._reply, packet))
                await writer.drain()
        except (OSError, ValueError):
            # A stopped job can close the socket at any point in a frame.
            pass
        finally:
            if token is not None:
                read_stop.reset(token)
            stop.set()
            writer.close()
            with suppress(OSError):
                await writer.wait_closed()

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
        try:
            with child:
                if sys.platform == "win32":
                    # Windows socket duplication needs the destination process id.
                    env[CHANNEL] = "shared"
                    process = await asyncio.create_subprocess_exec(
                        *args,
                        env=env,
                        cwd=cwd,
                        stdin=asyncio.subprocess.PIPE,
                        stdout=stdout,
                        stderr=stderr,
                    )
                else:
                    env[CHANNEL] = str(child.fileno())
                    process = await asyncio.create_subprocess_exec(
                        *args,
                        env=env,
                        cwd=cwd,
                        stdin=stdin,
                        stdout=stdout,
                        stderr=stderr,
                        pass_fds=(child.fileno(),),
                    )
                if sys.platform == "win32":
                    try:
                        if process.stdin is None:
                            msg = "Missing Wiki job bootstrap pipe."
                            raise_error(RuntimeError(msg))
                        process.stdin.write(child.share(process.pid))
                        process.stdin.close()
                    except Exception:
                        with suppress(ProcessLookupError):
                            process.kill()
                        require_scheduled(await process.communicate(), "process cleanup")
                        raise
            return process, asyncio.create_task(self.serve(parent))
        except BaseException:
            parent.close()
            raise
