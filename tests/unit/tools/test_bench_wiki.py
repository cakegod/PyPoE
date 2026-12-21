"""An empty, failed or different export cannot count as a speedup."""

from dataclasses import dataclass

import pytest

from pypoe.export import batch
from tools.release import bench_wiki as bench


@dataclass(frozen=True, slots=True)
class _Run:
    wall: float
    cpu: float
    rss_mb: float
    digest: batch.PageDigest
    rc: int


def result(body: bytes = b"text", *, cpu: float = 1, rc: int = 0, failures: int = 0) -> _Run:
    digest = batch.PageDigest()
    if bool(body):
        digest.update(batch.encode_page("Page", body))
    digest.failures = failures
    return _Run(wall=2, cpu=cpu, rss_mb=5, digest=digest, rc=rc)


@pytest.mark.parametrize(
    "args", [["--runs"], ["--runs", "0"], ["--runs=-3"], ["--expect-sha256=x"]]
)
def test_bad_options_fail_before_export(args: list[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        pytest.fail(str(bench.main(args)))
    usage_error = 2
    assert exc.value.code == usage_error


def test_repeated_exports_compare_page_content(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    runs = iter([result(), result(b"edit")])

    def export(args: list[str]) -> object:
        assert args == ["--patch", "1.0"]
        return next(runs)

    monkeypatch.setattr(bench, "_run_once", export)
    assert bench.main(["--patch", "1.0", "--runs=2"]) == 1
    assert "Page digest changed" in capsys.readouterr().err


@pytest.mark.parametrize("run", [result(b""), result(rc=1), result(failures=1)])
def test_bad_exports_fail_immediately(monkeypatch: pytest.MonkeyPatch, run: object) -> None:
    def export(args: list[str]) -> object:
        del args
        return run

    monkeypatch.setattr(bench, "_run_once", export)
    assert bench.main(["--runs", "1"]) == 1


def test_compare_to_a_saved_digest(monkeypatch: pytest.MonkeyPatch) -> None:
    run = result()

    def export(args: list[str]) -> object:
        del args
        return run

    monkeypatch.setattr(bench, "_run_once", export)
    assert bench.main(["--expect-sha256", run.digest.sha256]) == 0
    assert bench.main(["--expect-sha256", "0" * 64]) == 1


def test_cpu_guard_uses_the_median(monkeypatch: pytest.MonkeyPatch) -> None:
    slow = result(cpu=bench.CPU_LIMIT + 1)
    runs = iter([result(), slow, slow])

    def export(args: list[str]) -> object:
        del args
        return next(runs)

    monkeypatch.setattr(bench, "_run_once", export)
    assert bench.main([]) == 1
