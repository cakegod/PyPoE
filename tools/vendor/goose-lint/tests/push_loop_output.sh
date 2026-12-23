#!/usr/bin/env bash
# Compile and run push-loop and append forms for every covered destination
# kind and every source shape the rule fires on in the repository, in debug
# and native mode, and compare stdout bytes exactly.
set -euo pipefail
goose=tools/goose
tmp=$(mktemp -d .cache/goose/pushloop.XXXXXXXX)
trap 'rm -rf "$tmp"' EXIT
run_pair() {
    local label=$1
    local lint_bin=.cache/goose/goose-lint
    for side in before after; do
        local file="$tmp/$label.$side.goose"
        "$goose" check "$file" --offline
        "$goose" build "$file" --offline -o "$tmp/program" >/dev/null
        "$tmp/program" >"$tmp/$label.$side.native"
        "$goose" run "$file" --offline --debug >"$tmp/$label.$side.debug"
        cmp "$tmp/$label.$side.native" "$tmp/$label.$side.debug"
        local status=0
        if [ "$side" = before ]; then
            "$lint_bin" -A all -W push-loop-append --deny-warnings --format short "$file" >/dev/null 2>"$tmp/$label.$side.lint" || status=$?
            [[ $status == 1 ]]
            grep -Fq 'error[push-loop-append]' "$tmp/$label.$side.lint"
        else
            "$lint_bin" -A all -W push-loop-append --deny-warnings --format short "$file" >/dev/null 2>"$tmp/$label.$side.lint"
            [[ ! -s "$tmp/$label.$side.lint" ]]
        fi
    done
    [[ -s "$tmp/$label.before.native" ]]
    cmp "$tmp/$label.before.native" "$tmp/$label.after.native"
}

# Grow-only local destination: fixed local source and array literal source.
cat >"$tmp/grow.before.goose" <<'EOF'
fn main() {
    var out: i64[>..] = [];
    let xs = [1, 2, 3];
    for x in xs {
        out.push(x);
    }
    print(out);
}
EOF
cat >"$tmp/grow.after.goose" <<'EOF'
fn main() {
    var out: i64[>..] = [];
    let xs = [1, 2, 3];
    out.append(xs);
    print(out);
}
EOF
run_pair grow

# Grow-shrink local destination.
cat >"$tmp/growshrink.before.goose" <<'EOF'
fn main() {
    var out: i64[>..<] = [];
    let xs = [1, 2, 3];
    for x in xs {
        out.push(x);
    }
    print(out);
}
EOF
cat >"$tmp/growshrink.after.goose" <<'EOF'
fn main() {
    var out: i64[>..<] = [];
    let xs = [1, 2, 3];
    out.append(xs);
    print(out);
}
EOF
run_pair growshrink

# Read-only (`let`) local grow-only destination.
cat >"$tmp/letlocal.before.goose" <<'EOF'
fn main() {
    let out: i64[>..] = [];
    let xs = [1, 2, 3];
    for x in xs {
        out.push(x);
    }
    print(out);
}
EOF
cat >"$tmp/letlocal.after.goose" <<'EOF'
fn main() {
    let out: i64[>..] = [];
    let xs = [1, 2, 3];
    out.append(xs);
    print(out);
}
EOF
run_pair letlocal

# Grow-only root-struct field destination, same-root field source.
cat >"$tmp/rootfield.before.goose" <<'EOF'
root struct Plan { seed: i64[2] = [1, 2], paths: i64[>..] = [] }
fn main() {
    var plan = Plan {};
    for x in plan.seed {
        plan.paths.push(x);
    }
    print(plan.paths);
}
EOF
cat >"$tmp/rootfield.after.goose" <<'EOF'
root struct Plan { seed: i64[2] = [1, 2], paths: i64[>..] = [] }
fn main() {
    var plan = Plan {};
    plan.paths.append(plan.seed);
    print(plan.paths);
}
EOF
run_pair rootfield

# Root-struct field of const slices, direct array-literal source (cache_verify shape).
cat >"$tmp/rootstr.before.goose" <<'EOF'
root struct Plan { paths: const u8[:][>..] = [] }
fn main() {
    var plan = Plan {};
    for p in ["a", "b"] {
        plan.paths.push(p);
    }
    print(plan.paths.len, plan.paths[0]);
}
EOF
cat >"$tmp/rootstr.after.goose" <<'EOF'
root struct Plan { paths: const u8[:][>..] = [] }
fn main() {
    var plan = Plan {};
    plan.paths.append(["a", "b"]);
    print(plan.paths.len, plan.paths[0]);
}
EOF
run_pair rootstr

# Plain-reference parameter destination; fixed local source.
cat >"$tmp/paramref.before.goose" <<'EOF'
fn fill(out: i64[>..]&) {
    let xs = [1, 2, 3];
    for x in xs {
        out.push(x);
    }
}
fn main() {
    var out: i64[>..] = [10];
    fill(out);
    print(out);
}
EOF
cat >"$tmp/paramref.after.goose" <<'EOF'
fn fill(out: i64[>..]&) {
    let xs = [1, 2, 3];
    out.append(xs);
}
fn main() {
    var out: i64[>..] = [10];
    fill(out);
    print(out);
}
EOF
run_pair paramref

# Local slice parameter source (gems/arguments shape).
cat >"$tmp/sliceparam.before.goose" <<'EOF'
fn show(xs: i64[:]) {
    var out: i64[>..] = [];
    for x in xs {
        out.push(x);
    }
    print(out);
}
fn main() {
    let base = [1, 2, 3];
    show(base[..]);
}
EOF
cat >"$tmp/sliceparam.after.goose" <<'EOF'
fn show(xs: i64[:]) {
    var out: i64[>..] = [];
    out.append(xs);
    print(out);
}
fn main() {
    let base = [1, 2, 3];
    show(base[..]);
}
EOF
run_pair sliceparam

# Local grow-array reference source (stat_lines shape).
cat >"$tmp/growrefsrc.before.goose" <<'EOF'
fn show(xs: i64[>..]&) {
    var out: i64[>..] = [];
    for x in xs {
        out.push(x);
    }
    print(out);
}
fn main() {
    var xs: i64[>..] = [1, 2, 3];
    show(xs);
}
EOF
cat >"$tmp/growrefsrc.after.goose" <<'EOF'
fn show(xs: i64[>..]&) {
    var out: i64[>..] = [];
    out.append(xs);
    print(out);
}
fn main() {
    var xs: i64[>..] = [1, 2, 3];
    show(xs);
}
EOF
run_pair growrefsrc

# Local fixed array of const slices source (unique shape).
cat >"$tmp/prefix.before.goose" <<'EOF'
fn main() {
    var argv: (const u8[:])[>..] = [];
    let prefix = ["--offline", "unique"];
    for arg in prefix {
        argv.push(arg);
    }
    print(argv.len, argv[0]);
}
EOF
cat >"$tmp/prefix.after.goose" <<'EOF'
fn main() {
    var argv: (const u8[:])[>..] = [];
    let prefix = ["--offline", "unique"];
    argv.append(prefix);
    print(argv.len, argv[0]);
}
EOF
run_pair prefix

# Fixed-class slice elements over a slice-of-slices parameter.
cat >"$tmp/slices.before.goose" <<'EOF'
fn show(xs: i64[:][:]) {
    var out: i64[:][>..] = [];
    for x in xs {
        out.push(x);
    }
    print(out.len, out[0][0], out[1][2]);
}
fn main() {
    let base = [1, 2, 3];
    let ss = [base[..], base[..]];
    show(ss[..]);
}
EOF
cat >"$tmp/slices.after.goose" <<'EOF'
fn show(xs: i64[:][:]) {
    var out: i64[:][>..] = [];
    out.append(xs);
    print(out.len, out[0][0], out[1][2]);
}
fn main() {
    let base = [1, 2, 3];
    let ss = [base[..], base[..]];
    show(ss[..]);
}
EOF
run_pair slices

# Local slice view source and direct array-literal source.
cat >"$tmp/localview.before.goose" <<'EOF'
fn main() {
    var out: i64[>..] = [];
    let base = [1, 2, 3];
    let xs: i64[:] = base[..];
    for x in xs {
        out.push(x);
    }
    print(out);
}
EOF
cat >"$tmp/localview.after.goose" <<'EOF'
fn main() {
    var out: i64[>..] = [];
    let base = [1, 2, 3];
    let xs: i64[:] = base[..];
    out.append(xs);
    print(out);
}
EOF
run_pair localview

cat >"$tmp/literal.before.goose" <<'EOF'
fn main() {
    var out: i64[>..] = [];
    for x in [1, 2, 3] {
        out.push(x);
    }
    print(out);
}
EOF
cat >"$tmp/literal.after.goose" <<'EOF'
fn main() {
    var out: i64[>..] = [];
    out.append([1, 2, 3]);
    print(out);
}
EOF
run_pair literal

# Local grow-only array of const slices from an array literal (tables shape).
cat >"$tmp/constliteral.before.goose" <<'EOF'
fn main() {
    var argv: (const u8[:])[>..] = [];
    for arg in ["--offline", "table", "export"] {
        argv.push(arg);
    }
    print(argv.len, argv[0], argv[2]);
}
EOF
cat >"$tmp/constliteral.after.goose" <<'EOF'
fn main() {
    var argv: (const u8[:])[>..] = [];
    argv.append(["--offline", "table", "export"]);
    print(argv.len, argv[0], argv[2]);
}
EOF
run_pair constliteral

# Local grow-only array of const slices from a const slice parameter
# (gems/arguments shape).
cat >"$tmp/constsliceparam.before.goose" <<'EOF'
fn show(xs: const u8[:][:]) {
    var out: const u8[:][>..] = [];
    for x in xs {
        out.push(x);
    }
    print(out.len, out[0], out[1]);
}
fn main() {
    let base = ["a", "b"];
    show(base[..]);
}
EOF
cat >"$tmp/constsliceparam.after.goose" <<'EOF'
fn show(xs: const u8[:][:]) {
    var out: const u8[:][>..] = [];
    out.append(xs);
    print(out.len, out[0], out[1]);
}
fn main() {
    let base = ["a", "b"];
    show(base[..]);
}
EOF
run_pair constsliceparam

# Local grow-only i64 array from a grow-only local array (masteries shape).
cat >"$tmp/growlocal.before.goose" <<'EOF'
fn main() {
    var out: i64[>..] = [9];
    var xs: i64[>..] = [];
    xs.push(1);
    xs.push(2);
    for x in xs {
        out.push(x);
    }
    print(out);
}
EOF
cat >"$tmp/growlocal.after.goose" <<'EOF'
fn main() {
    var out: i64[>..] = [9];
    var xs: i64[>..] = [];
    xs.push(1);
    xs.push(2);
    out.append(xs);
    print(out);
}
EOF
run_pair growlocal

# Local grow-only array of const slices from another grow-only local array
# (modifiers shape).
cat >"$tmp/constgrowlocal.before.goose" <<'EOF'
fn main() {
    var conflicts: const u8[:][>..] = [];
    conflicts.push("a");
    conflicts.push("b");
    var sorted: const u8[:][>..] = [];
    for c in conflicts {
        sorted.push(c);
    }
    print(sorted.len, sorted[0], sorted[1]);
}
EOF
cat >"$tmp/constgrowlocal.after.goose" <<'EOF'
fn main() {
    var conflicts: const u8[:][>..] = [];
    conflicts.push("a");
    conflicts.push("b");
    var sorted: const u8[:][>..] = [];
    sorted.append(conflicts);
    print(sorted.len, sorted[0], sorted[1]);
}
EOF
run_pair constgrowlocal
