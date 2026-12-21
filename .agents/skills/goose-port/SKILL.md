---
name: goose-port
description: Port one PyPoE behavior to aardappel Goose or edit Goose code, bindings, or build tooling.
---

1. Read `docs/plans/goose.md`. Select one unchecked behavior. Trace its CLI caller,
   Python implementation, resources and failure tests. Write down the observable
   contract before choosing types. Don't translate the Python class hierarchy.
2. Use `tools/goose version`. For syntax and APIs consult the matching release in
   `.cache/goose/goose-v2026.6-linux-x64/`: `docs/tutorial.md`, `docs/reference.md`,
   `docs/goose_spec.md`, `docs/stdlib.md`, `stdlib/*.goose` and `samples/`.
   Check `docs/packages.md` before proposing native code. Don't guess APIs from Go.
3. Keep ownership explicit. `u8[:]` is a slice, not a Unicode string; keep backing
   storage alive. `u8[>..]` is a growable buffer. See `goose/tests/snapshot.goose`
   for the separate source, node and decoded buffers required by `json::parse`.
   That smoke test is not a schema validator. Preserve strict input checks and
   diagnostics. Check lengths, offsets and arithmetic before accessing binary data.
4. Add a standalone test program under `goose/tests/` for the behavior and a
   failure case. Use explicit failure paths that also run in native builds.
   Format with `tools/goose format goose`, then `bash tools/ci/goose.sh`.
5. Follow the goose-parity skill. Record evidence or blockers in the plan.
   Commit the tested slice without switching the Python entry point.
