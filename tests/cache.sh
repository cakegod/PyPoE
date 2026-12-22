#!/usr/bin/env bash
set -euo pipefail
# A source and its imported module stay unchanged; only the embedded bytes move.
root=$(mktemp -d .cache/goose/cache-XXXXXXXX)
trap 'rm -rf "$root"' EXIT
mkdir "$root/data"
cat >"$root/sample.goose" <<'SUITE'
import testing from "../../../testing";
import data from "./data";
fn test_bytes(t: Test&) { t.equal(payload(), "original"); }
SUITE
cat >"$root/data/data.goose" <<'MODULE'
fn payload() -> const u8[:] { return embed_file("bytes"); }
MODULE
printf original >"$root/data/bytes"
./goose-test run "$root/sample.goose"
printf modified >"$root/data/bytes"
if ./goose-test run "$root/sample.goose" --filter bytes >"$root/log"; then exit 1; fi
grep -q 'expected original, got modified' "$root/log"
