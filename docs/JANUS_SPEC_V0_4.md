# JANUS Language Specification — v0.4

Status: **Approved — locked for v0.4.**

This specification extends v0.1 ([JANUS_LANGUAGE_SPEC.md](JANUS_LANGUAGE_SPEC.md)), v0.2 ([JANUS_SPEC_V0_2.md](JANUS_SPEC_V0_2.md)), and v0.3 ([JANUS_SPEC_V0_3.md](JANUS_SPEC_V0_3.md)) with the locked **v0.4** scope from `SKILL.md`:

- Imports and multi-file compilation (`import "strings"`, `import "./helpers.jn"`, `import "strings" as s`)
- Standard library modules (`stdlib/`): `strings`, `collections`, `math`, `files`, `csv`, `json`, `time`, `args`
- Milestone: **JSON-backed to-do manager** (`examples/todo.jn`, coverage task `P02`)

---

## 1. Imports & Multi-File Modules

Proposed syntax (see `V4-OQ-1`):

```janus
import "strings"
import "utils/math.jn"
```

- Relative file paths resolve against the importing file's directory.
- Named standard library imports resolve against `stdlib/<name>.jn`.
- Circular imports are rejected at compile time with the import chain reported in the diagnostic.
- Each module is parsed once, monomorphized together, and checked in a deterministic topological order.
- Symbol collisions between modules are compile-time errors unless qualified (see `V4-OQ-2`).

---

## 2. Standard Library Modules (`stdlib/`)

Per `SKILL.md`, stdlib modules are written in JANUS where possible, using minimal C11 runtime primitives only for OS I/O (files, clock, CLI arguments).

### 2.1 `strings` (`stdlib/strings.jn`)
Functions built on `char_at`, `len`, `char_to_i64`, and `+`:
- `trim(s: String) -> String`
- `starts_with(s: String, prefix: String) -> bool`
- `ends_with(s: String, suffix: String) -> bool`
- `find(s: String, needle: String) -> i64` (first byte index or `-1`)
- `split(s: String, sep: String) -> [String]`
- `join(parts: [String], sep: String) -> String`
- `replace_all(s: String, old: String, new_text: String) -> String`
- `to_upper(s: String) -> String` / `to_lower(s: String) -> String`
- `reverse(s: String) -> String`
- `parse_i64(s: String) -> Result<i64, String>`

Unlocks coverage tasks: `S02`, `S03`, `S05`–`S15`, `E01`.

### 2.2 `collections` (`stdlib/collections.jn`)
- `sort_i64(xs: [i64]) -> [i64]`
- `sort_strings(xs: [String]) -> [String]`
- `reverse_i64(xs: [i64]) -> [i64]`
- `unique_i64(xs: [i64]) -> [i64]`
- `filter_i64(xs: [i64], pred: fn(i64) -> bool) -> [i64]`
- `map_i64(xs: [i64], f: fn(i64) -> i64) -> [i64]`
- Generic `Stack<T>` / `Queue<T>` (depends on `V4-OQ-3` for generic `impl<T>` methods)

Unlocks coverage tasks: `L03`–`L15`, `M01`–`M08`, `G02`–`G05`.

### 2.3 `math` (`stdlib/math.jn` + small C11 wrappers)
- `abs_i64(x: i64) -> i64` (traps on `INT64_MIN`)
- `min_i64(a: i64, b: i64) -> i64`, `max_i64(a: i64, b: i64) -> i64`
- `sqrt(x: f64) -> f64`, `pow(base: f64, exp: f64) -> f64`, `floor(x: f64) -> f64`, `ceil(x: f64) -> f64`
- `PI` / `pi() -> f64`

### 2.4 `files` (C11 runtime `runtime/jn_fs.h/.c` + `stdlib/files.jn`)
- `read_file(path: String) -> Result<String, String>`
- `write_file(path: String, content: String) -> Result<bool, String>`
- `append_file(path: String, content: String) -> Result<bool, String>`
- `file_exists(path: String) -> bool`
- `read_line() -> Result<String, String>` (reads one line from stdin, strips trailing `\r\n` or `\n`, returns `err("EOF")` at end of input)

All file errors (missing file, permission denied, directory path) return `err(reason)` cleanly without crashing.

Unlocks coverage tasks: `E03`, `I01`–`I04`.

### 2.5 `args` (C11 runtime + `stdlib/args.jn`)
- `cli_args() -> [String]` returning arguments after `--` (e.g., `python -m compiler.cli run prog.jn -- a b` yields `["a", "b"]`).

Unlocks coverage task: `I08`.

### 2.6 `time` (C11 runtime + `stdlib/time.jn`)
- `now_ms() -> i64` (UTC Unix timestamp in milliseconds)
- `monotonic_ms() -> i64` (monotonic clock for elapsed measurements)

### 2.7 `csv` (`stdlib/csv.jn`)
- `parse_csv(text: String) -> Result<[[String]], String>` (supports quoted fields and `""` escapes)
- `format_csv(rows: [[String]]) -> String`

Unlocks coverage tasks: `I05`, `I06`.

### 2.8 `json` (`stdlib/json.jn`)
Written in JANUS using recursive `enum Json`:
- `Json.Null`, `Json.Bool(bool)`, `Json.Num(f64)`, `Json.Str(String)`, `Json.Arr([Json])`, `Json.Obj(Map<String, Json>)`
- `parse_json(text: String) -> Result<Json, String>`
- `stringify_json(value: Json) -> String`

Unlocks coverage task: `I07`.

---

## 3. C11 Runtime & Safety Rules

- `runtime/jn_fs.c` compiles with `-std=c11 -Wall -Wextra -Werror` on both Windows (MinGW/MSYS2) and Linux (`_POSIX_C_SOURCE 200809L`).
- Every file handle is closed before returning from `read_file`, `write_file`, or `append_file`.
- Every `String`, list, and `Json` value returned by stdlib is ARC-managed and must pass `check_leaks=True` (`live_allocs == 0`).
- `compiler/cli.py` passes `--` trailing arguments cleanly to the executed binary during `janus run file.jn -- arg1 arg2`.

---

## 4. Browser Playground Impact

- `strings`, `collections`, `math`, `csv`, and `json` work directly in the browser Playground once `import` resolves `stdlib/*.jn` inside Pyodide's virtual filesystem.
- `files` (`read_file`, `write_file`, `append_file`, `file_exists`) and `cli_args` will report clear errors or empty args in the browser unless backed by an in-memory sandbox (see `V4-OQ-8`).

---

## 5. Locked Design Decisions (V4-OQ-1 through V4-OQ-9)

- **V4-OQ-1 (Import syntax):** String-based: `import "strings"` (resolves `stdlib/<name>.jn`) and `import "./helpers.jn"` (resolves relative to the importing file's directory).
- **V4-OQ-2 (Module namespaces):** Qualified access: `strings.trim(s)`, with optional aliasing via `import "strings" as s`.
- **V4-OQ-3 (Generic methods):** Use free generic functions in v0.4 (no generic `impl<T>` blocks yet).
- **V4-OQ-4 (File write return type):** `write_file` and `append_file` return `Result<bool, String>` (no `()` unit type added in v0.4).
- **V4-OQ-5 (stdin line reading):** Add `read_line() -> Result<String, String>` for line-based stdin.
- **V4-OQ-6 (`cli_args`):** Return only user arguments (after `--`), excluding `argv[0]`.
- **V4-OQ-7 (JSON numbers):** `Json.Num(f64)` only.
- **V4-OQ-8 (Browser Playground files):** Back `files` with a temporary in-memory Pyodide virtual filesystem so `stdlib/files` and `examples/todo.jn` run in the Playground.
- **V4-OQ-9 (`examples/todo.jn`):** Commands `add`, `list`, `done <id>`, `delete <id>`, persisted as JSON via `stdlib/json` and `stdlib/files`.
