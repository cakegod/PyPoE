#!/usr/bin/env bash
set -euo pipefail
repo=$(cd "$(dirname "$0")/../.." && pwd -P)
exec python3 - "$repo" "$@" <<'PY'
"""Fresh-process throughput of one native batch vs identical one-shot queries."""
import argparse
import hashlib
import json
from pathlib import Path
import statistics
import subprocess
import sys
import time

repo = Path(sys.argv.pop(1))
ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument("--binary", type=Path, required=True)
ap.add_argument("--output", type=Path, required=True)
ap.add_argument("--repeats", type=int, default=5)
ap.add_argument("--cpu", type=int)
ap.add_argument("--game-facts", type=Path)
ap.add_argument("--real-json", type=Path)
args = ap.parse_args()
assert 1 <= args.repeats <= 30
binary, work = args.binary.resolve(), args.output.resolve()
work.mkdir(parents=True, exist_ok=True)
measure = work / "measure"
subprocess.run(["cc", "-O2", repo / "goose/bench/measure.c", "-o", measure], check=True)
pin = ["taskset", "-c", str(args.cpu)] if args.cpu is not None else []
if args.game_facts:
    game = args.game_facts.resolve()
else:
    # Deterministic relationship-rich workload, not installed-client data.
    game = work / "game.tsv"
    with game.open("w") as stream:
        for i in range(70000):
            stream.write(f"Entity:E{i}\tname\t=Entity {i}\n")
            for j, offset in enumerate((1, 6, 137)):
                stream.write(f"Entity:E{i}\tref{j}\tEntity:E{(i+offset)%70000}\n")
wiki, cites = work / "wiki.facts.tsv", work / "wiki.evidence.tsv"
if args.real_json:
    api = args.real_json.resolve()
    expected = json.loads((repo / "goose/tests/fixtures/maintainer/eval.json").read_text())["real"]["snapshot_sha256"]
    assert hashlib.sha256(api.read_bytes()).hexdigest() == expected
else:
    api = work / "api.json"
    api.write_text(json.dumps({"query": {"pages": [
        {"title":"Template:Item", "ns":10, "revisions":[{"revid":101, "slots":{"main":{
            "contentmodel":"wikitext", "content":"{{#invoke:Skill|main}}"}}}]},
        {"title":"Module:Skill", "ns":828, "revisions":[{"revid":102, "slots":{"main":{
            "contentmodel":"Scribunto", "content":"local s = require('Module:Shared')"}}}]},
    ]}}))
subprocess.run([binary, "index", work / "wiki", api], check=True)
requests = [{"query": f"Entity:E{i*777}", "limit": 16} for i in range(16)]
requests += [{"query": f"Entity {i*781}", "limit": 16} for i in range(8)]
requests += [{"query": query, "limit": 16} for query in (
    "Template:Item | code", "Module:Skill | code", "Page:Fireball | game",
    "CargoTable:skill | cargo", "NotFound:NoSuchRecord", "Template:Item",
    "Module:Skill", "Entity:E777")]
request_file = work / "requests.json"
request_file.write_text(json.dumps(requests))
common = [game, wiki, cites]
bcommand = [binary, "query-batch", *common, request_file]
scommands = [[binary, "query", *common, q["query"], str(q["limit"])] for q in requests]
def run(command):
    result = subprocess.run([*pin, measure, *command], capture_output=True, check=True)
    elapsed, rss = result.stderr.decode().split()
    return result.stdout, float(elapsed), int(rss)
def batch():
    raw, elapsed, rss = run(bcommand)
    rows = list(map(json.loads, raw.splitlines()))
    assert len(rows) == len(requests)
    for i, row in enumerate(rows):
        assert row["index"] == i + 1 and row["ok"] and row["query"] == requests[i]["query"]
        assert row["limit"] == requests[i]["limit"]
    return [row["tsv"].encode() for row in rows], elapsed, rss
def single():
    outputs, elapsed, rss = [], 0.0, 0
    for command in scommands:
        data, ms, kib = run(command)
        outputs.append(data)
        elapsed += ms
        rss = max(rss, kib)
    return outputs, elapsed, rss
# One warmup in each mode and exact output parity across every repeat.
expected, _, _ = single()
assert batch()[0] == expected
samples = {"one_shot": [], "batch": []}
for n in range(args.repeats):
    order = ("one_shot", "batch") if n % 2 == 0 else ("batch", "one_shot")
    for mode in order:
        start = time.perf_counter()
        actual, ms, rss = (single if mode == "one_shot" else batch)()
        wall_ms = (time.perf_counter() - start) * 1000
        assert actual == expected, mode
        samples[mode].append(dict(measured_ms=ms, driver_wall_ms=wall_ms, peak_rss_kib=rss))
report = dict(binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
              game_rows=len(game.read_bytes().splitlines()),
              game_sha256=hashlib.sha256(game.read_bytes()).hexdigest(),
              wiki_rows=len(wiki.read_bytes().splitlines()), evidence_rows=len(cites.read_bytes().splitlines()),
              requests=len(requests), output_rows=sum(len(data.splitlines())-1 for data in expected),
              pinned_cpu=args.cpu, repeats=args.repeats, exact_tsv_parity=True, samples=samples,
              median={mode:{k:statistics.median(sample[k] for sample in values) for k in values[0]}
                      for mode,values in samples.items()})
(work / "report.json").write_text(json.dumps(report,indent=2)+"\n")
print(json.dumps({k:v for k,v in report.items() if k != "samples"},indent=2))
PY
