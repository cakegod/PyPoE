"""An empty, failed or different export cannot count as a speedup."""

import pytest

from tools.release import bench_wiki as bench


def result(body=b"text", *, cpu=1, rc=0, failures=0):
    digest = bench.batch.PageDigest()
    if body:
        digest.update(bench.batch.encode_page("Page", body))
    digest.failures = failures
    return bench._Run(wall=2, cpu=cpu, rss_mb=5, digest=digest, rc=rc)


@pytest.mark.parametrize(
    "args", [["--runs"], ["--runs", "0"], ["--runs=-3"], ["--expect-sha256=x"]]
)
def test_bad_options_fail_before_export(args):
    with pytest.raises(SystemExit) as exc:
        bench.main(args)
    assert exc.value.code == 2


def test_repeated_exports_compare_page_content(monkeypatch, capsys):
    runs = iter([result(), result(b"edit")])

    def export(args):
        assert args == ["--patch", "1.0"]
        return next(runs)

    monkeypatch.setattr(bench, "_run_once", export)
    assert bench.main(["--patch", "1.0", "--runs=2"]) == 1
    assert "Page digest changed" in capsys.readouterr().err


@pytest.mark.parametrize("run", [result(b""), result(rc=1), result(failures=1)])
def test_bad_exports_fail_immediately(monkeypatch, run):
    monkeypatch.setattr(bench, "_run_once", lambda args: run)
    assert bench.main(["--runs", "1"]) == 1


def test_compare_to_a_saved_digest(monkeypatch):
    run = result()
    monkeypatch.setattr(bench, "_run_once", lambda args: run)
    assert bench.main(["--expect-sha256", run.digest.sha256]) == 0
    assert bench.main(["--expect-sha256", "0" * 64]) == 1


def test_cpu_guard_uses_the_median(monkeypatch):
    slow = result(cpu=bench.CPU_LIMIT + 1)
    runs = iter([result(), slow, slow])
    monkeypatch.setattr(bench, "_run_once", lambda args: next(runs))
    assert bench.main([]) == 1
