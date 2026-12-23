#!/usr/bin/env bash
# Every fixture file and every complete program used by tests/rules.goose must
# be accepted by the real compiler. Incomplete statement fragments in
# rules.goose test syntax-level rules and are not standalone programs.
set -euo pipefail
goose=tools/goose
tmp=$(mktemp -d .cache/goose/rulescompile.XXXXXXXX)
trap 'rm -rf "$tmp"' EXIT

# Fixture inputs and test harness sources.
for file in tests/cases/*.goose tests/ui/*.goose tests/facts.goose tests/rules.goose tests/span_probe.goose tests/type_matrix_probe.goose; do
    "$goose" check "$file" --offline
done

# Extract every complete program passed to expect_program() in tests/rules.goose.
# There is no first-token filter: the marker declares a complete program, and
# every one is compiled whatever its first token is.
awk -v dir="$tmp" '
    /^[[:space:]]*expect_program\("/ {
        if (index($0, "\\") != 0) {
            print "rules_compile: escaped program on line " NR > "/dev/stderr"
            exit 2
        }
        rest = substr($0, index($0, "expect_program(\"") + 16)
        q = index(rest, "\", \"")
        if (q == 0) {
            print "rules_compile: malformed expect_program on line " NR > "/dev/stderr"
            exit 2
        }
        n++
        file = sprintf("%s/rules_%03d.goose", dir, n)
        print substr(rest, 1, q - 1) > file
        close(file)
        print file > (dir "/manifest")
    }
    END {
        print n > (dir "/count")
        close(dir "/manifest")
        close(dir "/count")
    }
' tests/rules.goose
count=$(cat "$tmp/count")
while IFS= read -r file; do
    "$goose" check "$file" --offline
done <"$tmp/manifest"
# Guard against a complete program slipping into expect() instead of expect_program().
awk '
    /^[[:space:]]*expect\("(fn |recursive fn |root struct |struct |const |enum |type |var |let .*fn )/ {
        print "rules_compile: unmarked complete program on line " NR > "/dev/stderr"
        exit 2
    }
' tests/rules.goose
echo "rules_compile: checked fixture sources and $count rule programs"
