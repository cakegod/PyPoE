#!/usr/bin/env bash
# Offline acceptance. Inputs named in the optional capture must already exist.
set -euo pipefail
if (( $# < 2 || $# > 3 )); then
    echo "Usage: $0 MAINTAINER_BINARY FRESH_OUTPUT_DIR [SAVED_AMAZON_CAPTURE_DIR]" >&2
    exit 2
fi
python3 - "$@" <<'PY'
import copy
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import time

binary = str(Path(sys.argv[1]).resolve())
base = Path(sys.argv[2]).resolve()
base.mkdir(parents=True)
site = "https://www.poe2wiki.net/api.php"
metrics = {}

def sha(data):
    return hashlib.sha256(data).hexdigest()

def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
    return str(path)

def load(path):
    return json.loads(Path(path).read_bytes())

def page(title, pid, rev, content, ns=0, model="wikitext"):
    return {"title": title, "pageid": pid, "ns": ns, "lastrevid": rev,
            "revisions": [{"revid": rev, "slots": {"main": {"contentmodel": model, "content": content}}}]}

def snapshot(path, pages):
    return dump(path, {"query": {"pages": pages}})

def pinned(d, path):
    return dump(d / "source-spec.json", {"site": site, "batches": [
        {"path": path, "format": "api", "sha256": sha(Path(path).read_bytes())}]})

def captured(d, request, rows, name="cargo"):
    q = dump(d / (name + "-request.json"), request)
    r = dump(d / (name + "-response.json"), {"cargoquery": [{"title": row} for row in rows]})
    c = dump(d / (name + "-capture.json"), {"site": site, "captured_at": "2026-01-01T00:00:00Z",
                 "request_sha256": sha(Path(q).read_bytes()), "response_sha256": sha(Path(r).read_bytes())})
    return {"capture": c, "request": q, "response": r}

def run(name, *args, bad=False):
    started = time.monotonic()
    p = subprocess.run([binary, *map(str, args)], capture_output=True)
    (base / (name + ".stdout")).write_bytes(p.stdout)
    (base / (name + ".stderr")).write_bytes(p.stderr)
    metrics[name] = {"status": p.returncode, "bytes": len(p.stdout), "elapsed_ms": round((time.monotonic() - started)*1000, 3)}
    if bad:
        assert p.returncode != 0 and not p.stdout, (name, p.returncode, p.stdout[:300])
        return
    assert p.returncode == 0, (name, p.stderr.decode(errors="replace")[-2000:])
    if p.stdout.strip():
        return json.loads(p.stdout)

def task(d, spec, name, bad=False):
    return run(name, "maintenance-task", dump(d / (name + "-task.json"), spec), bad=bad)

def table(d, title, raw, kind, key, revision=17, pages=None, rules=None, candidate=None):
    cap = snapshot(d / "wiki.json", pages or [page(title, 1, revision, raw)])
    req = {"page": title, "revision": revision, "source_sha256": sha(Path(cap).read_bytes()),
           "table": 1, "key_kind": kind, "identity_column": key, "rules": rules or []}
    if candidate is not None:
        req["candidate"] = {"text": candidate, "table": 1}
    return {"snapshot": cap, "request": dump(d / "table-request.json", req), "limit": 100, "byte_limit": 262144}

def cells(report):
    return {(r["key"], c["column"]): c for r in report["table"]["rows"] for c in r["cells"]}

def verify_spans(report, raw):
    raw = raw.encode()
    for c in cells(report).values():
        if isinstance(c["value"], str):
            span = c["value_span"]
            assert raw[span["start_byte"]:span["end_byte"]].decode() == c["value"]

def safe(report):
    assert report["policy"] == "review_only" and report["publish_authorized"] is False
    assert report["table"]["rendered_equivalence"] == "not_executed"

# Holdout 1: the Item/SkillGems/Skill join in the user's pasted Lua.
# A second independently renamed schema checks genericity. The source rows
# are supplied observations, not live query results. Gold is computed before
# invoking the native CLI, without using any of its output.
population = [
    (102, None, "Base-A", 0, "A"), (102, None, "Base-A", 0, "B"),
    (103, None, "Base-A", 0, "C"), (104, None, "Base-A", 2, "Z"),
    (105, None, "Base-B", 0, "D"), (106, "Standalone", "Base-A", 0, "E"),
]
gold = [r for r in population if r[1] is None and r[2] == "Base-A" and r[3] == 0]
assert len(gold) == 3 and len({r[0] for r in gold}) == 2

for renamed in (False, True):
    label = "renamed-joined" if renamed else "item-joined"
    d = base / label
    d.mkdir()
    tables = ["catalogue", "links", "effects"] if renamed else ["items", "skill_gems", "skill"]
    meta, parent, ns, sid = ("meta", "parent", "namespace", "skill_id") if renamed else ("metadata_id", "base_item_id", "_pageNamespace", "id")
    fieldmap = {"pid": "i._pageID", "metadata": f"i.{meta}", "base": f"i.{parent}", "ns": f"i.{ns}", "skill": f"s.{sid}", "gem_pid": "g._pageID", "skill_pid": "s._pageID"}
    q = {"action": "cargoquery", "tables": ",".join(f"{n}={a}" for n, a in zip(tables, "igs")),
         "fields": ",".join(f"{v}={k}" for k, v in fieldmap.items()),
         "join_on": "i._pageID=g._pageID,g._pageID=s._pageID",
         "where": f"i.{meta} IS NULL AND i.{parent}='Base-A' AND i.{ns}=0", "limit": 50}
    rows = [{"pid": p, "metadata": m, "base": b, "ns": n, "skill": s, "gem_pid": p, "skill_pid": p} for p,m,b,n,s in gold]
    cap = captured(d, q, rows)
    raw = "{| class=\"wikitable\"\n! Identity !! Parent\n|-\n| A || Base-A\n|-\n| B || Wrong\n|-\n| C || Base-A\n|}"
    tab = table(d, "Variant index", raw, "Skill", "Identity", candidate=raw)
    src = pinned(d, tab["snapshot"])
    intent = {"tables": [{"table": n, "alias": a} for n,a in zip(tables,"igs")],
              "select": [{"field": v, "as": k} for k,v in fieldmap.items()],
              "joins": [{"left": "i._pageID", "right": "g._pageID"}, {"left": "g._pageID", "right": "s._pageID"}],
              "filters": [{"field": fieldmap["metadata"], "op": "is_null"}, {"field": fieldmap["base"], "op": "eq", "value": "Base-A"}, {"field": fieldmap["ns"], "op": "eq", "value": 0}],
              "row_key": ["pid", "skill"], "limit": 50}
    empty = d / "empty.tsv"
    empty.touch()
    spec = {"table": tab, "source_spec": src, "wiki_scope": "wiki", "byte_limit": 262144,
            "cargo": dict(cap, scope="cargo", artifact="sample.json", key_kind="Skill", key_field=fieldmap["skill"], columns=[{"column":"Parent","field":fieldmap["base"]}]),
            "cargo_plan": {"intent": dump(d/"intent.json", intent), "wiki_facts": str(empty), "evidence": str(empty)}}
    x = task(d, spec, label)
    safe(x); verify_spans(x, raw)
    plan = x["cargo_plan"]
    assert plan["sample_key_checked"] and plan["capture"]["returned_rows"] == 3
    assert plan["row_key"]["distinct_keys"] == 3 and plan["row_unit"] == "raw_joined_rows_no_grouping"
    c = cells(x)
    assert c[("Skill:B", "Parent")]["resolved"]["comparison"] == "different_supplied_source_bytes"
    assert c[("Skill:A", "Parent")]["resolved"]["comparison"] == "same_supplied_source_bytes"
    assert x["table"]["coverage"]["source_rows"] == 3
    if not renamed:
        for key, expected in [(["pid"], ("duplicate_observed_key", 2, 1, 0)), (["metadata"], ("missing_observed_key", 0, 0, 3))]:
            key_intent = dict(intent, row_key=key)
            p = run("joined-" + key[0], "cargo-plan", src, empty, empty,
                    dump(d / (key[0]+".json"), key_intent), cap["capture"], cap["request"], cap["response"])
            assert not p["sample_key_checked"]
            k = p["row_key"]
            assert (k["status"], k["distinct_keys"], k["duplicate_key_rows"], k["missing_key_rows"]) == expected
        bad_rows = copy.deepcopy(rows)
        bad_rows[1]["gem_pid"] = 999
        bad_cap = captured(d, q, bad_rows, "contradictory")
        bad = copy.deepcopy(spec); bad["cargo"].update(bad_cap)
        task(d, bad, "contradictory-join", bad=True)
        bad = copy.deepcopy(spec); bad["cargo"]["scope"] = "wiki"
        task(d, bad, "duplicated-role-scope", bad=True)
        # Exact same revision/title/bytes, inconsistent stable page owner.
        conflict = snapshot(d/"conflicting-owner.json", [page("Variant index", 2, 17, raw)])
        bad = copy.deepcopy(spec)
        bad["source_spec"] = dump(d/"conflicting-source.json", {"site":site, "batches":[{"path":conflict,"format":"api","sha256":sha(Path(conflict).read_bytes())}]})
        task(d, bad, "shared-revision-owner-conflict", bad=True)

# Holdout 2: a source-defined recipe progression graph with colliding IDs
# across membership scopes. Missing edge/root values are not negatives.
d = base / "recipe-graph"
d.mkdir()
raw = "{|\n! Identity !! Previous !! Earlier\n|-\n| B || [[Same]] || [[Same]]\n|}"
tab = table(d, "Recipe progression", raw, "Recipe", "Identity", candidate=raw)
graph = {"tree":"Synthetic", "classes":[{"ascendancies":[{"id":"A"},{"id":"B"}]}], "nodes":{
    "root":{"in":[],"out":["1"]},
    "1":{"skill":1,"id":"R","name":"Start","ascendancyId":"A","isAscendancyStart":True,"out":["2"],"in":["root"]},
    "2":{"skill":2,"id":"A","name":"Same","ascendancyId":"A","isNotable":True,"out":["3"],"in":["1"]},
    "3":{"skill":3,"id":"B","name":"Same","ascendancyId":"A","isNotable":True,"out":[],"in":["2"]},
    "4":{"skill":4,"id":"A","name":"Other","ascendancyId":"B","out":[],"in":[]}}, "skillOverrides":{}}
data = dump(d/"graph.json",graph)
official = dump(d/"graph-capture.json",{"revision":"0123456789abcdef0123456789abcdef01234567","sha256":sha(Path(data).read_bytes())})
cap = captured(d, {"action":"cargoquery","tables":"recipes","fields":"recipes.id=id,recipes.connections=edges,recipes.start=root","limit":50},
               [{"id":"R","edges":None,"root":None}])
spec = {"table":tab,"byte_limit":262144,
        "cargo":dict(cap,scope="rows",artifact="sample.json",key_kind="Recipe",key_field="recipes.id",columns=[],edge_field="recipes.connections",root_field="recipes.start",root_true="1",root_false="0"),
        "official":{"scope":"tree","artifact":"graph.json","capture":official,"data":data,"key_kind":"Recipe","selector":{
            "source":0,"kind":"TreeNode:","membership":{"relation":"ascendancyId","value":"TreeAscendancy:A"},
            "root":{"relation":"isAscendancyStart","value":"=true"},"mark":{"relation":"isNotable","value":"=true"},"edge":"out","mode":"undirected","reverse":False},
            "label_relation":"name","columns":[{"column":"Previous","mode":"predecessor","render":"link_label","empty":"N/A"},{"column":"Earlier","mode":"nearest_mark","render":"link_label","empty":"N/A"}]}}
x = task(d,spec,"recipe-graph");safe(x);verify_spans(x,raw)
g = x["graph"]
assert g["nodes"] == 3 and g["official_edges"] == 2 and g["cargo_edges"] == 0
assert g["official_edges_not_comparable"] == 2 and g["official_edges_not_observed_in_both_known_cargo_rows"] == 0
assert not g["root_disagreements"] and g["cargo_root_unknown"] == 1
for col in ("Previous","Earlier"):
    assert cells(x)[("Recipe:B", col)]["resolved"]["status"] == "held"

# Optional actual saved capture: exact hashes, fixed revision and independent
# expected spans frozen before candidate execution. No new HTTP requests.
if len(sys.argv) == 4:
    p = Path(sys.argv[3]).resolve()
    d = base / "amazon"
    d.mkdir()
    manifest = load(p/"review-manifest.json")
    for name,digest in manifest["files"].items():
        assert sha((p/name).read_bytes()) == digest, name
    assert sha((p/"official.json").read_bytes()) == "568b170cc9eccdefd9a83aef051d8e047eafca1badd6016e0e77e22a839e4e9b"
    snap = load(p/"wiki.json")
    amazon = next(v for v in snap["query"]["pages"] if v["title"]=="Amazon")
    raw = amazon["revisions"][0]["slots"]["main"]["content"]
    assert amazon["revisions"][0]["revid"] == 137884
    authored = re.findall(r"(?m)^\{\{psl\|id=([^|]+)\|format=tablerow\}\}\s*\|\|\s*([^\n]*?)\s*\|\|\s*([^\n]*?)\s*$",raw)
    assert len(authored)==9
    head = '{| class="wikitable sortable" style="text-align: center;"\n! Skill !! class="unsortable" | Modifiers !! Prerequisite !! Preceding Passive\n'
    candidate = head + "".join("|-\n{{Review row|id="+i+"|prerequisite="+a+"|preceding="+b+"}}\n" for i,a,b in authored)+"|}"
    projection = [{"column":"Skill","mode":"lookup","field":"Module:Passive skill link#skill"},{"column":"Modifiers","mode":"lookup","field":"Cargo:passive_skills.stat_text"}]
    rules = [{"template":"Template:Psl","identity_arg":"id","selector_arg":"format","selector_value":"tablerow","outputs":projection,
              "contract":{"page":"Module:Passive skill link","revision":110344,"sha256":"7f080dd351c8b0ab3118fabc5777d1233301b996b0c53aa87b60ce4e8aa577ec","first_line":241,"last_line":251,
                          "witnesses":["tpl_args.format == 'tablerow'","'| %s\\n| %s'","passive['passive_skills.stat_text']"]}},
             {"template":"Template:Review row","identity_arg":"id","outputs":projection+[{"column":"Prerequisite","mode":"argument","field":"prerequisite"},{"column":"Preceding Passive","mode":"argument","field":"preceding"}]}]
    # The source capture may have been relocated; bind actual paths+hashes.
    source = dump(d/"source-spec.json", {"site":site,"batches":[{"path":str(p/n),"format":"api","sha256":sha((p/n).read_bytes())} for n in ("wiki.json","passives.json","smalls-present.json")]})
    req = dump(d/"request.json",{"page":"Amazon","revision":137884,"source_sha256":sha((p/"wiki.json").read_bytes()),"table":1,"key_kind":"Passive","rules":rules,"candidate":{"text":candidate,"table":1}})
    deps = dump(d/"dependencies.json",[{"entity":"Page:Amazon","intent":"code","first_line":16,"last_line":47,"revision":137884,"content_sha256":sha(raw.encode())}])
    route = [("transcludes","Page:Template:Psl"),("redirects","Page:Template:Passive skill link"),("invokes","Page:Module:Passive skill link"),("reads_field","CargoField:passive_skills.stat_text")]
    retr = dump(d/"retrieval.json",[{"name":"stat-rendering","anchor":"Page:Amazon","steps":[{"relation":r,"target":v,"origin":"wiki"} for r,v in route],"limit":3}])
    req_raw=load(p/"cargo-aliased-request.json")
    intent=dump(d/"intent.json",{"tables":[{"table":"passive_skills","alias":"passive_skills"}],"select":[dict(zip(("field","as"),f.split("="))) for f in req_raw["fields"].split(",")],"filters":[{"field":"passive_skills.ascendancy_class","op":"eq","value":"Amazon"}],"row_key":["id"],"order":[{"field":"passive_skills.id","direction":"asc"}],"limit":50,"discover_limit":128})
    spec={"table":{"snapshot":str(p/"wiki.json"),"request":req,"limit":100,"byte_limit":262144},"source_spec":source,"wiki_scope":"wiki","byte_limit":1048576,
          "cargo":{"scope":"cargo","artifact":"cargo-aliased.json","capture":str(p/"cargo-capture.json"),"request":str(p/"cargo-aliased-request.json"),"response":str(p/"cargo-aliased.json"),"key_kind":"Passive","key_field":"passive_skills.id","columns":[{"column":"Skill","field":"passive_skills.name"},{"column":"Modifiers","field":"passive_skills.stat_text"}],"root_field":"passive_skills.is_starting_node","root_true":"1","root_false":"0","edge_field":"passive_skills.connections"},
          "official":{"scope":"official","artifact":"official.json","capture":str(p/"official-capture.json"),"data":str(p/"official.json"),"key_kind":"Passive","selector":{"source":0,"kind":"TreeNode:","membership":{"relation":"ascendancyId","value":"TreeAscendancy:Huntress1"},"root":{"relation":"isAscendancyStart","value":"=true"},"mark":{"relation":"isNotable","value":"=true"},"edge":"out","mode":"undirected","reverse":False},"label_relation":"name","columns":[{"column":"Preceding Passive","mode":"predecessor","render":"literal"},{"column":"Prerequisite","mode":"nearest_mark","render":"link_label","empty":"{{n/a}}"}]},
          "dependencies":{"requests":deps,"depth":6,"page_limit":100,"byte_limit":65536},"retrieval":{"game_facts":str(p/"game-empty.tsv"),"wiki_facts":str(p/"wiki-index.facts.tsv"),"evidence":str(p/"wiki-index.evidence.tsv"),"requests":retr,"rows":100,"byte_limit":65536},
          "cargo_plan":{"intent":intent,"wiki_facts":str(p/"wiki-index.facts.tsv"),"evidence":str(p/"wiki-index.evidence.tsv")}}
    x=task(d,spec,"amazon");safe(x);verify_spans(x,raw)
    actual={}
    for (key,col), c in cells(x).items():
        resolved=c["resolved"]
        if resolved and resolved["comparison"] in ("different_supplied_source_bytes","different_supplied_source_label"):
            span=c["value_span"];actual[(key,col)]=(c["value"],resolved["value"],span["start_byte"],span["end_byte"],span["line"])
    gold={("Passive:AscendancyHuntress1Notable6","Preceding Passive"):("Evasion","Elemental Damage",1570,1577,25),
          ("Passive:AscendancyHuntress1Notable5","Prerequisite"):("[[Elemental Infusion]]","Elemental Surge",1639,1661,27),
          ("Passive:AscendancyHuntress1Notable5","Preceding Passive"):("Evasion","Elemental Damage",1665,1672,27)}
    assert actual==gold, actual
    cov=x["table"]["coverage"]
    assert cov["source_rows"]==9 and cov["included_rows"]==9 and cov["resolver_lookup_cells"]==18
    assert cov["same_authored_cells"]==18 and cov["conditional_projection_cells"]==18
    assert not cov["resolver_held_cells"] and not cov["resolver_unresolved_cells"]
    g=x["graph"]
    assert g["nodes"]==19 and g["identity_overlap"]==19 and g["official_edges"]==g["cargo_edges"]==18
    assert g["official_edges_not_comparable"]==0 and g["official_edges_not_observed_in_both_known_cargo_rows"]==0
    assert len(g["root_disagreements"])==1 and g["root_disagreements"][0]["key"]=="Passive:AscendancyHuntress1Start"
    assert g["root_disagreements"][0]["cargo_value"]=="0"
    assert x["cargo_plan"]["sample_key_checked"] and x["cargo_plan"]["capture"]["returned_rows"]==19
    paths=x["retrieval"]["routes"]
    assert len(paths)==1 and [(s["predicate"],s["target"]) for s in paths[0]["steps"]]==route
    assert all(s["snapshot_status"]=="matched_source" for s in paths[0]["steps"])
    assert x["dependencies"]["coverage"]["selected"]==6 and not x["dependencies"]["coverage"]["frontier_omitted"]

dump(base/"metrics.json", metrics)
print("maintenance-task acceptance:", len(metrics), "commands; all assertions passed")
PY
