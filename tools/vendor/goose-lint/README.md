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
- `lint/tokens.goose` and the focused type modules hold token accessors and
  type handling: `lint/type_parse.goose` parses annotation types, builds and
  copies descriptors, and implements exact equality, `PlainOf` and load
  semantics; `lint/type_resolve.goose` resolves declarations, aliases and
  generic arguments; `lint/type_layout.goose` owns sizes, padding, layout,
  fixed/re/resizable classes and element linear/self-relative properties. Type
  positions are parsed by a separate path and never create value nodes; cast
  targets recognize nested generic types without turning array lengths such as
  `T[T.len]` into value expressions. Type descriptors live in flat parallel
  arrays and resolve aliases and named declarations by binding identity, never
  by spelling.
- `lint/parse_util.goose` contains declaration predicates, pattern binding,
  generic lookahead and operator precedence. `lint/literals.goose` owns the
  single integer literal decoder, `decode_literal()`, for decimal and
  hexadecimal spellings with compiler-valid underscores; it returns syntax,
  fit, nonzero, magnitude and `i64`/`u64` classification once, and parser,
  type, root and rule code all call it. Negative unary remains an operator,
  and `expr_facts` decides the `i64`/`u64` boundary there. Negative literal
  checks accept any nonzero spelling, including `i64.min`; `reversed-slice`
  skips bounds that do not fit non-negative `i64`.
  `lint/parser.goose` parses
  qualified declarations, bounded generics with nested `>>` closes, struct
  `let`/`const` fields and `pad` entries, statements, patterns, expressions,
  calls, trailing function blocks with explicit or implicit `it` bindings,
  match arms, generics and nested functions into the tree. It also parses
  annotation types into descriptor ids and records field qualifiers, by-ref
  initialization, cast target types and pad sizes. Unknown fragments recover
  to an error node instead of rescanning or hanging.
- The fact layer is split by responsibility: `lint/type_resolve.goose` binds
  names and resolves annotation types (`let`/`var`/`const`, parameters, loop,
  pattern, lambda and implicit `it` bindings, nested scopes, fields, functions,
  types and aliases); `lint/mutation.goose` marks mutated/escaped slice slots
  from syntax and type descriptors without evaluating expressions;
  `lint/expr_facts.goose` evaluates expression facts on demand for expressions
  rules ask about; and `lint/roots.goose` builds storage-root path primitives
  and canonicalisation without importing fact evaluation. `binding_root` lives
  in `lint/expr_facts.goose`, and the leaf `lint/facts_shared.goose` holds
  `binding_init_node` for both `expr_facts` and `mutation`. `prepare_facts`
  is the single owner of init, type resolution and mutation marking before
  demand-driven fact evaluation. Together they answer resolved
  type, array kind/capacity/mask, writability, element linear and self-relative
  properties, storage root/alias and checked-bounds (`f_bce`), using tri-state
  values with an explicit unknown state. Test inspection, span and fact helpers
  live under `tests/support/` and `tests/facts.goose`, outside the production
  lint package.
  Production imports form an acyclic graph: `lexer` and `rules` are leaves;
  `diagnostic -> rules`; `syntax -> lexer`; `tokens -> lexer, syntax`;
  `literals -> syntax`; `facts_shared -> syntax`;
  `parse_util -> lexer, syntax, tokens`;
  `type_parse -> tokens, syntax, literals`;
  `type_resolve -> syntax, type_parse`;
  `type_layout -> syntax, type_resolve`;
  `parser -> lexer, syntax, tokens, type_parse, parse_util, literals`;
  `roots -> syntax, literals`;
  `mutation -> syntax, facts_shared`;
  `expr_facts -> lexer, syntax, literals, facts_shared, parser, type_parse,
  type_resolve, type_layout, roots, mutation`;
  `matcher -> lexer, syntax, rules, literals, type_parse, type_layout,
  expr_facts, roots`; `lint ->` every lint module including `diagnostic`.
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
compiler or LSP at run time. `lint/type_resolve.goose`, `lint/type_parse.goose`
and `lint/type_layout.goose` resolve declarations and annotation types by
lexical scope and visibility into flat descriptors, and `lint/mutation.goose`
marks mutated or escaped slice-like slots in `prepare_facts` without evaluating
any expression node: mutation marking uses only syntax and type descriptors.
Expression facts are evaluated **on demand** in `lint/expr_facts.goose`: the
only current consumer, `match_push_loop`, calls `eval_node` for the receiver,
iterable and argument of candidate push loops; `lint/roots.goose` supplies the
root path primitives and alias canonicalisation used by `binding_root`.
Evaluating those expressions
recursively evaluates their subexpressions and, through
`binding_type`/`binding_root`, the declaration initializers and alias bindings
they resolve to; every other expression node stays at its initialized unknown
state and is never evaluated. Fact tests materialise all nodes with a local
`resolve_facts` helper under `tests/facts.goose`. There is no second tree,
second parse, per-node map or per-rule pass.

Every expression node answers each fact with a tri-state (`FV_UNKNOWN`,
`FV_NO`, `FV_YES`) or an explicit unknown sentinel. Decided exactly from the
pinned grammar and compiler source:

- resolved type: primitives, arrays, slices, references, structs and enums by
  declaration identity, aliases, `const`/`linear`/optional/in-pool qualifiers,
  generic arguments, and exact `TypeEq` (const and linear flags at every
  level, array kind and capacity or variable length storage, reference width,
  optionality and pool binding). Load results follow `PlainOf` and `LoadType`:
  a const non-reference/non-slice value loads as a plain copy with outer
  `const` and `linear` cleared, a relative reference loads as a plain
  reference (its storage width and pool binding are stripped; a plain
  reference reports its pointee array/slice mask), `varint` loads as `i64`,
  and references or slices keep their own qualifiers. Type parameters compare
  equal only with the same parameter; a generic argument against a concrete
  type, or two different parameters, is `unknown`;
- array kind and constant capacity with receiver masks exactly as
  `builtins.h` defines them (`BR_FIXED`, `BR_VAR`, `BR_LIMITED`, `BR_GROW`,
  `BR_GROWSHRINK`, `BR_SLICE`, plus `BR_GROWABLE`, `BR_INDEXABLE` and
  `BR_SHRINKABLE`). `BF_WRITE` is represented by the separate `f_writable`
  tri-state rather than packed into `f_mask`. Plain references report their
  pointee's mask; relative, optional and unknown references report 0 because
  those are not the plain receivers the builtins require;
- sizes the compiler knows: primitive widths, fixed and limited arrays
  (including the limited length-prefix width), slices (16), plain references
  (16 or 8 by pointee resizable class, otherwise 8/4/2/1 by width), struct
  fields with explicit and bare pads (bare `pad` aligns to the next real
  field's `PadAlign`: scalar width, slice 8, relative reference width, other
  types 1), an empty struct (1), and fixed-mode enums (tag width 1 for at
  most 256 variants, otherwise 2, plus the largest variant payload). Root
  structs are `SC_ROOT`: they have no packed size (`CAP_UNKNOWN`), are not
  fixed-class and are not resizable; plain references to them are 8 bytes;
- writability from the binding (`const`, `let`, `var`, parameter, field
  `let`/`const` flag, receiver writability) and const slice/reference type
  qualifiers;
- element properties: holds linear values and holds self-relative references
  (plain refs and slices do not expose what they point at; in-pool refs copy
  safely and report no self-relative references). Like the compiler's
  `HoldsLinearOf`, enum properties recurse through enum payload fields; a
  linear payload field makes the enum hold linear values, and the compiler's
  typecheck rejects such a payload (`typecheck_types.h:242-245`);
- storage root and alias: local, parameter, global and captured roots, inline
  field chains where distinct fields of one non-root or root struct are
  distinct, fixed array elements at constant indices, slice/reference and
  captured bindings keeping their initializer root (a captured root has
  `RK_CAPTURED` and links to the source root used for alias comparison),
  temporary roots, call results as opaque roots, and conservative
  parameter/global aliasing. Slices inherit their base root. A field or
  element whose type is a reference or slice has unknown root; indexing a
  slice view, dynamic indices and non-fixed or unknown elements have unknown
  roots. A plain reference binding keeps its own root (initializer or
  parameter), and field/element paths through a known root are added under
  it, matching the compiler's reference-root model; a reference or slice
  loaded from a field or element, a reference-to-slice binding, and a
  rebound reference have unknown roots. Slice-like bindings whose slot can
  change (direct assignment, `.=`, `&`, aggregate/call/return escape,
  mutating member call, or a reference-to-slice alias) are marked and answer
  unknown; grow arrays cannot be copied or rebound implicitly (`§4.1`), and
  direct assignment or `.=` marks them unknown too. `roots_alias` returns
  `ALIAS_NO` only for proven distinct storage (different exact fields of one
  owner, distinct own locals of one function, parameter versus a local of
  the same function, a temporary versus anything except itself), `ALIAS_MAYBE`
  for the same/prefix path or two parameters/globals/captured roots, and
  `ALIAS_UNKNOWN` when a call root is involved.

Fixed-mode enums are `SC_FIXED` in the compiler's `ClassOf`, have exact
tag+payload size from valid fixed payloads and variant-field self-relative
properties (self-relative fixed-mode payloads are rejected by the compiler).
Enum linear properties recurse through payload fields as `HoldsLinearOf` does;
typecheck rejects a linear payload, so the fact and the compiler both report
the recursive property. Variable-mode enums (`E..`) are never fixed class and
have no fixed byte image (`CAP_UNKNOWN`); their resizable class comes
from variant fields. Marked `unknown` and never guessed: cross-file and
qualified types, generic or untyped parameters, call results, dynamic
capacities (`i64[..]`), non-literal capacities, layout or element
properties that depend on a generic parameter, varint sizes, missing
generic instantiations, mixed or ill-typed array literals, unresolved
in-pool alias bindings, reference- or slice-typed fields or elements,
elements reached through a slice view, reference-to-slice bindings, and
references loaded from fields or elements. `checkfree` (`f_bce`) is
always `BCE_UNKNOWN`: `goose check --bce-lines` reports per-line kept/elided
counts, not the proof for one source expression, and the generated C has no
exact map back to an expression node. The fact is stored explicitly for
future use and no current rule consumes it.

### Fact proofs

Compiler/grammar source is the pinned Goose v2026.6 tree under
`.cache/goose/goose-src/src/` (downloaded and verified by `make setup`). Every
fact the layer decides has one of these proofs; anything outside a row stays
`unknown`.

| Fact | Linter code path | Compiler / grammar proof |
| --- | --- | --- |
| Type descriptors: primitive, array kind/capacity/length storage, slice, reference width/optional/in-pool, `const`/`linear`, enum variable mode | `type_parse.goose parse_type_cursor()` 190-303, `parse_type_primary_cursor()` 305-391, `classify_type()` 399-443, `add_array_type()` 170-178, `add_ref_type()` 160-168, `add_slice_type()` 180-185, `lenstore_of()` 147-154 | `parser.h:1252` `ParseType` (postfix slice/array/reference/optional/variable-mode/variant nodes; closes 1363); `parser.h:1367` `ParseLengthStorage` (u8/u16/u32/u64/varint); `parser.h:1389` `ParseTypePrimary` (primitive/named/generic/fn); `parser.h:752` `ParseEnumDecl` (variant bodies 778-782); `parser.h:2117` `ParseArrayLit`; `ast.h:60,240,255` enum mode |
| Named types, aliases, generic arguments, declaration identity | `type_resolve.goose type_find_binding()` 6-25, `resolve_type()` 29-85, `resolve_all_types()` 87-90, `resolve_names()` 137-146; `syntax.goose find_binding_for()` 314-333; `expr_facts.goose binding_type()` 147-180, `loop_binding_type()` 124-145 | `resolve.h:22` `ResolveTypeNames` classification/namespace lookup; `resolve.h:145-224` alias cycle rejection and structural substitution plus variant lookup; `ast.h:3209-3238` shared type namespace, nearest declaration shadows; `ast.h:2692-2705` structs/enums/aliases share one type namespace; `typecheck_flow.h:2074-2130` for-loop iterable/element binding (refs iterate pointee, `LoadType`, fixed-class by value, relative refs load plain) |
| Exact type equality (`TypeEq`, tri-state) | `type_parse.goose type_equal()` 474-573 | `typecheck.h:989-1034` `TypeEq` (qualifiers, nominal declaration+args, enum mode, array kind/capacity/length storage, slice element, reference width/optional/pool); generic-parameter identity is the only generic equality claimed |
| Literal and expression types (`f_type`), unary/binary/cast/index/slice shapes, unknown call/member boundaries | `expr_facts.goose eval_node()` 315-768; `set_expr_facts()` 54-94; `unary_literal_operand()` 304-313; `literals.goose decode_literal()` 29-79 | Literals `typecheck_nodes.h:10` IntLit (value: i64, or u64 above i64.max; no suffix; lexer.h:403-483), `21` FltLit f64, `30` BoolLit, `55` StrLit `const u8[:]`; char literal `lexer.h:379-384` (same token/flags as IntLit, i64); unary `typecheck_nodes.h:425`; unary minus `typecheck_exprs.h:2256-2273` (u64 constant accepted only at `INT64_MIN`, result i64); binary/logical/result `typecheck_exprs.h:1928` CheckLogical, `1963` CheckBinaryResult, `2113` NumericBinary; cast `typecheck_nodes.h:550`; member `.len`/builtin shape `typecheck_nodes.h:469-518` (`Dot::Check`, len 500-507), `builtins.h:58` RecvKindOf, `72` BUILTINS; containers `typecheck_exprs.h:254-325`, `typecheck_nodes.h:500-547` (index 523-526, slice 528-547); struct literal `typecheck_nodes.h:314` `StructLit::Check`; array literal homogeneity/natural type `typecheck_nodes.h:183` (`natural()` 217-224) |
| Array kind/capacity/mask/element (`f_akind`, `f_cap`, `f_mask`, `f_elem`) | `expr_facts.goose fill_shape()` 40-52, `set_expr_facts()` 54-94, `eval_node()` 315-768 (index 521-559, slice 560-588, array literal 589-670, member 708-759); `type_layout.goose mask_of_akind()` 342-350 | `ast.h:351` `IsPlainRef`, `355` `IsRelRef`; `builtins.h:43` receiver masks, `58` `RecvKindOf`, `72` BUILTINS table (`len` 97, `push` 102, `append` 103); `typecheck_types.h:360` `ClassOf`; `typecheck_types.h:796` array validation |
| `PlainOf` and load semantics (`load_type`, `plain_of`) | `type_parse.goose plain_of()` 577-585, `load_type()` 589-612 | `ast.h:3026` `PlainOf` clears only outer `const`/`linear`, leaving refs/slices alone; `typecheck_types.h:873` `LoadType` order (varint→i64, const non-ref/slice→plain, relative ref→plain ref preserving qualifiers); `typecheck_types.h:890` `LoadedTypeEq`; `typecheck_exprs.h:1561` `CheckRefOf` (no ref-to-ref, loads stored reference) |
| Sizes: primitives, arrays, slices, references, limited length prefix, variable length default | `type_layout.goose type_size()` 140-235, `type_resizable()` 86-138, `type_is_fixed_class()` 352-354, `type_is_fixed_class_depth()` 356-405; `type_parse.goose lenstore_of()` 147-154 | `codegen_types.h:142` `IsFatRef`, `293` `FixedSize` (primitive/ref/slice/struct/enum/fixed-array/limited-array cases); `codegen_types.h:178` `LenStore` (A_VAR default u32, A_LIMITED smallest fitting width); `typecheck_types.h:360` `ClassOf`; `codegen.h:459` `TagStore`, `460` `TagSize`; `codegen.h:390` `IsResz`, `391` `IsRoot` |
| Pad and alignment, packed struct layout, empty struct | `type_layout.goose pad_align_of()` 6-23, `type_size()` struct pad/layout branch 182-221 (root check 185, empty 220), `enum_payload_size()` 25-84 (pad branch 48-74) | `codegen_types.h:239` `PadAlign` (int/float width, varint 1, plain ref 8, relative ref width/varint 1, slice 8, default 1); `codegen_types.h:252` `LayoutFields` (explicit pad bytes, bare pad aligns next real field, fields sum); `codegen_types.h:279` `StructLayout`, `286` `VariantLayout`; empty struct 1 in `FixedSize` at `293`; `typecheck_types.h:93-101` root fields independent/no packed layout |
| Root struct facts (`SC_ROOT`: no packed size, not fixed class/resizable, plain references 8 bytes) | `type_layout.goose type_size()` root check `node.aux == 1` 185, `type_resizable()` root check 98, `type_is_fixed_class_depth()` root check 382; root facts are set in `expr_facts.goose binding_root()` 219-302 (`roots.goose root_add()` fresh roots 16-24) and `expr_facts.goose eval_node()` 315-768 | `typecheck_types.h:67` `GetStructInst` (`SC_ROOT` 77-95, root fields independent storage 93-95); `typecheck_types.h:100-101` root no pad; `typecheck_types.h:128-135` root resizable-field rule; `typecheck_types.h:755-764` root placement; `typecheck_types.h:855-857` root references must be plain; `ast.h:2145` `varclass`; `codegen_types.h:89-102` `Cls` class view (struct 93, array 96-101); `codegen.h:391` `IsRoot` |
| Fixed-mode and variable-mode enum sizes, classes and properties | `type_layout.goose enum_payload_size()` 25-84, `type_size()` enum branch 222-232, `type_resizable()` enum branch 115-135, `type_props()` enum branch 247-277, `type_is_fixed_class_depth()` enum branch 361-366 | `typecheck_types.h:168` `GetEnumInst` (builds all variants 193-194); `typecheck_types.h:227` `BuildVariant` (linear payload rejected 244-247, variant layout/varclass 249-256); `typecheck_types.h:376-383` `ClassOf` (fixed mode `SC_FIXED`, variable mode `varclass`); `typecheck_types.h:766-781` enum validation (fixed-mode payloads must be fixed size, self-relative fixed payloads rejected); `ast.h:2145` `varclass = SC_VARIABLE`; `ast.h:3109` `EnumOf`; `codegen_types.h:293` `FixedSize` enum branch 310-317; `codegen_types.h:252` `LayoutFields`, `286` `VariantLayout`; `codegen.h:459` tag width; `ast.h:2178` `HoldsLinearOf`, `2193` `HasRelRefOf` |
| Element linear and self-relative properties (`f_elem_linear`, `f_elem_relref`) | `type_layout.goose type_props()` 237-324, `type_has_linear()` 326-332, `type_has_relref()` 334-340; `expr_facts.goose fill_shape()` 40-52 | `ast.h:2178` `HoldsLinearOf` (self `linear`, refs/slices stop, arrays recurse, struct/enum fields recurse); `ast.h:2193` `HasRelRefOf` (plain refs/slices stop, in-pool offsets copy safely, self-relative refs count); `typecheck_types.h:680` `HoldsLinear`; `HoldsLinearOf` recurses enum payload fields and typecheck rejects a linear enum payload at `typecheck_types.h:242-245` (the fact reports the recursive property); `typecheck_types.h:950` `HasRelRefT`; `builtins.h:30-38` flags |
| Writability (`f_writable`) | `expr_facts.goose binding_writable()` 188-217, `eval_node()` 315-768 (unary 398-470, index 521-559, slice 560-588, member 708-759) | `builtins.h:34` `BF_WRITE`; `typecheck_builtins.h:374-375` writable-receiver error; `typecheck_exprs.h:1561` `CheckRefOf` writability (const/fields/refs/slices); `typecheck_exprs.h:254-291` `ReadBackLVal`/`SlotLoadWritable` shallow const and self-relative rules; `typecheck_exprs.h:294` `ContainerRead` const slot; `typecheck_nodes.h:528` slice view retains base writability |
| Storage roots and alias (`f_root`, `roots_alias`) | `mutation.goose type_descriptor_slice_like()` 41-55, `node_is_slice_like()` 57-85, `binding_is_slice_like()` 87-100, `type_is_ref_to_slice()` 102-109, `mark_binding_mutated()` 111-136, `slice_name_escapes()` 150-173, `mark_mutations()` 178-222 (all evaluation-free); `roots.goose root_add()` 16-24, `root_canonical()` 59-71, `roots_alias()` 73-106; `expr_facts.goose binding_root()` 219-302 and `eval_node()` root branches 315-768 (index 521-559, member 708-759); `syntax.goose` root arrays | `typecheck.h:1378` `RootsOf` variable own storage, `1390` `TempRoot`, `1403` `RefRootOf`; `typecheck.h:295-319` `Dest` variable storage; `typecheck.h:1855` read-back roots; `typecheck_builtins.h:4072` `MayAliasRoots` (same root, distinct exact component fields of one owner, own local versus class, inexact bounds, temp distinct); `typecheck_nodes.h:528-547` slice view (`SliceProvenance`/`SetProv`); `typecheck_exprs.h:1561` references; `typecheck_exprs.h:545` for-sequence storage; `typecheck_types.h:93-95` root fields independent storage; `codegen_types.h:252` inline struct fields; `typecheck_types.h:855-857` root refs plain |
| Checked-bounds (`f_bce`) | `expr_facts.goose init_fact_arrays()` 14-38, `set_expr_facts()` 54-94 | Always `BCE_UNKNOWN`: `goose check --bce-lines` is a per-line count (generated C has no expression-node map), so no source proof for a per-expression fact exists; no rule consumes it |

Tests validate these facts against the compiler (`tests/facts.goose`) and keep
unknown states silent (`tests/rules.goose`).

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
Unknown types, call results, cross-file values, dynamic capacities, mutated
or escaped slice slots and typed-as-unknown parameters stay silent. Every
rule that reads a fact declares it in `lint/rules.goose`. The linter never
rewrites sources; use `goose check` and `goose format --check` alongside it.

Directory discovery uses glibc's `readlink` because Goose v2026.6's `os.is_dir`
follows symlinks.

## Migrated sites

Nine push loops in eight `goose/` files were replaced with `append`. Every
destination the rule fires on in this repository is a grow-only array
(`i64[>..]`, `const u8[:][>..]`, or `(const u8[:])[>..]`); there is no
grow-shrink site in `goose/`. Each site was checked against all preconditions:

| Site | Destination kind and element | Roots (out vs source) | Why allowed |
| --- | --- | --- | --- |
| `cache_verify.goose:96` `plan.paths.append([...])` | grow-only field of local `root struct CachePaths`; element `const u8[:]` (slice, fixed class, 16 bytes) | `plan` local -> inline field `paths` vs array-literal temporary `RK_TEMP` -> `ALIAS_NO` | writable field; literal elements homogeneous `const u8[:]`; fixed class; known size; no linear/self-relative values; distinct roots |
| `gems/gems.goose:157` `sorted.append(names)` | local grow-only `const u8[:][>..]`; element `const u8[:]` | local `sorted` fresh root vs parameter `names` (`RK_PARAM`) -> `ALIAS_NO` | local writable; source slice mask `BR_SLICE`; element fixed class/size; no linear/self-relative values; distinct roots |
| `masteries.goose:241` `selected.append(candidates)` | local grow-only `i64[>..]`; element `i64` | local `selected` fresh root vs local grow array `candidates` fresh root -> `ALIAS_NO` | both writable; source grow mask; `i64` equal/fixed/no properties; distinct locals |
| `modifiers.goose:386` `sorted_conflicts.append(conflicts)` | local grow-only `const u8[:][>..]`; element `const u8[:]` | local `sorted_conflicts` vs local `conflicts`, distinct fresh roots -> `ALIAS_NO` | both writable; source grow mask; element fixed class/size; distinct locals |
| `stat_lines.goose:118` `sorted.append(ids)` | local grow-only `const u8[:][>..]`; element `const u8[:]` | local `sorted` fresh vs parameter `ids: const u8[:][>..]&` (plain reference loaded to grow array) `RK_PARAM` -> `ALIAS_NO` | parameter reference is writable receiver; loaded source mask `BR_GROW`; fixed-class element; distinct roots |
| `tests/arguments.goose:282` `argv.append(extra)` | local grow-only `(const u8[:])[>..]`; element `const u8[:]` | local `argv` initialized from array literal (fresh root) vs parameter slice `extra` (`RK_PARAM`) -> `ALIAS_NO` | writable local; source slice mask; fixed-class element; known size; distinct roots |
| `tests/tables.goose:81` `argv.append(["--offline", ...])` | local grow-only `(const u8[:])[>..]`; element `const u8[:]` | local `argv` initialized `[]` (fresh root) vs fixed array-literal temp -> `ALIAS_NO` | writable local; literal homogeneous `const u8[:]`; fixed class; known size; distinct roots |
| `tests/tables.goose:83` `argv.append(["ItemClasses", ...])` | local grow-only `(const u8[:])[>..]`; element `const u8[:]` | same `argv` fresh root vs fixed array-literal temp -> `ALIAS_NO` | same facts as the first `tables.goose` site; the intervening `argv.push(data_dir[..]);` at line 82 is byte-for-byte the original non-loop call |
| `tests/unique.goose:12` `argv.append(prefix)` | local grow-only `(const u8[:])[>..]`; element `const u8[:]` | local `argv` initialized `[exe[..]]` (fresh root) vs local fixed array `prefix` fresh root -> `ALIAS_NO` | writable local; source fixed mask; element fixed class/size; distinct locals |

`git diff 415e37f2 -- goose/tests/tables.goose` shows only the two loop
replacements; the restored non-loop `argv.push(data_dir[..]);` line is exactly
the original call.

## Output-equivalence coverage

`tests/push_loop_output.sh` compiles and runs each before/after pair in debug
and native mode, checks each side compiles with the compiler, requires native
stdout to equal debug stdout, and compares before/after native stdout byte for
byte. It also runs the built linter with only `push-loop-append` enabled:
each before program must report `error[push-loop-append]` (exit 1) and each
after program must be silent (exit 0, empty stderr). It covers every
destination shape the rule fires on in `goose/` plus the other destination
kinds the rule supports:

| Scenario | Destination kind | Source shape / repository match |
| --- | --- | --- |
| `grow` | local grow-only `i64[>..]` | fixed local array (positive shape) |
| `growshrink` | local grow-shrink `i64[>..<]` | fixed local array (rule's other covered destination kind; no repo site) |
| `letlocal` | `let` local grow-only `i64[>..]` | fixed local array; writable contents |
| `rootfield`, `rootstr` | grow-only field of local root struct (`i64[>..]`, `const u8[:][>..]`) | same-root field and direct array literal (`cache_verify` shape) |
| `paramref` | plain-reference parameter `i64[>..]&` | fixed local array |
| `constliteral` | local grow-only `(const u8[:])[>..]` | direct array literal (`tables` shape) |
| `sliceparam` | local grow-only `i64[>..]` | slice parameter |
| `constsliceparam` | local grow-only `const u8[:][>..]` | const-slice parameter (`gems`/`arguments` shape) |
| `growrefsrc` | local grow-only `i64[>..]` | plain-reference grow-array parameter (`stat_lines` shape) |
| `growlocal` | local grow-only `i64[>..]` | grow-only local array (`masteries` shape) |
| `constgrowlocal` | local grow-only `const u8[:][>..]` | grow-only local const-slice array (`modifiers` shape) |
| `prefix` | local grow-only `(const u8[:])[>..]` | fixed local const-slice array (`unique` shape) |
| `slices` | local grow-only `i64[:][>..]` | slice-of-slices parameter (fixed-class slice elements) |
| `localview`, `literal` | local grow-only `i64[>..]` | local slice view and direct array literal |

## Testing

- `tests/facts.goose` is the fact-layer fixture harness. It asserts one case
  per array kind, size, mask, element property, storage-root/alias shape and
  explicit `unknown` case (cross-file type, call result, dynamic capacity,
  untyped parameter, `f_bce`). It covers bare pads before slices and relative
  references, `PlainOf`/load stripping (const/linear copies, relative refs as
  plain refs with pointee mask, slices keeping qualifiers), root-struct
  references, array-of-reference/slice/dynamic-index unknown roots,
  escaped/mutated slice roots, reference-to-slice unknown roots, direct/call
  argument/slice reassignment and nested alias scoping, enum payloads with
  bare and explicit pads, the 256/257-variant enum tag-width boundary, and
  fixed- and variable-mode enum sizes and properties including a fixed-mode
  generic enum whose size stays unknown. It also checks that `prepare_facts`
  evaluates no expression node (all `f_done` entries stay zero) and that
  mutation marking has already marked a reassigned reference before any
  evaluation. Unary-negated literal facts cover decimal and hex
  `-9223372036854775808`, signed unary, oversized unsigned negation as
  unknown, bitwise `~`, plain boundary literals and array elements. Every
  fixture creates its own local `lint::Program` owned by the test;
  `independence_fixture` keeps two live Programs through interleaved
  parse/reset, and the suite also passes in reversed fixture order. It runs
  in debug and native mode.
- `tests/rules.goose` uses `tests/support/` to check rule matches, exact
  locations (including BOM, CRLF and UTF-8 byte columns), scopes, bindings,
  aliases, qualified declarations, struct qualifiers, implicit `it`, bounded
  generic functions, constant bounds (hex, underscores, unary precedence,
  comments, strings and near misses), self-assignment bindings and
  compiler-aligned spans in debug and native mode. For `push-loop-append` it
  has known-true positives for each precondition (local/root-struct/plain-ref
  destinations, grow-only and grow-shrink, writable `let`/`var`/parameter,
  repo destination shapes `const u8[:][>..]`, `(const u8[:])[>..]` and the
  tables shape, fixed/slice/grow/limited/relative-ref/literal/captured
  sources, equal fixed-class elements, plain-reference fields, known roots)
  and compiler-valid silent near-miss cases naming the blocking fact (unknown
  call/untyped source, read-only field, variable-array source, generic or
  uninstantiated payload element facts, same/parameter/captured/dynamic/
  escaped/reference-element roots, reassigned references and grow arrays,
  and index-binder loops). Compiler-rejected shapes (non-writable or
  fixed/slice/variable destinations, mismatched literal elements, linear or
  self-relative elements, linear enum payloads) are covered by fact fixtures
  instead; the const-local destination cannot compile with a push loop
  (`cannot .push through a non-writable value`). It tests the
  body guard directly for `break`, `continue`, `return` and `const`, and
  includes regressions where a reassigned reference or grow array must not
  have a root cached before mutation marking. Losing any required fact
  changes a positive to silent and fails the test.
- `tests/rules_compile.sh` compiles every fixture source
  (`tests/cases/*.goose`, `tests/ui/*.goose`, `tests/facts.goose`,
  `tests/rules.goose`, `tests/span_probe.goose`) and every complete matrix
  program passed to `expect(...)` in `tests/rules.goose` (82 programs); it
  fails if any program has a compiler error.
- `tests/unary_minus_probe.sh` probes decimal and hex
  `-9223372036854775808` against the real compiler: an `i64[>..]` destination
  compiles, builds and runs to `[-9223372036854775808]`, and the linter
  reports `push-loop-append`; a `u64[>..]` destination is rejected with
  `expected a value of type u64, got i64`, and the linter stays silent.
- `tests/push_loop_output.sh` compiles and runs 16 before/after pairs in debug
  and native mode, checks each side compiles, compares native and debug
  stdout, and compares before/after stdout byte for byte. For each pair it
  also runs the built linter with only `push-loop-append` enabled: the before
  program must report `error[push-loop-append]` (exit 1) and the after
  program must be silent (exit 0 with empty stderr). The pairs cover every
  destination and source shape the rule fires on in `goose/` plus grow-shrink,
  `let`, plain-reference parameter and slice-element destination kinds.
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
| Previous: eager fact layer (7dd1ac0e) | 53.6-71.8 ms | 55.9 ms | 16,488 KiB |
| Previous: evaluation-free preparation, demand-driven facts (1742e76b) | 45.7-88.1 ms | 50.0 ms | 11,872 KiB |
| Current: single literal decoder, shared leaf, cheap `Program.source` | 41.5-79.7 ms | 44.5 ms | 3,564 KiB* |

The current binary was measured in one 16-run session on the cloud checkout
(41.5-79.7 ms, median 44.5 ms, after three warm-ups). The spread is cloud CPU
noise; the median is below the 75 ms budget. Peak RSS is 3,564 KiB (median
3,410 KiB over 16 runs) with a minimal C `wait4` launcher; a rebuilt 1742e76b
binary measures 3,528 KiB peak under the same launcher and rebuilt e5ecb22d
3,444 KiB. A Python subprocess harness reports about 15.4 MiB for both the
current and rebuilt 1742e76b linters and 15.3 MiB for `/bin/true`, because its
`ru_maxrss` includes the parent Python process; the earlier 11.9-16.5 MiB
rows record that harness floor, not the linter's own pages. `Program.source`
is again the non-owning `const u8[:]` slice (no per-file copy), test reset
lives in `tests/support/`, and the current peak is back at the 1742e76b
baseline with the same facts.

The stage profile over all 131 files (1,003,577 bytes, three in-process passes
with `clock_ns`) puts the cost at: `parse_program` 25.0 ms, `resolve_names`
28.7 ms, `init_fact_arrays` 1.7 ms, `resolve_all_types` 1.1 ms,
`mark_mutations` 3.2 ms, and rule matching plus requested facts 0.67 ms
(demand-driven `eval_node` itself 0.003 ms). `mark_mutations` is now
syntax/descriptor-only and evaluates no expression node, so its profile does
not hide fact evaluation. Evaluating every node instead (eager mode in the
same profile harness) added 18.1 ms; demand-driven facts leave every node no
rule asks about at its initialized unknown state and never compute it. Most
time is parsing and name resolution (53.7 ms in this noisy profile run) and
the mutation/escape scan (3.2 ms) that keeps slice and reference roots sound.
The only computed expression facts are candidate receiver, iterable and
argument expressions of push loops, their subexpressions, and declaration
initializers/aliases they resolve through. Every file is still analyzed once,
and the current binary exits 0 with empty stdout and stderr on this tree
(zero findings).

### Before committing

Run `make hooks` once per clone to enable the repository's pre-commit hook.
This sets the local `core.hooksPath` to `.githooks`; check for existing custom
hooks first. Every commit checks **all** tracked `.goose` files with
`goose check --offline` against a temporary snapshot of the Git index. Unstaged
edits are not included. `make check` checks your working tree instead.
