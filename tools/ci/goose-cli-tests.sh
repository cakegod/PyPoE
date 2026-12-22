#!/usr/bin/env bash
set -euo pipefail
if [[ ! -x .cache/goose/arguments || goose/tests/arguments.goose -nt .cache/goose/arguments ]]; then
    echo "Build the arguments test first (make test)." >&2
    exit 1
fi
root=$(mktemp -d .cache/goose/cli.XXXXXXXX)
trap 'rm -rf "$root"' EXIT
export HOME="$PWD/$root" USERPROFILE="$PWD/$root" APPDATA="$PWD/$root"
unset PYPOE_DATA_DIR PYPOE2_DATA_DIR PYPOE_BOT_USER PYPOE_BOT_PASSWORD
"$@" > "$root/vectors"
i=0
while IFS= read -r vector; do
    # An extra separator preserves the final argument when it is empty.
    IFS='|' read -ra args <<< "$vector|"
    status=0
    if [[ ${args[0]} == @parse ]]; then
        cmd=("$PWD/.cache/goose/arguments" --parse-only "${args[@]:1}")
    else
        cmd=("$PWD/.cache/goose/pypoe" "${args[@]}")
    fi
    (cd "$root" && "${cmd[@]}") </dev/null > "$root/$i.out" 2> "$root/$i.err" || status=$?
    printf %s "$status" > "$root/$i.status"
    ((i+=1))
done < "$root/vectors"
"$@" "$root"
