# Goose source review

Run `tools/goose-analyze` from a plain checkout with the usual Goose toolchain installed. Pass files or directories to narrow the scan; `--top 0` prints every group. The default scans every Goose source under `goose/`, including tests. Example:

```sh
tools/goose-analyze --top 8 goose/game goose/equipment.goose
tools/goose-test run tools/analysis/analysis.test.goose --native
```

The report is advisory: no thresholds fail CI, no source is changed, and suggested clones are not automatic fixes. Two rankings show executable statement count and cognitive complexity. Span is the number of source lines from the start of the function to its final brace, including trivia. Statements count executable children of blocks and chained `else if` branches, not declarations of types or functions. A nested function gets its own row and does not inflate its parent's statement/complexity totals.

Cyclomatic is a source approximation: base one, plus conditional branches, conditional loops, each short-circuit operator, and each additional match arm. The cognitive proxy adds one per control construct plus its enclosing control depth, and one per short-circuit operator. Chained `else if` stays at the original depth; an unconditional loop affects nesting and cognitive weight, not cyclomatic. Neither metric claims to measure compiler control flow, time or value.

Clone detection considers complete runs of statements under a common AST block, and sliding four-statement windows in longer runs. It compares tokens (comments/spacing ignored), not lines or hash equality. Candidates under 16 tokens are omitted as noise. A second mode may rename parser-resolved locals and parameters: it preserves parameter order, explicit types, literals, field names, callees, and identifier reuse. Distinct scopes and unknown identifiers are not guessed to be equivalent. Normalized groups that add no evidence beyond exact matches are hidden. Source locations are 1-based inclusive byte columns.

Rank is repeated token count: tokens per copy × (nonoverlapping occurrences − 1). The default report avoids filling the top ranks with windows overlapping the same sites. Use `--top 0` to see every raw group. Valid near-duplicates with reordered statements, syntax the vendored standalone parser cannot recognize, and copies crossing its statement boundaries may not appear. Matching text from different contexts or independently meaningful tests may deserve to stay separate. Review each location before extracting or deleting anything.
