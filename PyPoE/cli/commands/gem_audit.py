"""Check every named PoE 2 gem projection against its pinned client records."""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from PyPoE.cli import gem_cache
from PyPoE.cli.arguments import file_or_stdout, json_needs_ascii
from PyPoE.game.source.discovery import resolve_data_root
from PyPoE.game.source.manifest import pinned_index_sha256
from PyPoE.support.atomic import atomic_output
from PyPoE.support.diagnostics import console
from PyPoE.wiki.parser_base import get_language
from PyPoE.wiki.poe2.gems.comparison import (
    compare_audits,
    validate_baseline,
)
from PyPoE.wiki.poe2.gems.projection import project_gems
from PyPoE.wiki.poe2.parser import DataContext


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        metavar="FILE",
        help="Save JSON or use -o - for JSON on stdout (default: summary)",
    )
    parser.add_argument(
        "--baseline",
        type=Path,
        metavar="REPORT.json",
        help="Compare with a previous error-free gem audit",
    )
    parser.add_argument(
        "--fail-on-change",
        action="store_true",
        help="Exit nonzero on any difference from --baseline",
    )
    parser.set_defaults(func=audit, needs_config=True)


def _summary_line(line: str) -> None:
    try:
        print(line)
    except UnicodeEncodeError:
        # The report may already be saved. Do not turn a display failure into a failed audit.
        print(line.replace(" · ", " | ").encode("ascii", "backslashreplace").decode())


def audit(args: argparse.Namespace) -> int:
    path = file_or_stdout(args.output)
    language = get_language()
    baseline = None
    if args.baseline is not None:
        previous = args.baseline.expanduser()
        if path and previous.resolve() == path.resolve():
            raise ValueError("The audit output must be separate from --baseline")
        baseline = json.loads(previous.read_text(encoding="utf-8"))
        validate_baseline(baseline, language)
    elif args.fail_on_change:
        raise ValueError("--fail-on-change requires --baseline")
    root = resolve_data_root(poe2=True, patch=args.patch, data_dir=args.data_dir)
    console(f"Checking PoE 2 gems · {args.patch.value} · {language}")
    digest = pinned_index_sha256(root, args.patch)
    version = None if args.data_dir else gem_cache.fingerprint(root, args.patch.value, language)
    context = DataContext(str(root), language, args.patch)
    cache = gem_cache.AuditCache() if version else None
    build = project_gems(
        context,
        debug=args.debug,
        quiet=args.quiet,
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
        changed = any(diff[key] for key in ("added", "removed", "changed"))
        console(
            f"Since {diff['build']}: {len(diff['added'])} added, {len(diff['removed'])} removed, {len(diff['changed'])} changed."
        )
    status = int(bool(counts["error"]) or (args.fail_on_change and changed))
    if args.output == Path("-"):
        print(json.dumps(report, ensure_ascii=json_needs_ascii(path), indent=2))
        return status
    if path:
        path.parent.mkdir(parents=True, exist_ok=True)
        with atomic_output(path) as output:
            output.write_text(
                json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
    _summary_line(
        f"PoE 2 {args.patch.value} · {len(records):,} gems · {counts['checked']:,} checked · {counts['internal']} internal · {counts['review']} to review · {counts['error']} errors"
    )
    reasons = Counter(
        str(finding["check"])
        for item in records
        if item["status"] == "review"
        for finding in item["findings"]
        if finding["severity"] == "review"
    )
    labels = {
        "fewer_sections_than_stat_owners": "Fewer visible sections than stat sets",
        "no_description": "Missing description",
        "repeated_section_lines": "Repeated lines across sections",
    }
    if reasons:
        print("Most common findings (may overlap):")
        for reason, count in reasons.most_common(3):
            _summary_line(
                f"  {count:>4}  {labels.get(reason, reason.replace('_', ' ').capitalize())}"
            )
    if build.rendering_warnings and not args.debug:
        console(f"{build.rendering_warnings} rendering warnings. Use --debug for details.")
    for item in records:
        for finding in item["findings"]:
            if finding["severity"] == "error":
                _summary_line(
                    f"  {item['name']} ({item['id']}): {finding.get('message', finding['check'])}"
                )
    if path:
        _summary_line(f"Report: {path}")
    elif counts["review"]:
        print("Add -o audit.json to save all findings.")
    return status
