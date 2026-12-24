#!/usr/bin/env bash
set -euo pipefail
out=.cache/goose/maintainer-ci
mkdir -p "$out"
tools/goose build goose/bench/maintainer.goose --offline -o "$out/maintainer"
python3 - "$out/maintainer" "$out" <<'PY'
import copy
import csv
import hashlib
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
# Batch queries reuse one validated corpus without changing any individual
# ranking, provenance, or empty-result semantics. Invalid requests are local.
requests = [dict(query=gem_id + " | game", limit=20),
            dict(query="CargoTable:skills | cargo", limit=20),
            dict(query="Unknown:NoSuchRecord", limit=10),
            dict(query="Fireball | nonsense", limit=10),
            dict(query="Fireball", limit=0),
            dict(query=gem_id + " | game", limit=20),
            dict(query="Fireball\x00", limit=10),
            dict(query="x"*257, limit=10),
            dict(query="Fireball", limit=-1),
            dict(query="Fireball", limit=1001)]
request_file = save("batch-requests.json", requests)
batch = list(map(json.loads, run("query-batch", game, facts, evidence, request_file).splitlines()))
assert len(batch) == len(requests)
for i, (request, entry) in enumerate(zip(requests, batch)):
    assert entry["index"] == i + 1 and entry["query"] == request["query"] and entry["limit"] == request["limit"]
    if i in (3, 4, 6, 7, 8, 9):
        assert entry["ok"] is False and entry["tsv"] is None
    else:
        assert entry["ok"] is True
        assert entry["tsv"].encode() == run("query", game, facts, evidence, request["query"], request["limit"])
assert batch[0]["tsv"] == batch[5]["tsv"]
run("query-batch", game, facts, bad_cite, request_file, success=False)
for bad_requests in [[], {}, [{"query": "Fireball", "limit": 1.5}],
                     [{"query": "Fireball", "limit": 1, "extra": True}],
                     [{"query": "Fireball", "limit": 1000}] * 11,
                     [{"query": "Fireball", "limit": 1}] * 101]:
    run("query-batch", game, facts, evidence, save("bad-requests.json", bad_requests), success=False)
bad_requests = root / "bad-requests.json"
for invalid_json in ['[{"query":"Fireball","query":"Other","limit":1}]',
                     '[{"query":"Fireball","qu\\u0065ry":"Other","limit":1}]',
                     '[{"query":"Fireball","limit":1.0}]',
                     '[{"query":"Fireball","limit":1e2}]',
                     '[{"query":"Fireball","limit":1}]trailing']:
    bad_requests.write_text(invalid_json)
    run("query-batch", game, facts, evidence, bad_requests, success=False)

# Prose passages retrieve mechanics from saved source, not invented graph edges.
prose_text = "== Mechanics ==\nA fireball projectile explodes on impact, igniting nearby foes. β\n\nThe projectiles travel toward the target.\n"
prose_pages = [page("Fireball", 0, 103, prose_text),
               page("Unrelated", 0, 2002, "== Description ==\nCold damage chills the opponent.\n"),
               page("Template:Hidden", 10, 2003, "A fireball projectile explodes on impact.\n")]
prose_api = save("prose-api.json", response(prose_pages))
raw_prose = run("prose", "-", "projectile explodes impact", 10, 4096, prose_api)
prose = json.loads(raw_prose)
assert len(raw_prose) <= 4096 and prose["format"] == "maintainer.prose.v1"
assert prose["results"] and prose["results"][0]["page"] == "Fireball", prose
for result in prose["results"]:
    assert result["page"] == "Fireball" and result["revision"] == 103
    lo, hi = result["start_byte"], result["end_byte"]
    assert prose_text.encode()[lo:hi].decode() == result["text"]
    assert prose_text.encode()[:lo].count(b"\n") + 1 == result["first_line"]
    assert result["confidence"] == "lexical_candidate" and result["untrusted_data"] is True
    assert result["graph_boost_milli"] == 0
assert prose["coverage"]["included"] == len(prose["results"])
# A graph hint can rank a passage only when the page/revision is matched.
hinted = json.loads(run("prose", retrieved, "projectile explodes impact", 10, 4096, prose_api))
assert all(row["confidence"] == "lexical_candidate" for row in hinted["results"])
assert any(row["graph_boost_milli"] > 0 for row in hinted["results"]), hinted
stale_prose = copy.deepcopy(prose_pages)
stale_prose[0]["revisions"][0]["revid"] = 4000
stale_prose_api = save("stale-prose.json", response(stale_prose))
stale_hints = json.loads(run("prose", retrieved, "projectile explodes impact", 10, 4096, stale_prose_api))
assert all(row["graph_boost_milli"] == 0 for row in stale_hints["results"]), stale_hints
assert json.loads(run("prose", "-", "impossibleword", 10, 4096, prose_api))["results"] == []
run("prose", "-", "projectile", 10, 4096, prose_api, prose_api, success=False)
run("prose", "-", "projectile", 0, 4096, prose_api, success=False)

# A corpus inventory proves complete *supplied namespace scope*, never site
# coverage or ownership. Preserve exact content/batch digests and page IDs.
site = "https://www.poe2wiki.net/api.php"
def corpus_page(id_, title, revision, content):
    return dict(page(title, 0, revision, content), pageid=id_, lastrevid=revision)

alpha = corpus_page(1, "Alpha", 3001, "Unicode β\n")
beta = corpus_page(2, "Beta", 3002, "A second page")
old_batch = save("corpus-old.json", response([alpha]))
beta_batch = save("corpus-beta.json", response([beta]))
new_alpha = corpus_page(1, "Alpha", 4001, "Unicode β\n")
new_batch = save("corpus-new.json", response([new_alpha]))
moved_alpha = corpus_page(1, "Alpha moved", 3001, "Unicode β\n")
moved_batch = save("corpus-moved.json", response([moved_alpha]))
def inventory(name, items):
    return save(name, response([{k: row[k] for k in ("pageid", "ns", "title", "lastrevid")} for row in items]))
old_inventory = inventory("corpus-old-inventory.json", [alpha, beta])
new_inventory = inventory("corpus-new-inventory.json", [new_alpha])
def corpus_spec(name, batches, inventory_path=None, scope=(0,), site=site, format_="api"):
    value = {"site": site, "batches": [dict(path=str(path), format=format_) for path in batches]}
    if inventory_path is not None:
        value["inventory"] = dict(path=str(inventory_path), complete_namespaces=list(scope))
    return save(name, value)

spec = corpus_spec("old-spec.json", [old_batch, beta_batch], old_inventory)
manifest_raw = run("corpus-manifest", spec)
manifest = json.loads(manifest_raw)
assert manifest["format"] == "maintainer.corpus.v1" and manifest["site"] == site
assert manifest["complete_namespaces"] == [0] and len(manifest["pages"]) == 2, manifest
assert manifest["pages"][0]["content_sha256"] == hashlib.sha256("Unicode β\n".encode()).hexdigest()
assert manifest_raw == run("corpus-manifest", corpus_spec("reordered-spec.json", [beta_batch, old_batch], old_inventory))
assert len(run("corpus-delta", spec, spec).splitlines()) == 1
def delta(spec_after):
    return {int(row["pageid"]): row["change"] for row in csv.DictReader(
        run("corpus-delta", spec, spec_after).decode().splitlines(), delimiter="\t")}
assert delta(corpus_spec("incomplete-spec.json", [new_batch])) == {1: "revision_only", 2: "unobserved"}
assert delta(corpus_spec("complete-spec.json", [new_batch], new_inventory)) == {1: "revision_only", 2: "absent_from_after_scope"}
assert delta(corpus_spec("moved-spec.json", [moved_batch, beta_batch])) == {1: "moved"}
assert json.loads(run("corpus-manifest", corpus_spec("unmatched-spec.json", [new_batch], old_inventory)))["complete_namespaces"] == []
run("corpus-manifest", corpus_spec("wrong-site.json", [new_batch], site="https://www.poewiki.net/api.php"), success=False)
run("corpus-manifest", corpus_spec("duplicate-batch.json", [old_batch, old_batch]), success=False)
run("corpus-manifest", corpus_spec("overlap-batch.json", [old_batch, new_batch]), success=False)
jsonl = root / "corpus-raw.jsonl"
jsonl.write_text(json.dumps(dict(page_id=1, namespace=0, title="Alpha", revision=3001,
    model="wikitext", text="Unicode β\n", server_time="2026-01-01T00:00:00Z"))+"\n")
jl_manifest = json.loads(run("corpus-manifest", corpus_spec("jsonl-spec.json", [jsonl], format_="jsonl")))
assert jl_manifest["pages"][0]["content_sha256"] == manifest["pages"][0]["content_sha256"]

# Observed parse output is a separately hashed capture of one page revision;
# it is not silently treated as a direct source-line or transclusion revision.
parse = {"parse": {"title": "Fireball", "ns": 0, "pageid": 1234, "revid": 103,
                   "templates": [{"ns": 10, "title": "Template:Item", "exists": True}], "links": []}}
def capture_spec(value):
    raw = save("parse.json", value)
    capture = dict(site="https://www.poe2wiki.net", title="Fireball", ns=0, pageid=1234,
                   revid=103, captured_at="2026-12-24T05:00:00Z",
                   sha256=hashlib.sha256(raw.read_bytes()).hexdigest())
    return raw, capture

observed = root / "observed"
def observe(value):
    raw, capture = capture_spec(value)
    run("observe", save("capture.json", capture), raw, facts, evidence, observed)
    return [list(csv.DictReader(observed.with_suffix(suffix).read_text().splitlines(), delimiter="\t"))
            for suffix in (".observed.tsv", ".coverage.tsv", ".comparison.tsv")]
obs, cov, comp = observe(parse)
assert any(row["property"] == "templates" and row["target"] == "Page:Template:Item" and
           row["page_revision"] == "103" for row in obs), obs
assert any(row["target"] == "Page:Template:Item" and row["status"] == "both" for row in comp), comp
assert any(row["property"] == "links" and row["coverage"] == "provided" for row in cov), cov
warned = dict(parse, warnings={"parse": {"warnings": "sample"}})
warned["parse"] = dict(parse["parse"], templates=[])
_, _, comp = observe(warned)
assert any(row["target"] == "Page:Template:Item" and row["status"] == "static_unconfirmed" for row in comp), comp
prior_observed = [observed.with_suffix(suffix).read_bytes() for suffix in
                  (".observed.tsv", ".coverage.tsv", ".comparison.tsv")]
raw, capture = capture_spec(parse)
capture["sha256"] = "0"*64
run("observe", save("bad-capture.json", capture), raw, facts, evidence, observed, success=False)
assert prior_observed == [observed.with_suffix(suffix).read_bytes() for suffix in
                          (".observed.tsv", ".coverage.tsv", ".comparison.tsv")]
print(f"maintainer acceptance: {len(triples)} unique wiki facts, {len(cites)} citations; indexed, queried, planned, packed, batch/prose/corpus/observed validated")
PY
