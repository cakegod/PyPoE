import hashlib
import json
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast
lazy from pathlib import Path

import msgspec
import pytest

from pypoe.export import batch
from pypoe.export.catalog import BuilderCommand, BuilderParserFactory
from pypoe.export.draft import Draft
from pypoe.export.jobs import BatchJob
from pypoe.export.options import BuilderOptions
from pypoe.export.render import ExporterResult
from pypoe.support import diagnostics
from pypoe.wiki.model import POE2, Record
from pypoe.wiki.poe2.uniques import UniquesParser
lazy from pypoe.export.context import DataContext
lazy from tests._native import Native
lazy from tests.conftest import CliResult

from ._access import get_attribute
from ._io import write_text as _write_text

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

TWO = 2


def _command(parser_class: object, action: object) -> BuilderCommand:
    return BuilderCommand(
        cast("BuilderParserFactory", parser_class),
        cast("Callable[..., ExporterResult]", action),
    )


def _private(obj: object, name: str) -> object:
    return get_attribute(obj, name)


def _load_json(data: str | bytes) -> dict[str, object]:
    parsed = msgspec.json.decode(data, type=object)
    assert isinstance(parsed, dict)
    return cast("dict[str, object]", cast("dict[object, object]", parsed))


@pytest.fixture
def run_batch(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Callable[..., int]:
    monkeypatch.setenv("PYPOE2_DATA_DIR", str(tmp_path))

    def run(*builders: BatchJob, fail_fast: bool = False) -> int:
        command = batch.Batch(builders)
        return command.run(fail_fast=fail_fast)

    return run


@pytest.mark.shared_native
def test_runs_builder_with_empty_table_and_reports_zero_pages(
    native: Native | None, run_batch: Callable[..., int], capsys: pytest.CaptureFixture[str]
) -> None:
    class Empty:
        rr: dict[str, object]

        def __init__(self, **kwargs: object) -> None:
            del kwargs
            self.rr = {"Table.dat": SimpleNamespace(table_rows=0)}

        def by_rowid(self, args: BuilderOptions) -> ExporterResult:
            del self
            del args
            pytest.fail("empty table should not need a chunk")

    assert run_batch(BatchJob("empty", _command(Empty, Empty.by_rowid), 2, "Table.dat")) == 0
    out = capsys.readouterr().out
    assert "empty" in out
    assert "Not run: empty" not in out
    assert "Builder empty failed" not in out
    if native is not None:
        assert native("batch.jobs", [["empty", "Table.dat", 0, 2, False, None]], False) == [
            0,
            [],
            [],
            [],
        ]


@pytest.mark.parametrize("error", [FileNotFoundError("required table"), ValueError("bad header")])
@pytest.mark.shared_native
def test_required_table_lookup_error_fails_batch(
    native: Native | None,
    run_batch: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
    error: type[Exception],
) -> None:
    class Unreadable:
        rr: object

        def __init__(self, **kwargs: object) -> None:
            del kwargs
            self.rr = self

        def __getitem__(self, name: str) -> object:
            del name
            raise error

        def by_rowid(self, args: BuilderOptions) -> ExporterResult:
            del self
            del args
            pytest.fail("failed table lookup should not need a chunk")

    assert (
        run_batch(BatchJob("required", _command(Unreadable, Unreadable.by_rowid), 2, "Table.dat"))
        == 1
    )
    assert f"Builder required failed: {type(error).__name__}: {error}" in capsys.readouterr().err
    if native is not None:
        assert native(
            "batch.jobs",
            [["required", "Table.dat", None, 2, False, [type(error).__name__, str(error)]]],
            False,
        ) == [1, [], [], [f"Builder required failed: {type(error).__name__}: {error}"]]


@pytest.mark.shared_native
def test_absent_optional_snapshot_is_reported_as_not_run(
    native: Native | None,
    run_batch: Callable[..., int],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PYPOE_ALL_DEBUG", "1")
    path = tmp_path / "missing.json"
    builder = BatchJob("uniques", _command(UniquesParser, UniquesParser.all), optional_file=path)
    assert run_batch(builder) == 0
    out, err = capsys.readouterr()
    assert f"Not run: uniques (missing data file {path})" in out
    assert "START uniques" in err
    assert "START uniques" not in out
    assert "TIME uniques" not in err + out
    if native is not None:
        assert native("batch.jobs", [["uniques", str(path), None, 0, True, None]], False) == [
            0,
            [],
            [f"Not run: uniques (missing data file {path})"],
            [],
        ]


@pytest.mark.parametrize("fail_fast", [False, True])
@pytest.mark.shared_native
def test_render_failure_returns_nonzero_and_obeys_fail_fast(
    native: Native | None,
    run_batch: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
    *,
    fail_fast: bool,
) -> None:
    calls: list[object] = []

    class Broken:
        rr: dict[str, object]

        def __init__(self, **kwargs: object) -> None:
            del kwargs
            self.rr = {"Table.dat": SimpleNamespace(table_rows=3)}

        def by_rowid(self, args: BuilderOptions) -> ExporterResult:
            del self
            calls.append((args.start, args.end))
            result = ExporterResult()
            options = BuilderOptions(format="broken" if args.start == 0 else "template")
            Record("area", "Test", {"id": "Test"}).emit(result, POE2, options)
            return result

    class Next:
        def __init__(self, **kwargs: object) -> None:
            del kwargs
            calls.append("next")

        def run(self, args: BuilderOptions) -> list[Draft]:
            del self
            del args
            return []

    assert (
        run_batch(
            BatchJob("broken", _command(Broken, Broken.by_rowid), 2, "Table.dat"),
            BatchJob("next", _command(Next, Next.run)),
            fail_fast=fail_fast,
        )
        == 1
    )
    assert (
        "Failed to render Area:Test: ValueError: Unknown output format" in capsys.readouterr().err
    )
    assert calls == ([(0, 2)] if fail_fast else [(0, 2), (2, 3), "next"])
    if native is not None:
        from tests._native import _transport

        assert native(
            "batch.jobs",
            [
                ["broken", "Table.dat", 3, 2, False, [0, "Area:Test", "broken"]],
                ["next", "", 1, 0, False, None],
            ],
            fail_fast,
        ) == _transport(
            [1, calls, [], ["Failed to render Area:Test: ValueError: Unknown output format"]]
        )


@pytest.mark.shared_native
def test_missing_optional_table_is_not_a_failure(
    native: Native | None, run_batch: Callable[..., int], capsys: pytest.CaptureFixture[str]
) -> None:
    class Absent:
        rr: object

        def __init__(self, **kwargs: object) -> None:
            del kwargs
            self.rr = self

        def __getitem__(self, name: str) -> object:
            raise FileNotFoundError(name)

        def by_rowid(self, args: BuilderOptions) -> ExporterResult:
            del self
            del args
            pytest.fail("missing optional table should not need a chunk")

    job = BatchJob(
        "optional", _command(Absent, Absent.by_rowid), 2, "Table.dat", optional_table=True
    )
    assert run_batch(job) == 0
    assert "Not run: optional (optional table Table.dat missing)" in capsys.readouterr().out
    if native is not None:
        assert native(
            "batch.jobs",
            [["optional", "Table.dat", None, 2, True, ["FileNotFoundError", "Table.dat"]]],
            False,
        ) == [0, [], ["Not run: optional (optional table Table.dat missing)"], []]


@pytest.mark.shared_native
def test_batch_hashes_the_exact_stream_written_to_disk(
    native: Native | None,
    run_batch: Callable[..., int],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    del run_batch

    class Source:
        def __init__(self, **kwargs: object) -> None:
            del kwargs

        def build(self, args: BuilderOptions) -> Iterator[Draft]:
            del self
            del args
            yield Draft("items", "é", "ü", alternatives=("Skill:Test",))

    job = BatchJob("unicode", _command(Source, Source.build))
    output = tmp_path / "output"
    with batch.capture_pages() as digest:
        assert batch.Batch([job]).run(directory=output, fail_fast=True) == 0
    stream = (output / "pages.stream").read_bytes()
    assert digest.pages == TWO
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
    if native is not None:
        out = tmp_path / "native"
        assert native(
            "batch.write",
            2,
            str(out),
            [Draft("items", "é", "ü", alternatives=("Skill:Test",))],
            [],
            False,
        ) == [0, digest.pages, digest.byte_count, digest.sha256]
        for name in ("pages.stream", "pages.jsonl", "00001__.wiki", "00002_Skill_Test.wiki"):
            assert (out / name).read_bytes() == (output / name).read_bytes()


@pytest.mark.shared_native
def test_nonempty_output_directory_preserves_console_state(
    native: Native | None,
    run_batch: Callable[..., int],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    del run_batch
    monkeypatch.setattr(diagnostics, "quiet", False)
    (tmp_path / "existing").touch()
    assert batch.Batch([]).run(directory=tmp_path, fail_fast=True) == 1
    assert not diagnostics.quiet
    if native is not None:
        assert native("batch.write", 2, str(tmp_path), [], [], False) == [1, False]


@pytest.mark.shared_native
def test_title_snapshot_counts_equivalent_titles_without_rewriting_pages(
    native: Native | None,
    exporter_cli: Callable[..., CliResult],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    names = ["Aegis Aurora", "Module:Game/gem_tags", "New Title", "Skill:Blocked"]

    class Source:
        def __init__(self, **kwargs: object) -> None:
            del kwargs

        def build(self, args: BuilderOptions) -> Iterator[Draft]:
            del self
            del args
            yield Draft("items", names[0], "draft", alternatives=tuple(names[1:]))

    job = BatchJob("sample", _command(Source, Source.build))

    def jobs(game: int) -> tuple[BatchJob, ...]:
        del game
        return (job,)

    monkeypatch.setattr("pypoe.export.jobs.release_jobs", jobs)
    snapshot = tmp_path / "titles.json"
    # Namespaces ignore case, but the second word of an article title does not.
    _write_text(
        snapshot,
        json.dumps(
            {
                "items": ["aegis__Aurora", "New title", "Skill:Blocked"],
                "module": "module:game/gem tags",
            }
        ),
    )
    out = tmp_path / "out"
    result = exporter_cli(
        "batch", "export", "--data-dir", tmp_path, "--wiki-titles", snapshot, "--output-dir", out
    )
    assert result.returncode == 0, result.stderr
    manifest = (out / "pages.jsonl").read_text(encoding="utf-8").splitlines()
    assert [json.loads(row)["title"] for row in manifest] == names
    for label in ("sample", "TOTAL"):
        row = next(line for line in result.stdout.splitlines() if line.startswith(label))
        # Pages, New, Update, Blocked, Failures.
        assert [int(cell) for cell in row.split()[1:6]] == [4, 1, 2, 1, 0]
    if native is not None:
        assert native(
            "batch.titles",
            2,
            str(snapshot),
            [Draft("items", names[0], "draft", alternatives=tuple(names[1:]))],
        ) == [names, [4, 1, 2, 1, 0]]


@pytest.mark.parametrize("broken", [False, True])
@pytest.mark.shared_native
def test_local_batch_drafts_do_not_gain_wiki_titles_or_claim_complete_coverage(
    native: Native | None,
    run_batch: Callable[..., int],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    broken: bool,
) -> None:
    del run_batch

    class Source:
        def __init__(self, **kwargs: object) -> None:
            del kwargs

        def build(self, args: BuilderOptions) -> ExporterResult:
            del self
            assert args.item_scope == "items"
            result = ExporterResult(
                [Draft("items", "Ring (A)", "Data", match_only=True, hold="Missing tags")]
            )
            result.skipped.append(("Other", "Unsupported"))
            return result

    if broken:

        def fail(*args: object) -> None:
            del args
            raise OSError("disk full")

        monkeypatch.setattr(batch.PageFiles, "write", fail)
    job = BatchJob("items", _command(Source, Source.build))
    output = tmp_path / "drafts"
    assert batch.Batch([job]).run(directory=output, fail_fast=True) == int(broken)
    report = _load_json((output / "report.json").read_text())
    assert report["execution_complete"] is not broken
    assert not report["coverage_complete"]
    if not broken:
        row = _load_json((output / "pages.jsonl").read_text())
        assert row["title"] is None
        assert row["draft_name"] == "Ring (A)"
        assert row["review"] == "Missing tags"
        assert (output / str(row["file"])).read_text() == "Data"
        assert (output / "pages.stream").read_bytes() == batch.encode_page("", b"Data")
        jobs = cast("list[dict[str, object]]", report["jobs"])
        counts = cast("dict[str, object]", jobs[0]["counts"])
        assert counts["held"] == counts["local_drafts"] == counts["skipped"] == 1
    if native is not None:
        out = tmp_path / "native"
        draft = Draft("items", "Ring (A)", "Data", match_only=True, hold="Missing tags")
        assert native("batch.write", 2, str(out), [draft], [["Other", "Unsupported"]], broken) == [
            int(broken),
            not broken,
            False,
        ]
        if not broken:
            for name in ("pages.stream", "pages.jsonl", str(row["file"])):
                assert (out / name).read_bytes() == (output / name).read_bytes()


@pytest.mark.shared_native
def test_peak_memory_units_follow_platform(native: Native | None) -> None:
    peak_mb = cast("Callable[..., float]", _private(batch, "_peak_mb"))
    assert peak_mb(1024, platform="linux") == pytest.approx(1.0)
    assert peak_mb(1048576, platform="darwin") == pytest.approx(1.0)
    if native is not None:
        assert native("batch.memory", [[1024, "linux"], [1048576, "darwin"]]) == [1, 1]


@pytest.mark.shared_native
def test_poe1_title_snapshot_uses_poe1_namespace_and_case(
    native: Native | None, tmp_path: Path
) -> None:
    from pypoe.wiki.sites import POE1

    snapshot = tmp_path / "titles.json"
    _write_text(snapshot, json.dumps(["Mastery:fire", "File:foo"]))
    instance = batch.Batch([])
    existing_titles = cast(
        "Callable[[Path, object], set[str] | None]", _private(instance, "_existing_titles")
    )
    keys = existing_titles(snapshot, POE1)
    assert keys is not None
    title_key = cast("Callable[[str, object], str]", _private(batch.Batch, "_title_key"))
    assert title_key("Mastery:Fire", POE1) in keys
    assert title_key("File:Foo", POE1) in keys
    if native is not None:
        assert native("batch.keys", 1, str(snapshot)) == sorted(keys)


@pytest.mark.shared_native
def test_poe1_batch_uses_its_own_namespace_and_includes_gems(
    native: Native | None,
    tmp_path: Path,
    exporter_cli: Callable[..., CliResult],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Source:
        def __init__(
            self, base_path: object, parsed_args: BuilderOptions, context: DataContext
        ) -> None:
            del base_path
            assert context.game == parsed_args.game == 1
            assert parsed_args.item_scope is None

        def build(self, args: BuilderOptions) -> list[Draft]:
            del self
            del args
            return [Draft("skills", "Skill:Example", "Skill data", game=1)]

    job = BatchJob("items", _command(Source, Source.build))

    def jobs(game: int) -> tuple[BatchJob, ...]:
        del game
        return (job,)

    monkeypatch.setattr("pypoe.export.jobs.release_jobs", jobs)
    folder = tmp_path / "drafts"
    result = exporter_cli(
        "batch", "export", "--game", "1", "--data-dir", tmp_path, "--output-dir", folder
    )
    assert result.returncode == 0, result.stderr
    assert "PoE 1 builder summary" in result.stdout
    assert "Not run" not in result.stdout
    report = _load_json((folder / "report.json").read_text())
    assert report["coverage_complete"]
    assert not report["excluded"]
    job_rows = cast("list[dict[str, object]]", report["jobs"])
    counts = cast("dict[str, object]", job_rows[0]["counts"])
    assert counts["blocked"] == 0
    if native is not None:
        assert native(
            "batch.report", 1, "items", [Draft("skills", "Skill:Example", "Skill data", game=1)]
        ) == [None, "PoE 1 builder summary", True, [], 0]
