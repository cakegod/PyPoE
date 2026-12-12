"""Build a reproducible local gem review; no wiki connection or save path."""

import argparse
import hashlib
import json
from pathlib import Path

from PyPoE import __version__
from PyPoE.cli.arguments import file_or_stdout
from PyPoE.cli.console import console
from PyPoE.cli.data_paths import resolve_data_root
from PyPoE.support.atomic import atomic_output


def add_arguments(command: argparse.ArgumentParser) -> None:
    command.add_argument("gem", metavar="NAME_OR_ID", help="Exact name or base metadata ID")
    command.add_argument(
        "-o", "--output", type=Path, metavar="FILE", help="Write the JSON report to a file"
    )
    command.add_argument(
        "--article", type=Path, metavar="FILE", help="Unmodified UTF-8 article wikitext"
    )
    command.add_argument(
        "--base-revision", type=int, metavar="ID", help="Wiki revision of the article snapshot"
    )
    command.set_defaults(
        func=review,
        needs_config=True,
        store_images=False,
        english_file_link=False,
        include_gems=True,
        gem_inventory=True,
        format="template",
    )


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)


def _file_digest(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _write_report(text: str, output: Path | None) -> None:
    if output is None:
        print(text)
    else:
        output.parent.mkdir(parents=True, exist_ok=True)
        with atomic_output(output) as temporary:
            temporary.write_text(text + "\n", encoding="utf-8")
        console(f"Saved report to {output}")


def review(args: argparse.Namespace) -> int:
    from PyPoE.cli.fetch import pinned_index_sha256
    from PyPoE.wiki.parser_base import get_language
    from PyPoE.wiki.poe2.gem_review import content_digest, review_article
    from PyPoE.wiki.poe2.gem_source import read_gem_source
    from PyPoE.wiki.poe2.items import ItemsParser, ItemWikiCondition
    from PyPoE.wiki.poe2.parser import DataContext
    from PyPoE.wiki.poe2.runner import BuilderCommand

    args.output = file_or_stdout(args.output)
    if args.article:
        args.article = args.article.expanduser()
        if args.output and args.article.resolve() == args.output.resolve():
            raise ValueError("The report output must be separate from the article")
    if args.base_revision is not None:
        if not args.article:
            raise ValueError("--base-revision requires --article")
        if args.base_revision <= 0:
            raise ValueError("--base-revision must be positive")
    article = args.article.read_bytes().decode("utf-8") if args.article is not None else None

    data_root = resolve_data_root(poe2=True, patch=args.patch, data_dir=args.data_dir)
    digest = pinned_index_sha256(data_root, args.patch)
    context = DataContext(str(data_root), get_language(), args.patch)
    archive = read_gem_source(context, args.gem)
    report: dict[str, object] = {
        "report_version": 1,
        "patch": args.patch.value,
        "language": context.language,
        "pypoe_version": __version__,
        "source": archive,
        "source_sha256": content_digest(_json(archive)),
        "bundle_index_sha256": digest,
    }
    if (manifest := data_root / "manifest.json").is_file():
        report["fetch_manifest_sha256"] = _file_digest(manifest)
    if article is None:
        _write_report(_json(report), args.output)
        return 0

    reference = archive["item"]
    if not isinstance(reference, dict):
        raise ValueError("Missing base item reference")
    item_id = reference["Id"]
    args.id = [item_id]
    builder = BuilderCommand(ItemsParser, ItemsParser.by_id)
    source = builder.open(".", args, data_context=context)
    candidates = builder.build(source, args)
    # Ambiguous variants must not be resolved by display name or by choosing the first row.
    if len(candidates) != 1 or not isinstance(candidates[0].text, ItemWikiCondition):
        raise ValueError(
            "Expected one supported Item export for this gem; source-only review is available"
        )
    review = review_article(article, candidates[0].text.data, item_id)
    report["article"] = {
        "base_revision": args.base_revision,
        "source_sha256": content_digest(article),
        "proposed_sha256": content_digest(review.proposed),
        "generated_sha256": content_digest(candidates[0].render()),
        "selected_fields": [],
        "field_differences": review.changes,
        "diff": review.diff,
    }
    output = _json(report)
    _write_report(output, args.output)
    return 0
