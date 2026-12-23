# PyPoE → Goose migration

Branch `refactor/goose` starts at `38c7f01b` (`fix/survey`). Target:
[aardappel Goose](https://aardappel.github.io/goose/), not Go or the Goose AI agent.
The end state is a standalone Goose application and test suite, with no Python source, tests or build dependencies. Python remains the shipped application
and executable reference until replacement behavior is demonstrated. The native CLI searches local catalogues and exports tables and selected wiki
drafts without running Python. The native build embeds versioned data from `goose/data/`. Only the optional
reference checks use the locked Python environment for
schema and rule comparison and the original tests.

The [community Goose skill](https://github.com/immutex/goose-language/tree/063e5ce97ccc785588a6f71f18fa69eaa6ff409d) is MIT licensed; the pinned compiler documentation takes precedence.

## Local setup (Linux x86-64)

Run from the HDD checkout root. Requires Bash, curl, GNU coreutils, tar, gzip and
C and C++ compilers, glibc with `renameat2`, and ICU, Brotli and OpenSSL 3
development headers and libraries
(`pkg-config --modversion icu-uc libbrotlidec libcrypto`). Install GNU Make,
then follow the [native quick start](../../README.md#build-the-experimental-native-cli-linux-x86-64).
The wrapper does not install system dependencies or change PATH.

```sh
make setup            # pinned compiler only
tools/goose version
tools/goose toolchain
make check build      # generate inputs, check and compile once
make test             # includes the native test suite
```

Gem exports pin the bundle index with the system OpenSSL libcrypto
(Apache-2.0, Linux x86-64). The CLI loads the build headers’ major version
(`libcrypto.so.3` or `libcrypto.so.4`) on the first digest request. Packages must
include that runtime dependency even though `ldd` no longer lists it. Missing
libraries or EVP functions fail the digest request. A standalone EVP proof on the 142,300,195-byte
1.0.0.5.3 index matched `sha256sum` in 167 ms with about 3 MiB peak RSS.
The caller owns the terminated path and 32-byte destination. The adapter streams
blocks, closes its file, frees its digest context and returns failure on any
read or EVP error. A failed hash or manifest mismatch stops the export before
any output is published. With the check enabled, six alternating native
Ice Nova exports on 1.0.0.5.3 went from a median 800 ms / 124 MiB to
1,053 ms / 127 MiB. All drafts matched the Python output.

The wrapper verifies the [v2026.6 release](https://github.com/aardappel/goose/releases/tag/v2026.6)
archive against a pinned SHA-256 before extraction. It keeps the compiler, local
manuals, packages, C intermediates and temporary files under `.cache/goose/`.
Use that directory for executable outputs too. It is disposable when idle.
For upgrades review the release notes, update version and digest together, and
re-run from a clean cache. Use the bundled `docs/` for version-specific examples;
the [online reference](https://aardappel.github.io/goose/docs/reference.html) may differ.

CI checks formatting and runs each `goose/tests/*.goose` suite through
goose-test type checking, debug execution and a native build. The table suite
runs the native CLI export itself and checks known fixture values without
consulting Python. CI separately runs the Python comparison suites. Python quality jobs remain required.
The test framework prerequisites, commands, environment contract, migration
snapshot (52 suite files, 184 test functions; 33 cloud-runnable suites yield
928 passed, 0 failed, 4 skipped, 833 iterations per backend) and cloud blockers
are documented in [goose-test.md](goose-test.md). `make check` uses
`tools/goose-test check`, which validates the native compile/link and fails
with exit 3 when ICU/Brotli headers are missing; it no longer reports green
while native C suites cannot link.

`goose-lint` has a focused fact layer in flat parallel arrays keyed by node and binding id: `lint/syntax.goose` defines the shared tree and arrays with a cheap non-owning `const u8[:]` source slice, `lint/literals.goose` owns the single `decode_literal()` decoder, `lint/type_parse.goose` parses types and implements equality/PlainOf/load, `lint/type_resolve.goose` resolves declarations and type names, `lint/type_layout.goose` owns sizes/padding/classes/element properties, `lint/roots.goose` owns root path primitives and alias canonicalisation, `lint/facts_shared.goose` holds `binding_init_node` for mutation and expression facts, `lint/mutation.goose` marks mutated or escaped slice slots, and `lint/expr_facts.goose` owns `binding_root`, unary facts and demand-driven evaluation. `prepare_facts` is the single owner of init, type resolution and mutation marking; the production import graph is acyclic (`expr_facts` no longer reaches itself through `roots` or `mutation`), and each test owns a local `Program`. Each expression gets an explicit tri-state or unknown answer for resolved type, array kind/capacity/receiver mask (`BR_*`; `BF_WRITE` is the separate writability fact), size when known, writability, element linear/self-relative/byte-string properties, storage root/alias and checked-bounds (`f_bce`, always `BCE_UNKNOWN` because the compiler's line-level BCE output has no exact source-expression map). The `push-loop-append` rule fires only when every precondition is known: one unused `out.push(x)` body, plain `for x in xs` loop variable with no escape, writable grow-only or grow-shrink destination, exactly equal fixed-size element types, no linear or self-relative elements, and known non-aliasing roots. Cross-file, call-result, dynamic-capacity, generic and untyped facts stay silent. The firing sites in `goose/` were migrated to `append` (nine sites: the seven original matches plus two array-literal loops in `goose/tests/tables.goose`); the rule keeps zero findings on the tree.

`make reference` provisions `.venv` using `uv sync --locked --all-extras`. Make
keeps uv downloads, managed Python and temporary files under `.cache/goose/`.

## Phase 1: offline unique CLI (Linux x86-64)

```sh
bash tools/ci/goose.sh
.cache/goose/pypoe --offline unique find hail
.cache/goose/pypoe --offline unique export Widowhail
.cache/goose/pypoe --offline start unique hail
```

`goose/main.goose` embeds the tracked PoE2DB JSON at build time, so the binary
also works outside the checkout. Rebuild after refreshing the snapshot. Use
`--unique-snapshot FILE` on `unique find` or `unique export` to read another
local file. These commands do not depend on game settings; `--config` does
not load or write a config file. The guide saves unique drafts natively. See below for item and gem selection.

`goose/unicode.c` calls system ICU (Unicode License) for case folding and
canonical decomposition. It writes into caller-owned storage and fails on
conversion errors. `goose/files.c` uses Linux `mkdtemp` and `renameat2` with
`RENAME_NOREPLACE` to publish a complete file or folder from the same parent.
A conflicting destination or unsupported filesystem fails without replacing
the destination. Other operating systems need equivalent no-replace semantics.

### Regression checks

```sh
bash tools/ci/goose-parity.sh .cache/goose/pypoe
.venv/bin/python -m pytest -q tests/integration/test_unique_commands.py tests/unit/support/test_names.py tests/unit/wiki/poe2/test_poe2_uniques.py tests/unit/test_cli_contract.py tests/unit/test_guide.py tests/unit/test_atomic_output.py
```

The first command compares status, stdout and stderr including all bundled
wikitext drafts, Unicode queries, aliases, malformed input, help, guide retries
and cancellation. It also compares files and split directories, checks existing
files and symlinks, and tests a numbered default save outside the checkout.
The second runs the Python reference tests, not the native candidate. Keep
`pypoe/support/names.py`, `pypoe/wiki/poe2/uniques.py` and `pypoe/cli/guide.py`
as the behavior references. These checks do not certify every CLI option,
Unicode edge case, filesystem failure or platform.

## Phase 2: local game data (Linux x86-64)

```sh
bash tools/ci/goose.sh
.cache/goose/pypoe --offline item find bow --data-dir /path/to/poe2
.cache/goose/pypoe --offline gem find ice --data-dir /path/to/poe2 --language English
.cache/goose/pypoe --offline start item 'Crude Bow' --data-dir /path/to/poe2
```

Use a client directory, extracted `Data/Balance` parent, or downloaded build root.
`--patch` overrides layout inference. Without `--data-dir`, `--patch BUILD` uses
`.cache/pypoe2/BUILD`. Otherwise the reader checks `PYPOE2_DATA_DIR`, the
`[Config]` section of `--config FILE` or `~/.PyPoE/exporter.conf` (`poe2_data_dir`,
`build2`, `language`), then Linux Steam libraries. No downloads, config writes or
sparse cache merges. An unversioned install is matched against both ItemClasses
and BaseItemTypes delimiters, newest first; specify the patch for ambiguous
layouts. `start item` can print or save a native equipment draft. `start gem` prints
a quoted Python export command without executing it.

### Implementation and dependencies

- `tools/ci/goose-schema.sh` converts the tracked Python schemas and name rules
  into temporary files for comparison with the native data. Review changes after schema updates.
  `goose/game/` reads DAT32/64 scalars, references, lists, UTF-16, inline
  languages and common numeric CSD variants. It also exposes gem requirements.
- `goose/storage/` reads loose tables and indexed bundles (including `Content.ggpk`).
  It uses bounded reads for the index and requested spans (256 MiB each), with
  up to 4 MiB decoded per chunk. Use trusted client files. A native decoder is not
  an isolation boundary. The reader retains the bundle names and requested hits,
  not the full decompressed index.
- `tools/ci/goose-codec.sh` fetches the SHA-256-pinned pyooz 0.0.8 source from
  PyPI on the first build and caches it on the checkout disk. Only its GPL-3.0+
  C++ decoder is compiled, not the Python extension. The adapter passes
  caller-owned buffers with the required 64 bytes of output padding. Brotli uses
  the system `libbrotlidec` (MIT); no third-party binaries are committed.

### Verification and limits

```sh
bash tools/ci/goose-discovery.sh     # synthetic bilingual data, GGPK v2/v4, config and Steam
bash tools/ci/goose-game.sh /path/to/poe1 /path/to/poe2  # optional, both caches required
.venv/bin/python -m pytest -q tests/unit/game
```

Real caches tested: PoE 1 `3.30.0.9.2` and PoE 2 `1.0.0.5.2`. The optional
comparison checks the bytes of ItemClasses and BaseItemTypes in each game
and the full PoE 2 item and gem name lists. After building, run the native
schema and unique-key tests with an explicit client root and patch:

```sh
.cache/goose/client 2 .cache/pypoe2/1.0.0.5.2 1.0.0.5.2
.cache/goose/client 1 .cache/pypoe/3.30.0.9.2 3.30.0.9.2
```

For a focused native text-reader benchmark, build `goose/bench/dat_text.goose`
with `tools/goose build --offline` and run the executable with `project 30000`
(Id and Name) or `index 30000` (Id index). On the 105-row English ItemClasses
fixture, the ASCII path and on-demand UTF-16 lookahead reduced median elapsed
time from 331 to 190 ms and from 228 to 165 ms respectively (eight alternating
release-build pairs, gcc 14.2, one pinned CPU). Median peak RSS was unchanged at
1,172 KiB. These are repeated reads of a resident table, not full export times.

The default CI run uses the checked-in ItemClasses fixture. With the local
PoE 2 client, 1,096 tables and 497 unique fields passed. For PoE 1, 962 tables
and 430 unique fields passed. The checker reports six layout errors and exits
nonzero, matching the Python reference for AtlasThreadTiers, AtlasThreadTypes,
CustomAddModCurrency, EndgamePlayerHideoutRewards, HideoutDoodads and MapDevices.
Absent tables are counted separately. The test only probes schema names, so it
does not detect new client files missing from the schema.
PoE 1 data is exposed through the reader, not the PoE 2 name-search commands.
Keep Python for full wiki rendering, CSD include resolution and
data-dependent quantifiers, other specialist formats, sparse clients, non-Linux
installation detection, and the remaining game-data functionality. Unsupported
numeric modifiers return no translation rather than an invented result.

### Profiles

The native CLI supports `config show`, `get`, `set` and `unset`. It reads the
same default profile and `--config PATH` as Python, including legacy Terminal
keys. Reads never create a file. Edits preserve unrelated sections, clear
stale build pins on a folder change and use an atomic replacement. The
offline parity script uses an isolated home and compares profile operations,
missing files, legacy values, reset hints and invalid settings.

## Phase 3: table search and export

```sh
.cache/goose/pypoe --offline table find ItemClass --game 1
.cache/goose/pypoe --offline table export --game 1 --data-dir tests/fixtures/minimal_data \
    ItemClasses --objects --compact -o items.json
.cache/goose/pypoe --offline table export --game 2 --data-dir /path/to/poe2 \
    ItemClasses BaseItemTypes --format parquet --output-dir tables
```

Search uses the embedded catalogue, not installed game files. Exports read local
DAT tables. Give the build with `--patch` for unversioned PoE 2 sources. Use
`--language French` for localized lookup or give an exact client path. `--all`
skips absent schema tables but fails if an indexed bundle cannot be read.
`--help` lists JSON-only options including virtual headers and record lengths.

- JSON is emitted one row at a time into staging. Even stdout needs enough
  working disk space for the complete JSON document; run from the HDD checkout.
  A decode failure must not print a partial document. File and directory
  destinations must be new and are published via a no-replace rename.
- For object rows the writer escapes each column key once per table. In a
  warm seven-pair native comparison using the 105 shipped ItemClasses rows
  repeated 200 times (21,000 rows, 31 columns), compact objects took 63.83
  → 59.79 ms and pretty objects 64.50 → 62.52 ms median wall time. The
  outputs were byte-identical; peak RSS was about 9 MiB in both builds.
  This measures a scaled fixture, not an installed-client export.
- With `--ascii`, numeric-only rows need no Unicode pass. Object rows also
  require ASCII keys (DEL still needs escaping). On 120,000 generated
  AttackSkillDamageScalingValues records, 16 alternating native runs took
  57.21 → 45.04 ms median for pretty ASCII objects; peak RSS was unchanged
  at 8.94 MiB and all 15,457,584 output bytes matched. This optimization
  leaves the headers and all text-bearing tables on the original formatter.
- JSON and search do not require Arrow. To enable Parquet, use the HDD setup
  above with `uv sync --locked --extra parquet`, then `bash tools/ci/goose.sh`.
  `tools/ci/goose-parquet.sh` compiles the optional C++20 adapter beside the
  executable using the wheel's Arrow and Parquet shared libraries. No Python
  interpreter is loaded. Rebuild after moving the environment or updating Arrow;
  the local adapter references the build environment's library location.
- Parquet writes one Zstandard-compressed file per table, with a non-nullable
  `_rowid` and physical columns in 16,384-row batches. The reader still holds
  one decoded DAT source at a time, subject to the Phase 2 size limits.
- `bash tools/ci/goose-tables.sh` compares schema searches and JSON bytes to
  Python, reads back Parquet schemas and values when available, and tests late
  failures and output protection. Marked cases in `tests/integration/test_dat_export.py`
  also run against Goose with `--with-goose`. Additional manual comparisons
  covered ItemClasses and BaseItemTypes in both Phase 2 real caches, not every
  table or every error message.

### Offline verification and schema generation

The native `build verify` checks the pinned manifest, index and required
bundles. A table selection verifies only its own dependencies. A full check
also walks nested stat descriptions, item definitions and other indexed
assets. It leaves the cache unchanged. On the English 1.0.0.5.3 cache,
both engines reported 202 files. Three release runs had a median of 1.18 s
and 236 MiB peak RSS, compared with 4.30 s and 340 MiB for one Python run.

`schema generate SOURCE --game 1|2` accepts local upstream JSON. It validates
the selected layouts, preserves supported virtual fields, and emits a Python
schema module to stdout or a new file. Both games matched the reference
byte for byte on an upstream file with 1,687 table definitions. Remote
schema acquisition and build downloads still require Python.

The reference comparison also checks the command tree, help text and shell
completions. This lets the two CLIs share terminology while native command
implementations are still in progress. A command in help can still require
Python. Update the versioned data after changing the command tree.

## Phase 3.5: test migration

Run `make setup` and `make test` from the checkout root for native validation.
Install the C prerequisites from the [quick start](../../README.md#build-the-experimental-native-cli-linux-x86-64)
(ICU, Brotli, OpenSSL 3 headers) before `make check`/`make test`; the wrapper
contract, environment gates, helper build and cloud limits are in
[goose-test.md](goose-test.md). Only the temporary Python reference and inventory
commands require `make reference` (including Textual).

```sh
export TMPDIR="$PWD/.cache/goose/tmp"
mkdir -p "$TMPDIR"
bash tools/ci/goose.sh                 # build, then native debug + compiled tests
make test                             # check and run native tests in both modes
.venv/bin/python -m pytest -q --with-goose -m shared_cli tests
bash tools/ci/goose-inventory.sh       # all cases, including slow, without executing them
```

[Inventory by module](goose-tests.md) counts each original pytest case once,
not twice for two backends. Collection uses `--poe-version generated` without
`PYPOE_DATA_DIR` so local installations do not change the baseline. The detailed
report `.cache/goose/inventory.tsv` lists status, evidence and pytest node ID.
These are migration assignments, **not** pass counts or line coverage. Python-only
pytest remains the default. Differential scripts remain useful, but a matching
Python result alone does not count as a port.

- **Shared** tests use `@pytest.mark.shared_cli` with `exporter_cli` or
  `module_cli`. With `--with-goose`, pytest runs each assertion against Python
  and the compiled Goose CLI. The module fixture launches a fresh process for
  both engines. The exporter fixture runs the Python reference in process.
  Both use the test's isolated working directory and environment. Keep tests
  that require patching the running application or interactive stdin separate.
- **Ported**: `@pytest.mark.ported("language.goose")` names a suite in
  `goose/tests/` covering the same assertions, including every parameter. Add a
  new `.goose` file there with `test_*` functions that import `testing` from
  `../../tools/vendor/goose-test/testing`; use framework assertions and the
  `process` module for child processes. `tools/goose-test verify` checks and
  runs a suite in debug and compiled mode, and `make test` runs all suites.
  Share fixtures in `tests/fixtures/`, e.g. `gem_requirements.tsv`. Keep the
  original Python assertions until retirement.
- **Obsolete**: `@pytest.mark.obsolete("specific reason")` only for behavior
  genuinely irrelevant to the replacement, not an unimplemented feature.
- **Pending**: the default. Partial coverage is pending. Native-only tests do
  not increase migration counts unless tied to equivalent Python cases.

For each port, identify the cases, run failing tests first, implement the
behavior, run both backends and the relevant parity scripts, then review the
inventory diff. After intentional changes copy `.cache/goose/inventory.md` to
`docs/plans/goose-tests.md` and rerun the inventory check. CI rejects conflicting
markers, missing native references and stale module counts. Changes to the
assertions themselves still require review.

## Phase 3.6: native performance

Preserve observable behavior, not Python's internal layouts. Collect baseline
and candidate executables with their **own matching** optional Parquet adapter.
From the repository root, save the old build **before** rebuilding the candidate:

```bash
mkdir -p .cache/goose/baseline
cp .cache/goose/pypoe .cache/goose/baseline/
# If installed, also copy .cache/goose/pypoe-parquet.so into baseline/.
bash tools/ci/goose.sh
root=.cache/pypoe2/1.0.0.5.2
.venv/bin/python -m tools.goose_benchmark .cache/goose/baseline/pypoe "$root" --runs 8 --parquet
```

For a single table, replace `--parquet` with `--json-table Mods --game 2
--patch 1.0.0.5.3` and point `root` at the matching build. This runs pretty,
compact and object JSON and checks each output against the baseline. For
upstream Python comparisons see [the paired client results](goose-upstream-benchmark.md).

Omit `--parquet` without Arrow. Use the same command with an extracted root to
isolate catalogue and writer costs. Linux `wait4` reports peak RSS per process;
wall time includes startup. The runner discards one warmup, alternates order,
checks every result (bytes for text/JSON; decoded values and schema for Parquet),
and reports medians. Keep timing gates off shared CI runners.

```bash
tools/goose build goose/bench/storage.goose --offline -o .cache/goose/profile
.cache/goose/profile "$root" Data/Balance/ItemClasses.datc64 Data/Balance/BaseItemTypes.datc64
tools/goose build goose/bench/workers.goose --offline -o .cache/goose/workers
for n in 1 2 4; do
  .cache/goose/bench/measure .cache/goose/workers "$root/Bundles2/_.index.bin" "$n"
done
```

PoE 2 `1.0.0.5.2` on this Linux HDD checkout, eight warm trials per build,
`24464401` vs `931b2a8f` (both native Goose):

| Workload | Median ms before → after | Peak RSS MiB before → after |
| --- | ---: | ---: |
| Item catalogue | 284.97 → 101.86 | 184.18 → 16.78 |
| Gem catalogue | 272.68 → 98.06 | 185.25 → 17.32 |
| Compact JSON | 252.32 → 106.71 | 183.10 → 20.93 |
| Parquet | 316.44 → 138.97 | 229.59 → 70.83 |

Both exports use ItemClasses and BaseItemTypes. The first probe times request resolution and each table read. The second
compares sampled checksums across full loose-index decodes; the timer (built
by the CLI benchmark) prints ms and KiB on stderr. On the i5-4430, 1/2/4 workers
took 225/126/113 ms and 8.6/13.1/21.0 MiB in six trials each. This isn't the CLI:
production scans backwards in bounded windows, stops on preferred hits and
preserves last-record priority. Keep workers experimental until ordered merging
beats early stopping end to end. Don't persist a second index without reliable
invalidation for both GGPK and loose updates; stale offsets can select wrong data.

The catalogue now selects the patch layouts once per batch. For the full PoE 2
`table export --all --compact` on 1.0.0.5.2, six alternating warm runs against
`837d7d11` took 1,747 → 1,457 ms median at 40.42 → 40.51 MiB peak RSS.
All 86,985,796 bytes matched both the baseline and Python.

Resolve field types once per layout and columns once per catalogue. Cache only
referenced classes; keep ICU for non-ASCII. Full chunks decode into the destination
with 64 bytes of temporary padding. Numeric scalar Parquet columns (integers,
booleans and references) cross the adapter once per column per 16,384-row group.
Extracted Parquet improved from 61.8 to 55.3 ms at a cost of 4.4 MiB peak RSS
(12 trials). Rebuild both binary and adapter together. Keep explicit errors for
missing versus unreadable entries: only missing entries allow a fallback.

## Phase 4: local wiki drafts (partial)

`goose/wiki.goose` renders PoE 2 ascendancy pages (wikitext and Lua) and
`tags` / `gemtags` Lua modules. `goose/modules.goose` exports `monster`,
`minimap` and `ot` for both games and `bestiary` for PoE 1. Use
`--output-dir DIR` for these multi-file modules.

`goose/game/descriptions.goose` indexes rules by stat ID and locale, including
compound inputs, suppressed stats, quality variants and custom overrides.
`goose/game/data/` contains the ordered English link spellings from PoE 1
`inter_wiki` and PoE 2 `keyword_links` targets. The native tests include the
17 original English phrase pairs and check existing wiki links and aliases.

CSD rule operands reference interned numeric bounds instead of reparsing text
on each selection. On the shipped PoE 1 override dictionary (233 groups ×
5,000 varied rolls), 12 interleaved release runs per revision measured 40.12 →
26.25 ms median for selection and 924 → 916 KiB process peak RSS; wording
checksums matched. Reproduce with `tools/goose build goose/bench/csd.goose
--offline -o .cache/goose/csd` and run the binary. This measures rule
selection, not complete gem or modifier exports.

For `module export ot` (three local runs, median wall time and peak RSS,
baseline 93d703ad), PoE 2 1.0.0.5.2 went from 498 ms / 148 MiB to 257 ms /
75 MiB. PoE 1 3.30.0.9.2 went from 794 ms / 137 MiB to 237 ms / 69 MiB.
All four Lua files match Python, including previously missing PoE 1 links
and custom descriptions. PoE 2 output also matches the native baseline.

`goose/maps.goose` exports PoE 1 series, historical and current atlas nodes,
legacy maps and map keys. Map and equipment exports accept `--images-dir`
for raw DDS icons (including aliases and Brotli-wrapped data). This does not
convert images or compose overlays. Draft and image destinations are published
separately, not as one atomic transaction. The numeric stat formatter supports
signed ranges, repeated fields and negated intervals.

### Handoff — incomplete Goose migration

`goose/modifiers.goose` implements offline `mod export` for both games.
The release comparison covers all 18,698 PoE 2 modifiers and five PoE 1
ranges (41,341 drafts). Python rejects four PoE 1 rows with conflicting
stat amounts at indices 4154, 9871, 10304 and 32449. Both formats matched
for the first 20 rows of each game. Draft review warnings, `--debug`
truncation and held-file suffixes now match Python on synthetic fixtures,
including preserving existing files on the four PoE 1 failures. Full PoE 2
1.0.0.5.2 wikitext export matches Python byte for byte; French and 1.0.0.4.3
samples also match.

PoE 2 Affinity and Headhunter descriptions build a local choice index only
when used. These lookups reject incomplete, duplicate, or unnamed choices
rather than formatting a plausible result from an inconsistent family. The
shared modifier fixture checks tier-local numbering, selected and ranged
labels, and failures even when the requested index itself is valid.

A synthetic CLI stress test used 196 shuffled monster choices and 4,000
modifier drafts repeating adjacent choice ranges. In 12 interleaved release
runs per revision, median elapsed time was 98.36 → 46.29 ms and peak RSS was
14,006 → 14,008 KiB; all 1,651,505 output bytes matched. With 1 or 4 drafts,
startup dominated and the new build was 0.46 or 0.27 ms slower, respectively.
This is a repeated-lookup stress test, not a measured real-client speedup.

`goose/areas.goose` exports areas for both games (wikitext and Lua) and
`goose/masteries.goose` exports PoE 1 masteries. On the available caches:
PoE 2 1.0.0.5.2 produced all 525 area files byte-identical to Python,
including the four `- review` names and summary. PoE 1 mastery produced all
61 files byte-identical in both formats. The local PoE 1 area cache cannot
run either implementation because its WorldAreas row size does not match the
pinned schema. The mastery count progress line matches Python; the `PoE 2 data:`
progress byline and Python warning lines are still omitted, and regex error
text uses Goose diagnostics.

`goose/gems/` renders PoE 2 uncut and skill gems for `gem export NAME` and
`gem export --id ID`. Uncut gems work with an empty SkillGems table and no
GemEffects or GrantedEffects. Skill exports select sibling variants in client
order, filter on aliases and `--effect`, and report review findings per page
even under `--quiet`. The English and French single-export checks on 1.0.0.5.3
cover Ice Nova, Shield Charge, Falling Thunder, Blood Hunt, Dark Tempest,
Shock and Awe, Hydra and Detonate Minion. Output, diagnostics and exit status
matched Python. The real-client native test also checks 368 held and 58 internal
variants in English, with fixed levels above one and sparse secondary rows.
Six alternating runs of the native skill test on 1.0.0.5.3 measured a median
1,660 ms / 146 MiB at 7db4f40a and 1,583 ms / 133 MiB with per-page checks.
Both reported 1,398 skills, 13,592 visible levels and eight fixed levels above
one. These timings exclude index hashing and file publication.

Primary stat samples share a grow-only store. Each level merges into its own
suffix, leaving previous slices intact. Pair DAT slots before skipping null
references and report incomplete vectors, repeated implicit flags, conflicting
crit chances and malformed playable costs per variant. Quality vectors are
validated before writing any bonuses. Ambiguous or missing quality slots
fail the whole base with the original field names and slot numbers.

`gem export --all --output-dir DIR` stages the public drafts and a version 2
`gems.json` audit together. Every rendered Item is decoded before publication.
The audit identifies cells by level and stat ID and includes internal records
and projection failures. A failed base cannot publish any of its siblings.
The English 1.0.0.5.3 export matched Python byte for byte for 1,383 drafts
(1,015 checked and 368 marked for review) and the complete 1,441-record audit.
The French export matched for all 1,418 drafts and its report, including two
failed projections (SummonBeast and SoulCrystal) and exit status 1. A space
before the localized placeholder survives name formatting but disappears
when reading the Item arguments. Include the French SupportGemFamily and
Words tables in the cache to reproduce this comparison.

The gem table plan resolves the preferred and fallback paths for all 30
tables in a single bundle-index pass. Only the chosen groups are decoded.
Support and minion tables are conditional. English keyword targets and
temporary minion tables are released after their lookups have been built.
On the 1.0.0.5.3 English cache, index opens fell from 1,145 to 614 (including
the build check and a separate pass for paths discovered in DAT rows).
Six alternating exports against e483f2b7 took a median 2,488 → 2,455 ms
at 166 → 167 MiB peak RSS. Timing varied considerably. Ice Nova went from
956 to 870 ms with a peak of 126 → 138 MiB.

The description reader now decodes UTF-16 in batches of roughly 256 KiB,
extending each batch to the next description so all locales stay together.
The temporary UTF-8 slice is released after each batch. One paired run
against 6741c411 reduced peak RSS from 138 to 118 MiB for Ice Nova and
167 to 147 MiB for a full English export. Elapsed times were 1,098 → 828 ms
and 1,607 → 1,627 ms respectively. Both full locale comparisons matched
Python, including the two reported French errors.

Full gem projection uses one export-local cache of eight decoded 256 KiB
blocks for small files in loose bundles. It also shares ClientStrings lookups
across uncut and skill gems. On Linux x86-64, 1.0.0.5.3 English bundle opens
fell from 15,728 to 2,405. Six alternating full exports went from a median
2,531 ms / 164 MiB at 5048b1a7 to 1,921 ms / 166 MiB. Every file and report
matched Python. The cache is opt-in and does not change archive, oversized or
cross-block reads.

`gem check` shares the projection and skips storing wiki bodies. It emits
a summary or a full JSON audit and compares `--baseline REPORT.json` using
metadata and variant IDs. Invalid, filtered and internally inconsistent
baselines fail before output. Projection failures are listed as unavailable
so they cannot appear as removals. The English 1.0.0.5.3 baseline check,
including comparison JSON and stderr, matched Python with no changes in
all 1,441 records. The native run took 2.08 seconds and 181 MiB peak RSS.
The French summary, warning count and nonzero exit also matched. Goose
does not populate the Python CLI's persistent single-page lookup cache.

Native `gem inspect` emits the raw source archive, links, diagnostics and
digests. The 1.0.0.5.3 reports matched Python on 16 examples in English and
French. An optional `--article FILE` compares a saved UTF-8 Item template
against a single generated variant and preserves the original article bytes.
Use `--base-revision N` to record the revision. The native reader handles
nested templates, links, comments and literal spans in the Item parameters.
General MediaWiki parsing and article editing remain outside this reader.

**Incomplete.** `gem package` still requires Python. Keep checking other
builds, sparse clients and independent source validation before cutover. `goose/formats/` ports keyvalues, IDL, MAT and
table path parsing with native tests.

Selection errors now match Python argparse messages for `--id`, `--rows`
and `--all` conflicts, blank `--filter-id`, repeated single-use options,
invalid `--patch` and `--language` values, and the `--data-dir`/`--patch`
exclusions on mastery and map. Group help matches Python for `area`, `mastery`
and `gem`, image options are accepted on item and mastery exports, and gem
export rejects an existing directory as its output file. Native compact Item
tables now preserve sparse and fixed levels, quality stats and literal pipes.
The debug and compiled `gem_format` tests decoded, re-encoded and compared
all 1,383 generated English .wiki files for 1.0.0.5.2 byte for byte. This
checks the compact format independently of DAT projection. The real-client test
`.cache/goose/skills .cache/pypoe2/1.0.0.5.3` checks the native row joins
for all 1,398 skill variants, 13,592 visible levels and eight fixed levels
above one. It verifies level counts, field validity and Ice Nova's starting
requirements. The new PoE 1
modifier regression covers five equal stat slots with a single description.
All 60,039 modifier bodies match the reference after the fix. Measured on the local caches: 2,000 PoE 2 mod rows
take about 560 ms CPU and 130 MiB RSS (same CPU as baseline, byte-identical
output); full PoE 2 area export takes about 830 ms wall and 53 MiB; full
PoE 1 mastery export takes about 480 ms wall and 84 MiB. Wall times vary
with host load. The test inventory still marks most cases pending; continue
with full gem progression, the remaining topics and commands before switching
launchers.

`goose/equipment.goose` joins PoE 1 and 2
base rows to equipment and recovery flask components for wikitext and Lua. It
resolves inherited `.it` tags, client help, rarity rules and implicit IDs. Drafts share the existing no-clobber publisher.

```bash
root=.cache/pypoe2/1.0.0.5.3
.cache/goose/pypoe --offline gem export --all --data-dir "$root" --output-dir .cache/goose/gem-drafts
.cache/goose/pypoe --offline gem check --data-dir "$root" --baseline .cache/goose/gem-drafts/gems.json --fail-on-change
.cache/goose/pypoe --offline item export 'Crude Bow' --data-dir "$root"
.cache/goose/pypoe --offline ascendancy export Deadeye --format lua --data-dir "$root"
.cache/goose/pypoe --offline module export gemtags --data-dir "$root"
.cache/goose/pypoe --offline map export --kind atlas --data-dir .cache/pypoe/3.30.0.9.2
bash tools/ci/goose-wiki.sh "$root" .cache/pypoe/3.30.0.9.2
```

The offline comparison needs complete caches; the PoE 1 argument is optional.
On those builds 26 bows, 27 ascendancies, 19 PoE 2 recovery flasks and 30 PoE 1
recovery flasks (including hybrids) matched Python byte for byte in both formats,
as did tags, gemtags and 20 files from the seven verified multi-file exports
plus the map catalogue, current atlas, Necropolis atlas, Necropolis wikitext
and Faridun Lua exports (plus four modifier directory comparisons). Shared pytest contracts also exercise both games' equipment
fixtures, localized tags, Lua escaping and selection errors. The discovery script
checks guide cancellation, stdout and no-clobber behavior.

Use Python for full skill-gem progression and translated stats, specialist item
classes such as utility flasks, passives, skills, monsters, incursions, other
Lua modules, batch jobs and non-DDS image formats. Generic equipment
output is not proof of parity for every class or `--all`. Name filters use
Goose regex syntax with simple start/end boundary checks, not Python `re`.

## Migration checklist

Each row is a milestone, not a single commit. Split by command or format and
record the passing tests alongside each completed item. Investigate dependency
blockers early; do not assume Python packages have Goose equivalents.

- [x] Pin compiler, exercise native JSON parsing, add CI and CLI comparison tooling.
- [x] **Offline unique CLI** — `unique find`, `unique export` and the unique
  path through `start`. Linux validation: 68 CLI comparisons, file/directory
  checks and 231 Python reference tests (commands above).
- [x] **Local game-data core** — binary readers, local source discovery, native
  codecs, linked item/gem catalogues, guide selection, common numeric stat
  rules and gem calculations. See Phase 2 for the exact coverage.
- [ ] **Game-data parity** — remaining formats, data-dependent translations,
  sparse source handling, other platforms and full native item/gem rendering.
- [x] **Tables** — local schema search, JSON and optional Parquet. See Phase 3
  for the verified scope and runtime library requirements.
- [x] **Test migration infrastructure** — shared CLI contracts, native runner and inventory.
- [x] **Native performance** — bounded storage, typed decoding, catalogue and Arrow batching, reproducible benchmarks.
- [ ] **Port outstanding tests** — track pending cases by module through cutover.
- [ ] **Drafts and wiki models** — `pypoe/export`, `pypoe/wiki`, `pypoe/resources`.
  Port one topic and game at a time; compare local batch files, markup, localized
  values, image handling and cancellation. Check parser and Pillow alternatives.
- [ ] **Connected workflows** — downloads, cache integrity, review history,
  MediaWiki API and release actions. Prove TLS verification, OS keyring storage,
  safe XML parsing, retries and explicit write confirmation with fakes. Offline
  mode must not contact services or attempt login. Keep live tests opt-in.
- [ ] **Terminal UI** — replace Textual/Rich, image protocols and browser-backed
  previews. Verify keyboard navigation, accessibility, resizing, cancellation
  and offline operation against `tests/unit/tui` and integration tests.
- [ ] **Distribution and tooling** — inventory `PyPoE.py`, `pypoe/__main__.py`,
  `compat.py`, public imports, launchers, completions, Docker, `tools/`, CI,
  fixtures and documentation. Decide Python API compatibility before removing
  packaging. Port remaining utilities and regression coverage; account for every
  dependency and optional extra in `pyproject.toml` before retiring `uv.lock`.

For missing libraries, first build a small proof on real fixtures. Record the
chosen library, license, supported targets, ownership and failure handling before
adding a C binding. If blocked, leave the Python path intact and mark the gap.
Never substitute a reduced feature set without approval.

## Cutover and rollback

Require parity on Linux, macOS and Windows, including resource lookup from outside
the checkout, paths with spaces, fresh installs and upgrades. Compare latency and
peak memory on matching data with the existing `tools/runtime_benchmark.py` and
`tools/browser_benchmark.py` workloads. Verify offline runs, config compatibility,
no lost drafts and no leaked credentials. Keep a last-known-good Python release
and test restoration before changing launchers in a separate reversible commit.
Retire Python only after equivalent tests run independently of the reference.

### Native data ownership

The end state is **no Python code, tests, generators or runtime**. Keep the
reference application runnable during the migration; new tests must run in
Goose without pytest. Do not remove a Python assertion until an equivalent
native test exists. Shared pytest cases still need a native replacement.

`goose/data` holds the CLI help and completion bytes (`commands.bin` with
byte offsets in `commands.tsv`), physical layouts, item rules, version strings,
and the table catalogue. `tables.tsv` indexes `headers.bin` records by byte
offset: two little-endian 32-bit lengths (raw and packed), then Brotli-compressed
JSON header alternatives separated by NULs. Update each index with its payload.
During migration `make reference` and `bash tools/ci/goose-schema.sh` regenerate
reference data under `.cache/goose/` and compare every file. They never update
the checked-in files. Review any differences before replacing source data.

Native tests use fixed expectations in `goose/tests/fixtures/` and construct
DAT rows, raw Kraken blocks, bundle indexes and GGPK archives in Goose.
`bash tools/ci/goose-fixtures.sh` independently checks the shared text vectors
against Python during migration. It is not a prerequisite for `make test`.

`goose/tests/cli.goose` and `goose/tests/local_client.goose` exercise the CLI
through the goose-test `process` API in temporary directories. Cases marked
`@parse` invoke the compiled helper `goose/tests/support/arguments_cli.goose`
to stop before command dispatch. Run these through `make test`, which builds
that helper to `.cache/goose/arguments` first (the standalone command is
`tools/goose build goose/tests/support/arguments_cli.goose --offline -o .cache/goose/arguments`).
Process failures include argv, cwd, env mode, stdout and stderr; long streams
use an explicit omitted-byte marker instead of silent truncation.

`goose/tests/workflows.goose` and `goose/tests/validation.goose` use the same
framework process and sandbox APIs, with isolated working and home directories,
scripted stdin, and output-file assertions. Set `PYPOE_TEST_CLIENT` to a PoE 1
client directory when running `make test` to include the 45 real item exports;
`tools/ci/goose-tests.sh` accepts `PYPOE_DATA_DIR` only as a PoE 1 alias when
`PYPOE_TEST_CLIENT` is unset. Without a root that test skips with a reason
naming the variable; a skipped-only selection exits 4 unless `--allow-skipped`
is passed, and `--fail-on-skipped` rejects skips. Set
`PYPOE_TEST_POE2_CLIENT` to one or more newline-separated PoE 2 client
directories for the optional skills and uncut-source external checks, and
`PYPOE_ARGUMENT_TOPICS` to newline-separated topics for indexed argument
selection. `PYPOE_DECIMAL_FORMAT=1` enables the legacy decimal case as pending
(`xfail`), never as a pass. The complete variable table and skip contract are
in [goose-test.md](goose-test.md#environment-gates-m17).

`goose/tests/validation.goose` covers offline input validation and source-file
protection. It creates links inside temporary homes and verifies that aliases
still identify the same file. For narrow help, it passes terminal output to
`goose/tests/support/arguments_cli.goose --examples`, which parses each
displayed command with dispatch disabled.

See the [data integrity and relationship discovery plan](data-integrity.md) for whole-catalog profiling and validation.
