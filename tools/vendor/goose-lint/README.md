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
| correctness | deny | `index-len`, `negative-index`, `reversed-slice`, `negative-slice` |
| suspicious | warn | `self-assignment`, `unmet-expectation` |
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
- `lint/tokens.goose` and `lint/types.goose` hold token accessors and the
  type-only parser. Type positions are parsed by a separate path and never
  create value nodes; cast targets recognize nested generic types without
  turning array lengths such as `T[T.len]` into value expressions.
- `lint/parse_util.goose` contains declaration predicates, pattern binding,
  generic lookahead and operator precedence. `lint/literals.goose` decodes
  decimal and hexadecimal integer literals with underscores for the
  constant-bound rules. Negative literal checks accept any nonzero spelling,
  including `i64.min`; `reversed-slice` skips bounds that do not fit
  non-negative `i64`.
  `lint/parser.goose` parses
  qualified declarations, bounded generics with nested `>>` closes, struct
  `let`/`const` fields and `pad` entries, statements, patterns, expressions,
  calls, trailing function blocks with explicit or implicit `it` bindings,
  match arms, generics and nested functions into the tree. Unknown fragments
  recover to an error node instead of rescanning or hanging.
- `lint/facts.goose` resolves declarations by lexical scope and visibility:
  `let`/`var`/`const`, parameters, loop, pattern, lambda and implicit `it`
  bindings, nested scopes, fields, functions, types and aliases. Alias chains
  are resolved by declaration, never by spelling. Test inspection and span
  helpers live under `tests/support/`, outside the production lint package.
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
| `negative-index` | syntax |
| `reversed-slice` | syntax |
| `negative-slice` | syntax |
| `unchecked-cast` | syntax |
| `self-assignment` | syntax, scopes, bindings |
| `unmet-expectation` | comments, lines |

## Compiler facts

The linter never guesses types, element types, aliases or overloads from
identifier names. The eight current rules need only syntax, scopes, bindings
and line comments, so the built binary stays standalone and does not spawn
the compiler. Where the language needs semantic facts, tests and future rules use
the pinned compiler:

- Every UI fixture is checked with
  `tools/goose check --offline --diagnostics json`; the harness requires `[]`
  and rejects fixtures with compiler diagnostics.
- `tests/ui.sh` compiles `tests/span_probe.goose` and compares `node_span`
  live with the compiler's `severity`, `file`, `line`, `col`, `endLine` and
  `endCol` fields for an out-of-range integer and a mismatched string.
- `tests/ui.sh` also sends `initialize`, `didOpen` and
  `textDocument/definition` to `tools/goose lsp --stdio` and checks that the
  definition range for `value` matches the linter's binding span, with an
  empty diagnostics list.
- `--bce-lines` verifies that every `index_len` finding line keeps exactly one
  bounds check, while safe near-miss lines elide theirs.
- The generated C verifies a `GS_IDX` check at the exact source line of every
  `index-len` finding.
- Type-sensitive rules added later must obtain compiler facts from these
  interfaces (`check --diagnostics json`, `lsp`, `--bce-lines`, generated C)
  instead of inferring aliases or overloads from names. The built linter and
  none of the current eight rules need to spawn the compiler or LSP at run
  time.

## Scope

This is a syntactic and scope-aware linter, not a type checker. It skips
nested comments, strings, character literals and raw strings. `counted-loop`
matches `for name in 0..name.len` with a block body. `index-len` matches
explicit `name[name.len]` index expressions in value positions, including
initializers, calls, arithmetic, returns, match arms, lambdas, generic
function bodies and nested scopes; type positions such as `T[T.len]`, generic
cast targets, aliases and slices stay clean. `xs[xs.len - 1]`, slices
`xs[..xs.len]`, a different index owner, custom `.len()` methods, generic
slices, empty arrays, different element types and signed/unsigned cases are
covered by UI tests. Bounded generic functions with nested `Foo<Bar>` bounds,
qualified declarations, struct qualifiers/padding and trailing-block `it`
bindings are covered in the internal and clean-case suites.
`negative-index` matches a direct unary minus on a nonzero integer literal
(decimal or hexadecimal, optional underscores) in an index, including
`i64.min`. `xs[-0]`, `xs[-1 + 1]`, dynamic `xs[-offset]`, parenthesized
literals, character literals, named constants, comments, strings and raw
strings are not reported. `reversed-slice` matches a slice only when both bounds are plain
nonnegative integer literals and the start is greater than the end. Equal
bounds, open bounds, dynamic or computed bounds and negative bounds (handled
by `negative-slice`) stay clean. `negative-slice` matches a direct unary
minus on a nonzero integer literal in either bound, including `i64.min`,
and reports the slice once, preferring the lower bound. `^k` bounds, `-0`,
dynamic bounds, parenthesized literals, character literals, named constants,
comments and strings stay clean. `self-assignment` matches plain `x = x`
with the `=` operator only, when both names resolve to the same local `var`
or parameter binding (unresolved standalone fragments also match). Fields,
indexes, calls, compound assignments, different names, globals, comments
and strings stay clean. `unchecked-cast` only matches an explicit `as!`
expression; checked `as` casts stay clean. `unmet-expectation` only considers
real line comments.
No copy or append rewrites are recommended based on names alone. It never
rewrites sources. Use `goose check` and `goose format --check` alongside it.

The measured `for x in xs { out.push(x) }` to `out.append(xs)` rewrite was dropped, not disabled: Goose v2026.6 accepts push loops that `append` rejects (implicit element widening, `for &x` over linear-element arrays) and checks a limited array's total capacity before copying, so aborting at a push can report a different source location; this syntactic, scope-only linter cannot decide the element-type, array-kind, linear/self-relative-element or storage-root non-aliasing preconditions.

Directory discovery uses glibc's `readlink` because Goose v2026.6's `os.is_dir`
follows symlinks.

## Testing

- `tests/rules.goose` uses `tests/support/` to check rule matches, exact
  locations (including BOM, CRLF and UTF-8 byte columns), scopes, bindings,
  aliases, qualified declarations, struct qualifiers, implicit `it`, bounded
  generic functions, constant bounds (hex, underscores, unary precedence,
  comments, strings and near misses), self-assignment bindings and
  compiler-aligned spans in debug and native mode.
- `tests/cli.sh` checks policy, output formats, exit codes, traversal,
  expectations and stable JSON Lines keys. Its self-clean pass checks the
  linter sources and clean cases, not the intentionally bad UI fixtures.
- `tests/span_probe.goose` exposes `node_span` and `binding_span` for the
  live compiler `check` and LSP comparisons in `tests/ui.sh`; it is a test
  helper, not part of the linter build.
- `tests/compiler.sh` compiles and runs every `tests/cases/*.goose` in debug
  and native mode, then compiles and runs every rule's before/after
  explanation examples in both modes (expecting bounds traps in both modes
  for `index-len`, `negative-index`, `reversed-slice` and `negative-slice`
  before examples).
- `tests/ui/*.goose` are exact-output Clippy-style UI tests. Each has an exact
  `.stderr` (text format) and `.jsonl` expectation, and an optional `.args`
  file. Clean cases have empty expectation files. `tests/ui.sh` compares both
  outputs and exit status exactly, validates every fixture with the compiler,
  and verifies the compiler span, LSP definition, BCE and generated-C facts
  above. `generic_bounds.goose` covers `counted-loop`, `index-len` and
  `unchecked-cast` inside a nested-bound generic function; `lsp_binding.goose` is the clean LSP definition case.
  `negative_index*`, `reversed_slice*`, `negative_slice*` and
  `self_assignment*` add exact bad and clean near-miss cases for the new
  correctness and suspicious rules. Clean UI fixtures assert compiler
  validity and lint silence; runtime-safe near-miss programs run in
  `tests/compiler.sh` through `tests/cases/`.
- `tests/cases/` holds valid near-miss counterexamples, including custom
  `.len()` methods, generic slices, bounded generic functions, struct
  qualifiers/padding, nested scopes, checked casts, empty arrays,
  `array_bounds_clean.goose` and `self_assignment_clean.goose`, which must
  stay lint-clean and produce identical debug/native output.

### Performance

Measured on the whole `goose/` tree (130 files, 20,330 lines) with
`--deny-warnings`, 16 alternating runs each after a warm-up, on the cloud
checkout:

| Version | Wall time per full-tree run | Median | Peak RSS |
| --- | --- | --- | --- |
| Before: token scanner | 6.2-9.3 ms | 6.4 ms | 16,792 KiB |
| Previous: shared syntax front end | 29.5-45.4 ms | 30.2 ms | 20,148 KiB |
| Current: shared front end and new rules | 29.9-58.0 ms | 30.3 ms | 16,792 KiB |

The shared front end pays about 0.23 ms per file for lexing, parsing, scopes,
bindings and matching. The four added rules share the same single node pass
and keep the median at 30.3 ms, essentially the 30.2 ms baseline. Each file
is analyzed once; rules share the syntax tree and fact set instead of
rescanning tokens per rule. Both current and before binaries exit 0 with
identical empty stdout/stderr on this tree (the tree has no findings).

### Before committing

Run `make hooks` once per clone to enable the repository's pre-commit hook.
This sets the local `core.hooksPath` to `.githooks`; check for existing custom
hooks first. Every commit checks **all** tracked `.goose` files with
`goose check --offline` against a temporary snapshot of the Git index. Unstaged
edits are not included. `make check` checks your working tree instead.
