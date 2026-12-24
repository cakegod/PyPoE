#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "$0")/../.." && pwd -P)
exec python3 - "$root" "$@" <<'PY'
"""Compare bounded maintainer retrieval on fixed questions, not generated answers.

Use an already-built Wave1 and candidate native CLI. All writes are scratch
outputs under the requested directory, no network. The optional real saved API
fixture is checked by SHA-256; only citation coordinates are checked in.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
import statistics
import subprocess
import sys
from collections import defaultdict

REPO = Path(sys.argv.pop(1)).resolve()
MANIFEST = REPO / "goose/tests/fixtures/maintainer/eval.json"


def rows(text: bytes, columns: int) -> list:
    result = list(csv.reader(text.decode("utf-8").split("\n"), delimiter="\t", quoting=csv.QUOTE_NONE))
    result = [row for row in result if row]
    if any(len(row) != columns for row in result):
        raise ValueError(f"Expected {columns}-column TSV")
    return result


def retrieval(text: bytes) -> list:
    reader = csv.DictReader(text.decode("utf-8").split("\n"), delimiter="\t", quoting=csv.QUOTE_NONE)
    result = list(reader)
    required = {"rank", "source", "predicate", "target", "origin", "page", "revision", "line",
                "confidence", "claim_confidence", "revision_status", "coverage"}
    if not reader.fieldnames or not required <= set(reader.fieldnames) or any(
        not required <= row.keys() or None in row or None in row.values() for row in result
    ):
        raise ValueError("Malformed ranked retrieval TSV")
    return result


def triple(row: dict) -> tuple:
    return row["source"], row["predicate"], row["target"]


def exact_proof(row: dict, gold: dict) -> bool:
    if list(triple(row)) != gold["fact"]:
        return False
    if "page" not in gold:
        return row["origin"] == "game" and row["confidence"] == "game_fact"
    return (row["origin"] == "wiki" and row["page"] == gold["page"]
            and row["revision"] == str(gold["revision"]) and row["line"] in map(str, gold["lines"]))


def connectivity(result, facts):
    def adjacency(triples):
        graph = defaultdict(set)
        for src, _, target in triples:
            if not target.startswith("="):
                graph[src].add(target)
                graph[target].add(src)
        return graph

    def reachable(graph, seed, bound):
        distances, queue = {seed: 0}, [seed]
        for node in queue:
            if distances[node] == bound:
                continue
            for neighbor in graph[node]:
                if neighbor not in distances:
                    distances[neighbor] = distances[node] + 1
                    queue.append(neighbor)
        return distances

    full = adjacency(facts)
    visible = adjacency({triple(row) for row in result})
    cache = {}
    disconnected = 0
    for row in result:
        seed, distance = row["matched_entity"], int(row["distance"])
        if not 0 <= distance <= 6 or triple(row) not in facts:
            raise ValueError("Retrieved fact or distance absent from corpus contract")
        if seed not in cache:
            cache[seed] = reachable(full, seed, 6), reachable(visible, seed, 6)
        available, emitted = cache[seed]
        src, _, target = triple(row)
        literal = target.startswith("=")
        def connected(distances):
            return distances.get(src, 7) <= distance if literal else min(
                distances.get(src, 7), distances.get(target, 7)
            ) < distance
        if not connected(available):
            raise ValueError(f"Retrieved row is not connected within advertised distance: {row}")
        if not connected(emitted):
            disconnected += 1
    return disconnected


def evaluate(case: dict, result: list, facts: set, evidence: list) -> dict:
    if len(result) > case["limit"] or [int(row["rank"]) for row in result] != list(range(1, len(result) + 1)):
        raise ValueError(f"{case['name']}: exceeded or invalid row budget")
    gold = case["gold"]
    selected = {triple(row) for row in result if row["predicate"] != "revision"}
    target = {tuple(g["fact"]) for g in gold}
    available = {tuple(g["fact"]) for g in gold if tuple(g["fact"]) in facts}
    hit = selected & target
    proof_hits = sum(any(exact_proof(row, g) for row in result) for g in gold)
    available_proofs = sum(
        tuple(g["fact"]) in facts and ("page" not in g or any(
            x[:3] == g["fact"] and x[3] == g["page"] and x[4] == str(g["revision"])
            and x[5] in map(str, g["lines"]) for x in evidence)) for g in gold
    )
    cited = [r for r in result if r["origin"] == "wiki" and r["page"]]
    known = {(tuple(x[:3]), *x[3:7]) for x in evidence}
    unsupported = sum((triple(r), r["page"], r["revision"], r["line"], r["claim_confidence"]) not in known
                      for r in cited)
    if unsupported or any(r["confidence"] == "direct" and r["revision_status"] != "verified"
                          for r in result if r["origin"] == "wiki"):
        raise ValueError(f"{case['name']}: unsupported or improperly promoted source proof")
    return {
        "gold": len(gold), "gold_facts_available": len(available), "gold_proofs_available": available_proofs,
        "fact_hits": len(hit), "proof_hits": proof_hits, "unique_nonmetadata_facts": len(selected),
        "rows": len(result), "wiki_citations": len(cited), "unsupported_citations": unsupported,
        "metadata_rows": sum(r["predicate"] == "revision" for r in result),
        "disconnected_from_seed_in_returned_rows": connectivity(result, facts),
        "fact_recall": len(hit) / len(target),
        # Gold is deliberately narrow; unjudged retrieved facts count against this lower bound.
        "gold_precision_lower_bound": len(hit) / len(selected) if selected else 0.0,
        "proof_recall": proof_hits / len(gold),
        "available_proof_recall": proof_hits / available_proofs if available_proofs else None,
        "coverage": sorted({r["coverage"] for r in result}),
        "missing_gold": [g for g in gold if not any(exact_proof(row, g) for row in result)],
    }


def run(command: list, *, measure: Path | None = None, cpu: int | None = None) -> tuple[bytes, float, int]:
    prefix = ["taskset", "-c", str(cpu)] if cpu is not None else []
    if measure:
        prefix.append(str(measure))
    result = subprocess.run([*prefix, *map(str, command)], capture_output=True, check=True)
    if not measure:
        return result.stdout, 0.0, 0
    elapsed, rss = result.stderr.decode().split()
    return result.stdout, float(elapsed), int(rss)


def index(binary: Path, source: Path, prefix: Path) -> tuple[Path, Path]:
    run([binary, "index", prefix, source])
    return prefix.with_suffix(".facts.tsv"), prefix.with_suffix(".evidence.tsv")


def context_score(binary, retrieval_path, rows, case, source, budget):
    raw, _, _ = run([binary, "context", retrieval_path, budget, source])
    context = json.loads(raw)
    if len(raw) > budget or not context["untrusted_data"]:
        raise ValueError("Context exceeded byte budget or lost untrusted-data designation")
    facts, passages, coverage = context["facts"], context["passages"], context["coverage"]
    if [r["rank"] for r in facts] != list(range(1, len(facts) + 1)):
        raise ValueError("Context reordered rank")
    if coverage["input_facts"] != len(rows) or coverage["included_facts"] != len(facts) or coverage["omitted_facts"] != len(rows) - len(facts):
        raise ValueError("Context coverage count inconsistent")
    wiki_pages = {}
    for page in json.loads(source.read_text())["query"]["pages"]:
        rev = page["revisions"][0]
        # All benchmark titles are canonical; corpus loader tests aliases separately.
        content = rev["slots"]["main"]["content"]
        lines = content.split("\n")
        wiki_pages[page["title"], rev["revid"]] = [
            line + "\n" if i < len(lines)-1 else line for i, line in enumerate(lines)
        ]
    by_id = {}
    for p in passages:
        lines = wiki_pages[p["page"], p["revision"]]
        first, last = p["first_line"], p["last_line"]
        if (not p["untrusted_data"] or not 1 <= first <= last <= len(lines)
                or p["text"] != "".join(lines[first-1:last]) or p["id"] in by_id):
            raise ValueError("Context passage is not an exact source slice")
        by_id[p["id"]] = p
    if coverage["passages"] != len(by_id):
        raise ValueError("Context passage count inconsistent")
    with_source = []
    for fact, row in zip(facts, rows, strict=False):
        if (triple(fact) != triple(row) or fact["input_confidence"] != row["confidence"]
                or fact["input_revision_status"] != row["revision_status"]):
            raise ValueError("Packed fact diverges from original ranked evidence")
        trust = {"unresolved": 0, "candidate": 1, "direct": 2, "game_fact": 3}
        if trust[fact["confidence"]] > trust[row["confidence"]]:
            raise ValueError("Context improperly promoted an original claim")
        if fact["passage"] is None:
            continue
        p = by_id[fact["passage"]]
        if (p["page"] != row["page"] or str(p["revision"]) != row["revision"]
                or not p["first_line"] <= int(row["line"]) <= p["last_line"]
                or fact["snapshot_status"] != "matched_source"):
            raise ValueError("Passage link does not support the stated source location")
        with_source.append(row)
    hits = sum(any(exact_proof(row, g) for row in with_source) for g in case["gold"] if "page" in g)
    return {
        "budget": budget, "bytes": len(raw), "included_facts": len(facts),
        "passages": len(passages), "matched_source_rows": len(with_source),
        "gold_wiki_proofs_with_source": hits,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--baseline", type=Path, required=True, help="Wave1 native maintainer executable")
    ap.add_argument("--candidate", type=Path, required=True, help="Candidate native maintainer executable")
    ap.add_argument("--output", type=Path, required=True, help="Scratch results directory")
    ap.add_argument("--real-json", type=Path, help="Optional exact real ten-revision saved API fixture")
    ap.add_argument("--repeats", type=int, default=5)
    ap.add_argument("--cpu", type=int, help="Optional Linux CPU affinity")
    args = ap.parse_args()
    if not 1 <= args.repeats <= 50:
        ap.error("--repeats must be 1..50")
    work = args.output.resolve()
    work.mkdir(parents=True, exist_ok=True)
    baseline, candidate = args.baseline.resolve(), args.candidate.resolve()
    spec = json.loads(MANIFEST.read_text())
    measure = work / "measure"
    subprocess.run(["cc", "-O2", REPO / "goose/bench/measure.c", "-o", measure], check=True)
    synthetic = work / "synthetic.json"
    synthetic.write_text(json.dumps(spec["synthetic"]["snapshot"], ensure_ascii=False))
    synthetic_game = work / "synthetic-game.tsv"
    synthetic_game.write_text("".join("\t".join(row) + "\n" for row in spec["synthetic"]["game_facts"]))
    datasets = [("synthetic", synthetic, synthetic_game, spec["synthetic"]["cases"])]
    if args.real_json:
        source = args.real_json.resolve()
        if hashlib.sha256(source.read_bytes()).hexdigest() != spec["real"]["snapshot_sha256"]:
            ap.error("The real snapshot differs from the exact pinned fixture")
        empty_game = work / "no-game-facts.tsv"
        empty_game.write_text("")  # Never manufacture installed-game facts.
        datasets.append(("real", source, empty_game, spec["real"]["cases"]))
    all_results = []
    for dataset, source, game, cases in datasets:
        original = index(baseline, source, work / (dataset + "-original"))
        improved = index(candidate, source, work / (dataset + "-candidate"))
        game_triples = {tuple(x) for x in rows(game.read_bytes(), 3)}
        facts_and_proofs = {}
        for label, (facts, evidence) in [("original", original), ("candidate", improved)]:
            facts_and_proofs[label] = game_triples | {tuple(x) for x in rows(facts.read_bytes(), 3)}, rows(evidence.read_bytes(), 7)
        for case in cases:
            entity, intent = case["entity"], case["intent"]
            modes = [
                ("baseline", baseline, "original", original, entity),
                ("candidate_default", candidate, "original", original, entity),
                ("candidate_intent", candidate, "original", original, f"{entity} | {intent}"),
                ("candidate_pipeline", candidate, "candidate", improved, f"{entity} | {intent}"),
            ]
            commands, expected, latency, memory = {}, {}, defaultdict(list), defaultdict(list)
            for mode, binary, corpus, paths, query in modes:
                commands[mode] = [binary, "query", game, *paths, query, str(case["limit"])]
                expected[mode], _, _ = run(commands[mode], cpu=args.cpu)
                (work / f"{case['name']}-{mode}.tsv").write_bytes(expected[mode])
            for n in range(args.repeats):
                order = modes[n % len(modes):] + modes[:n % len(modes)]
                for mode, *_ in order:
                    actual, elapsed, rss = run(commands[mode], measure=measure, cpu=args.cpu)
                    if actual != expected[mode]:
                        raise ValueError(f"{case['name']}/{mode}: nondeterministic retrieval")
                    latency[mode].append(elapsed)
                    memory[mode].append(rss)
            for mode, binary, corpus, paths, query in modes:
                result_rows = retrieval(expected[mode])
                metrics = evaluate(case, result_rows, *facts_and_proofs[corpus])
                if mode == "candidate_pipeline":
                    path = work / f"{case['name']}-{mode}.tsv"
                    metrics["context"] = [context_score(candidate, path, result_rows, case, source, budget)
                                          for budget in (2048, 8192)]
                metrics.update(dataset=dataset, split=case["split"], question=case["name"], prompt=case["question"],
                               mode=mode, corpus=corpus, query=query, limit=case["limit"],
                               wall_ms=statistics.median(latency[mode]), peak_rss_kib=statistics.median(memory[mode]),
                               samples_ms=latency[mode], samples_rss_kib=memory[mode])
                all_results.append(metrics)
    report = {"schema": 1, "baseline_sha256": hashlib.sha256(baseline.read_bytes()).hexdigest(),
              "candidate_sha256": hashlib.sha256(candidate.read_bytes()).hexdigest(),
              "manifest_sha256": hashlib.sha256(MANIFEST.read_bytes()).hexdigest(),
              "notes": ["Fixed hand-labeled questions, not generated answers or complete relevance judgments.",
                        "Every emitted fact is tested against corpus reachability and its claimed distance; rows disconnected within returned facts are counted separately.",
                        "Development questions exposed ranking gaps during this wave. Disjoint held-out questions were fixed before final evaluation; all use known synthetic or pinned sample pages.",
                        "Candidate intent and default modes use exactly the baseline corpus; pipeline mode also tests extraction.",
                        "Exact proof recall uses indexed source/revision/line; unjudged results lower reported gold precision.",
                        "Timing includes fresh process and I/O; no SOTA or installed-game claims."],
              "results": all_results}
    (work / "evaluation.json").write_text(json.dumps(report, indent=2) + "\n")
    print("dataset\tsplit\tmode\tproof_hits/gold\tavailable_proofs\tmean_gold_precision_lower_bound\tmedian_wall_ms\tmedian_peak_rss_kib")
    for dataset, split in sorted({(r["dataset"],r["split"]) for r in all_results}):
        for mode in ("baseline", "candidate_default", "candidate_intent", "candidate_pipeline"):
            group = [r for r in all_results if r["dataset"] == dataset and r["split"] == split and r["mode"] == mode]
            print(dataset, split, mode, f"{sum(x['proof_hits'] for x in group)}/{sum(x['gold'] for x in group)}",
                  sum(x["gold_proofs_available"] for x in group),
                  f"{statistics.mean(x['gold_precision_lower_bound'] for x in group):.3f}",
                  f"{statistics.median(x['wall_ms'] for x in group):.2f}",
                  f"{statistics.median(x['peak_rss_kib'] for x in group):.0f}", sep="\t")
    for budget in (2048, 8192):
        packed = [c for r in all_results for c in r.get("context", []) if c["budget"] == budget]
        print(f"context {budget} bytes: {sum(c['gold_wiki_proofs_with_source'] for c in packed)} exact gold wiki proofs "
              f"with source passages; {sum(c['passages'] for c in packed)} total verified source slices")
    print(f"Per-question scores, misses and samples: {work / 'evaluation.json'}")


if __name__ == "__main__":
    main()
PY
