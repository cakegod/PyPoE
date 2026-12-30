# Offline CLI replay

Run `make test` from the repository root. After that build, repeat a subset:

```sh
PYPOE_REPLAY=map_export tools/goose-test verify goose/tests/replay.test.goose --jobs 2
```

`PYPOE_REPLAY` filters case names by substring. `--keep-failed` retains a failed invocation's scratch tree.
The old `.cache/goose/replay --blob` inspector is retired; inspect a case
through its `cases.tsv` row and the `files.b64` line numbers described below.

Each `cases.tsv` row is one invocation in an independent temporary directory:
case name, input tree, expected tree, exit status, stdout, stderr, pipe-separated
arguments. `{cwd}` expands to that directory. A `-` for stderr means the original
contract permits different progress chatter; stdout and files are still exact.

The trees and byte streams are zero-based line numbers in `files.b64`. A tree
is a sorted list of `blob-id<TAB>relative-path` lines (`-` for directories).
A blank base64 line is an empty file. Reuse an existing ID or append a new
line with `base64 -w0 < file; echo`. Keep parents before children.

These snapshots came from synthetic Python reference cases at `cae18aa2`,
not from the CLI under test. Each row restores its own starting state, even
when it includes the result of an earlier call. Preserve reviewed expectations;
do not regenerate them from native output to silence a mismatch.

For cases that only specify part of a result, `*` in the expected tree
means a regular file must exist but its contents were not specified.
`ids:N` compares the ordered `metadata_id` values (including duplicates)
with blob N. For stderr, `!` requires a nonempty diagnostic; `+text; -text`
requires the first fragment and rejects the second. Unprefixed numeric IDs
always compare every byte. Additional cases use the same reference inputs
captured before the initial replay port.

Gem projections pair the original Python CLI results with the shared tests'
on-disk synthetic clients. The expected reports use the SHA-256 of the fixture
bundle index instead of the in-memory reader's 64-character dummy digest.
For the ASCII pipe, both destinations must reproduce the Python report file.

Gem draft expectations use the numbered wiki fields from Python at `fcda790c`,
with the reviewed level-one ranges, separate Advanced Thaumaturgy text and
missing secondary level warnings. Fixed-tier gems use their one playable level.
