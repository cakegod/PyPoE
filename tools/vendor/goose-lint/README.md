# goose-lint

A small, native linter for [Goose](https://aardappel.github.io/goose/)
v2026.6. Inspired by [Clippy](https://doc.rust-lang.org/clippy/lints.html)'s
lint groups and explanations, and [Ruff](https://docs.astral.sh/ruff/linter/)'s
focused diagnostics. Runs without Python or a compiler once built.

## Build and use

Linux x86-64 with glibc, Bash, Make, GCC, curl, tar and sha256sum:

```sh
make setup       # download and verify Goose v2026.6 under .cache/goose/
make test        # format check, type check, native build and tests
.cache/goose/goose-lint --list
.cache/goose/goose-lint --explain counted-loop
.cache/goose/goose-lint --deny-warnings path/to/src
```

Alternatively, `GOOSE_BIN=/absolute/path/to/goose make build` uses your
existing compiler. The single executable is `.cache/goose/goose-lint`.
Without paths it scans the current directory. Directories are searched for
`.goose` files, skipping hidden entries, `build` directories and discovered
symlinks. You can also give multiple files, `-` for stdin, or `--` before
paths that start with a dash.

```sh
echo 'for i in 0..items.len { print(i); }' | .cache/goose/goose-lint -
```

```text
<stdin>:1:1: warning[counted-loop]: zero-based range used as a count
  | for i in 0..items.len { print(i); }
  | ^^^
  = help: use the length directly as the loop bound
```

## Policy

| Group | Default | Rules |
| --- | --- | --- |
| correctness | deny | `index-len` |
| suspicious | warn | `unmet-expectation` |
| style | warn | `counted-loop` |
| restriction | allow | `unchecked-cast` |

Use `-A` / `--allow`, `-W` / `--warn`, or `-D` / `--deny` with a rule ID
or group. Options apply left to right. `all` selects the default-enabled
rules, not restrictions. `warnings` selects rules currently at warn level;
`--deny-warnings` is shorthand for `-D warnings`.

```sh
goose-lint -D style -A unmet-expectation src
goose-lint -W unchecked-cast --deny-warnings src
goose-lint --format json-lines src > findings.jsonl
```

For an intentional exception, put a trailing expectation on the **line
reported**. It consumes one matching finding, even if disabled by policy.
A stale or misspelled ID triggers `unmet-expectation`.

```goose
let low = n as! u8; // goose-lint: expect unchecked-cast -- keep only the low byte
```

`--format text` (default) and `--format short` write to stderr. JSON Lines
writes one object per finding to stdout with `path`, `line`, `column`,
`length`, `rule`, `group`, `severity`, `message` and `help`. Lines and UTF-8
byte columns start at 1. `length` is in bytes. Exit codes: **0** no denied
findings, **1** one or more denied findings, **2** input or CLI error.

## Scope

This is a token-based linter, not a type checker. It skips nested comments,
strings, character literals and raw strings. `index-len` checks simple
identifiers in selected value contexts, not every possible expression. It
does not try to resolve custom methods, overloads, aliases or element types.
No copy or append rewrites are recommended based on names alone. It never
rewrites sources. Use `goose check` and `goose format --check` alongside it.
Directory discovery uses glibc's
`readlink` because Goose v2026.6's `os.is_dir` follows symlinks.

Rules live in `lint/rules.goose`, matching in `lint/lint.goose`. `make test`
compiles the before and after examples in every explanation and compares
outputs in debug and compiled mode. For the intentionally out-of-bounds
example it verifies a debug bounds failure instead. `tests/cases/` holds
valid counterexamples which must stay lint-clean. `make check` runs only
formatting and compiler checks.

### Before committing

Run `make hooks` once per clone to enable the repository's pre-commit hook.
This sets the local `core.hooksPath` to `.githooks`; check for existing custom
hooks first. Every commit checks **all** tracked `.goose` files with
`goose check --offline` against a temporary snapshot of the Git index. Unstaged
edits are not included. `make check` checks your working tree instead.
