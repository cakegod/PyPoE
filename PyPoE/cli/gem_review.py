"""Build a reproducible local gem review; no wiki connection or save path."""

import argparse
import hashlib
import json
from pathlib import Path

from PyPoE import __version__
from PyPoE.cli.data_paths import PatchVersion, resolve_data_root
from PyPoE.support.atomic import atomic_output


def add_arguments(command: argparse.ArgumentParser) -> None:
    command.add_argument("item_id", metavar="METADATA_ID", help="Exact BaseItemTypes ID")
    command.add_argument("--patch", metavar="VERSION", type=PatchVersion.parse, required=True)
    command.add_argument("-o", "--output", type=Path, help="Write the JSON report to a file")
    command.add_argument("--article", type=Path, help="Unmodified UTF-8 article wikitext")
    command.add_argument("--base-revision", type=int, help="Wiki revision of the article snapshot")
    command.add_argument(
        "--field",
        action="append",
        default=[],
        help="Mechanical Item field to change; repeat for each",
    )
    command.add_argument(
        "--proposed", type=Path, help="Save reviewed fields to a new wikitext file"
    )
    command.set_defaults(
        func=review,
        needs_config=True,
        output_only=True,
        store_images=False,
        english_file_link=False,
        include_gems=True,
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


def review(args: argparse.Namespace) -> int:
    from PyPoE.game.storage.bundle import Index
    from PyPoE.wiki.parser_base import get_language
    from PyPoE.wiki.poe2.gem_review import content_digest, review_article
    from PyPoE.wiki.poe2.gem_source import read_gem_source
    from PyPoE.wiki.poe2.items import ItemsParser, ItemWikiCondition
    from PyPoE.wiki.poe2.parser import DataContext
    from PyPoE.wiki.poe2.runner import BuilderCommand

    if args.output == Path("-"):
        args.output = None
    if args.output is not None:
        args.output = args.output.expanduser()
    if args.output is not None and any(
        path is not None and path.resolve() == args.output.resolve()
        for path in (args.article, args.proposed)
    ):
        raise ValueError("The report output must be separate from the article and proposal")
    if args.article is None and (args.field or args.proposed or args.base_revision is not None):
        raise ValueError("--field, --proposed and --base-revision require --article")
    if args.base_revision is not None and args.base_revision <= 0:
        raise ValueError("--base-revision must be positive")
    if args.proposed is not None and not args.field:
        raise ValueError("--proposed requires at least one explicitly selected --field")
    article = args.article.read_bytes().decode("utf-8") if args.article is not None else None

    data_root = resolve_data_root(poe2=True, patch=args.patch)
    context = DataContext(str(data_root), get_language(), args.patch)
    archive = read_gem_source(context, args.item_id)
    report: dict[str, object] = {
        "report_version": 1,
        "patch": args.patch.value,
        "language": context.language,
        "pypoe_version": __version__,
        "source": archive,
        "source_sha256": content_digest(_json(archive)),
        "bundle_index_sha256": _file_digest(data_root / Index.PATH),
    }
    if (manifest := data_root / "manifest.json").is_file():
        report["fetch_manifest_sha256"] = _file_digest(manifest)
    if article is None:
        _write_report(_json(report), args.output)
        return 0

    args.id = [args.item_id]
    builder = BuilderCommand(ItemsParser, ItemsParser.by_id)
    source = builder.open(".", args, data_context=context)
    candidates = builder.build(source, args)
    # Ambiguous variants must not be resolved by display name or by choosing the first row.
    if len(candidates) != 1 or not isinstance(candidates[0].text, ItemWikiCondition):
        raise ValueError(
            "Expected one supported Item export for this gem; source-only review is available"
        )
    review = review_article(article, candidates[0].text.data, args.item_id, args.field)
    report["article"] = {
        "base_revision": args.base_revision,
        "source_sha256": content_digest(article),
        "proposed_sha256": content_digest(review.proposed),
        "generated_sha256": content_digest(candidates[0].render()),
        "selected_fields": args.field,
        "field_differences": review.changes,
        "diff": review.diff,
    }
    output = _json(report)
    if args.proposed is not None and review.proposed != article:
        # Never overwrite the snapshot or any existing target, including via a symlink.
        with args.proposed.open("xb") as handle:
            handle.write(review.proposed.encode("utf-8"))
    _write_report(output, args.output)
    return 0
