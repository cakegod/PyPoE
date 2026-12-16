"""Real, controlled children exercise both pipe drains and cancellation."""

import asyncio
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

from PyPoE.tui import runner
from PyPoE.wiki.poe2.publishing.job_api import CHANNEL


def test_runner_uses_this_package_even_in_another_checkout(tmp_path, monkeypatch):
    spoof = tmp_path / "PyPoE"
    spoof.mkdir()
    (spoof / "__main__.py").write_text("raise SystemExit(51)")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    result = asyncio.run(runner.run_cli(("--version",)))
    assert result.returncode == 0 and result.stdout.startswith(b"PyPoE ")


def test_process_gets_literal_argv_and_bounded_separate_streams(monkeypatch):
    spawn = asyncio.create_subprocess_exec
    operand = "--it's [literal]; $HOME"
    program = """
import sys
assert sys.stdin.read() == ""
sys.stdout.buffer.write(sys.argv[1].encode() + b'O' * 300000)
sys.stderr.buffer.write(b'E' * 300000)
sys.exit(2)
"""

    async def child(*args, **kwargs):
        assert args[0] == sys.executable
        assert args[-5:] == ("-m", "PyPoE", "find-test", "--", operand)
        assert Path(kwargs["cwd"]) == Path(runner.__file__).resolve().parents[2]
        return await spawn(sys.executable, "-B", "-c", program, args[-1], **kwargs)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", child)
    result = asyncio.run(runner.run_cli(("find-test", "--", operand)))
    assert result.returncode == 2
    assert result.stdout == operand.encode().ljust(runner.LIMIT + 1, b"O")
    assert result.stderr == b"E" * (runner.LIMIT + 1)


def test_cancel_reaps_the_child(monkeypatch):
    spawn = asyncio.create_subprocess_exec
    children = []

    async def exercise():
        started = asyncio.Event()

        async def child(*args, **kwargs):
            process = await spawn(sys.executable, "-c", "import time; time.sleep(20)", **kwargs)
            children.append(process)
            started.set()
            return process

        monkeypatch.setattr(asyncio, "create_subprocess_exec", child)
        job = asyncio.create_task(runner.run_cli(("find-test",)))
        await asyncio.wait_for(started.wait(), timeout=5)
        job.cancel()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(job, timeout=5)
        assert children[0].returncode is not None

    asyncio.run(exercise())


def test_bundled_child_has_no_credentials_or_profile_and_data_overrides(monkeypatch, tmp_path):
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

    async def child(*args, **kwargs):
        return await spawn(
            sys.executable, "-B", "-E", "-c", program, str(tmp_path), *blocked, **kwargs
        )

    monkeypatch.setattr(asyncio, "create_subprocess_exec", child)
    assert asyncio.run(runner.run_cli(("find-test",))) == runner.Result(0, b"", b"")


def test_cancel_waits_for_a_durable_child_to_finish(monkeypatch, tmp_path):
    target = tmp_path / "completed"
    spawn = asyncio.create_subprocess_exec
    program = """
import sys
from pathlib import Path
from unittest.mock import Mock
assert sys.stdin.buffer.read() == b"finish"
Path(sys.argv[1]).write_bytes(b"complete")
"""

    async def exercise():
        started = asyncio.Event()
        children = []

        async def child(*args, **kwargs):
            kwargs["stdin"] = asyncio.subprocess.PIPE
            process = await spawn(sys.executable, "-B", "-c", program, str(target), **kwargs)
            children.append(process)
            started.set()
            return process

        monkeypatch.setattr(asyncio, "create_subprocess_exec", child)
        job = asyncio.create_task(runner.run_cli(("save-test",), durable=True))
        await asyncio.wait_for(started.wait(), timeout=5)
        job.cancel()
        await asyncio.sleep(0)
        process = children[0]
        process.stdin.write(b"finish")
        process.stdin.close()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(job, timeout=5)
        assert process.returncode == 0 and target.read_bytes() == b"complete"

    asyncio.run(exercise())


def test_progress_survives_fragmentation_and_full_diagnostics():
    async def exercise():
        stream = asyncio.StreamReader()
        events = []
        token = runner.progress_listener.set(events.append)
        try:
            job = asyncio.create_task(runner._diagnostics(stream, 8, "test"))
            for char in b'warning!!\x1etest:{"phase":"Checking","done":4,"total":5}\r\n':
                stream.feed_data(bytes([char]))
                await asyncio.sleep(0)
            stream.feed_eof()
            assert await job == b"warning!!"
            assert events == [runner.Progress("Checking", 4, 5)]
        finally:
            runner.progress_listener.reset(token)

    asyncio.run(exercise())


def test_real_build_child_reports_progress_without_polluting_stderr(tmp_path):
    async def exercise():
        events = []
        token = runner.progress_listener.set(events.append)
        try:
            result = await runner.run_cli(
                ("build", "verify", "--offline", "--patch", "1.2.3", "--cache-dir", str(tmp_path))
            )
            assert result.returncode and b"incomplete" in result.stderr
            assert b"\x1e" not in result.stderr
            assert runner.Progress("Reading manifest") in events
        finally:
            runner.progress_listener.reset(token)

    asyncio.run(exercise())


def test_reader_login_only_passes_separate_credentials_to_live_preview(monkeypatch):
    async def record(argv, durable, environment):
        assert "PYPOE_BOT_PASSWORD" not in environment
        assert "PYPOE_READ_PASSWORD" not in environment
        return runner.Result(0, b"", b"")

    monkeypatch.setattr(runner, "_run", record)
    args = ("release", "preview", "--live")
    assert asyncio.run(runner.run_cli(args)).returncode == 0
    with pytest.raises(ValueError, match="Wiki account"):
        asyncio.run(runner.run_cli((*args, "--login-reader")))
    assert asyncio.run(runner.run_cli(("find-test", "--login-reader"))).returncode == 0


def test_explicit_stop_reaps_unresponsive_durable_preview(monkeypatch, tmp_path):
    spawn = asyncio.create_subprocess_exec
    ready = tmp_path / "ready"
    children = []
    program = """
import signal, sys, time
from pathlib import Path
from unittest.mock import Mock
signal.signal(signal.SIGINT, signal.SIG_IGN)
Path(sys.argv[1]).touch()
time.sleep(30)
"""

    async def child(*args, **kwargs):
        process = await spawn(sys.executable, "-c", program, str(ready), **kwargs)
        children.append(process)
        return process

    async def exercise():
        monkeypatch.setattr(asyncio, "create_subprocess_exec", child)
        job = asyncio.create_task(runner.run_cli(("release", "preview", "--live"), durable=True))
        async with asyncio.timeout(5):
            while not ready.exists():
                await asyncio.sleep(0.01)
        runner.stop_progress(job)
        runner.stop_progress(job)
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(job, timeout=5)
        assert children[0].returncode is not None

    asyncio.run(exercise())


def test_session_reader_is_only_given_to_live_reader_child(monkeypatch):
    from PyPoE.tui.session import ReaderLogin

    spawn = asyncio.create_subprocess_exec
    reader = ReaderLogin("Test@Reader", "test-generated-secret", 500, api=Mock(reader_name="Test"))
    seen = []

    async def child(*args, **kwargs):
        assert reader.password not in args and reader.user not in args
        env = kwargs["env"]
        assert not {"PYPOE_READ_USER", "PYPOE_READ_PASSWORD"}.intersection(env)
        seen.append(CHANNEL in env)
        return await spawn(sys.executable, "-c", "pass", **kwargs)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", child)
    live = ("release", "preview", "--live")
    asyncio.run(runner.run_cli((*live, "--login-reader"), reader=reader))
    asyncio.run(runner.run_cli(live, reader=reader))
    asyncio.run(runner.run_cli(("release", "publish"), reader=reader))
    audit = ("wiki", "audit", "--live", "--login-reader")
    asyncio.run(runner.run_cli(audit, reader=reader))
    asyncio.run(runner.run_cli((*audit, "--wiki-snapshot", "local"), reader=reader))
    asyncio.run(runner.run_cli((*audit, "--offline"), reader=reader))
    assert seen == [True, False, False, True, False, False]


def test_confirmed_publication_uses_displayed_bot_only(monkeypatch, tmp_path):
    from hashlib import sha256

    from PyPoE.cli.contract import release_preview, release_publish
    from PyPoE.tui.session import PublisherLogin, ReaderLogin

    monkeypatch.delenv("PYPOE_BOT_USER", raising=False)
    monkeypatch.delenv("PYPOE_BOT_PASSWORD", raising=False)
    reader = ReaderLogin(
        "Test@Editor",
        "generated-test-password",
        500,
        frozenset({"edit"}),
        api=Mock(reader_name="Test"),
    )
    with pytest.raises(ValueError, match="cannot create"):
        PublisherLogin.resolve(reader, create=True)
    publisher = PublisherLogin.resolve(reader, create=False)
    assert reader.password not in repr(publisher)
    monkeypatch.setenv("PYPOE_BOT_USER", "Other@Bot")
    monkeypatch.setenv("PYPOE_BOT_PASSWORD", "other-test-password")
    assert PublisherLogin.resolve(reader, create=False) == publisher
    with pytest.raises(ValueError, match="Wiki account"):
        PublisherLogin.resolve(None, create=False)
    preview = release_preview(
        "area", patch="1.0.0.2.8", data_dir=tmp_path, state_dir=tmp_path, live=True
    )
    approved = tmp_path / "approved"
    approved.write_bytes(
        b'{"topic":"areas","title":"Town","page_id":42,"revision":7,"before":"a","after":"b"}\n'
    )
    request = release_publish(
        preview,
        reviewed=approved,
        digest=sha256(approved.read_bytes()).hexdigest(),
        limit=2,
        create=False,
    )
    spawn = asyncio.create_subprocess_exec

    async def child(*args, **kwargs):
        assert reader.password not in args and publisher.user not in args
        env = kwargs["env"]
        assert "PYPOE_READ_PASSWORD" not in env
        assert "PYPOE_BOT_USER" not in env and "PYPOE_BOT_PASSWORD" not in env
        assert CHANNEL in env
        return await spawn(sys.executable, "-c", program, **kwargs)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", child)
    program = """
from types import SimpleNamespace
from PyPoE.wiki.poe2.publishing.job_api import JobAPI
from PyPoE.wiki.poe2.publishing.release.writer import ReleaseWriter
from PyPoE.wiki.poe2.publishing.update_api import Snapshot, WikiRefusal
api = JobAPI.inherited()
writer = ReleaseWriter(api, SimpleNamespace(publish=True, metadata={}), lambda: 1/0)
writer.sign_in_for_checks()
assert not api.csrf
assert api._request('POST', action='parse', text='example') == {'parse': {}}
writer.authenticate()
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
except WikiRefusal as exc:
    assert exc.code == 'editconflict'
else:
    raise AssertionError('lost refusal')
try:
    api.save(base, 'b', 'test')
except ValueError as exc:
    assert 'confirmed review' in str(exc)
else:
    raise AssertionError('repeated edit')
"""
    from PyPoE.wiki.poe2.publishing.update_api import WikiAPI, WikiRefusal

    reader.api._reader = "Test"
    reader.api.enable_edits.side_effect = lambda: WikiAPI.enable_edits(reader.api)
    reader.api._request.side_effect = [
        {"parse": {}},
        {"query": {"userinfo": {"name": "Test"}, "tokens": {"csrftoken": "local-only"}}},
        WikiRefusal("editconflict", "Changed"),
    ]
    result = asyncio.run(runner.run_publication(request, publisher))
    assert result.returncode == 0, result.stderr
    assert reader.api._request.call_count == 3
    assert reader.api._request.call_args.kwargs.get("token") == "local-only"
    approved.write_bytes(b" " + approved.read_bytes())
    with pytest.raises(ValueError, match="file changed"):
        asyncio.run(runner.run_publication(request, publisher))
