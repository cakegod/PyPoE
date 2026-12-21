"""Check every named PoE 2 gem projection against its pinned client records."""

import json
import sys
from collections import Counter
from dataclasses import dataclass
from typing import Protocol, cast
lazy import argparse
lazy from pathlib import Path

from pypoe.cli.arguments import (
    add_destination,
    add_flag,
    file_or_stdout,
    json_needs_ascii,
    nonblank_path,
    register_argument,
    write_output,
)
from pypoe.cli.data_paths import LanguageArgs, SourceArgs, gem_source
from pypoe.cli.destinations import Destination
from pypoe.export import context as export_context
from pypoe.export.context import get_language
from pypoe.game.source.manifest import pinned_index_sha256
from pypoe.support.diagnostics import console, summary_line
from pypoe.wiki.poe2.gem_projection import GemBuild, project_gems
from pypoe.wiki.poe2.gems import cache as gem_cache
from pypoe.wiki.poe2.gems.checks import finding_label
from pypoe.wiki.poe2.gems.comparison import (
    Baseline,
    Record,
    compare_audits,
)
lazy from pypoe.game.formats.identity import Language
lazy from pypoe.game.source.builds import PatchVersion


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


@dataclass(frozen=True, slots=True)
class _AuditInputs:
    output: Path | None
    language: Language
    baseline: Baseline | None


def _prepare_audit(args: GemAuditArgs) -> _AuditInputs:
    path = file_or_stdout(args.output)
    previous = args.baseline.expanduser() if args.baseline is not None else None
    if previous is not None and bool(path) and previous.resolve() == path.resolve():
        raise ValueError("The audit output must be separate from --baseline")
    destination = Destination(path)
    with destination.after_validation():
        language = get_language()
        baseline = (
            Baseline.parse(cast("object", json.loads(previous.read_bytes())), language)
            if previous is not None
            else None
        )
    return _AuditInputs(path, language, baseline)


def _run_gem_build(
    args: GemAuditArgs, root: Path, patch: PatchVersion, language: Language
) -> tuple[GemBuild, str]:
    digest = pinned_index_sha256(root, patch)
    version = None if bool(args.data_dir) else gem_cache.fingerprint(root, patch.value, language)
    context = export_context.DataContext(str(root), language, patch)
    cache = gem_cache.AuditCache() if bool(version) else None
    build = project_gems(
        context,
        debug=args.debug,
        retain_text=False,
        progress=console if sys.stderr.isatty() else None,
        on_export=cache.collect if bool(cache) else None,
    )
    if bool(cache) and bool(version) and not bool(build.counts["error"]):
        cache.save(root, version)
    return build, digest


def _compare_baseline(report: dict[str, object], baseline: Baseline, records: list[Record]) -> bool:
    diff = compare_audits(baseline, records)
    report["comparison"] = diff
    changed = any(cast("list[object]", diff[key]) for key in ("added", "removed", "changed"))
    added = cast("list[object]", diff["added"])
    removed = cast("list[object]", diff["removed"])
    modified = cast("list[object]", diff["changed"])
    console(
        f"Since {diff['build']}: {len(added)} added, {len(removed)} removed, {len(modified)} changed."
    )
    return changed


def _audit_report(
    build: GemBuild,
    patch: str,
    language: str,
    digest: str,
    baseline: Baseline | None,
) -> tuple[dict[str, object], bool]:
    report = build.report(patch, language, digest)
    changed = _compare_baseline(report, baseline, build.records) if baseline is not None else False
    return report, changed


def _write_text_audit(args: GemAuditArgs, build: GemBuild, path: Path | None) -> None:
    records, counts = build.records, build.counts
    lines: list[str] = [
        f"PoE 2 {args.patch.value if bool(args.patch) else ''} · {len(records):,} gems · {counts['checked']:,} checked · {counts['internal']} internal · {counts['review']} to review · {counts['error']} errors"
    ]
    reasons = Counter(
        str(finding["check"])
        for item in records
        if item.get("status") == "review"
        for finding in item["findings"]
        if finding["severity"] == "review"
    )
    if bool(reasons):
        lines.append("Most common findings (may overlap):")
        for reason, count in reasons.most_common(3):
            lines.append(f"  {count:>4}  {finding_label(reason)}")
    if bool(build.rendering_warnings) and not args.debug:
        console(f"{build.rendering_warnings} rendering warnings. Use --debug for details.")
    lines.extend(
        f"  {item['name']} ({item['id']}): {finding.get('message', finding['check'])}"
        for item in records
        for finding in item["findings"]
        if finding["severity"] == "error"
    )
    if bool(counts["review"]):
        lines.append("Add --format json -o audit.json to save all findings.")
    if bool(path):
        write_output("\n".join(lines), path, overwrite=False)
    else:
        for line in lines:
            summary_line(line)


def audit(args: GemAuditArgs) -> int:
    inputs = _prepare_audit(args)
    root, args.patch = gem_source(args)
    console(f"Checking PoE 2 gems · {args.patch.value} · {inputs.language}")
    build, digest = _run_gem_build(args, root, args.patch, inputs.language)
    report, changed = _audit_report(
        build, args.patch.value, inputs.language, digest, inputs.baseline
    )
    status = int(bool(build.counts["error"]) or (args.fail_on_change and changed))
    if args.format == "json":
        write_output(
            json.dumps(report, ensure_ascii=json_needs_ascii(inputs.output), indent=2),
            inputs.output,
            overwrite=False,
        )
        return status
    _write_text_audit(args, build, inputs.output)
    return status
