#!/usr/bin/env bash
set -euo pipefail
out=.cache/goose/maintainer-ci
mkdir -p "$out"
tools/goose build goose/bench/maintainer.goose --offline -o "$out/maintainer"
python3 - "$out/maintainer" "$out" <<'PY'
import copy
import csv
import json
from pathlib import Path
import subprocess
import sys

binary = Path(sys.argv[1]).resolve()
root = Path(sys.argv[2]).resolve()

def run(*args, success=True):
    p = subprocess.run([binary, *map(str, args)], capture_output=True, check=False)
    assert (p.returncode == 0) == success, (args, p.returncode, p.stderr.decode(errors="replace"))
    if not success:
        assert not p.stdout, (args, p.stdout)
    return p.stdout

def page(title, namespace, revision, content, model="wikitext"):
    return dict(title=title, ns=namespace, revisions=[dict(
        revid=revision, slots={"main": {"contentmodel": model, "content": content}}
    )])

def response(pages):
    return {"query": {"pages": pages}}

def save(name, value):
    path = root / name
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
    return path

# Synthetic saved revisions, not assertions about today's wiki.
gem_id = "Gem:Metadata/Items/Gem/SkillGemFireball#FireballVariant"
pages = [
    page("Template:Item", 10, 101, "{{#invoke:Skill|main}}"),
    page("Module:Skill", 828, 102, """
local s = require('Module:Shared')
local d = mw.loadData('Module:Skill/data')
local r = mw.ext.cargo.query('skills', 'name')
return s
""", "Scribunto"),
    page("Fireball", 0, 103, """{{Item
|class_id=Active Skill Gem
|metadata_id=Metadata/Items/Gem/SkillGemFireball
|skill_id=FireballPlayer
|gem_effect_id=FireballVariant
}} [[Fiery support]]
"""),
    page("MediaWiki:Common.css", 8, 104, "", "css"),
    page("Passive Skill:Power", 10002, 105, "{{Passive skill|id=Power|stat1_id=damage|stat1_value=12}}"),
    page("modifier:strong", 10004, 106, "{{Mod|id=Strong|stat1_id=damage_+%}}"),
    page("Monster:Candlemass", 10006, 107, "{{MonsterBox|metadata_id=Metadata/Monsters/Boss|name=Candlemass}}"),
    page("Area:Lake", 10012, 108, "{{Area|id=Lake|connection_ids=Cave}}"),
    page("Widget:Example", 274, 109, ""),
]
api = save("snapshot.json", response(pages))
prefix = root / "index"
run("index", prefix, api)
facts = prefix.with_suffix(".facts.tsv")
evidence = prefix.with_suffix(".evidence.tsv")
triples = {tuple(row) for row in csv.reader(facts.read_text().splitlines(), delimiter="\t", quoting=csv.QUOTE_NONE)}
cites = list(csv.reader(evidence.read_text().splitlines(), delimiter="\t", quoting=csv.QUOTE_NONE))
assert all(len(row) == 3 for row in triples)
assert all(len(row) == 7 for row in cites)
assert triples == {tuple(row[:3]) for row in cites}
assert ("Page:Template:Item", "invokes", "Page:Module:Skill") in triples
assert ("Page:Module:Skill", "requires", "Page:Module:Shared") in triples
assert ("Page:Module:Skill", "loads_data", "Page:Module:Skill/data") in triples
assert ("Page:Module:Skill", "queries", "CargoTable:skills") in triples
assert ("Page:Module:Skill", "reads_field", "CargoField:skills.name") in triples
assert ("Page:Fireball", "transcludes", "Page:Template:Item") in triples
assert ("Page:Fireball", "game identity", gem_id) in triples
assert ["Page:Fireball", "game identity", gem_id, "Fireball", "103", "5", "direct"] in cites
assert ["Page:MediaWiki:Common.css", "revision", "=104", "MediaWiki:Common.css", "104", "0", "direct"] in cites
for title, identity in [("Passive Skill:Power", "Passive:Power"), ("Modifier:Strong", "Modifier:Strong"),
                        ("Monster:Candlemass", "Monster:Metadata/Monsters/Boss"), ("Area:Lake", "Area:Lake")]:
    assert ("Page:" + title, "game identity", identity) in triples, (title, triples)
assert ("Page:Widget:Example", "revision", "=109") in triples
again = root / "again"
run("index", again, api)
assert facts.read_bytes() == again.with_suffix(".facts.tsv").read_bytes()
assert evidence.read_bytes() == again.with_suffix(".evidence.tsv").read_bytes()

game = root / "game.tsv"
new = root / "new.tsv"
base = f"{gem_id}\tname\t=Fireball\n{gem_id}\tprimary\tSkill:FireballPlayer\n"
game.write_text(base + "Skill:FireballPlayer\tCastTime\t=1000\n")
new.write_text(base + "Skill:FireballPlayer\tCastTime\t=1100\n")
result = run("query", game, facts, evidence, gem_id, 100).decode()
rows = list(csv.DictReader(result.splitlines(), delimiter="\t", quoting=csv.QUOTE_NONE))
assert rows and any(row["source"] == "Page:Fireball" and row["target"] == gem_id
                    and row["revision"] == "103" and row["confidence"] == "direct" for row in rows), result
assert len(list(csv.DictReader(run("query", game, facts, evidence, "Unknown:NoSuchRecord", 10).decode().splitlines(), delimiter="\t"))) == 0
patch = json.loads(run("patch", game, new, facts, evidence, 100))
assert patch["change_counts"]["removed_records"] == 1 and patch["change_counts"]["added_records"] == 1, patch
assert any(row["entity"] == "Page:Fireball" for row in patch["review_candidates"]), patch
assert not any(f["relation"] == "revision" for f in patch["changed_facts"]), patch

# Every malformed batch must preserve a previously valid index.
prior = (facts.read_bytes(), evidence.read_bytes())
def rejected(value):
    path = save("invalid.json", value)
    run("index", prefix, api, path, success=False)
    assert (facts.read_bytes(), evidence.read_bytes()) == prior

rejected(response([pages[0]]))  # repeated exact page and revision
rejected(response([page("template:item", 10, 999, "")]))  # canonical alias
rejected(response([page("Different", 0, 101, "")]))  # duplicate revision
rejected(response([{"ns": 0, "title": "Missing", "missing": True}]))
rejected({"query": {"pages": [page("Partial", 0, 999, "")]}, "continue": {"rvcontinue": "unfinished"}})
rejected({"query": {"pages": {"1": page("Legacy", 0, 999, "")}}})
rejected({"query": {"pages": [page("Warnings", 0, 999, "")]}, "warnings": {}})
rejected(response([page("Template:Mismatch", 0, 999, "")]))
rejected(response([page("Unknown:Page", 9999, 999, "")]))
rejected(response([page("Modifier:Misplaced", 0, 999, "{{Mod|id=Wrong}}")]))
rejected(response([page("Passive Skill:Wrong", 10004, 999, "")]))
rejected(response([page("modifier:Strong", 10004, 999, "")]))
rejected(response([page("Unsupported", 0, 999, "", "unknown")]))
rejected(response([page("Bad\tTitle", 0, 999, "")]))
two = copy.deepcopy(page("Historical", 0, 999, ""))
two["revisions"].append(copy.deepcopy(two["revisions"][0]))
rejected(response([two]))
raw = root / "duplicate-key.json"
raw.write_text('{"query":{"pages":[],"pages":[]}}')
run("index", prefix, api, raw, success=False)
assert (facts.read_bytes(), evidence.read_bytes()) == prior
for bad_limit in ["0", "-1", "+1", "1001", "1.5", "1foo"]:
    run("query", game, facts, evidence, "Fireball", bad_limit, success=False)
    run("patch", game, new, facts, evidence, bad_limit, success=False)
bad_cite = root / "bad-cite.tsv"
bad_cite.write_text("Page:Fireball\tgame identity\tSkill:Other\tFireball\t103\t5\tdirect\n")
run("query", game, facts, bad_cite, "Fireball", 10, success=False)
run("patch", game, new, facts, bad_cite, 10, success=False)
# Direct evidence must have a matching revision-level metadata witness.
def query_rows(wiki_path, evidence_path, entity="Page:P"):
    result = run("query", game, wiki_path, evidence_path, entity, 100).decode()
    return list(csv.DictReader(result.splitlines(), delimiter="\t", quoting=csv.QUOTE_NONE))

meta = "Page:P\trevision\t=41"
identity = "Page:P\tgame identity\t" + gem_id
meta_proof = meta + "\tP\t41\t0\tdirect\n"
identity_proof = identity + "\tP\t41\t1\tdirect\n"
w = root / "provenance.facts.tsv"
e = root / "provenance.evidence.tsv"
w.write_text(meta + "\n" + identity + "\n")
e.write_text(meta_proof + identity_proof)
identity_rows = lambda: [r for r in query_rows(w, e) if r["source"] == "Page:P" and r["target"] == gem_id]
rows = identity_rows()
assert rows and all(r["claim_confidence"] == "direct" and r["confidence"] == "direct"
                    and r["revision_status"] == "verified" for r in rows), rows
# Claim mismatch with a supplied snapshot revision is not direct.
e.write_text(meta_proof + identity + "\tP\t42\t1\tdirect\n")
rows = identity_rows()
assert rows and all(r["claim_confidence"] == "direct" and r["confidence"] == "unresolved"
                    and r["revision_status"] == "conflict" for r in rows), rows
# A change to the gem itself yields explicit review candidates on both sides.
changed = root / "changed-gem.tsv"
changed.write_text(game.read_text().replace("=Fireball\n", "=Updated Fireball\n"))
plan = json.loads(run("patch", game, changed, w, e, 10))
candidates = [r for r in plan["review_candidates"] if r["entity"] == "Page:P"]
assert candidates and all(r["confidence"] == "unresolved" and r["page_revision"] is None
                          and r.get("page_revision_conflict") for r in candidates), plan
# A metadata fact whose exact witness is absent differs from having no
# metadata at all; neither can establish direct confidence.
e.write_text(identity_proof)
rows = identity_rows()
assert rows and all(r["confidence"] == "unresolved" and r["revision_status"] == "unverified" for r in rows), rows
w.write_text(identity + "\n")
rows = identity_rows()
assert rows and all(r["confidence"] == "candidate" and r["revision_status"] == "missing" for r in rows), rows
w.write_text(meta + "\n" + identity + "\n")
for forged in [identity + "\tP\t41\t0\tdirect\n",
               meta + "\tP\t42\t0\tdirect\n",
               meta + "\tOther\t41\t0\tdirect\n",
               meta + "\tP\t41\t0\tcandidate\n"]:
    e.write_text(forged)
    run("query", game, w, e, "Page:P", 10, success=False)
    run("patch", game, changed, w, e, 10, success=False)
# Mixing wiki facts into the game side must not promote them to game facts.
empty = root / "empty.tsv"
empty.write_text("")
for kind in ["Page", "CargoTable", "CargoField", "CSSClass", "CSSId", "ResourceLoader", "Article", "TemplateParam", "LuaFunction"]:
    forged = root / "forged-game.tsv"
    for row in [f"{kind}:Fake\tname\t=Fake\n", f"Skill:S\tlink\t{kind}:Fake\n"]:
        forged.write_text(row)
        run("query", forged, empty, empty, f"{kind}:Fake", 10, success=False)
        run("patch", forged, changed, empty, empty, 10, success=False)
run("query", game, facts, evidence, "x" * 257, 10, success=False)
# Context packs preserve ranked facts, bind excerpts to the exact saved
# revision, and never describe unavailable source as present.
retrieved = root / "retrieval.tsv"
retrieved.write_bytes(run("query", game, facts, evidence, gem_id + " | game", 100))
raw_context = run("context", retrieved, 8192, api)
packed = json.loads(raw_context)
assert len(raw_context) <= 8192 and packed["untrusted_data"] is True
assert packed["format"] == "maintainer.context.v1"
assert packed["coverage"]["included_facts"] + packed["coverage"]["omitted_facts"] == packed["coverage"]["input_facts"]
assert [r["rank"] for r in packed["facts"]] == list(range(1, len(packed["facts"]) + 1))
assert any(p["page"] == "Fireball" and p["revision"] == 103 and "gem_effect_id=FireballVariant" in p["text"]
           and p["untrusted_data"] for p in packed["passages"]), packed
smaller = run("context", retrieved, 2048, api)
assert len(smaller) <= 2048
assert json.loads(smaller)["coverage"]["included_facts"] <= packed["coverage"]["included_facts"]
stale_pages = copy.deepcopy(pages)
stale_pages[2]["revisions"][0]["revid"] = 9999
stale = save("stale.json", response(stale_pages))
missing = json.loads(run("context", retrieved, 8192, stale))
assert any(f["page"] == "Fireball" and f["snapshot_status"] == "revision_mismatch" and f["passage"] is None
           for f in missing["facts"]), missing
assert not any(p["page"] == "Fireball" for p in missing["passages"])
for bad_limit in ["255", "16777217", "+8192"]:
    run("context", retrieved, bad_limit, api, success=False)
run("context", bad_cite, 8192, api, success=False)
run("context", retrieved, 8192, api, api, success=False)
assert any(f["page"] == "Fireball" and f["snapshot_status"] == "revision_mismatch"
           and f["confidence"] == "unresolved" for f in missing["facts"])
# A syntactically valid TSV can claim a real line for a fabricated triple.
# Merely matching the saved revision/line is not verification of the claim.
reader = csv.DictReader(retrieved.read_text().splitlines(), delimiter="\t")
header = reader.fieldnames
direct = next(row for row in reader if row["page"] == "Fireball" and row["line"] != "0"
              and row["confidence"] == "direct")
fake_context = root / "forged-context.tsv"
def write_context_rows(items):
    with fake_context.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=header, delimiter="\t", lineterminator="\n", quoting=csv.QUOTE_NONE)
        writer.writeheader()
        for rank, row in enumerate(items, 1):
            writer.writerow(dict(row, rank=str(rank)))
write_context_rows([dict(direct, target="Skill:InventedClaim")])
forged = json.loads(run("context", fake_context, 8192, api))
assert forged["facts"][0]["snapshot_status"] == "citation_not_reproduced"
assert forged["facts"][0]["confidence"] == "unresolved" and forged["facts"][0]["input_confidence"] == "direct"
assert forged["facts"][0]["passage"] is None and not forged["passages"]
# Exact revision metadata is valid but has no corresponding source passage.
write_context_rows([dict(direct, source="Page:Fireball", predicate="revision", target="=103",
                         distance="0", line="0")])
metadata = json.loads(run("context", fake_context, 8192, api))
assert metadata["facts"][0]["snapshot_status"] == "matched_metadata"
assert metadata["facts"][0]["passage"] is None and not metadata["passages"]
# Conflicting row revisions cannot both be certified by a single snapshot.
write_context_rows([direct, dict(direct, revision="9999")])
mixed = json.loads(run("context", fake_context, 8192, api))
assert all(f["confidence"] == "unresolved" and f["revision_status"] == "conflict" for f in mixed["facts"]), mixed

# A revision-only change is metadata, not a semantic difference. A changed
# template invocation is review evidence, not proof of any rendered change.
revision_pages = copy.deepcopy(pages)
revision_pages[0]["revisions"][0]["revid"] = 2001
revised_api = save("revised.json", response(revision_pages))
revised = root / "revised"
run("index", revised, revised_api)
revision_plan = json.loads(run("wiki-impact", facts, evidence, revised.with_suffix(".facts.tsv"),
                               revised.with_suffix(".evidence.tsv"), 10))
assert revision_plan["scope"] == "wiki_change"
assert not revision_plan["changed_facts"] and not revision_plan["review_candidates"], revision_plan
revision_pages[0]["revisions"][0]["slots"]["main"]["content"] = "{{#invoke:Another module|main}}"
changed_api = save("changed.json", response(revision_pages))
updated = root / "updated"
run("index", updated, changed_api)
wiki_change = json.loads(run("wiki-impact", facts, evidence, updated.with_suffix(".facts.tsv"),
                             updated.with_suffix(".evidence.tsv"), 20))
assert wiki_change["scope"] == "wiki_change" and wiki_change["render_status"] == "not_evaluated"
changes = {(x["side"], x["source"], x["relation"], x["target"]) for x in wiki_change["changed_facts"]}
assert ("removed", "Page:Template:Item", "invokes", "Page:Module:Skill") in changes, wiki_change
assert ("added", "Page:Template:Item", "invokes", "Page:Module:Another module") in changes, wiki_change
assert not any(x["relation"] == "revision" for x in wiki_change["changed_facts"])
assert any(x["entity"] == "Page:Fireball" for x in wiki_change["review_candidates"]), wiki_change
# Verify each side's chosen transitive article witness and change trigger
# against that side's indexed facts (never the union across revisions).
side_facts = {"removed": set(facts.read_text().splitlines()),
              "added": set(updated.with_suffix(".facts.tsv").read_text().splitlines())}
fireball_candidates = [x for x in wiki_change["review_candidates"] if x["entity"] == "Page:Fireball"]
assert {x["side"] for x in fireball_candidates} == {"removed", "added"}
for candidate in fireball_candidates:
    side = candidate["side"]
    node = candidate["entity"]
    for edge in candidate["witness"]:
        assert edge["source"] == node
        assert "\t".join(edge[key] for key in ("source", "relation", "target")) in side_facts[side]
        node = edge["target"]
    assert node == candidate["changed_source"]
    trigger = candidate["trigger"]
    assert (side, trigger["source"], trigger["relation"], trigger["target"]) in changes
run("wiki-impact", facts, bad_cite, updated.with_suffix(".facts.tsv"), updated.with_suffix(".evidence.tsv"), 10, success=False)
run("wiki-impact", facts, evidence, updated.with_suffix(".facts.tsv"), updated.with_suffix(".evidence.tsv"), 0, success=False)
print(f"maintainer acceptance: {len(triples)} unique wiki facts, {len(cites)} citations; indexed, queried, planned, validated")
PY
