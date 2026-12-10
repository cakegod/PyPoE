import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("args", [("--poe2", "--cache"), ("-c", "-2")])
def test_poe2_cache_mode_fails_before_invoking_exporter(args, tmp_path):
    bash = shutil.which("bash")
    if bash is None or shutil.which("getopt") is None:
        pytest.skip("legacy wrapper requires Bash and getopt")
    marker = tmp_path / "invoked"
    fake = tmp_path / "pypoe_exporter"
    fake.write_text('#!/bin/sh\ntouch "$PYPOE_TEST_MARKER"\n', encoding="utf-8")
    fake.chmod(0o755)
    env = dict(os.environ, PATH=f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    env["PYPOE_TEST_MARKER"] = str(marker)
    result = subprocess.run(
        [bash, str(ROOT / "export.bash"), *args], env=env, capture_output=True, text=True
    )
    assert result.returncode == 2, result.stdout + result.stderr
    assert "--cache is not supported with --poe2" in result.stderr
    assert "pypoe_exporter poe2wiki all --wiki-dry-run" in result.stderr
    assert not marker.exists()
