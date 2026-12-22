"""Real, controlled children exercise both pipe drains and cancellation."""

import asyncio
import sys
import time
from collections.abc import Callable, Coroutine
from pathlib import Path
from typing import TYPE_CHECKING, TypedDict, Unpack, cast
from unittest.mock import Mock

import pytest

from pypoe.support.progress import Progress
from pypoe.tui import runner
from pypoe.tui.calls import write_bytes, write_text
from pypoe.tui.session import ReaderLogin
from pypoe.wiki.job_api import CHANNEL
from pypoe.wiki.sites import POE2
lazy from tests._native import Native

from .helpers import attr, set_attr

if TYPE_CHECKING:
    from collections.abc import Mapping


type _ProgressDiagnostics = Callable[
    [asyncio.StreamReader, int, str], Coroutine[object, object, bytes]
]

_USAGE_ERROR = 2
_EXPECTED_REQUEST_COUNT = 3


class _SpawnKwargs(TypedDict, total=False):
    cwd: Path
    env: dict[str, str]
    stdin: int
    stdout: int
    stderr: int


@pytest.mark.shared_native
async def test_runner_uses_this_package_even_in_another_checkout(
    native: Native | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spoof = tmp_path / "pypoe"
    spoof.mkdir()
    write_text(spoof / "__main__.py", "raise SystemExit(51)")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    result = await runner.run_cli(("--version",))
    assert result.returncode == 0
    assert result.stdout.startswith(b"PyPoE ")
    if native is not None:
        assert native("runner.cli", ["--version"]) == [0, result.stdout.decode(), "", []]


@pytest.mark.shared_native
async def test_process_gets_literal_argv_and_bounded_separate_streams(
    native: Native | None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spawn = asyncio.create_subprocess_exec
    operand = "--it's [literal]; $HOME"
    program = """
import sys
assert sys.stdin.read() == ""
sys.stdout.buffer.write(sys.argv[1].encode() + b'O' * 300000)
sys.stderr.buffer.write(b'E' * 300000)
sys.exit(2)
"""

    async def child(*args: str, **kwargs: Unpack[_SpawnKwargs]) -> asyncio.subprocess.Process:
        assert args[0] == sys.executable
        assert args[-5:] == ("-m", "pypoe", "find-test", "--", operand)
        cwd = kwargs.get("cwd")
        assert cwd is not None
        assert _as_path(cwd) == _CHECKOUT
        return await spawn(sys.executable, "-B", "-c", program, args[-1], **kwargs)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", child)
    result = await runner.run_cli(("find-test", "--", operand))
    assert result.returncode == _USAGE_ERROR
    assert result.stdout == operand.encode().ljust(runner.LIMIT + 1, b"O")
    assert result.stderr == b"E" * (runner.LIMIT + 1)
    if native is not None:
        from tests._native import _transport

        assert native(
            "runner.child",
            [sys.executable, "-B", "-c", program, operand],
            runner.LIMIT,
            False,
            "",
            None,
        ) == _transport([_USAGE_ERROR, result.stdout, result.stderr])


@pytest.mark.shared_native
async def test_cancel_reaps_the_child(
    native: Native | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    spawn = asyncio.create_subprocess_exec
    children: list[asyncio.subprocess.Process] = []

    started = asyncio.Event()

    async def child(*args: str, **kwargs: Unpack[_SpawnKwargs]) -> asyncio.subprocess.Process:
        del args
        process = await spawn(sys.executable, "-c", "import time; time.sleep(20)", **kwargs)
        children.append(process)
        started.set()
        return process

    monkeypatch.setattr(asyncio, "create_subprocess_exec", child)
    job = asyncio.create_task(runner.run_cli(("find-test",)))
    assert await asyncio.wait_for(started.wait(), timeout=5)
    assert job.cancel()
    with pytest.raises(asyncio.CancelledError):
        assert (await asyncio.wait_for(job, timeout=5)).returncode >= 0
    assert children[0].returncode is not None
    if native is not None:
        assert native(
            "runner.cancel",
            [sys.executable, "-c", "import time; time.sleep(20)"],
            False,
            False,
            None,
            None,
        ) == [True, True]


@pytest.mark.shared_native
async def test_bundled_child_has_no_credentials_or_profile_and_data_overrides(
    native: Native | None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    blocked = (
        "PYPOE_BOT_USER",
        "PYPOE_BOT_PASSWORD",
        "PYPOE_DATA_DIR",
        "PYPOE2_DATA_DIR",
        "PYPOE_ALL_DEBUG",
        "PYTHONPATH",
        "HOME",
        "USERPROFILE",
        "APPDATA",
        "UNRELATED_TOKEN",
    )
    for key in blocked:
        monkeypatch.setenv(key, "synthetic-only")
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    spawn = asyncio.create_subprocess_exec
    # Observe only key presence in a real child, never private values.
    program = """
import os, sys
assert os.environ["TMPDIR"] == sys.argv[1]
assert not any(key in os.environ for key in sys.argv[2:])
"""

    async def child(*_args: str, **kwargs: Unpack[_SpawnKwargs]) -> asyncio.subprocess.Process:
        return await spawn(
            sys.executable, "-B", "-E", "-c", program, str(tmp_path), *blocked, **kwargs
        )

    monkeypatch.setattr(asyncio, "create_subprocess_exec", child)
    assert (await runner.run_cli(("find-test",))) == runner.Result(0, b"", b"")
    if native is not None:
        assert native(
            "runner.child",
            [sys.executable, "-B", "-E", "-c", program, str(tmp_path), *blocked],
            runner.LIMIT,
            False,
            "",
            None,
        ) == [0, "", ""]


@pytest.mark.shared_native
async def test_cancel_waits_for_a_durable_child_to_finish(
    native: Native | None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    target = tmp_path / "completed"
    spawn = asyncio.create_subprocess_exec
    program = """
import sys
from pathlib import Path
from unittest.mock import Mock
assert sys.stdin.buffer.read() == b"finish"
Path(sys.argv[1]).write_bytes(b"complete")
"""

    started = asyncio.Event()
    children: list[asyncio.subprocess.Process] = []

    async def child(*args: str, **kwargs: Unpack[_SpawnKwargs]) -> asyncio.subprocess.Process:
        del args
        kwargs["stdin"] = asyncio.subprocess.PIPE
        process = await spawn(sys.executable, "-B", "-c", program, str(target), **kwargs)
        children.append(process)
        started.set()
        return process

    monkeypatch.setattr(asyncio, "create_subprocess_exec", child)
    job = asyncio.create_task(runner.run_cli(("save-test",), durable=True))
    assert await asyncio.wait_for(started.wait(), timeout=5)
    assert job.cancel()
    await asyncio.sleep(0)
    process = children[0]
    assert process.stdin is not None
    process.stdin.write(b"finish")
    process.stdin.close()
    with pytest.raises(asyncio.CancelledError):
        assert (await asyncio.wait_for(job, timeout=5)).returncode >= 0
    assert process.returncode == 0
    assert target.read_bytes() == b"complete"
    if native is not None:
        out = tmp_path / "native"
        assert native(
            "runner.cancel",
            [sys.executable, "-B", "-c", program, str(out)],
            True,
            False,
            "finish",
            None,
        ) == [False, True]
        assert out.read_bytes() == b"complete"


@pytest.mark.shared_native
async def test_progress_survives_fragmentation_and_full_diagnostics(native: Native | None) -> None:
    stream = asyncio.StreamReader()
    events: list[Progress] = []
    token = runner.progress_listener.set(events.append)
    try:
        diagnostics = cast("_ProgressDiagnostics", attr(runner, "_diagnostics"))
        job = asyncio.create_task(diagnostics(stream, 8, "test"))
        for char in b'warning!!\x1etest:{"phase":"Checking","done":4,"total":5}\r\n':
            stream.feed_data(bytes([char]))
            await asyncio.sleep(0)
        stream.feed_eof()
        assert await job == b"warning!!"
        assert events == [Progress("Checking", 4, 5)]
    finally:
        runner.progress_listener.reset(token)
    if native is not None:
        assert native(
            "runner.progress",
            8,
            "test",
            list(b'warning!!\x1etest:{"phase":"Checking","done":4,"total":5}\r\n'),
        ) == ["warning!!", [["Checking", 4, 5]]]


@pytest.mark.shared_native
async def test_real_build_child_reports_progress_without_polluting_stderr(
    native: Native | None, tmp_path: Path
) -> None:
    events: list[Progress] = []
    token = runner.progress_listener.set(events.append)
    try:
        result = await runner.run_cli(
            ("build", "verify", "--offline", "--patch", "1.2.3", "--cache-dir", str(tmp_path))
        )
        assert result.returncode
        assert b"incomplete" in result.stderr
        assert b"\x1e" not in result.stderr
        assert Progress("Reading manifest") in events
    finally:
        runner.progress_listener.reset(token)
    if native is not None:
        status = native(
            "runner.cli",
            ["build", "verify", "--offline", "--patch", "1.2.3", "--cache-dir", str(tmp_path)],
        )
        assert isinstance(status, list)
        assert status[0]
        assert "incomplete" in str(status[2])
        assert "\x1e" not in str(status[2])
        assert "Reading manifest" in str(status[3])


@pytest.mark.shared_native
async def test_reader_login_only_passes_separate_credentials_to_live_preview(
    native: Native | None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def record(
        argv: tuple[str, ...], durable: object, environment: Mapping[str, str]
    ) -> runner.Result:
        del argv, durable
        await asyncio.sleep(0)
        assert "PYPOE_BOT_PASSWORD" not in environment
        assert "PYPOE_READ_PASSWORD" not in environment
        return runner.Result(0, b"", b"")

    monkeypatch.setattr(runner, "_run", record)
    args = ("wiki", "compare", "--live")
    assert (await runner.run_cli(args)).returncode == 0
    with pytest.raises(ValueError, match="Wiki account"):
        assert (await runner.run_cli((*args, "--login-reader"))).returncode >= 0
    assert (await runner.run_cli(("find-test", "--login-reader"))).returncode == 0
    if native is not None:
        assert native("runner.reader", args, False) == [False, []]
        assert "Wiki account" in native.reject("runner.reader", [*args, "--login-reader"], False)
        assert native("runner.reader", ["find-test", "--login-reader"], False) == [False, []]


@pytest.mark.shared_native
async def test_explicit_stop_reaps_unresponsive_durable_preview(
    native: Native | None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    spawn = asyncio.create_subprocess_exec
    ready = tmp_path / "ready"
    children: list[asyncio.subprocess.Process] = []
    program = """
import signal, sys, time
from pathlib import Path
from unittest.mock import Mock
signal.signal(signal.SIGINT, signal.SIG_IGN)
Path(sys.argv[1]).touch()
time.sleep(30)
"""

    async def child(*args: str, **kwargs: Unpack[_SpawnKwargs]) -> asyncio.subprocess.Process:
        del args
        process = await spawn(sys.executable, "-c", program, str(ready), **kwargs)
        children.append(process)
        return process

    monkeypatch.setattr(asyncio, "create_subprocess_exec", child)
    job = asyncio.create_task(runner.run_cli(("wiki", "compare", "--live"), durable=True))
    await asyncio.wait_for(asyncio.to_thread(_wait_for_path, ready), timeout=5)
    runner.stop_progress(cast("asyncio.Task[None]", job))
    runner.stop_progress(cast("asyncio.Task[None]", job))
    with pytest.raises(asyncio.CancelledError):
        assert (await asyncio.wait_for(job, timeout=5)).returncode >= 0
    assert children[0].returncode is not None
    if native is not None:
        marker = tmp_path / "native"
        assert native(
            "runner.cancel",
            [sys.executable, "-c", program, str(marker)],
            True,
            True,
            None,
            str(marker),
        ) == [True, True]
        assert marker.exists()


@pytest.mark.shared_native
async def test_session_reader_is_only_given_to_live_reader_child(
    native: Native | None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spawn = asyncio.create_subprocess_exec
    reader = ReaderLogin(
        "Test@Reader", "test-generated-secret", 500, api=Mock(reader_name="Test", site=POE2)
    )
    seen: list[bool] = []

    async def child(*args: str, **kwargs: Unpack[_SpawnKwargs]) -> asyncio.subprocess.Process:
        assert reader.password not in args
        assert reader.user not in args
        env = kwargs.get("env")
        assert env is not None
        assert not {"PYPOE_READ_USER", "PYPOE_READ_PASSWORD"}.intersection(env)
        seen.append(CHANNEL in env)
        return await spawn(sys.executable, "-c", "pass", **kwargs)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", child)
    live = ("wiki", "compare", "--live")
    assert (await runner.run_cli((*live, "--login-reader"), reader=reader)).returncode == 0
    assert (await runner.run_cli(live, reader=reader)).returncode == 0
    assert (await runner.run_cli(("wiki", "publish"), reader=reader)).returncode == 0
    audit = ("wiki", "audit", "--live", "--login-reader")
    assert (await runner.run_cli(audit, reader=reader)).returncode == 0
    assert (
        await runner.run_cli((*audit, "--wiki-snapshot", "local"), reader=reader)
    ).returncode == 0
    assert (await runner.run_cli((*audit, "--offline"), reader=reader)).returncode == 0
    verify = ("wiki", "verify", "publication", "--login-reader")
    assert (await runner.run_cli(verify, reader=reader)).returncode == 0
    assert (await runner.run_cli((*verify, "--offline"), reader=reader)).returncode == 0
    assert seen == [True, False, False, True, False, False, True, False]
    if native is not None:
        for args, enabled in zip(
            [
                (*live, "--login-reader"),
                live,
                ("wiki", "publish"),
                audit,
                (*audit, "--wiki-snapshot", "local"),
                (*audit, "--offline"),
                verify,
                (*verify, "--offline"),
            ],
            seen,
            strict=True,
        ):
            assert native("runner.reader", args, True) == [enabled, []]


@pytest.mark.shared_native
async def test_confirmed_publication_uses_displayed_bot_only(
    native: Native | None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:

    from pypoe.tui.session import PublisherLogin, ReaderLogin
    from pypoe.wiki.api import WikiAPI
    from pypoe.wiki.contract import release_preview

    from . import approved_request, typed_mock

    monkeypatch.delenv("PYPOE_BOT_USER", raising=False)
    monkeypatch.delenv("PYPOE_BOT_PASSWORD", raising=False)
    api = typed_mock(Mock(reader_name="Test", site=POE2))
    reader = ReaderLogin(
        "Test@Editor",
        "generated-test-password",
        500,
        frozenset({"edit"}),
        api=cast("WikiAPI", cast("object", api)),
    )
    with pytest.raises(ValueError, match="cannot create"):
        assert not PublisherLogin.resolve(reader, create=True).reader.closed
    publisher = PublisherLogin.resolve(reader, create=False)
    assert reader.password not in repr(publisher)
    monkeypatch.setenv("PYPOE_BOT_USER", "Other@Bot")
    monkeypatch.setenv("PYPOE_BOT_PASSWORD", "other-test-password")
    assert PublisherLogin.resolve(reader, create=False) == publisher
    with pytest.raises(ValueError, match="Wiki account"):
        assert not PublisherLogin.resolve(None, create=False).reader.closed
    preview = release_preview(
        "area", patch="1.0.0.2.8", data_dir=tmp_path, state_dir=tmp_path, live=True
    )
    request = approved_request(preview)
    approved = request.approval
    spawn = asyncio.create_subprocess_exec

    async def child(*args: str, **kwargs: Unpack[_SpawnKwargs]) -> asyncio.subprocess.Process:
        assert reader.password not in args
        assert publisher.user not in args
        env = kwargs.get("env")
        assert env is not None
        assert "PYPOE_READ_PASSWORD" not in env
        assert "PYPOE_BOT_USER" not in env
        assert "PYPOE_BOT_PASSWORD" not in env
        assert CHANNEL in env
        return await spawn(sys.executable, "-c", program, **kwargs)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", child)
    program = """
from pypoe.wiki.job_api import JobAPI
from pypoe.wiki.api import Snapshot, WikiRefusalError
api = JobAPI.inherited()
assert api.reader_name == "Test"
assert not api.csrf
assert api._request('POST', action='parse', text='example') == {'parse': {}}
api.enable_edits()
assert api.account == 'Test' and api.csrf == 'job'
base = Snapshot('Town', 42, 7, 'a', 'now')
for page, text in [(base,'other'), (Snapshot('New',0,0,'','now'),'b'), (Snapshot('Town',42,8,'a','now'),'b')]:
    try:
        api.save(page, text, 'test')
    except ValueError as exc:
        assert 'confirmed review' in str(exc)
    else:
        raise AssertionError('unreviewed edit')
try:
    api.save(base, 'b', 'test')
except WikiRefusalError as exc:
    assert exc.code == 'editconflict'
else:
    raise AssertionError('lost refusal')
try:
    api.save(base, 'b', 'test')
except ValueError as exc:
    assert 'not approved' in str(exc)
else:
    raise AssertionError('repeated edit')
"""
    from pypoe.wiki.api import WikiRefusalError

    set_attr(api, "_reader", "Test")
    api.enable_edits.side_effect = lambda: WikiAPI.enable_edits(
        cast("WikiAPI", cast("object", api))
    )
    api_request = cast("Mock", attr(api, "_request"))
    api_request.side_effect = [
        {"parse": {}},
        {"query": {"userinfo": {"name": "Test"}, "tokens": {"csrftoken": "local-only"}}},
        WikiRefusalError("editconflict", "Changed"),
    ]
    result = await runner.run_publication(request, publisher)
    assert result.returncode == 0, result.stderr
    assert api_request.call_count == _EXPECTED_REQUEST_COUNT
    assert api_request.call_args.kwargs.get("token") == "local-only"
    if native is not None:
        assert "cannot create" in native.reject("runner.publisher", "Test", ["edit"], True)
        assert "Wiki account" in native.reject("runner.publisher", None, [], False)
        assert native("runner.publisher", "Test", ["edit"], False) == ["Test", []]
        attempts = [
            ["Town", 42, 7, "other"],
            ["New", 0, 0, "b"],
            ["Town", 42, 8, "b"],
            ["Town", 42, 7, "b"],
            ["Town", 42, 7, "b"],
        ]
        assert native(
            "runner.edits", str(approved), request.digest, attempts, ["editconflict"]
        ) == [False, False, False, "editconflict", False]
    write_bytes(approved, b" " + approved.read_bytes())
    if native is not None:
        assert "SHA-256" in native.reject("runner.edits", str(approved), request.digest, [], [])
    with pytest.raises(ValueError, match="SHA-256"):
        assert (await runner.run_publication(request, publisher)).returncode >= 0


_CHECKOUT = Path(runner.__file__).resolve().parents[2]


def _as_path(value: object) -> Path:
    return Path(str(value))


def _wait_for_path(path: Path) -> None:
    deadline = time.monotonic() + 5
    while not path.exists():
        if time.monotonic() >= deadline:
            raise TimeoutError(path)
        time.sleep(0.01)
