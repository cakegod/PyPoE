# goose-test API by task

See [runner options](README.md) or `goose-test COMMAND --help`. The
[API suite](tests/feedback/api.goose) is a runnable example.

## Check a value

Pass actual first, expected second, then an optional reason. Prefer
`t.equal(count, 105, "item classes")` over a manual failure guard followed by
another assertion. `t.fail` only records a check if reached; use `t.truth(ok)`
for a positive check even if zero assertions are otherwise allowed.

| Task | Methods on `t` |
| --- | --- |
| Boolean | `truth`, `is_false` |
| Values | `equal`, `not_equal`, `approx`, `less`, `greater`, `in_range` |
| Bytes / text | `contains`, `excludes`, `starts_with`, `ends_with`, `bytes_equal` |
| Optional reference | `is_some`, `is_none`, `require_some` |
| Sequence | `empty`, `nonempty`, `contains_item`, `excludes_item`, `sorted` (nondecreasing), `unique` |
| Equality | `same_items` (ordered), `same_set` (ignores counts), `same_multiset` (unordered, preserves counts) |

`unique` and `same_multiset` use pairwise equality for small expected tables;
they take quadratic time and don't require a hash function. `require_some`
returns a borrowed reference, not a copy. Use `let field .= t.require_some(json::member(row, "fields"));`
for self-referential nodes. A present JSON null is still a present reference.

## Tables, files and applications

```goose
import testing;
import process;

fn test_upper(t: Test&) {
    t.each(["A", "B"]) { text => t.nonempty(text); };
    let input = t.fixture("data/input", "hello");
    let out, _ = t.expect([t.binary("app"), input]);
    t.equal(out, "HELLO\n");
}
```

`t.each(values)` uses numbered rows just like `cases` (`each_case` remains
compatible). `t.fixture(relative, data)` and `t.temp_dir(relative)` share the
per-test directory. Use explicit roots or `sandbox()` for fresh state per row.
`t.read_fixture(relative)` defaults to the suite directory unless `fixtures=`
is configured. `t.binary("app")` resolves `binary.app=` or `GOOSE_TEST_BINARY_app`;
it does not build the application. See [project mode](README.md#start-a-project).

## Share assertions

Use a generic helper throughout the call chain. Forward the caller's source
location and include the helper context in the reason:

```goose
fn check_name<T>(t: T&, actual: u8[:], file: u8[:] = src_file(), line: i64 = src_line()) {
    t.equal(actual, "Sword", "check_name: item name", file, line);
}
```

Without forwarding, the reported line is the assertion inside the helper.
`t.context(key, value) { ... };` adds context on failure. `done_row()` exits
through nested contexts. `row_return` is the compatibility spelling. Use
`check_bytes` for byte shrinking (`check_string` is an alias).

## Files and processes

Prefer `sandbox`, `fixture`, `make_fixture_dir`, `read_fixture`, `entry_names`,
`file_exists`, `dir_exists`, `exists`, `absent` and `file_equal`. `entries`
returns raw directory data; `entry_names` returns NUL-separated names.
`embed_fixture` is a runtime compatibility alias, not `embed_file`.

With `import process`, use:

```goose
let status, stdout, stderr = t.run(argv, opts);
let out, err = t.expect(["/bin/true"]);
let text, warnings = t.expect(argv, opts, 0, "catalog export");
t.reject(argv, "invalid option", 1, opts);
```

`run` returns status without asserting it. `expect` checks a normal exit;
`reject` also checks the diagnostic. `command` and `capture` are compatibility
APIs (legacy signal encoding and replacement environments). `ProcessOptions`
inherits by default and overlays supplied entries. `clear_environment: true`
replaces the environment, even with no entries. Diagnostics show variable names,
not their values; argv and captured output can still contain sensitive text.
Use `--keep-failed` to retain failed scratch directories.

`bytes_equal`, `file_equal` and snapshot mismatches show a zero-based byte offset, one-based line and byte column (LF boundaries), and bounded hex previews.
