from argparse import ArgumentParser, Namespace
from types import SimpleNamespace

import pytest

from PyPoE.cli.exporter.poe2wiki import all as batch
from PyPoE.cli.exporter.poe2wiki.page import PageResult
from PyPoE.cli.exporter.poe2wiki.runner import BatchJob, BuilderCommand


@pytest.fixture
def run_batch(monkeypatch, tmp_path):
    monkeypatch.setenv("PYPOE2_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(batch, "release_memory", lambda **kwargs: None)

    def run(*builders, fail_fast=False):
        wiki_parser = ArgumentParser()
        sub = wiki_parser.add_subparsers()
        jobs = []
        for job, builder, method in builders:
            command = BuilderCommand(builder, getattr(builder, method, None))
            sub.add_parser(job.argv[0]).set_defaults(builder_command=command)
            jobs.append(job)
        command = batch.AllCommandHandler(sub, wiki_parser=wiki_parser, jobs=jobs)
        return command.run(Namespace(wiki_titles=None, fail_fast=fail_fast))

    return run


def test_runs_builder_with_empty_table_and_reports_zero_pages(run_batch, capsys):
    class Empty:
        def __init__(self, **kwargs):
            self.rr = {"Table.dat": SimpleNamespace(table_data=[])}

        def by_rowid(self, args):
            pytest.fail("empty table should not need a chunk")

    assert run_batch((BatchJob("empty", ("empty",), 2, "Table.dat"), Empty, "by_rowid")) == 0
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

    assert (
        run_batch((BatchJob("required", ("required",), 2, "Table.dat"), Unreadable, "by_rowid"))
        == 1
    )
    assert f"Builder required failed: {type(error).__name__}: {error}" in capsys.readouterr().out


def test_absent_optional_snapshot_is_reported_as_not_run(run_batch, tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("PYPOE_ALL_DEBUG", "1")
    monkeypatch.setattr(batch, "release_memory", lambda: pytest.fail("a skipped job has no work"))
    path = tmp_path / "missing.json"
    builder = (BatchJob("uniques", ("uniques",), optional_file=path), None, "all")
    assert run_batch(builder) == 0
    out = capsys.readouterr().out
    assert f"Not run: uniques (missing data file {path})" in out
    assert "START uniques" in out
    assert "TIME uniques" not in out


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
            return [PageResult(broken_page if args.start == 0 else "OK")]

    class Next:
        def __init__(self, **kwargs):
            calls.append("next")

        def run(self, args):
            return []

    assert (
        run_batch(
            (BatchJob("broken", ("broken",), 2, "Table.dat"), Broken, "by_rowid"),
            (BatchJob("next", ("next",)), Next, "run"),
            fail_fast=fail_fast,
        )
        == 1
    )
    assert "Failed to render a page: bad page" in capsys.readouterr().out
    assert calls == ([(0, 2)] if fail_fast else [(0, 2), (2, 3), "next"])


def test_missing_optional_table_is_not_a_failure(run_batch, capsys):
    class Absent:
        def __init__(self, **kwargs):
            self.rr = self

        def __getitem__(self, name):
            raise FileNotFoundError(name)

    job = BatchJob("optional", ("optional",), 2, "Table.dat", optional_table=True)
    assert run_batch((job, Absent, "by_rowid")) == 0
    assert "Not run: optional (optional table Table.dat missing)" in capsys.readouterr().out
