"""Optional, bounded progress records for a supervising terminal process.

The CLI keeps stdout for its contract. Only a child launched with a per-run
channel tag emits records on stderr. Never include request data or credentials.
"""

import json
import os
import sys
import time
from contextlib import suppress
from dataclasses import asdict, dataclass
from typing import TypedDict, cast

from pypoe.support.options import validate_options

CHANNEL = "PYPOE_PROGRESS_TAG"
_tag = os.environ.get(CHANNEL)
_last = 0.0
_phase = ""
_MIN_INTERVAL = 0.12
_POSITIONAL_NAMES = ("done", "total", "unit")


class _ProgressOptions(TypedDict, total=False):
    done: int
    total: int
    unit: str
    detail: str
    rate: float


@dataclass(frozen=True, slots=True)
class Progress:
    phase: str
    done: int = 0
    total: int = 0
    unit: str = ""
    detail: str = ""
    rate: float = 0


def report_progress(phase: str, *positional: int | str, **options: object) -> None:
    if len(positional) > len(_POSITIONAL_NAMES):
        raise TypeError("report_progress() got too many positional arguments")
    validate_options("report_progress", options, _ProgressOptions)
    values = dict(options)
    for name, value in zip(_POSITIONAL_NAMES, positional, strict=False):
        if name in values:
            raise TypeError(f"report_progress() got multiple values for argument {name!r}")
        values[name] = value
    done = cast("int", values.get("done", 0))
    total = cast("int", values.get("total", 0))
    unit = cast("str", values.get("unit", ""))
    detail = cast("str", values.get("detail", ""))
    rate = cast("float", values.get("rate", 0))
    global _last, _phase
    if not bool(_tag):
        return
    now = time.monotonic()
    if phase == _phase and now - _last < _MIN_INTERVAL and not (bool(total) and done == total):
        return
    _last, _phase = now, phase
    event = Progress(phase, done, total, unit, detail[:128], rate)
    # Lost telemetry must never interrupt a write or verification.
    with suppress(OSError):
        _emit(f"\x1e{_tag}:{json.dumps(asdict(event))}\n")


def _emit(line: str) -> None:
    written = sys.stderr.write(line)
    if isinstance(written, int) and written != len(line):
        raise OSError("Short progress write")
    if sys.stderr.flush() is not None:
        raise OSError("Unexpected flush result")
