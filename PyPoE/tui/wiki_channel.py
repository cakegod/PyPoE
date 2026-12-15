"""Serve one isolated CLI job over an inherited socket, never a listening port."""

import asyncio
import json
import socket
import sys
from contextlib import suppress

from PyPoE.tui.session import ReaderLogin
from PyPoE.wiki.poe2.publishing.job_api import CHANNEL, MAX_REQUEST
from PyPoE.wiki.poe2.publishing.update_api import WikiRefusal


class WikiChannel:
    def __init__(self, reader: ReaderLogin, *, limit: int = 0, create: bool = False) -> None:
        if reader.closed or not reader.api or not reader.api.reader_name:
            raise ValueError("Wiki session ended. Sign in again in Settings → Wiki account.")
        self.reader = reader
        self.account = reader.api.reader_name
        self.publishing = limit > 0
        self.remaining = limit
        self.create = create
        self._token = ""

    def exchange(self, method: str, values: dict) -> dict:
        if self.reader.closed:
            raise ValueError("Wiki session ended. Sign in again in Settings → Wiki account.")
        if method == "session":
            return {"account": self.account, "title_limit": self.reader.title_limit}
        action = values.get("action")
        if method == "GET" and action in {"query", "cargoquery", "parse", "expandtemplates"}:
            if "meta" not in values:
                return self.reader.request(method, values, publishing=self.publishing)
            if self.publishing and values == {
                "action": "query",
                "meta": "tokens|userinfo",
                "assert": "user",
            }:
                # Only the confirmed writer's enable_edits step can arm this channel.
                query = self.reader.request(method, values, publishing=True)["query"]
                csrf = query["tokens"]["csrftoken"]
                if query["userinfo"]["name"] != self.account or not csrf or csrf == "+\\":
                    raise ValueError("Could not establish an authenticated wiki session")
                self._token = csrf
                return {
                    "query": {"userinfo": {"name": self.account}, "tokens": {"csrftoken": "job"}}
                }
        elif (
            method == "POST"
            and action == "edit"
            and self.remaining > 0
            and self._token
            and values.get("assert") == "user"
            and values.get("assertuser") == self.account
            and values.get("token") == "job"
            and (
                (values.get("nocreate") == 1 and values.get("pageid") and values.get("baserevid"))
                or (self.create and values.get("createonly") == 1 and values.get("title"))
            )
        ):
            self.remaining -= 1
            return self.reader.request(method, {**values, "token": self._token}, publishing=True)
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
        try:
            while packet := await stream.readline():
                # Keep network waits and large revision encodes off the UI loop.
                writer.write(await asyncio.to_thread(self._reply, packet))
                await writer.drain()
        except (OSError, ValueError):
            # A stopped job can close the socket at any point in a frame.
            pass
        finally:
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
