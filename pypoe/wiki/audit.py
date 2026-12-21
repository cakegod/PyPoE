"""Read-only inventory of article shapes, missing fields and editor requests."""

import gzip
import json
import re
import sys
from collections import Counter
from contextlib import closing, nullcontext
from dataclasses import asdict, dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, Protocol, TextIO, cast
from urllib.parse import quote

from pypoe.game.source.manifest import sha256
from pypoe.support.progress import report_progress
from pypoe.wiki.api import Snapshot, WikiAPI, sign_in_reader
from pypoe.wiki.audit_text import page_title, tasks
from pypoe.wiki.job_api import JobAPI
from pypoe.wiki.poe1 import GEM_CLASSES as POE1_GEMS
from pypoe.wiki.poe2.article import ArticleTemplate
from pypoe.wiki.poe2.gems.infobox import GEM_CLASSES, GEM_FORMAT, GEM_ITEM_CLASSES, flat_gem
from pypoe.wiki.poe2.publishing.article_review import HISTORICAL
from pypoe.wiki.release.contracts import DATA_NAMESPACES, family_for
from pypoe.wiki.sites import POE2, SITES, Site
from pypoe.wiki.snapshot import import_wiki, read_snapshot, snapshot_report

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

MAIN_TEMPLATES = {
    "Item": "items",
    family_for(1, "incursion").template: "incursion",
    "MonsterBox": "monsters",
    "Ascendancy class": "ascendancies",
    "Buff": "buffs",
    "BuffBox": "buffs",
    "Map": "maps",
}
_MAIN = re.compile(
    r"\{\{\s*(?:Template:)?(" + "|".join(MAIN_TEMPLATES) + r")\s*[|}]", re.IGNORECASE
)
_NAMES = {name.casefold(): name for name in MAIN_TEMPLATES}


def _emit(stream: TextIO, text: str) -> None:
    written = cast("int | None", stream.write(text))
    if written is not None and written != len(text):
        raise OSError("Incomplete output write")


@dataclass(frozen=True, slots=True)
class Review:
    topic: str
    missing: tuple[str, ...] = ()
    reason: str = ""


def _precheck_page(page: Snapshot) -> Review | None:
    if page.model != "wikitext":
        return Review(page.model)
    if page.redirect:
        return Review("redirects")
    if bool(HISTORICAL.search(page.text)):
        return Review("historical")
    return None


def _classify_page(page: Snapshot, site: Site) -> tuple[str, str] | Review:
    precheck = _precheck_page(page)
    if precheck is not None:
        return precheck
    namespaces = DATA_NAMESPACES[site.game]
    if page.namespace in namespaces:
        topic = namespaces[page.namespace]
        return topic, family_for(site.game, topic).template
    if bool(page.namespace == 0 and (m := _MAIN.search(page.text))):
        name = _NAMES[m[1].casefold()]
        topic = MAIN_TEMPLATES[name]
        if topic == "incursion" and site.game != 1:
            return Review("editorial")
        return topic, name
    return Review(
        {0: "editorial", 10: "templates"}.get(
            page.namespace, site.namespaces.get(page.namespace, "other")
        )
    )


def _is_historical(fields: Mapping[str, str]) -> bool:
    return bool(fields.get("removal_version")) or fields.get("is_in_game", "").casefold() in {
        "false",
        "0",
        "no",
    }


def _poe1_item_topic(
    fields: Mapping[str, str], topic: str, required: list[str]
) -> tuple[str, list[str], str]:
    kind = fields.get("class_id")
    if kind in POE1_GEMS:
        required.append("skill_id")
        return "gems", required, ""
    if kind in {"Map", "MapKey"}:
        required.append("map_series")
        return "maps", required, ""
    return topic, required, ""


def _poe2_item_topic(
    fields: Mapping[str, str], topic: str, required: list[str]
) -> tuple[str, list[str], str]:
    if fields.get("class_id") not in GEM_ITEM_CLASSES:
        return topic, required, ""
    if fields.get("gem_format") != str(GEM_FORMAT) or not flat_gem(fields):
        reason = f"Older gem reader layout. Use format {GEM_FORMAT} with flat tables."
    else:
        reason = ""
    if fields.get("class_id") in GEM_CLASSES:
        required.extend(("skill_id", "gem_effect_id", "gem_description"))
    return "gems", required, reason


def _item_requirements(
    site: Site, topic: str, fields: Mapping[str, str]
) -> tuple[str, list[str], str]:
    required = ["class_id", "release_version"]
    if fields.get("rarity_id") == "unique":
        return "uniques", [*required, "base_item"], ""
    if not bool(fields.get("base_item_id")):
        required.append("metadata_id")
    if site.game == 1:
        return _poe1_item_topic(fields, topic, required)
    return _poe2_item_topic(fields, topic, required)


def _field_requirements(
    site: Site,
    name: str,
    topic: str,
    fields: Mapping[str, str],
    namespaces: Mapping[int, str],
) -> tuple[str, list[str], str]:
    required: list[str] = []
    reason = ""
    if name == "Item":
        topic, required, reason = _item_requirements(site, topic, fields)
    elif topic in namespaces.values() or topic == "incursion":
        required.append(family_for(site.game, topic).identity)
    elif topic == "monsters" and not bool(fields.get("metadata_id")):
        reason = "No explicit monster metadata ID. Resolve the name against client variants."
    elif topic == "ascendancies":
        required.append("name")
    return topic, required, reason


def review(page: Snapshot, site: Site = POE2) -> Review:
    classified = _classify_page(page, site)
    if isinstance(classified, Review):
        return classified
    topic, name = classified
    try:
        fields = ArticleTemplate.read(page.text, name).fields
    except ValueError as exc:
        return Review(topic, reason=str(exc))
    if _is_historical(fields):
        return Review("historical")
    namespaces = DATA_NAMESPACES[site.game]
    topic, required, reason = _field_requirements(site, name, topic, fields, namespaces)
    return Review(topic, tuple(key for key in required if not bool(fields.get(key))), reason)


class AuditArgs(Protocol):
    snapshot: Path | None
    login_reader: bool
    game: int
    output: Path | None
    cache: Path


def audit_command(args: AuditArgs) -> int:
    if bool(args.snapshot) and args.login_reader:
        raise ValueError("--login-reader requires --live")
    site = SITES[args.game]
    output = (
        args.output.expanduser()
        if bool(args.output)
        else Path(site.domain.split(".")[0] + "-audit")
    )
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        raise ValueError(f"Use an empty output directory: {output}")
    # Closing gzip after a late input error would turn a partial scan into a
    # valid, replayable archive. Expose it last, after all reports succeed.
    with TemporaryDirectory(prefix=".pypoe-", dir=output) as temp:
        staged = Path(temp)
        job = JobAPI.inherited() if args.login_reader else None
        api = job or (WikiAPI(site.game) if not bool(args.snapshot) else None)
        with closing(api.session) if (bool(api) and not bool(job)) else nullcontext():
            if bool(api) and api.site != site:
                raise ValueError("This reader session belongs to a different wiki.")
            if bool(api) and args.login_reader and job is None:
                sign_in_reader(api)
            summary = _write_audit(args, staged, site, api)
        if bool(api) and site.game == POE2.game:
            from pypoe.wiki.release.indexes import prepare_snapshot

            try:
                prepare_snapshot(staged / "pages.jsonl.gz", site)
            except (OSError, ValueError, TypeError, KeyError) as exc:
                _emit(sys.stderr, f"Snapshot index skipped: {exc}\n")
        names = ("issues.jsonl", "report.json", "pages.jsonl.gz")
        if any((output / name).exists() for name in names):
            raise ValueError(f"Audit output files already exist in {output}")
        for name in names:
            moved = (staged / name).replace(output / name)
            if moved != output / name:
                raise OSError(f"Could not move {name} into {output}")
    _emit(sys.stdout, f"{summary} · {output}\n")
    return 0


def _source_pages(args: AuditArgs, site: Site, api: WikiAPI | None) -> Iterator[Snapshot]:
    if bool(api):
        return import_wiki(api, site.cache_path(args.cache.expanduser()), site.namespaces)
    snapshot = args.snapshot
    if snapshot is None:
        raise ValueError("A snapshot path is required when auditing offline")
    snapshot_info = snapshot_report(snapshot, site)
    del snapshot_info
    return read_snapshot(snapshot, site)


def _write_checked(stream: TextIO, text: str, message: str) -> None:
    written = stream.write(text)
    if written != len(text):
        raise OSError(message)


@dataclass(slots=True)
class _AuditArchive:
    site: Site
    out: TextIO
    archive: TextIO
    issues: Counter[str] = field(default_factory=Counter)
    namespaces: Counter[str] = field(default_factory=Counter)
    topics: Counter[str] = field(default_factory=Counter)
    missing: Counter[str] = field(default_factory=Counter)
    stamps: set[str] = field(default_factory=set)

    def issue(self, kind: str, title: str, **details: object) -> None:
        self.issues[kind] += 1
        url = self.site.origin + "/wiki/" + quote(title.replace(" ", "_"), safe="/:")
        line = (
            json.dumps({"issue": kind, "title": title, "url": url, **details}, ensure_ascii=False)
            + "\n"
        )
        _write_checked(self.out, line, "Incomplete audit issue write")

    def record(self, page: Snapshot) -> None:
        line = json.dumps(asdict(page), ensure_ascii=False) + "\n"
        _write_checked(self.archive, line, "Incomplete audit archive write")
        result = review(page, self.site)
        self.namespaces[self.site.namespaces.get(page.namespace) or "Main"] += 1
        self.stamps.add(page.server_time)
        self.topics[result.topic] += 1
        self._record_result(page, result)

    def _record_result(self, page: Snapshot, result: Review) -> None:
        for line, task in tasks(page.text):
            self.issue(
                "todo",
                page.title,
                topic=result.topic,
                revision=page.revision,
                line=line,
                reason=task,
            )
        if bool(result.missing):
            self.missing.update(result.missing)
            self.issue(
                "missing_fields",
                page.title,
                topic=result.topic,
                revision=page.revision,
                fields=result.missing,
            )
        if bool(result.reason):
            self.issue(
                "review",
                page.title,
                topic=result.topic,
                revision=page.revision,
                reason=result.reason,
            )

    def check_links(self, api: WikiAPI) -> list[str]:
        unavailable: list[str] = []
        report_progress("Checking missing links")
        for report in ("Wantedpages", "Wantedtemplates", "Wantedfiles"):
            try:
                for wanted in api.listings("querypage", qppage=report, qplimit=api.list_limit):
                    self.issue(report, page_title(wanted), links=wanted.get("value"))
            except ValueError as exc:
                unavailable.append(str(exc))
        return unavailable

    def summary(
        self, args: AuditArgs, output: Path, api: WikiAPI | None, unavailable: list[str]
    ) -> dict[str, object]:
        extra = {"read_batch_limit": api.title_limit} if (bool(api) and args.login_reader) else {}
        return {
            "wiki": self.site.api,
            "source": str(args.snapshot or "live"),
            "snapshot_sha256": sha256(output / "pages.jsonl.gz"),
            "complete_namespaces": list(self.site.namespaces) if bool(api) else [],
            "pages": self.topics.total(),
            **extra,
            "namespaces": self.namespaces,
            "first_read": min(self.stamps, default=None),
            "last_read": max(self.stamps, default=None),
            "topics": self.topics,
            "issues": self.issues,
            "missing_fields": self.missing,
            "unavailable": unavailable,
        }


def _write_report(output: Path, summary: Mapping[str, object]) -> None:
    raw_report = json.dumps(summary, ensure_ascii=False, indent=2) + "\n"
    written = (output / "report.json").write_text(raw_report, encoding="utf-8")
    if written != len(raw_report):
        raise OSError("Incomplete audit report write")


def _write_audit(args: AuditArgs, output: Path, site: Site, api: WikiAPI | None) -> str:
    pages = _source_pages(args, site, api)
    with (
        (output / "issues.jsonl").open("x", encoding="utf-8") as out,
        gzip.open(output / "pages.jsonl.gz", "xt", encoding="utf-8") as archive,
    ):
        audit = _AuditArchive(site, out, archive)
        for number, page in enumerate(pages):
            report_progress("Archiving", number, unit="pages")
            audit.record(page)
        unavailable = audit.check_links(api) if bool(api) else []
    summary = audit.summary(args, output, api, unavailable)
    _write_report(output, summary)
    return (
        f"{audit.topics.total():,} pages · {audit.issues['missing_fields']:,} with field gaps"
        f" · {audit.issues['todo']:,} TODOs"
    )
