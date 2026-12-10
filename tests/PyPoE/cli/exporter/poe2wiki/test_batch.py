from argparse import ArgumentParser, Namespace
from types import SimpleNamespace

import pytest

from PyPoE.cli.exporter.poe2wiki import all as batch


@pytest.fixture
def run_batch(monkeypatch, tmp_path):
    monkeypatch.setenv("PYPOE2_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(batch, "release_memory", lambda **kwargs: None)

    def run(*builders, fail_fast=False):
        monkeypatch.setattr(batch, "BUILDERS", builders)
        command = batch.AllCommandHandler(ArgumentParser().add_subparsers())
        return command.run(Namespace(wiki_titles=None, fail_fast=fail_fast))

    return run


def test_runs_builder_with_empty_table_and_reports_zero_pages(run_batch, capsys):
    class Empty:
        def __init__(self, **kwargs):
            self.rr = {"Table.dat": SimpleNamespace(table_data=[])}

        def by_rowid(self, args):
            pytest.fail("empty table should not need a chunk")

    assert run_batch(batch.Builder("empty", Empty, "by_rowid", 2, "Table.dat")) == 0
    out = capsys.readouterr().out
    assert "empty" in out
    assert "Not run: empty" not in out
    assert "Builder empty failed" not in out


@pytest.mark.parametrize("error", [FileNotFoundError("required table"), ValueError("bad header")])
def test_required_table_lookup_error_fails_batch(run_batch, capsys, error):
    class Unreadable:
        def __init__(self, **kwargs):
            self.rr = self

        def __getitem__(self, name):
            raise error

    assert run_batch(batch.Builder("required", Unreadable, "by_rowid", 2, "Table.dat")) == 1
    assert f"Builder required failed: {type(error).__name__}: {error}" in capsys.readouterr().out


def test_absent_optional_snapshot_is_reported_as_not_run(run_batch, tmp_path, capsys):
    path = tmp_path / "missing.json"
    builder = batch.Builder("uniques", None, "all", required_file=path)
    assert run_batch(builder) == 0
    assert f"Not run: uniques (missing data file {path})" in capsys.readouterr().out


@pytest.mark.parametrize("fail_fast", [False, True])
def test_render_failure_returns_nonzero_and_obeys_fail_fast(run_batch, capsys, fail_fast):
    calls = []

    def broken_page():
        raise ValueError("bad page")

    class Broken:
        def __init__(self, **kwargs):
            self.rr = {"Table.dat": SimpleNamespace(table_data=[0, 1, 2])}

        def by_rowid(self, args):
            calls.append((args.start, args.end))
            return [{"text": broken_page if args.start == 0 else "OK"}]

    class Next:
        def __init__(self, **kwargs):
            calls.append("next")

        def run(self, args):
            return []

    assert (
        run_batch(
            batch.Builder("broken", Broken, "by_rowid", 2, "Table.dat"),
            batch.Builder("next", Next, "run"),
            fail_fast=fail_fast,
        )
        == 1
    )
    assert "Failed to render a page: bad page" in capsys.readouterr().out
    assert calls == ([(0, 2)] if fail_fast else [(0, 2), (2, 3), "next"])
