# PoE 2 wiki page hash baseline

This is the checkable output baseline for the 0.5.5.10 cache. Use it to tell
whether a run changed rendered output or only changed speed.

| Item | Value |
| --- | --- |
| Cache | `.cache/pypoe2/0.5.5.10` |
| Command | `poe2wiki --patch 0.5.5.10 all --wiki-dry-run` |
| Pages | **27,927** |
| Failures | **0** |
| Stream bytes | **22,484,886** |
| SHA-256 | `39dfd498744503f8f48ff0f73a30cc69c56569a4128c357768c3bce7c5e30b1c` |

## What the hash covers

The stream has one record per page candidate, in builder order:

1. a 4-byte unsigned little-endian length of the UTF-8 title;
2. the UTF-8 title;
3. a 4-byte unsigned little-endian length of the UTF-8 rendered text;
4. the UTF-8 rendered text.

The SHA-256 of all records is the page hash. Timing, peak memory, console
messages and wiki metadata are not in the stream.

Reproduce with:

```bash
PYPOE_ALL_MEMORY=1 PYPOE_ALL_DEBUG=1 \
.venv/bin/python tools/release/page_hash.py --patch 0.5.5.10
```

The command prints the normal builder summary, then:

```text
PAGE_HASH 39dfd498... BYTES 22484886 PAGES 27927
```

## How to read it

A run with 27,927 pages and this hash has the same rendered output. A different
hash means the output changed; find the cause before you keep the change. A
different time or peak memory with the same hash is a speed change only.

The older recorded hashes (`5f190743...` and `fdabc609...`) came from harnesses
that are not in the repository or from a different stream. Do not compare them
with this baseline. This baseline was measured on 2026-12-11 from the tree after
the marker fix (`c6bb4490`).
