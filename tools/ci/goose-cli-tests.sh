#!/usr/bin/env bash
set -euo pipefail
if [[ ! -x .cache/goose/arguments || goose/tests/support/arguments_cli.goose -nt .cache/goose/arguments ]]; then
    echo "Build the arguments test first (make test)." >&2
    exit 1
fi
root=$(mktemp -d .cache/goose/cli.XXXXXXXX)
trap 'rm -rf "$root"' EXIT
export PYPOE_TEST_ROOT="$PWD/$root"
export PYPOE_TEST_REPO="$PWD"
export PYPOE_TEST_PARQUET="$PWD/.cache/goose/pypoe-parquet.so"
if [[ -n ${PYPOE_DATA_DIR:-} ]]; then export PYPOE_TEST_CLIENT="$(realpath -- "$PYPOE_DATA_DIR")"; else unset PYPOE_TEST_CLIENT; fi
export HOME="$PWD/$root" USERPROFILE="$PWD/$root" APPDATA="$PWD/$root"
unset PYPOE_DATA_DIR PYPOE2_DATA_DIR PYPOE_BOT_USER PYPOE_BOT_PASSWORD
"$@" > "$root/vectors"
i=0
while IFS= read -r vector; do
    # An extra separator preserves the final argument when it is empty.
    IFS='|' read -ra args <<< "$vector|"
    linked=
    status=0
    cwd=$PYPOE_TEST_ROOT
    input=/dev/null
    if [[ ${args[0]} == @parse ]]; then
        cmd=("$PWD/.cache/goose/arguments" --parse-only "${args[@]:1}")
    elif [[ ${args[0]} == @work ]]; then
        cwd="$PYPOE_TEST_ROOT/$i.dir"
        input="$PYPOE_TEST_ROOT/$i.in"
        # Goose v2026.6 has no symlink, hardlink or same-file API.
        if [[ -f $cwd/.link ]]; then
            IFS=: read -r kind source < "$cwd/.link"
            linked="$cwd/$source"
            case $kind in
                soft) ln -s "$linked" "$cwd/alias" ;;
                hard) ln "$linked" "$cwd/alias" ;;
                *) exit 2 ;;
            esac
        fi
        cmd=("$PWD/.cache/goose/pypoe" "${args[@]:1}")
    elif [[ ${args[0]} == @poe1 ]]; then
        cmd=("$PWD/.cache/goose/pypoe" --offline item export --game 1 --data-dir "$PYPOE_TEST_CLIENT" "${args[1]}")
    else
        cmd=("$PWD/.cache/goose/pypoe" "${args[@]}")
    fi
    (
        cd "$cwd" || exit 1
        export HOME="$cwd" USERPROFILE="$cwd" APPDATA="$cwd"
        if [[ -d $cwd/home ]]; then export HOME="$cwd/home" USERPROFILE="$cwd/home" APPDATA="$cwd/home"; fi
        if [[ -f $cwd/.encoding ]]; then export PYTHONIOENCODING="ascii:$(<"$cwd/.encoding")"; fi
        if [[ -f $cwd/.narrow ]]; then export COLUMNS=50; fi
        if [[ -f $cwd/.ambient-client ]]; then export PYPOE2_DATA_DIR="$cwd"; fi
        if [[ -f $cwd/.missing-client ]]; then export PYPOE2_DATA_DIR="$cwd/configured-missing"; fi
        "${cmd[@]}"
    ) <"$input" > "$root/$i.out" 2> "$root/$i.err" || status=$?
    # Profile workflows inspect intermediate state across separate processes.
    if [[ -f $cwd/.observe ]]; then
        profile=$(<"$cwd/.observe")
        [[ $profile == "$PYPOE_TEST_ROOT/"* && $profile != *..* ]] || exit 2
        if [[ -f $profile ]]; then cp -- "$profile" "$cwd/.snapshot"; fi
        if [[ -d ${profile%/*} ]]; then touch "$cwd/.parent"; fi
    fi
    if [[ -f $cwd/.narrow && $status == 0 ]]; then
        .cache/goose/arguments --examples < "$root/$i.out"
    fi
    if [[ -n $linked && ! $cwd/alias -ef $linked ]]; then
        echo "Source alias replaced in case $i: $vector" >&2
        exit 1
    fi
    printf %s "$status" > "$root/$i.status"
    ((i+=1))
done < "$root/vectors"
"$@" "$root"
