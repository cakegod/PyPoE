# Blood conventions

This repository contains the native Blood implementation under `blood/`.

## Layout and names

- Group modules by domain: `blood/<domain>/`. Use `namespace pypoe_blood.<domain>`
  in every file. Files with the same namespace share definitions.
- Root CLI modules live in `blood/root/` with namespace `pypoe_blood.root`.
- Preserve public names (snake_case) and struct field meaning so other areas
  can call them. Rename only where Blood requires it; note such departures.
- Existing core APIs: `pypoe_blood.game`, `pypoe_blood.formats`,
  `pypoe_blood.storage`, `pypoe_blood.tables`, `pypoe_blood.cli`. Read those
  files before you call them.
- Test files sit beside their modules with a `_tests.blood` suffix. Each suite
  must have at least one real `test "..."` that asserts behavior with fixture
  data, not a stub.

## Blood style

- Use typed effects and services for file system, time, randomness and
  environment access (`needs { std.sys.Fs }`, `std.sys.Clock`, etc.). Tests use
  fake layers (for example `std.sys.MemFs`, `std.sys.Clock.Fixed`) when useful.
- Use refinement types (`u64 where self <= N`) for invariants at boundaries,
  sum types / typed error enums for failures, generics for reusable containers,
  and slices/patterns where they fit.
- Add property tests with shrinking (`verify.property`) for pure algorithms and
  model checks for stateful behavior where it fits.
- Avoid unused code, `any`, and callbacks that require the caller to fill in the
  final behavior.

## Blood syntax reminders

- No `import` statements: use full names (`pypoe_blood.game.Table`).
- No `let mut`: locals are mutable by default. Use `mut` in parameter lists.
- No `as`: use `.to_i64()`, `.to_u64()`, `.to_u8()`, `.to_usize()`.
- No `for a, b in x`: use `for i, x in xs` style that Blood accepts (check
  existing files) or index loops.
- `?` propagates errors; functions that fail need `fails { ... }`. Calls that
  need host authority need `needs { ... }`.
- String interpolation uses `$name`; write `$$` for a literal `$`.
- Test names are `test "..." { ... }`; assertions are `assert cond`.
- Do not run `blood lint --fix` on shared trees; fix only your own files.
- Do not commit or push; the coordinator commits.

## Checks

Run `cd blood && ../tools/blood/blood check`. Do not weaken behavior to make a
check pass.
