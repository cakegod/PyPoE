"""Serve one isolated CLI job over an inherited socket, never a listening port."""

import asyncio
import base64
import json
import socket
import sys
from contextlib import suppress
from hashlib import sha256
from threading import Event

from PyPoE.cli.contract import ReleasePublication
from PyPoE.tui.session import PublisherLogin, ReaderLogin
from PyPoE.wiki.api import WikiRefusal, read_stop
from PyPoE.wiki.job_api import CHANNEL, MAX_REQUEST
from PyPoE.wiki.wikitext import content_digest


class WikiChannel:
    def __init__(self, reader: ReaderLogin) -> None:
        if reader.closed or not reader.api or not reader.api.reader_name:
            raise ValueError("Wiki session ended. Sign in again in Settings → Wiki account.")
        if reader.api.site.game != reader.game:
            raise ValueError("This account belongs to a different wiki.")
        self.reader = reader
        self.account = reader.api.reader_name
        self.publishing = False
        self.remaining = 0
        self._approved: dict[tuple[str | int, int, str], str] = {}
        self._uploads: dict[str, str] = {}
        self._build = ""
        self._token = ""

    @classmethod
    def reviewed(cls, reader: ReaderLogin, request: ReleasePublication) -> "WikiChannel":
        """Independently pin targets even if the worker is interrupted."""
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
            raise ValueError("This review is for a different site, build or write limit.")
        PublisherLogin.resolve(
            reader, create=bool(approval.creates), upload=bool(selection.uploads)
        )
        channel.remaining = request.limit
        channel._approved = {
            (e.page_id or title, e.revision, e.after): e.model
            for title, e in selection.pending.items()
            if e.before != e.after
        }
        channel._build = approval.report["build"]
        channel._uploads = {name: file.sha256 for name, file in selection.uploads.items()}
        channel.publishing = True
        return channel

    def _authorize_edit(self, values: dict) -> None:
        if (
            not self._token
            or not self.remaining
            or values.get("token") != "job"
            or values.get("assert") != "user"
            or values.get("assertuser") != self.account
            or not isinstance(values.get("text"), str)
        ):
            raise ValueError("This Wiki edit was not approved.")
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
        after = content_digest(values["text"])
        if values.get("nocreate") == 1 and "title" not in values and "createonly" not in values:
            fields.update(("pageid", "baserevid", "nocreate"))
            target, revision = values.get("pageid"), values.get("baserevid")
        elif values.get("createonly") == 1 and "pageid" not in values and "nocreate" not in values:
            fields.update(("title", "createonly", "contentmodel"))
            target, revision = values.get("title"), 0
        else:
            raise ValueError("Expected a revision-pinned edit or an approved creation.")
        if not isinstance(target, (str, int)) or not isinstance(revision, int):
            raise ValueError("Invalid target or base revision.")
        key = (target, revision, after)
        if (
            values.keys() - fields
            or key not in self._approved
            or (not key[1] and values.get("contentmodel") != self._approved[key])
        ):
            raise ValueError("This change does not match the confirmed review.")
        del self._approved[key]
        self.remaining -= 1

    def exchange(self, method: str, values: dict) -> dict:
        if self.reader.closed:
            raise ValueError("Wiki session ended. Sign in again in Settings → Wiki account.")
        if method == "session":
            return {
                "account": self.account,
                "title_limit": self.reader.title_limit,
                "game": self.reader.game,
            }
        if (
            method == "image"
            and set(values) == {"url", "expected"}
            and all(isinstance(v, str) for v in values.values())
        ):
            with self.reader.asset_session() as api:
                data = api.image_bytes(values["url"], values["expected"])
            return {"png": base64.b64encode(data).decode("ascii")}
        if method == "upload" and self.publishing and self._token and self.remaining:
            name = values.get("filename")
            if (
                name in self._uploads
                and values.get("build") == self._build
                and values.get("token") == "job"
                and isinstance(values.get("png"), str)
            ):
                data = base64.b64decode(values["png"], validate=True)
                if sha256(data).hexdigest() == self._uploads[name]:
                    del self._uploads[name]
                    self.remaining -= 1
                    with self.reader.asset_session() as api:
                        if api.reader_name != self.account:
                            raise ValueError("Wiki account changed. Confirm again.")
                        if api.account != self.account or api.csrf != self._token:
                            raise ValueError("Wiki session changed. Confirm again.")
                        api.upload_png(name, data, self._build)
                    return {}
            raise ValueError("This file does not match the confirmed review.")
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
                        raise ValueError("Wiki account changed. Confirm again.")
                    api.enable_edits()
                    self._token = api.csrf
                return {
                    "query": {"userinfo": {"name": self.account}, "tokens": {"csrftoken": "job"}}
                }
        elif method == "POST":
            # A reader can verify a stored revision, never submit preview text or edits.
            if action == "parse" and (
                self.publishing
                or (
                    type(values.get("oldid")) is int
                    and values["oldid"] > 0
                    and values.keys() <= {"action", "oldid", "disableeditsection", "prop"}
                )
            ):
                return self.reader.request(method, values, publishing=self.publishing)
            if self.publishing and action == "edit":
                self._authorize_edit(values)
                return self.reader.request(
                    method, {**values, "token": self._token}, publishing=True
                )
        raise ValueError("This Wiki request was not approved for this task.")

    def _reply(self, packet: bytes) -> bytes:
        try:
            method, values = json.loads(packet)
            if not isinstance(values, dict) or not all(
                type(v) in (str, int) for v in values.values()
            ):
                raise ValueError("Invalid Wiki parameters.")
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
        if not self.publishing:
            read_stop.set(stop)
        try:
            while packet := await stream.readline():
                # Keep network waits and large revision encodes off the UI loop.
                writer.write(await asyncio.to_thread(self._reply, packet))
                await writer.drain()
        except (OSError, ValueError):
            # A stopped job can close the socket at any point in a frame.
            pass
        finally:
            stop.set()
            writer.close()
            with suppress(OSError):
                await writer.wait_closed()

    async def spawn(
        self, *args, env: dict, **kwargs
    ) -> tuple[asyncio.subprocess.Process, asyncio.Task]:
        parent, child = socket.socketpair()
        try:
            with child:
                if sys.platform == "win32":
                    # Windows socket duplication needs the destination process id.
                    env[CHANNEL] = "shared"
                    kwargs["stdin"] = asyncio.subprocess.PIPE
                else:
                    env[CHANNEL] = str(child.fileno())
                    kwargs["pass_fds"] = (child.fileno(),)
                process = await asyncio.create_subprocess_exec(*args, env=env, **kwargs)
                if sys.platform == "win32":
                    try:
                        if process.stdin is None:
                            raise RuntimeError("Missing Wiki job bootstrap pipe.")
                        process.stdin.write(child.share(process.pid))
                        process.stdin.close()
                    except Exception:
                        with suppress(ProcessLookupError):
                            process.kill()
                        await process.communicate()
                        raise
            return process, asyncio.create_task(self.serve(parent))
        except BaseException:
            parent.close()
            raise
