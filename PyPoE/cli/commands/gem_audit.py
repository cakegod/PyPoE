"""Check every named PoE 2 gem projection against its pinned client records."""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Protocol, cast

from PyPoE.wiki.poe2.gems import cache as gem_cache
from PyPoE.cli.arguments import (
    add_destination,
    add_flag,
    file_or_stdout,
    json_needs_ascii,
    nonblank_path,
    register_argument,
    write_output,
)
from PyPoE.cli.data_paths import LanguageArgs, SourceArgs, gem_source
from PyPoE.cli.destinations import Destination
from PyPoE.export.context import DataContext
from PyPoE.game.source.builds import PatchVersion
from PyPoE.game.source.manifest import pinned_index_sha256
from PyPoE.support.diagnostics import console, summary_line
from PyPoE.export.context import get_language
from PyPoE.wiki.poe2.gems.checks import finding_label
from PyPoE.wiki.poe2.gems.comparison import (
    Baseline,
    compare_audits,
)
from PyPoE.wiki.poe2.gem_projection import project_gems


class GemAuditArgs(SourceArgs, LanguageArgs, Protocol):
    """Typed values produced by argparse for gem check."""

    baseline: Path | None
    debug: bool
    fail_on_change: bool
    format: str
    output: Path | None
    patch: PatchVersion | None


def add_arguments(parser: argparse.ArgumentParser) -> None:
    add_destination(parser)
    register_argument(
        parser,
        "--format",
        choices=("summary", "json"),
        default="summary",
        help="Output format (default: summary)",
    )
    register_argument(
        parser,
        "--baseline",
        type=nonblank_path,
        metavar="REPORT.json",
        help="Compare with a previous error-free gem audit",
    )
    add_flag(parser, "--fail-on-change", "Exit nonzero on any difference from --baseline")
    parser.set_defaults(func=audit, needs_config=True)


def audit(args: GemAuditArgs) -> int:
    path = file_or_stdout(args.output)
    previous = args.baseline.expanduser() if args.baseline is not None else None
    if previous is not None and path and previous.resolve() == path.resolve():
        msg = "The audit output must be separate from --baseline"
        raise ValueError(msg)
    destination = Destination(path)
    with destination.after_validation():
        language = get_language()
        baseline = (
            Baseline.parse(cast("object", json.loads(previous.read_bytes())), language)
            if previous is not None
            else None
        )
    root, args.patch = gem_source(args)
    console(f"Checking PoE 2 gems · {args.patch.value} · {language}")
    digest = pinned_index_sha256(root, args.patch)
    version = None if args.data_dir else gem_cache.fingerprint(root, args.patch.value, language)
    context = DataContext(str(root), language, args.patch)
    cache = gem_cache.AuditCache() if version else None
    build = project_gems(
        context,
        debug=args.debug,
        progress=console if sys.stderr.isatty() else None,
        on_export=cache.collect if cache else None,
    )
    if cache and version and not build.counts["error"]:
        cache.save(root, version)
    records, counts = build.records, build.counts
    report = build.report(args.patch.value, context.language, digest)
    changed = False
    if baseline is not None:
        diff = compare_audits(baseline, records)
        report["comparison"] = diff
        changed = any(cast("list[object]", diff[key]) for key in ("added", "removed", "changed"))
        added = cast("list[object]", diff["added"])
        removed = cast("list[object]", diff["removed"])
        modified = cast("list[object]", diff["changed"])
        console(
            f"Since {diff['build']}: {len(added)} added, {len(removed)} removed, {len(modified)} changed."
        )
    status = int(bool(counts["error"]) or (args.fail_on_change and changed))
    if args.format == "json":
        write_output(
            json.dumps(report, ensure_ascii=json_needs_ascii(path), indent=2), path, overwrite=False
        )
        return status
    lines: list[str] = []
    lines.append(
        f"PoE 2 {args.patch.value} · {len(records):,} gems · {counts['checked']:,} checked · {counts['internal']} internal · {counts['review']} to review · {counts['error']} errors"
    )
    reasons = Counter(
        str(finding["check"])
        for item in records
        if item.get("status") == "review"
        for finding in item["findings"]
        if finding["severity"] == "review"
    )
    if reasons:
        lines.append("Most common findings (may overlap):")
        for reason, count in reasons.most_common(3):
            lines.append(f"  {count:>4}  {finding_label(reason)}")
    if build.rendering_warnings and not args.debug:
        console(f"{build.rendering_warnings} rendering warnings. Use --debug for details.")
    lines.extend(
        f"  {item['name']} ({item['id']}): {finding.get('message', finding['check'])}"
        for item in records
        for finding in item["findings"]
        if finding["severity"] == "error"
    )
    if counts["review"]:
        lines.append("Add --format json -o audit.json to save all findings.")
    if path:
        write_output("\n".join(lines), path, overwrite=False)
    else:
        for line in lines:
            summary_line(line)
    return status
