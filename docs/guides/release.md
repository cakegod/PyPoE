# Release-day runbook

Use this on patch day. Do not write to the wiki until the dry run is clean.

## 1. Install

```bash
python -m pip install "git+https://github.com/Project-Path-of-Exile-Wiki/PyPoE.git"
```

Confirm the entry point:

```bash
pypoe --version
pypoe config
```

`config` shows the file, saved values, defaults, and invalid settings. The file is
`~/.PyPoE/exporter.conf` on Linux and `%APPDATA%\PyPoE\exporter.conf` on
Windows.

## 2. Fetch the patch

```bash
pypoe fetch --poe2 --patch 0.5.5.10
```

The cache is `.cache/pypoe2/0.5.5.10` under the current directory. Check it
without using the network:

```bash
pypoe fetch --poe2 --patch 0.5.5.10 --check
```

Expected: `cache complete` and exit 0. If this fails, stop. Do not continue
with a partial cache. If the patch changes, replace `0.5.5.10` with the new
version in every command.

The cache used for the 2026-12-10 measurement was made before the manifest
file was added. `--check` reports it as incomplete. A fresh fetch writes
`manifest.json`; use a fresh cache for release day, or run `--force` once to
add the manifest.

## 3. Select the data source

Pass `--patch 0.5.5.10` before the builder name to select the exact patch from
the default cache, even if a different directory is configured. For a custom
cache, use `pypoe poe2wiki --data-dir /absolute/path/0.5.5.10 all` instead.
No config file is needed for the default cache.

## 4. Dry run

Use the title snapshot from the last release if you have one. It is the
namespace-to-title JSON used by `--wiki-titles`.

```bash
pypoe poe2wiki --patch 0.5.5.10 all \
  --wiki-titles /absolute/path/poe2wiki_titles.json
```

Expected on 0.5.5.10:

- exit 0
- 27,495 pages
- 520 new and 26,975 updated with the 2026-12-10 title snapshot
- 0 failures
- about 189 seconds
- peak memory about 5.3 GB
- `Not run: skill gems` because `Skill:` has no pages on poe2wiki

The old one-process-per-builder run took 389 seconds, but that total includes
63 seconds for the skipped skill-gem builder. The old run over the same
working builders took 326 seconds. The new run is 137 seconds faster than the
like-for-like 326 seconds, and it is one coordinator process and one summary.

Created and updated need the title snapshot. If the snapshot is missing, the
command still prints pages, failures, time and memory, but those two columns
are `-`. The snapshot is a JSON object that maps namespace IDs to title lists;
the measured file has SHA-256
`d2850bc05d9ff7d46a465f1ea0da77fba74303cd6b8cdaf838eb44e851a40a6b`.

Without `--wiki-titles`, the command still runs and reports pages and
failures, but it prints `-` for created and updated. That is expected.

No wiki connection is opened. The command has no wiki write option. A missing required table or rendering error makes the run fail; optional inputs missing from the patch are shown as `Not run`. Use `--fail-fast` to stop at the first failure.

For a standalone builder invoked with `--wiki`, `--wiki-dry-run` is also offline unless you add `--wiki-diff` to read existing wiki pages. A dry-run diff does not log in, save, or purge pages.

## 5. Check the summary

Before any write:

- `Failures` must be 0.
- `TOTAL` pages must match the count above, unless a builder intentionally
  changed.
- Created plus updated must equal pages.
- `Blocked` must be 0.
- Peak memory must fit the release machine.

If a builder fails, run the same command with `--debug` to see the traceback:

```bash
pypoe --debug poe2wiki --patch 0.5.5.10 all \
  --wiki-titles /absolute/path/poe2wiki_titles.json
```

The error names the table and the file path. Fix the cache or the spec first.

## 6. If the bundle format changed

1. Stop. Do not run a write command.
2. Fetch the patch again with `--force`.
3. Run `pypoe fetch --poe2 --patch 0.5.5.10 --check`.
4. Run a small builder, for example:
   `pypoe poe2wiki --patch 0.5.5.10 ascendancy name Deadeye Titan -w --wiki-dry-run`.
5. If the index or bundle reader fails, update `PyPoE/game/storage/bundle.py` and
   its tests before the full run.

## 7. If a table spec changed

1. Stop. The full run will report a missing table or field.
2. Regenerate the specification with `pypoe schema --poe2 --output PyPoE/game/schemas/poe2.py`.
3. Run the affected builder on one real row.
4. Compare the output with the live page, then rerun the full summary.
5. Commit the spec change separately from the page-code change.

## 8. After the run

Record the commit, patch, date, total pages, created, updated and failures.
Keep the summary log with the release notes. The next release uses the same
commands.
