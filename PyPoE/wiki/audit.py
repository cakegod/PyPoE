"""Read-only inventory of article shapes, missing fields and editor requests."""

import gzip
import json
import re
import sys
from collections import Counter
from collections.abc import Iterable, Iterator
from contextlib import closing, nullcontext
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Protocol, TextIO
from urllib.parse import quote

from PyPoE.game.source.manifest import sha256
from PyPoE.support.progress import report_progress
from PyPoE.wiki.api import Snapshot, WikiAPI, sign_in_reader
from PyPoE.wiki.job_api import JobAPI
from PyPoE.wiki.poe1 import GEM_CLASSES as POE1_GEMS
from PyPoE.wiki.poe2.article import ArticleTemplate
from PyPoE.wiki.poe2.gems.infobox import GEM_CLASSES, GEM_FORMAT, GEM_ITEM_CLASSES, flat_gem
from PyPoE.wiki.poe2.publishing.article_review import HISTORICAL
from PyPoE.wiki.release.contracts import DATA_NAMESPACES, family_for
from PyPoE.wiki.sites import POE2, SITES, Site
from PyPoE.wiki.snapshot import import_wiki, read_snapshot, snapshot_report

MAIN_TEMPLATES = {
    "Item": "items",
    family_for(1, "incursion").template: "incursion",
    "MonsterBox": "monsters",
    "Ascendancy class": "ascendancies",
    "Buff": "buffs",
    "BuffBox": "buffs",
    "Map": "maps",
}
_TASK = re.compile(
    r"\{\{\s*(?:Template:)?(?:todo|stub|needs? (?:update|verification|image|cleanup)|outdated|update|fix|verify|fact|citation needed|better source needed|math rework needed|merge(?: portions)?(?: from| to)?|incomplete|cleanup|missing (?:information|data))\s*(?=[|}])(?:[^{}]|\{\{[^{}]*\}\})*\}\}|<!--\s*(?:TODO|FIXME)\b.*?-->|^[ \t]*--[ \t]*(?:TODO|FIXME)\b[^\n]*",
    re.IGNORECASE | re.DOTALL | re.MULTILINE,
)
_MAIN = re.compile(
    r"\{\{\s*(?:Template:)?(" + "|".join(MAIN_TEMPLATES) + r")\s*[|}]", re.IGNORECASE
)
_NAMES = {name.casefold(): name for name in MAIN_TEMPLATES}


def _emit(stream: TextIO, text: str) -> None:
    written = stream.write(text)
    if written is not None and written != len(text):
        msg = "Incomplete output write"
        raise OSError(msg)


def tasks(text: str) -> Iterator[tuple[int, str]]:
    for match in _TASK.finditer(text):
        yield text.count("\n", 0, match.start()) + 1, " ".join(match[0].split())[:500]


def _page_title(page: dict[str, object]) -> str:
    value = page.get("title")
    if not isinstance(value, str):
        msg = "Invalid wiki listing page title"
        raise ValueError(msg)
    return value


def discover(api: WikiAPI, namespaces: Iterable[int]) -> Iterator[str]:
    for namespace in namespaces:
        for page in api.listings(
            "allpages", apnamespace=namespace, apfilterredir="nonredirects", aplimit=500
        ):
            yield _page_title(page)


@dataclass(frozen=True, slots=True)
class Review:
    topic: str
    missing: tuple[str, ...] = ()
    reason: str = ""


def review(page: Snapshot, site: Site = POE2) -> Review:
    if page.model != "wikitext":
        return Review(page.model)
    if page.redirect:
        return Review("redirects")
    if HISTORICAL.search(page.text):
        return Review("historical")
    namespaces = DATA_NAMESPACES[site.game]
    if page.namespace in namespaces:
        topic = namespaces[page.namespace]
        name = family_for(site.game, topic).template
    elif page.namespace == 0 and (m := _MAIN.search(page.text)):
        name = _NAMES[m[1].casefold()]
        topic = MAIN_TEMPLATES[name]
        if topic == "incursion" and site.game != 1:
            return Review("editorial")
    else:
        return Review(
            {0: "editorial", 10: "templates"}.get(
                page.namespace, site.namespaces.get(page.namespace, "other")
            )
        )
    try:
        fields = ArticleTemplate.read(page.text, name).fields
    except ValueError as exc:
        return Review(topic, reason=str(exc))
    if fields.get("removal_version") or fields.get("is_in_game", "").casefold() in {
        "false",
        "0",
        "no",
    }:
        return Review("historical")
    required: list[str] = []
    reason = ""
    if name == "Item":
        required.extend(("class_id", "release_version"))
        if fields.get("rarity_id") == "unique":
            topic = "uniques"
            required.append("base_item")
        else:
            if not fields.get("base_item_id"):
                required.append("metadata_id")
            if site.game == 1:
                if fields.get("class_id") in POE1_GEMS:
                    topic = "gems"
                    required.append("skill_id")
                elif fields.get("class_id") in {"Map", "MapKey"}:
                    topic = "maps"
                    required.append("map_series")
            elif fields.get("class_id") in GEM_ITEM_CLASSES:
                topic = "gems"
                if fields.get("gem_format") != str(GEM_FORMAT) or not flat_gem(fields):
                    reason = f"Older gem reader layout. Use format {GEM_FORMAT} with flat tables."
                if fields.get("class_id") in GEM_CLASSES:
                    required.extend(("skill_id", "gem_effect_id", "gem_description"))
    elif topic in namespaces.values() or topic == "incursion":
        required.append(family_for(site.game, topic).identity)
    elif topic == "monsters" and not fields.get("metadata_id"):
        reason = "No explicit monster metadata ID. Resolve the name against client variants."
    elif topic == "ascendancies":
        required.append("name")
    return Review(topic, tuple(key for key in required if not fields.get(key)), reason)


class AuditArgs(Protocol):
    snapshot: Path | None
    login_reader: bool
    game: int
    output: Path | None
    cache: Path


def audit_command(args: AuditArgs) -> int:
    if args.snapshot and args.login_reader:
        msg = "--login-reader requires --live"
        raise ValueError(msg)
    site = SITES[args.game]
    output = args.output.expanduser() if args.output else Path(site.domain.split(".")[0] + "-audit")
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        msg = f"Use an empty output directory: {output}"
        raise ValueError(msg)
    # Closing gzip after a late input error would turn a partial scan into a
    # valid, replayable archive. Expose it last, after all reports succeed.
    with TemporaryDirectory(prefix=".pypoe-", dir=output) as temp:
        staged = Path(temp)
        job = JobAPI.inherited() if args.login_reader else None
        api = job or (WikiAPI(site.game) if not args.snapshot else None)
        with closing(api.session) if api and not job else nullcontext():
            if api and api.site != site:
                msg = "This reader session belongs to a different wiki."
                raise ValueError(msg)
            if api and args.login_reader and job is None:
                sign_in_reader(api)
            summary = _write_audit(args, staged, site, api)
        if api and site.game == POE2.game:
            from PyPoE.wiki.release.indexes import prepare_snapshot

            try:
                prepare_snapshot(staged / "pages.jsonl.gz", site)
            except (OSError, ValueError, TypeError, KeyError) as exc:
                _emit(sys.stderr, f"Snapshot index skipped: {exc}\n")
        names = ("issues.jsonl", "report.json", "pages.jsonl.gz")
        if any((output / name).exists() for name in names):
            msg = f"Audit output files already exist in {output}"
            raise ValueError(msg)
        for name in names:
            moved = (staged / name).replace(output / name)
            if moved != output / name:
                msg = f"Could not move {name} into {output}"
                raise OSError(msg)
    _emit(sys.stdout, f"{summary} · {output}\n")
    return 0


def _write_audit(args: AuditArgs, output: Path, site: Site, api: WikiAPI | None) -> str:
    if api:
        pages = import_wiki(api, site.cache_path(args.cache.expanduser()), site.namespaces)
    else:
        snapshot = args.snapshot
        if snapshot is None:
            msg = "A snapshot path is required when auditing offline"
            raise ValueError(msg)
        snapshot_info = snapshot_report(snapshot, site)
        del snapshot_info
        pages = read_snapshot(snapshot, site)
    topics: Counter[str] = Counter()
    namespaces: Counter[str] = Counter()
    issues: Counter[str] = Counter()
    missing: Counter[str] = Counter()
    unavailable: list[str] = []
    stamps: set[str] = set()
    with (
        (output / "issues.jsonl").open("x", encoding="utf-8") as out,
        gzip.open(output / "pages.jsonl.gz", "xt", encoding="utf-8") as archive,
    ):

        def issue(kind: str, title: str, **details: object) -> None:
            issues[kind] += 1
            url = site.origin + "/wiki/" + quote(title.replace(" ", "_"), safe="/:")
            line = (
                json.dumps(
                    {"issue": kind, "title": title, "url": url, **details}, ensure_ascii=False
                )
                + "\n"
            )
            written = out.write(line)
            if written != len(line):
                msg = "Incomplete audit issue write"
                raise OSError(msg)

        for number, page in enumerate(pages):
            report_progress("Archiving", number, unit="pages")
            line = json.dumps(asdict(page), ensure_ascii=False) + "\n"
            written = archive.write(line)
            if written != len(line):
                msg = "Incomplete audit archive write"
                raise OSError(msg)
            result = review(page, site)
            namespaces[site.namespaces.get(page.namespace) or "Main"] += 1
            stamps.add(page.server_time)
            topics[result.topic] += 1
            for line, task in tasks(page.text):
                issue(
                    "todo",
                    page.title,
                    topic=result.topic,
                    revision=page.revision,
                    line=line,
                    reason=task,
                )
            if result.missing:
                missing.update(result.missing)
                issue(
                    "missing_fields",
                    page.title,
                    topic=result.topic,
                    revision=page.revision,
                    fields=result.missing,
                )
            if result.reason:
                issue(
                    "review",
                    page.title,
                    topic=result.topic,
                    revision=page.revision,
                    reason=result.reason,
                )
        if api:
            report_progress("Checking missing links")
            for report in ("Wantedpages", "Wantedtemplates", "Wantedfiles"):
                try:
                    for wanted in api.listings("querypage", qppage=report, qplimit=api.list_limit):
                        issue(report, _page_title(wanted), links=wanted.get("value"))
                except ValueError as exc:
                    unavailable.append(str(exc))
    summary: dict[str, object] = {
        "wiki": site.api,
        "source": str(args.snapshot or "live"),
        "snapshot_sha256": sha256(output / "pages.jsonl.gz"),
        "complete_namespaces": list(site.namespaces) if api else [],
        "pages": topics.total(),
        **({"read_batch_limit": api.title_limit} if api and args.login_reader else {}),
        "namespaces": namespaces,
        "first_read": min(stamps, default=None),
        "last_read": max(stamps, default=None),
        "topics": topics,
        "issues": issues,
        "missing_fields": missing,
        "unavailable": unavailable,
    }
    raw_report = json.dumps(summary, ensure_ascii=False, indent=2) + "\n"
    written = (output / "report.json").write_text(raw_report, encoding="utf-8")
    if written != len(raw_report):
        msg = "Incomplete audit report write"
        raise OSError(msg)
    return f"{topics.total():,} pages · {issues['missing_fields']:,} with field gaps · {issues['todo']:,} TODOs"
