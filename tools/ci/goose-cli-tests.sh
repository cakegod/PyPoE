#!/usr/bin/env bash
set -euo pipefail
if [[ ! -x .cache/goose/arguments || goose/tests/arguments.goose -nt .cache/goose/arguments ]]; then
    echo "Build the arguments test first (make test)." >&2
    exit 1
fi
root=$(mktemp -d .cache/goose/cli.XXXXXXXX)
trap 'rm -rf "$root"' EXIT
export PYPOE_TEST_ROOT="$PWD/$root"
if [[ -n ${PYPOE_DATA_DIR:-} ]]; then export PYPOE_TEST_CLIENT="$(realpath -- "$PYPOE_DATA_DIR")"; else unset PYPOE_TEST_CLIENT; fi
export HOME="$PWD/$root" USERPROFILE="$PWD/$root" APPDATA="$PWD/$root"
unset PYPOE_DATA_DIR PYPOE2_DATA_DIR PYPOE_BOT_USER PYPOE_BOT_PASSWORD
"$@" > "$root/vectors"
i=0
while IFS= read -r vector; do
    # An extra separator preserves the final argument when it is empty.
    IFS='|' read -ra args <<< "$vector|"
    status=0
    cwd=$PYPOE_TEST_ROOT
    input=/dev/null
    if [[ ${args[0]} == @parse ]]; then
        cmd=("$PWD/.cache/goose/arguments" --parse-only "${args[@]:1}")
    elif [[ ${args[0]} == @work ]]; then
        cwd="$PYPOE_TEST_ROOT/$i.dir"
        input="$PYPOE_TEST_ROOT/$i.in"
        cmd=("$PWD/.cache/goose/pypoe" "${args[@]:1}")
    elif [[ ${args[0]} == @poe1 ]]; then
        cmd=("$PWD/.cache/goose/pypoe" --offline item export --game 1 --data-dir "$PYPOE_TEST_CLIENT" "${args[1]}")
    else
        cmd=("$PWD/.cache/goose/pypoe" "${args[@]}")
    fi
    (cd "$cwd" && HOME="$cwd" USERPROFILE="$cwd" APPDATA="$cwd" "${cmd[@]}") <"$input" > "$root/$i.out" 2> "$root/$i.err" || status=$?
    printf %s "$status" > "$root/$i.status"
    ((i+=1))
done < "$root/vectors"
"$@" "$root"
