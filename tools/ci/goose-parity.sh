#!/usr/bin/env bash
# Run from the repository root with the candidate executable as the only argument.
set -euo pipefail
candidate=${1:?provide the candidate CLI path}
mkdir -p .cache/goose
work=$(mktemp -d "$PWD/.cache/goose/parity.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
export HOME="$work" XDG_CONFIG_HOME="$work/config" XDG_CACHE_HOME="$work/cache" TMPDIR="$work" NO_COLOR=1

compare() {
    local expected=$1 reference=0 actual=0
    shift
    printf 'Checking'; printf ' %q' "$@"; echo
    cat > "$work/input"
    .venv/bin/python -m pypoe --offline "$@" <"$work/input" >"$work/ref.out" 2>"$work/ref.err" || reference=$?
    "$candidate" --offline "$@" <"$work/input" >"$work/new.out" 2>"$work/new.err" || actual=$?
    if [[ $reference != "$expected" || $actual != "$expected" ]]; then
        echo "Expected exit $expected; Python: $reference, candidate: $actual" >&2
        cat "$work/ref.err" "$work/new.err" >&2
        exit 1
    fi
    diff -u "$work/ref.out" "$work/new.out"
    diff -u "$work/ref.err" "$work/new.err"
}

exec </dev/null
profile="$work/profile/settings.conf"
compare 0 --config "$profile" config show
compare 2 --config "$profile" config get langauge
compare 2 --config "$profile" config get xyz
test ! -e "$work/profile"
for key in GGG STEAM GARENA INTERNATIONAL ALL; do
    "$candidate" --config "$profile" config set distributor "$key"
    compare 0 --config "$profile" config get distributor
done
mkdir -p "$work/Path of Exile, 100% #2"
cat > "$profile" <<'PROFILE'
# local profile
[Config]
other = keep me
[Another]
user = editor
PROFILE
cp "$profile" "$work/profile.before"
"$candidate" config set poe2_data_dir "$work/Path of Exile, 100% #2" --config "$profile"
compare 0 --config "$profile" config get poe2_data_dir
"$candidate" config unset poe2_data_dir --config "$profile"
cmp "$profile" "$work/profile.before"
printf '[Config]\nlanguage = German\n[Terminal]\nlanguage = French\nicons = unicode\nfolder2 = "%s"\nbuild2 = 1.0.0.5.2\nextra = keep\n' "$work" > "$profile"
compare 0 --config "$profile" config show
"$candidate" --config "$profile" config set language japanese
test "$("$candidate" --config "$profile" config get language)" = Japanese
"$candidate" --config "$profile" config unset language
test "$("$candidate" --config "$profile" config get language)" = English
"$candidate" --config "$profile" config set poe2_data_dir "$work/"
test "$("$candidate" --config "$profile" config get build2)" = 1.0.0.5.2
"$candidate" --config "$profile" config set poe2_data_dir "$work/profile"
test -z "$("$candidate" --config "$profile" config get build2)"
grep -q 'extra = keep' "$profile"
cp "$profile" "$work/profile.before"
for pair in 'theme bad' 'icons bad' 'language invalid' 'game 3' 'artwork_bundles x' 'distributor 123'; do
    compare 1 --config "$profile" config set "${pair% *}" "${pair#* }"
done
cmp "$profile" "$work/profile.before"

compare 0 unique --help
compare 0 unique find --help
compare 0 unique export --help
compare 0 start --help
compare 0 unique find hail
compare 1 unique find --unique-snapshot "~/missing.json"
compare 2 unique find --unique-snapshot ""
compare 2 unique export -o "" Widowhail
compare 2 unique export --output-dir "" Widowhail
compare 0 unique find vowofnoama
compare 0 unique find ''
compare 0 unique find no-such-item-999
compare 1 unique find hail --unique-snapshot "$work/missing.json"
compare 0 unique find
compare 0 unique find 'Naoma Vow'
compare 0 unique find 'The Dancing Mirage'
compare 0 --config "$work/not-needed" unique find hail
compare 2 unique find two words
source_file="$work/custom items.json"
cat > "$source_file" <<'JSON'
{"uniques":[{"name":"Straße 10","class_id":"Ring","base_item":"Gold"},{"name":"Straße 2","class_id":"Ring","base_item":"Gold"},{"name":"Épée","class_id":"Sword","base_item":"Iron"}],"aliases":{"Old Name":"Épée"}}
JSON
for term in STRASSE epee $'E\u0301pe\u0301e' oldname; do
    compare 0 unique find "$term" --unique-snapshot "$source_file"
done
compare 0 unique export --unique-snapshot="$source_file" 'Old Name' 'Épée'
for invalid in '{"uniques":{}}' '{"uniques":[],"aliases":[]}' '{"uniques":[],"aliases":{" ":"Missing"}}' \
    '{"uniques":[],"aliases":{"foo":1}}' '{"uniques":[],"source":2}' '{"uniques":[],"fetched_at":null}' \
    '{"uniques":[1]}' '{"uniques":[{"name":2}]}' '{"uniques":[{"name":"x","base_item":"x","class_id":"x","implicit_mods":[""]}]}' \
    '{' '[]' '{"uniques":[],"uniques":[]}' '{"uniques":[{}]}' \
    '{"uniques":[],"aliases":{"Old":"Missing"}}' \
    '{"uniques":[{"name":"Bow","class_id":"Bow","base_item":"Oak"},{"name":"BOW","class_id":"Bow","base_item":"Oak"}]}'; do
    echo "$invalid" > "$source_file"
    compare 1 unique find --unique-snapshot "$source_file"
done
echo '{"uniques":[]}' > "$source_file"
compare 1 unique export --all --unique-snapshot "$source_file"
compare 0 unique export widowhail
compare 0 unique export --all
compare 0 unique export --format lua Widowhail
compare 0 unique export -o - 'Vow of Noama' 'Vow of Naoma'
compare 1 unique export Widowhail Widwhail
compare 2 unique export
compare 2 unique export Widowhail --all
compare 0 start <<< 'q'
compare 0 start <<< $'\n\n-'
compare 0 start <<< $'1\nhail\n2\n-'
compare 0 start unique Widowhail <<< '-'

# Compare a fresh save and an attempted overwrite without touching user drafts.
target="$work/my drafts/Widowhail.wiki"
.venv/bin/python -m pypoe --offline unique export Widowhail > "$work/expected"
"$candidate" --offline unique export -o "$target" Widowhail
cmp "$work/expected" "$target"
compare 1 unique export Agnar -o "$target"
cmp "$work/expected" "$target"
ln -s "$source_file" "$work/link"
compare 1 unique export Widowhail -o "$work/link"
compare 1 unique export -o "$source_file" --unique-snapshot "$source_file" Test
compare 1 unique export Widowhail Agnar --format lua
compare 2 unique export Widowhail --format bad
compare 2 unique find --unique-snapshot x --unique-snapshot y
compare 2 unique export -o first --output second Widowhail
compare 2 unique export '  '
compare 2 unique export Widowhail -o file --output-dir dir
for format in wikitext lua; do
    folder="$work/modules $format"
    .venv/bin/python -m pypoe --offline unique export --output-dir "$folder/" --format "$format" Agnar Widowhail
    mv "$folder" "$folder.expected"
    "$candidate" --offline unique export --output-dir "$folder/" --format "$format" Agnar Widowhail
    diff -ru "$folder.expected" "$folder"
    compare 1 unique export --output-dir "$folder/" --format "$format" Agnar Widowhail
done
compare 0 start </dev/null
compare 0 start <<< $'bad\n1\nwidwhail\nWidowhail\n-'
compare 0 start unique 'Vow of Noama' <<< '-'
compare 0 start unique Widowhail <<< $'back\nAgnar\n-'
compare 0 start unique the <<< $'\nback\n1\n-'
compare 0 start unique Widowhail <<< "$target"$'\n-'
compare 0 start unique Widowhail <<< $'https://example.invalid/draft\n-'

# Launch outside the checkout; defaults must not replace an editor's file.
candidate=$(realpath "$candidate")
export PYTHONPATH="$PWD"
reference="$PWD/.venv/bin/python"
cd "$work"
printf 'edited' > Widowhail.wiki
printf '\n\n\n' | "$reference" -m pypoe --offline start >ref.out 2>ref.err
mv 'Widowhail (2).wiki' ref.wiki
printf '\n\n\n' | "$candidate" --offline start >new.out 2>new.err
diff -u ref.out new.out
diff -u ref.err new.err
cmp ref.wiki 'Widowhail (2).wiki'
[[ $(cat Widowhail.wiki) == edited ]]
