#!/usr/bin/env bash
set -euo pipefail
repo=$(cd "$(dirname "$0")/../.." && pwd -P)
exec python3 - "$repo" "$@" <<'PY'
"""Small fixed lexical/graph-hinted excerpt test with exact source proof."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

repo = Path(sys.argv.pop(1))
ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument("--binary", type=Path, required=True)
ap.add_argument("--output", type=Path, required=True)
ap.add_argument("--real-json", type=Path)
args = ap.parse_args()
binary, work = args.binary.resolve(), args.output.resolve()
work.mkdir(parents=True, exist_ok=True)
def run(*a):
    return subprocess.run([binary, *map(str,a)], check=True, capture_output=True).stdout
def page(title, revision, text):
    return dict(title=title,ns=0,revisions=[dict(revid=revision,slots={"main":{
        "contentmodel":"wikitext","content":text}})])
source = [
    page("Storm orb", 5001, "== Mechanics ==\nA charged orb emits lightning arcs. Each chain consumes one charge.\n\n"
         "After the final chain the orb dissipates.\n"),
    page("Charge", 5002, "== Mechanics ==\nA charge is a resource stored by a character. A charge expires over time.\n"),
    page("Cold ray", 5003, "== Mechanics ==\nA cold ray slows enemies while channelled.\n\n"
         "Lightning arcs and charged orbs are unrelated to this skill.\n"),
    page("Fireburst", 5004, "== Mechanics ==\nOn hit, fireburst consumes a fire infusion, producing a nova of sparks.\n"),
]
api = work / "synthetic-prose.json"
api.write_text(json.dumps({"query":{"pages":source}}))
cases = [
    ("chain_cost","chain consumes charge","Page:Storm orb",2,"Storm orb",5001,2),
    ("final_chain","final chain orb dissipates","Page:Storm orb",2,"Storm orb",5001,4),
    ("resource_expiry","charge resource expires","Page:Charge",2,"Charge",5002,2),
    ("ray_mechanics","cold ray slows channelled","Page:Cold ray",2,"Cold ray",5003,2),
    ("infusion_nova","fireburst infusion producing nova","Page:Fireburst",2,"Fireburst",5004,2),
    ("absent","nonexistent mechanic word","Page:Storm orb",2,None,0,0),
]
# Real labels were read from exact saved revision before evaluating this
# command, not inferred from candidate-ranking outputs. The ten-page sample
# contains only one main-namespace article, and both questions use one line.
datasets = [("synthetic",api,cases)]
if args.real_json:
    api_real=args.real_json.resolve()
    expected=json.loads((repo / "goose/tests/fixtures/maintainer/eval.json").read_text())["real"]["snapshot_sha256"]
    assert hashlib.sha256(api_real.read_bytes()).hexdigest()==expected
    datasets.append(("real",api_real,[
        ("real_fire_infusion","fire infusion consumed firebolts","Page:Fireball | game",2,"Fireball",150406,231),
        ("real_impact","projectile damage area impact","Page:Fireball | links",2,"Fireball",150406,231),
    ]))
game=work / "empty-game.tsv"
game.write_bytes(b"")
measure=work / "measure"
subprocess.run(["cc","-O2",repo/"goose/bench/measure.c","-o",measure],check=True)
results=[]
for dataset, api, questions in datasets:
    prefix=work/dataset
    run("index",prefix,api)
    f,e=Path(str(prefix)+".facts.tsv"),Path(str(prefix)+".evidence.tsv")
    sources={x["title"]:(x["revisions"][0]["revid"],x["revisions"][0]["slots"]["main"]["content"].encode())
             for x in json.loads(api.read_text())["query"]["pages"]}
    for name,q,entity,row_limit,gold_page,gold_rev,gold_line in questions:
        qtsv=work/(name+".tsv")
        qtsv.write_bytes(run("query",game,f,e,entity,64))
        for mode, hint in [("lexical","-"),("hinted",qtsv)]:
            budgets = [8192,2048]
            for budget in budgets:
                elapsed=[]; rss=[]; raw=None
                for _ in range(3):
                    seen=subprocess.run([measure,binary,"prose",hint,q,str(row_limit),str(budget),api],
                                        capture_output=True,check=True)
                    if raw is not None:assert raw==seen.stdout
                    raw=seen.stdout
                    ms,kib=seen.stderr.decode().split()
                    elapsed.append(float(ms));rss.append(int(kib))
                result=json.loads(raw);found=[]
                for row in result["results"]:
                    rev,source_bytes=sources[row["page"]]
                    assert row["revision"]==rev
                    assert row["text"].encode()==source_bytes[row["start_byte"]:row["end_byte"]]
                    assert row["first_line"]==source_bytes[:row["start_byte"]].count(b"\n")+1
                    assert row["confidence"]=="lexical_candidate" and row["untrusted_data"] is True
                    assert mode!="lexical" or row["graph_boost_milli"]==0
                    if row["page"]==gold_page and row["revision"]==gold_rev and row["first_line"]<=gold_line<=row["last_line"]:
                        found.append(row["rank"])
                assert len(raw)<=budget and len(result["results"])<=row_limit
                hit=(bool(found) if gold_page is not None else not result["results"])
                results.append(dict(dataset=dataset,case=name,mode=mode,budget=budget,hit=hit,
                                    ranks=found,rows=len(result["results"]),bytes=len(raw),
                                    median_ms=sorted(elapsed)[1],peak_rss_kib=sorted(rss)[1]))
report={"questions":len(results)//4,"fixed_cases":results}
(work/"prose-report.json").write_text(json.dumps(report,indent=2)+"\n")
for dataset,_,_ in datasets:
    for mode in ("lexical","hinted"):
        for budget in (8192,2048):
            group=[r for r in results if r["dataset"]==dataset and r["mode"]==mode and r["budget"]==budget]
            print(dataset,mode,budget,sum(r["hit"] for r in group),len(group),
                  "returned rows",sum(r["rows"] for r in group),sep="\t")
PY
