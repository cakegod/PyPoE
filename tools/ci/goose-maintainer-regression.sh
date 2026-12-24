#!/usr/bin/env bash
set -euo pipefail
# Compare against a separately frozen baseline-self evaluation in addition
# to the eval harness's exact provenance/connectivity checks.
if (( $# != 4 )); then
  echo 'Usage: BASELINE CANDIDATE FRESH_RESULT_DIR BASELINE_SELF_EVALUATION_JSON' >&2
  exit 2
fi
base=$1 candidate=$2 out=$3 oracle=$4
[[ ! -e $out ]] || { echo 'Choose a fresh result directory' >&2; exit 2; }
bash tools/ci/goose-maintainer-eval.sh --baseline "$base" --candidate "$candidate" --output "$out" --repeats 3
python3 - "$oracle" "$out/evaluation.json" <<'PY'
import json
from pathlib import Path
import sys

before = json.loads(Path(sys.argv[1]).read_text())
after = json.loads(Path(sys.argv[2]).read_text())
assert before['baseline_sha256'] == after['baseline_sha256']
assert before['manifest_sha256'] == after['manifest_sha256']
assert before['baseline_sha256'] == before['candidate_sha256'], 'Expected baseline-self oracle'
key = lambda r: (r['dataset'], r['question'], r['mode'])
old = {key(r): r for r in before['results']}
new = {key(r): r for r in after['results']}
assert old.keys() == new.keys() and len(new) > 0
for k, a in new.items():
    b = old[k]
    assert a['gold'] == b['gold'] and a['gold_proofs_available'] >= b['gold_proofs_available'], k
    # Preserve the individual known proofs, not just aggregate recall count.
    missed = lambda r: {json.dumps(g, sort_keys=True) for g in r['missing_gold']}
    assert missed(a) <= missed(b), ('lost known proof', k, missed(a)-missed(b))
    assert a['unsupported_citations'] == 0, k
    assert a['disconnected_from_seed_in_returned_rows'] <= b['disconnected_from_seed_in_returned_rows'], k
    for x, y in zip(a.get('context', []), b.get('context', []), strict=True):
        assert x['budget'] == y['budget'] and x['gold_wiki_proofs_with_source'] >= y['gold_wiki_proofs_with_source'], (k, x, y)
print(f'Known synthetic proof regression gate: {len(new)} question/modes retained, all provenance and context checks passed')
PY
