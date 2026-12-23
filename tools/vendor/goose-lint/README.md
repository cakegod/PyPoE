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
| style | warn | `counted-loop`, `push-loop-append` |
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
  alias declarations, the shared `Program` root and the flat parallel fact
  arrays (`f_*` by node id, `b_*` by binding id, `r_*` for storage-root paths,
  `t_*` for type descriptors). Every node has a byte span, parent/child links,
  its lexical scope and rule-neutral child fields. Location helpers return
  1-based lines and byte columns; end columns point one past the last byte like
  `goose check --diagnostics json`.
- `lint/tokens.goose` and `lint/types.goose` hold token accessors and the type
  descriptor parser, resolver, layout, element-property and exact-equality
  code. Type positions are parsed by a separate path and never create value
  nodes; cast targets recognize nested generic types without turning array
  lengths such as `T[T.len]` into value expressions. Type descriptors live in
  flat parallel arrays and resolve aliases and named declarations by binding
  identity, never by spelling.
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
  match arms, generics and nested functions into the tree. It also parses
  annotation types into descriptor ids and records field qualifiers, by-ref
  initialization, cast target types and pad sizes. Unknown fragments recover
  to an error node instead of rescanning or hanging.
- `lint/facts.goose` resolves declarations by lexical scope and visibility:
  `let`/`var`/`const`, parameters, loop, pattern, lambda and implicit `it`
  bindings, nested scopes, fields, functions, types and aliases, then builds
  the shared fact layer in one traversal. It answers resolved type, array
  kind/capacity/mask, writability, element linear/self-relative/byte-string
  properties, storage root/alias and checked-bounds (`f_bce`) for every
  expression, using tri-state values with an explicit unknown state. Test
  inspection, span and fact helpers live under `tests/support/` and
  `tests/facts.goose`, outside the production lint package.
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
| `push-loop-append` | types, syntax, scopes, bindings |

## Fact layer

The linter never guesses types, element types, aliases or overloads from
identifier names, and the built binary stays standalone: it does not spawn the
compiler or LSP at run time. `lint/facts.goose` builds the only semantic layer
once per file after parsing, in flat parallel arrays keyed by node or binding
id. There is no second tree, second parse, per-node map or per-rule pass.

Every expression node answers each fact with a tri-state (`FV_UNKNOWN`,
`FV_NO`, `FV_YES`) or an explicit unknown sentinel. Decided exactly from the
pinned grammar and compiler source:

- resolved type: primitives, arrays, slices, references, structs and enums by
  declaration identity, aliases, `const`/`linear`/optional/in-pool qualifiers,
  generic arguments, and exact `TypeEq` (const and linear flags, array kind and
  capacity or variable length storage, reference width and pool binding). Load
  results follow `PlainOf`: a const non-reference/non-slice value loads as a
  plain copy with outer `const` and `linear` cleared, a relative reference as a
  plain reference, and `varint` as `i64`;
- array kind and constant capacity with receiver masks exactly as
  `builtins.h` defines them (`BR_FIXED`, `BR_VAR`, `BR_LIMITED`, `BR_GROW`,
  `BR_GROWSHRINK`, `BR_SLICE`, plus `BR_GROWABLE`, `BR_INDEXABLE` and
  `BR_SHRINKABLE`). `BF_WRITE` is represented by the separate `f_writable`
  tri-state rather than packed into `f_mask`. Plain references report their
  pointee's mask; relative and optional references report 0 because those are
  not the plain receivers the builtins require;
- sizes the compiler knows: primitive widths, fixed and limited arrays
  (including the limited length-prefix width), slices (16), plain references
  (16 or 8 by pointee resizable class, otherwise 8/4/2/1 by width), struct
  fields with explicit and bare pads (bare `pad` aligns to the next field's
  `PadAlign`: scalar width, slice 8, relative reference width), an empty struct
  (1), and fixed-mode enums (tag width plus the largest variant payload).
  Root structs are `SC_ROOT`: they have no packed size (`CAP_UNKNOWN`) and are
  not resizable; plain references to them are 8 bytes;
- writability from the binding (`const`, `let`, `var`, parameter, field
  `let`/`const` flag, receiver writability) and const slice/reference type
  qualifiers;
- element properties: holds linear values, holds self-relative references
  (plain refs and slices do not expose what they point at; in-pool refs copy
  safely), and is a byte string (array or slice whose element is `u8`);
- storage root and alias: local, parameter, global and captured roots, inline
  field chains where distinct fields of one struct are distinct, slice/reference
  and captured bindings keeping their initializer root (a captured root has
  `RK_CAPTURED` and links to the source root used for alias comparison),
  temporary roots, call results as opaque roots, and conservative
  parameter/global aliasing.

Fixed-mode enums are `SC_FIXED` with exact tag+payload size and self-relative
properties from their variant fields; enums never hold linear values in the
compiler's `HoldsLinear` model. Variable-mode enums (`E..`) are never fixed
class and have no fixed byte image (`CAP_UNKNOWN`); their resizable class comes
from variant fields. Marked `unknown` and never guessed: cross-file and
qualified types, generic or untyped parameters, call results, dynamic
capacities (`i64[..]`), non-literal capacities, generic layout and element
properties, varint sizes, and fields reached through slices or references.
`checkfree` (`f_bce`) is always
`BCE_UNKNOWN`: `goose check --bce-lines` reports per-line kept/elided counts,
not the proof for one source expression, and the generated C has no exact
map back to an expression node. The fact is stored explicitly for future use
and no current rule consumes it.

The pinned compiler remains the source of truth for validation:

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
- Type-sensitive rules use the shared fact layer; tests validate its facts
  against the compiler and keep unknown states silent. The linter spawns
  neither the compiler nor LSP at run time.

## Scope

This is a single-file, fact-aware linter, not a cross-file type checker. It
skips nested comments, strings, character literals and raw strings. `counted-loop`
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
`push-loop-append` fires only on the fact layer's known values: the body is
one unused `out.push(x)` statement; `x` is the plain loop variable of
`for x in xs`, with no index binder and no `break`, `continue`, `return` or
`const`/other escape; `out` is a writable, known grow-only or grow-shrink
array (through a direct array, slice or plain reference); `xs` is a known
iterable array/slice/plain reference; destination and source element types
are exactly equal and fixed-size; neither element holds linear or
self-relative values; `out` and `xs` have known, provably distinct roots;
and no source, element or fact is `unknown`. Limited arrays are excluded
because a capacity failure in a push loop aborts at a different source line
from `append`; fixed, variable and slice destinations are also excluded.
Unknown types, call results, cross-file values, dynamic capacities and
typed-as-unknown parameters stay silent. Every rule that reads a fact declares
it in `lint/rules.goose`. The linter never rewrites sources; use `goose check`
and `goose format --check` alongside it.

Directory discovery uses glibc's `readlink` because Goose v2026.6's `os.is_dir`
follows symlinks.

## Testing

- `tests/facts.goose` is the fact-layer fixture harness. It asserts one case
  per array kind, size, mask, element property, storage-root/alias shape and
  explicit `unknown` case (cross-file type, call result, dynamic capacity,
  untyped parameter, `f_bce`). It covers bare pads before slices and relative
  references, load/`PlainOf` stripping, root-struct references, and fixed- and
  variable-mode enum sizes and properties, and runs in debug and native mode.
- `tests/rules.goose` uses `tests/support/` to check rule matches, exact
  locations (including BOM, CRLF and UTF-8 byte columns), scopes, bindings,
  aliases, qualified declarations, struct qualifiers, implicit `it`, bounded
  generic functions, constant bounds (hex, underscores, unary precedence,
  comments, strings and near misses), self-assignment bindings and
  compiler-aligned spans in debug and native mode. It also covers
  `push-loop-append` positives for both covered destination kinds and silent
  near-misses naming the blocking fact.
- `tests/push_loop_output.sh` compiles and runs both the push-loop and
  `append` forms for grow-only and grow-shrink destinations in debug and
  native mode, comparing compiled and debug stdout byte for byte.
- `tests/cli.sh` checks policy, output formats, exit codes, traversal,
  expectations and stable JSON Lines keys. Its self-clean pass checks the
  linter sources, `tests/facts.goose` and clean cases, not the intentionally
  bad UI fixtures.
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

Measured on the whole `goose/` tree (131 files, 21,775 lines) with
`--deny-warnings`, 16 runs after three warm-ups, on the cloud checkout:

| Version | Wall time per full-tree run | Median | Peak RSS |
| --- | --- | --- | --- |
| Before: token scanner | 6.2-9.3 ms | 6.4 ms | 16,792 KiB |
| Previous: shared syntax front end | 29.5-45.4 ms | 30.2 ms | 20,148 KiB |
| Previous: shared front end and earlier rules | 29.9-58.0 ms | 30.3 ms | 16,792 KiB |
| Current: fact layer and all nine rules | 53.6-71.8 ms | 55.9 ms | 16,488 KiB |

The shared front end and earlier rules previously ran at a 30.3 ms median.
The fact layer adds about 26 ms for the whole tree (roughly 0.19 ms per file):
parsing annotation types into descriptors, resolving aliases and declarations,
and evaluating each node once into the flat fact arrays. Peak RSS stays flat
(16,488 KiB), the median is below the 75 ms budget, and every file is still
analyzed once; rules share the syntax tree and fact set instead of rescanning
tokens per rule. The current binary exits 0 with empty stdout and stderr on
this tree (zero findings).

### Before committing

Run `make hooks` once per clone to enable the repository's pre-commit hook.
This sets the local `core.hooksPath` to `.githooks`; check for existing custom
hooks first. Every commit checks **all** tracked `.goose` files with
`goose check --offline` against a temporary snapshot of the Git index. Unstaged
edits are not included. `make check` checks your working tree instead.
