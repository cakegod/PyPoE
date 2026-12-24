"""Build a reproducible local gem review; no wiki connection or article edits."""

import json
from typing import Protocol, cast
lazy import argparse
lazy from collections.abc import Mapping
lazy from pathlib import Path

from pypoe import __version__
from pypoe.cli.arguments import (
    add_destination,
    add_file,
    file_or_stdout,
    json_needs_ascii,
    register_argument,
    write_output,
)
from pypoe.cli.data_paths import (
    LanguageArgs,
    SourceArgs,
    add_read_language,
    gem_source,
    read_language,
)
from pypoe.cli.destinations import Destination
lazy from pypoe.game.source.builds import PatchVersion


class GemReviewArgs(SourceArgs, LanguageArgs, Protocol):
    """Typed values produced by argparse for gem inspect."""

    article: Path | None
    base_revision: int | None
    gem: str
    output: Path | None
    patch: PatchVersion | None


def add_arguments(command: argparse.ArgumentParser) -> None:
    add_destination(command)
    add_read_language(command)
    add_file(command, "--article", "Unmodified UTF-8 article wikitext")
    register_argument(
        command,
        "--base-revision",
        type=int,
        metavar="ID",
        help="Wiki revision of the article snapshot",
    )
    command.set_defaults(
        func=review,
        needs_config=True,
    )


def _json(value: object, *, ensure_ascii: bool = False) -> str:
    return json.dumps(value, ensure_ascii=ensure_ascii, sort_keys=True, indent=2, allow_nan=False)


def _write_report(report: dict[str, object], path: Path | None) -> int:
    # Only the final document may use escapes; the source digest is over canonical UTF-8.
    write_output(_json(report, ensure_ascii=json_needs_ascii(path)), path, overwrite=False)
    return 0


def _article_comparison(
    article: str,
    generated: str,
    fields: Mapping[str, object],
    item_id: str,
    base_revision: int | None,
) -> dict[str, object]:
    """Report differences only; inspect has no selected-field edit proposal.

    Returns:
        The computed value.
    """
    from pypoe.wiki.poe2.publishing.article_review import review_article
    from pypoe.wiki.wikitext import content_digest

    review = review_article(article, fields, item_id)
    return {
        "base_revision": base_revision,
        "source_sha256": content_digest(article),
        "generated_sha256": content_digest(generated),
        "field_differences": review.changes,
    }


def review(args: GemReviewArgs) -> int:
    from pypoe.export.catalog import BuilderCommand
    from pypoe.export.context import DataContext
    from pypoe.game.source.manifest import pinned_index_sha256, sha256
    from pypoe.wiki.poe2.gems.source import read_gem_source
    from pypoe.wiki.poe2.items import ItemsParser
    from pypoe.wiki.wikitext import content_digest

    args.output = file_or_stdout(args.output)
    if args.article:
        args.article = args.article.expanduser()
        if args.output and args.article.resolve() == args.output.resolve():
            raise ValueError("The report output must be separate from the article")
    Destination(args.output).check()
    article = args.article.read_bytes().decode("utf-8") if args.article is not None else None

    data_root, args.patch = gem_source(args)
    digest = pinned_index_sha256(data_root, args.patch)
    context = DataContext(str(data_root), read_language(args), args.patch)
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
        report["fetch_manifest_sha256"] = sha256(manifest)
    if article is None:
        return _write_report(report, args.output)

    reference = archive["item"]
    if type(reference) is not dict:
        raise ValueError("Missing base item reference")
    raw_id = cast("dict[str, object]", reference).get("Id")
    if not isinstance(raw_id, str) or not raw_id:
        raise ValueError("Missing base item reference ID")
    item_id = raw_id
    from pypoe.export.options import BuilderOptions

    options = BuilderOptions(id=(item_id,), english_file_link=False, item_scope="gems")
    builder = BuilderCommand(ItemsParser, ItemsParser.by_id)
    source = builder.open(".", options, context)
    candidates = builder.build(source, options)
    # Ambiguous variants must not be resolved by display name or by choosing the first row.
    if len(candidates) != 1 or candidates[0].fields is None:
        raise ValueError(
            "Expected one supported Item export for this gem; source-only review is available"
        )
    from pypoe.wiki.item_infobox import format_wiki_gem
    from pypoe.wiki.poe2.article import article_fields

    generated = format_wiki_gem(candidates[0].fields)
    report["article"] = _article_comparison(
        article,
        generated,
        candidates[0].fields
        if "gem_format" in article_fields(article)
        else article_fields(generated),
        item_id,
        args.base_revision,
    )
    return _write_report(report, args.output)
