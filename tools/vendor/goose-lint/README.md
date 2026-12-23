# goose-lint

A production-grade native linter for
[Goose](https://aardappel.github.io/goose/) v2026.6. It parses source into a
span-accurate syntax tree with scopes and name bindings, shares that analysis
between rules, and reports Clippy-style explanations. The built binary runs
without Python, a sibling checkout or a compiler. It is inspired by
[Clippy](https://doc.rust-lang.org/clippy/lints.html)'s lint groups and
explanations, and [Ruff](https://docs.astral.sh/ruff/linter/)'s focused
diagnostics.

## Build and use

Linux x86-64 with glibc, Bash, Make, GCC, curl, tar and sha256sum:

```sh
make setup       # download and verify Goose v2026.6 under .cache/goose/
make test        # format check, compiler checks, native build and all tests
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
`--explain` also prints the facts a rule requests.

## Architecture

The front end and the rule engine are separate layers:

- `lint/lexer.goose` tokenizes the whole file once. Tokens and comments keep
  exact raw byte spans. It handles UTF-8 BOM, CRLF, nested block comments,
  strings, character literals, raw triple-quoted strings, hexadecimal and
  fractional literals, and longest-match operators. Line starts are recorded
  as raw byte offsets so line and byte column conversion is exact.
- `lint/syntax.goose` defines the flat, indexed syntax tree, scopes, bindings,
  alias declarations and the shared `Program` root. Every node has a byte
  span, parent/child links, its lexical scope and rule-neutral child fields.
  Location helpers return 1-based lines and byte columns; end columns point
  one past the last byte like `goose check --diagnostics json`.
- `lint/parser.goose` parses declarations, types, statements, patterns,
  expressions, calls, trailing function blocks, match arms, generics and
  nested functions into that tree. Type positions are parsed by a separate
  path and never create value nodes. Unknown fragments recover to an error
  node instead of rescanning or hanging.
- `lint/facts.goose` resolves declarations by lexical scope and visibility:
  `let`/`var`/`const`, parameters, loop and pattern bindings, nested scopes,
  lambdas, fields, functions, types and aliases. Alias chains are resolved by
  declaration, never by spelling. It exposes `inspect` for parser facts and
  `node_span` for compiler-span checks.
- `lint/matcher.goose` matches all rules in one pass over the shared tree and
  sorts findings deterministically by source offset and rule order. Each rule
  declares its id, group, default level, message, help, why, before/after
  example and required facts in `lint/rules.goose`.
- `lint/diagnostic.goose` constructs immutable diagnostics from matches;
  `diagnostics.goose` only renders text, short or JSON Lines output.
  `lint/lint.goose` runs the shared analysis once per file and applies
  trailing `// goose-lint: expect` comments.

Rules declare their facts explicitly:

| Rule | Facts |
| --- | --- |
| `counted-loop` | syntax |
| `index-len` | syntax, scopes, bindings |
| `unchecked-cast` | syntax |
| `unmet-expectation` | comments, lines |

## Compiler facts

The linter never guesses types, element types, aliases or overloads from
identifier names. The four current rules need only syntax, scopes and
bindings, so the built binary stays standalone and does not spawn the
compiler. Where the language needs semantic facts, tests and future rules use
the pinned compiler:

- Every UI fixture is checked with
  `tools/goose check --offline --diagnostics json`; the harness requires `[]`
  and rejects fixtures with compiler diagnostics.
- `node_span` tests compare the parser's line, byte column and one-past-last
  end positions with the exact fields the compiler reports in
  `--diagnostics json`.
- `--bce-lines` verifies that every `index_len` finding line keeps exactly one
  bounds check, while safe near-miss lines elide theirs.
- The generated C verifies a `GS_IDX` check at the exact source line of every
  `index-len` finding.
- Type-sensitive rules added later must obtain compiler facts from these
  interfaces (`check --diagnostics json`, `lsp`, `--bce-lines`, generated C)
  instead of inferring aliases or overloads from names. None of the current
  four rules needs the LSP.

## Scope

This is a syntactic and scope-aware linter, not a type checker. It skips
nested comments, strings, character literals and raw strings. `counted-loop`
matches `for name in 0..name.len` with a block body. `index-len` matches
explicit `name[name.len]` index expressions in value positions, including
initializers, calls, arithmetic, returns, match arms, lambdas and nested
scopes; type positions such as `T[T.len]` stay clean. `xs[xs.len - 1]`,
slices `xs[..xs.len]`, a different index owner, custom `.len()` methods,
generic slices and empty/signed/unsigned cases are covered by UI tests.
`unchecked-cast` only matches an explicit `as!` expression; checked `as`
casts stay clean. `unmet-expectation` only considers real line comments.
No copy or append rewrites are recommended based on names alone. It never
rewrites sources. Use `goose check` and `goose format --check` alongside it.
Directory discovery uses glibc's `readlink` because Goose v2026.6's `os.is_dir`
follows symlinks.

## Testing

- `tests/rules.goose` checks rule matches, exact locations (including BOM,
  CRLF and UTF-8 byte columns), scopes, bindings, aliases and compiler-aligned
  node spans in debug and native mode.
- `tests/cli.sh` checks policy, output formats, exit codes, traversal,
  expectations and stable JSON Lines keys. Its self-clean pass checks the
  linter sources and clean cases, not the intentionally bad UI fixtures.
- `tests/compiler.sh` compiles and runs every `tests/cases/*.goose` in debug
  and native mode, then compiles and runs every rule's before/after
  explanation examples in both modes (expecting the debug bounds trap for
  `index-len`'s before example).
- `tests/ui/*.goose` are exact-output Clippy-style UI tests. Each has an exact
  `.stderr` (text format) and `.jsonl` expectation, and an optional `.args`
  file. Clean cases have empty expectation files. `tests/ui.sh` compares both
  outputs and exit status exactly, validates every fixture with the compiler,
  and verifies the BCE and generated-C facts above.
- `tests/cases/` holds valid near-miss counterexamples, including custom
  `.len()` methods, generic slices, nested scopes, checked casts and empty
  arrays, which must stay lint-clean and produce identical debug/native output.

### Performance

Measured on the whole `goose/` tree (130 files, 20,160 lines) with
`--deny-warnings`, eight runs each, on the cloud checkout:

| Version | Wall time per full-tree run | Median |
| --- | --- | --- |
| Before: token scanner | 6-12 ms | 9.5 ms |
| After: shared syntax front end | 33-47 ms | 36 ms |

The new front end pays about 0.28 ms per file for lexing, parsing, scopes,
bindings and matching. Each file is analyzed once; rules share the syntax
tree and fact set instead of rescanning tokens per rule.

### Before committing

Run `make hooks` once per clone to enable the repository's pre-commit hook.
This sets the local `core.hooksPath` to `.githooks`; check for existing custom
hooks first. Every commit checks **all** tracked `.goose` files with
`goose check --offline` against a temporary snapshot of the Git index. Unstaged
edits are not included. `make check` checks your working tree instead.
