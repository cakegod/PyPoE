"""Optional, bounded progress records for a supervising terminal process.

The CLI keeps stdout for its contract. Only a child launched with a per-run
channel tag emits records on stderr. Never include request data or credentials.
"""

import json
import os
import sys
import time
from dataclasses import asdict, dataclass

CHANNEL = "PYPOE_PROGRESS_TAG"
_tag = os.environ.get(CHANNEL)
_last = 0.0
_phase = ""


@dataclass(frozen=True, slots=True)
class Progress:
    phase: str
    done: int = 0
    total: int = 0
    unit: str = ""
    detail: str = ""
    rate: float = 0


def report_progress(
    phase: str, done: int = 0, total: int = 0, unit: str = "", *, detail: str = "", rate: float = 0
) -> None:
    global _last, _phase
    if not _tag:
        return
    now = time.monotonic()
    if phase == _phase and now - _last < 0.12 and not (total and done == total):
        return
    _last, _phase = now, phase
    event = Progress(phase, done, total, unit, detail[:128], rate)
    try:
        sys.stderr.write(f"\x1e{_tag}:{json.dumps(asdict(event))}\n")
        sys.stderr.flush()
    except OSError:
        # Lost telemetry must never interrupt a write or verification.
        pass
