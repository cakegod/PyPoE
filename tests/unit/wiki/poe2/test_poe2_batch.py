import hashlib
import json
from argparse import Namespace
from types import SimpleNamespace

import pytest

from PyPoE.wiki.poe2 import batch as batch
from PyPoE.wiki.poe2.page import PageCandidate, PageResult
from PyPoE.wiki.poe2.runner import BatchJob, BuilderCommand
from PyPoE.wiki.poe2.uniques import UniquesParser


@pytest.fixture
def run_batch(monkeypatch, tmp_path):
    monkeypatch.setenv("PYPOE2_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(batch, "release_memory", lambda **kwargs: None)

    def run(*builders, fail_fast=False):
        command = batch.AllCommandHandler(builders)
        return command.run(Namespace(wiki_titles=None, fail_fast=fail_fast))

    return run


def test_runs_builder_with_empty_table_and_reports_zero_pages(run_batch, capsys):
    class Empty:
        def __init__(self, **kwargs):
            self.rr = {"Table.dat": SimpleNamespace(table_data=[])}

        def by_rowid(self, args):
            pytest.fail("empty table should not need a chunk")

    assert run_batch(BatchJob("empty", BuilderCommand(Empty, Empty.by_rowid), 2, "Table.dat")) == 0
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

        def by_rowid(self, args):
            pytest.fail("failed table lookup should not need a chunk")

    assert (
        run_batch(
            BatchJob("required", BuilderCommand(Unreadable, Unreadable.by_rowid), 2, "Table.dat")
        )
        == 1
    )
    assert f"Builder required failed: {type(error).__name__}: {error}" in capsys.readouterr().err


def test_absent_optional_snapshot_is_reported_as_not_run(run_batch, tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("PYPOE_ALL_DEBUG", "1")
    monkeypatch.setattr(batch, "release_memory", lambda: pytest.fail("a skipped job has no work"))
    path = tmp_path / "missing.json"
    builder = BatchJob(
        "uniques", BuilderCommand(UniquesParser, UniquesParser.all), optional_file=path
    )
    assert run_batch(builder) == 0
    out, err = capsys.readouterr()
    assert f"Not run: uniques (missing data file {path})" in out
    assert "START uniques" in err and "START uniques" not in out
    assert "TIME uniques" not in err + out


@pytest.mark.parametrize("fail_fast", [False, True])
def test_render_failure_returns_nonzero_and_obeys_fail_fast(run_batch, capsys, fail_fast):
    calls = []

    class BrokenPage(PageResult):
        def render(self):
            raise ValueError("bad page")

    class Broken:
        def __init__(self, **kwargs):
            self.rr = {"Table.dat": SimpleNamespace(table_data=[0, 1, 2])}

        def by_rowid(self, args):
            calls.append((args.start, args.end))
            return [BrokenPage("") if args.start == 0 else PageResult("OK")]

    class Next:
        def __init__(self, **kwargs):
            calls.append("next")

        def run(self, args):
            return []

    assert (
        run_batch(
            BatchJob("broken", BuilderCommand(Broken, Broken.by_rowid), 2, "Table.dat"),
            BatchJob("next", BuilderCommand(Next, Next.run)),
            fail_fast=fail_fast,
        )
        == 1
    )
    assert "Failed to render a page: bad page" in capsys.readouterr().err
    assert calls == ([(0, 2)] if fail_fast else [(0, 2), (2, 3), "next"])


def test_missing_optional_table_is_not_a_failure(run_batch, capsys):
    class Absent:
        def __init__(self, **kwargs):
            self.rr = self

        def __getitem__(self, name):
            raise FileNotFoundError(name)

        def by_rowid(self, args):
            pytest.fail("missing optional table should not need a chunk")

    job = BatchJob(
        "optional", BuilderCommand(Absent, Absent.by_rowid), 2, "Table.dat", optional_table=True
    )
    assert run_batch(job) == 0
    assert "Not run: optional (optional table Table.dat missing)" in capsys.readouterr().out


def test_batch_hashes_the_exact_stream_written_to_disk(run_batch, tmp_path, capsys):
    class Source:
        def __init__(self, **kwargs):
            pass

        def build(self, args):
            yield PageResult("ü", candidates=(PageCandidate("é"), PageCandidate("Skill:Test")))

    job = BatchJob("unicode", BuilderCommand(Source, Source.build))
    output = tmp_path / "output"
    args = Namespace(wiki_titles=None, output_dir=output, fail_fast=True)
    with batch.capture_pages() as digest:
        assert batch.AllCommandHandler([job]).run(args) == 0
    stream = (output / "pages.stream").read_bytes()
    assert digest.pages == 2
    assert digest.byte_count == len(stream)
    assert digest.sha256 == hashlib.sha256(stream).hexdigest()
    assert (
        f"WROTE 2 pages STREAM_BYTES {len(stream)} SHA256 {digest.sha256}"
        in capsys.readouterr().out
    )
    rows = (output / "pages.jsonl").read_text(encoding="utf-8").splitlines()
    assert [json.loads(row) for row in rows] == [
        {"title": "é", "file": "00001__.wiki", "text_bytes": 2},
        {"title": "Skill:Test", "file": "00002_Skill_Test.wiki", "text_bytes": 2},
    ]
    assert (output / "00001__.wiki").read_bytes() == "ü".encode()


def test_nonempty_output_directory_preserves_console_state(run_batch, tmp_path, monkeypatch):
    monkeypatch.setattr(batch.core, "quiet", False)
    (tmp_path / "existing").touch()
    args = Namespace(wiki_titles=None, output_dir=tmp_path, fail_fast=True)
    assert batch.AllCommandHandler([]).run(args) == 1
    assert not batch.core.quiet
