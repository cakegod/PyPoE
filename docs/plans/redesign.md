# PyPoE maintenance and parity checks

## Before the migration

Measured at `9f2b69fd` on Linux with Python 3.12.14 and English local caches.
The 217 package Python files contain 52,302 hand-written lines and 30,009
generated schema lines. Count all tracked Python under PyPoE, excluding only
the two generated base schemas. Count moved logic, keep tests separate and
record new dependencies. The readers account for 7,392 lines.

Use a separate checkout with the same caches for the reference run. From the
checkout set `P1` to the 3.30.0.9.2 cache and `P2` to the 1.0.0.4.3 cache.

```sh
export PYTHONPATH="$PWD"
python tools/release/poe1_hash.py --data-dir "$P1"
python tools/release/bench_wiki.py --runs 3 --data-dir "$P2" --patch 1.0.0.4.3 \
    --expect-sha256 ffa6af4997adc643dec8746c16ec6cb91efe1a4c80de3285345d1cb2b5c63b99
for root in "$P1" "$P2"; do
    PYPOE_DATA_DIR="$root" pytest -q -m slow tests/integration/test_export_parity.py
done
PYPOE_DATA_DIR="$P2" pytest -q -m slow tests/integration/test_wiki_updates.py
python -m tools.browser_benchmark "$P2" 1.0.0.4.3 --kind all --warm 4 --runs 3
```

| Measurement | Reference result |
|---|---|
| PoE 1 ordered title and text pairs | 78,220 pairs in 123,846,150 bytes, SHA-256 `8460bfbb4c27eec6b8eee7e8b6bc1a06e03d1d9f92ae10fb3c799331cefae9b6` on two runs |
| PoE 2 batch | 31,102 pages in 24,586,939 bytes, median 10.119 s CPU and 10.104 s wall, peak 621.4 MiB |
| PoE 2 gem files | 1,383 drafts including 370 for review, plus 58 internal records in the audit |
| All resources, median cold / reopened | Names 724 / 144 ms, first gem after names 1,078 / 15 ms |

The PoE 1 hash includes alternative titles. The PoE 2 batch excludes gems.
The separate file tests cover those distinctions. Normalize only operating
system line endings for the cross-platform file tests. Check a changed digest
against individual records and independent source evidence before accepting it.
Record omissions and warnings separately from the byte comparisons.

Repeat the benchmarks on the same host when investigating a change over 10%.
Measure cold discovery, warm previews and export separately. The three-run
browser check is a smoke test. Use the [browser performance procedure](browser-performance.md)
for larger samples. No credentials or wiki writes are needed.
