"""A failed, empty, changed or slow native export cannot count as a speedup."""

import pytest

from tools.release import bench_wiki as bench
from tools.release.page_hash import PageHash


def result(*, value: str = "a", pages: int = 1, cpu: float = 1) -> bench.Run:
    return bench.Run(wall=2, cpu=cpu, rss_mb=5, digest=PageHash(value * 64, 10, pages))


@pytest.mark.parametrize(
    "args",
    [
        ["--runs"],
        ["--runs", "0"],
        ["--expect-sha256=x"],
        ["--max-cpu=nan"],
        ["--output-dir=existing"],
    ],
)
def test_bad_options_fail_before_export(args: list[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        pytest.fail(str(bench.main(args)))
    usage_error = 2
    assert exc.value.code == usage_error


def test_repeats_compare_real_content(monkeypatch: pytest.MonkeyPatch) -> None:
    runs = iter([result(), result(value="b")])

    def export(args: list[str]) -> bench.Run:
        assert args == ["--patch", "1.0"]
        return next(runs)

    monkeypatch.setattr(bench, "_run_once", export)
    assert bench.main(["--patch", "1.0", "--runs=2"]) == 1


def test_checks_reference_digest_and_nonempty_output(monkeypatch: pytest.MonkeyPatch) -> None:
    runs = iter([result(), result(), result(pages=0)])
    monkeypatch.setattr(bench, "_run_once", lambda _: next(runs))
    assert bench.main(["--runs=1", "--expect-sha256", "A" * 64]) == 0
    assert bench.main(["--runs=1", "--expect-sha256", "0" * 64]) == 1
    assert bench.main(["--runs=1"]) == 1


def test_only_comparable_cpu_budget_is_applied(monkeypatch: pytest.MonkeyPatch) -> None:
    runs = iter([result(cpu=1000), result(), result(cpu=3), result(cpu=3)])
    monkeypatch.setattr(bench, "_run_once", lambda _: next(runs))
    assert bench.main(["--runs=1"]) == 0
    assert bench.main(["--max-cpu=2"]) == 1


def test_failed_native_process_stops_immediately(monkeypatch: pytest.MonkeyPatch) -> None:
    def failed(_: list[str]) -> bench.Run:
        raise RuntimeError("native exited 1")

    monkeypatch.setattr(bench, "_run_once", failed)
    assert bench.main([]) == 1
