# JANUS Progress

## Current Status

- **Phase:** v0.5 in progress (`docs/JANUS_SPEC_V0_5.md` locked)
- **Active Milestone:** `v0.5-01` (`i32`, `u8`, `f32` scalar types + conversions)
- **Coverage Score:** 94 / 100 automated (`janus coverage` runs with leak checking enabled)
- **Latest Tag:** `v0.4` (preceded by `v0.3` at `7f973bb`, `v0.2` at `3b9d886`, `v0.1` at `bbbdf67`), remote: `https://github.com/kushi2-droid/JANUS`
- **Live Playground:** `https://kushi2-droid.github.io/JANUS/` (auto-deployed from `main` after `scripts/verify_web_examples.py` passes on Linux GCC)

## Completed in Pre-v0.1 Setup

- [x] Renamed `skill (1).md` to `SKILL.md`
- [x] Scaffolded empty project directories: `docs/`, `compiler/`, `runtime/`, `stdlib/`, `tests/coverage/`, `examples/`, `games/`
- [x] Frozen `tests/coverage/COVERAGE_TASKS.md` (100 tasks matching exact area counts in `SKILL.md`)
- [x] Approved & locked `docs/JANUS_LANGUAGE_SPEC.md` (v0.1 spec + OQ-1 through OQ-9)
- [x] Detected toolchain: Python 3.12.10, GCC 16.1.0 (`c:\msys64\ucrt64\bin\gcc.exe`), `clang` not installed

## v0.1 Task-by-Task Plan

> Rule from `SKILL.md`: For each task, add a **passing** and a **failing** test, implement, run all tests, show the real output, explain, and commit.

| Task | Scope | Passing Test | Failing Test | Status |
| --- | --- | --- | --- | --- |
| v0.1-01 | Diagnostics module & CLI skeleton (`janus run` / `janus build`) | Print formatted `file:line:col: error: ...` and return non-zero exit code without traceback | Missing source file or unsupported extension produces clean CLI diagnostic (no Python traceback) | Done |
| v0.1-02 | C11 runtime (`runtime/jn_runtime.h`, `runtime/jn_runtime.c`) compiled with `-std=c11 -Wall -Wextra -Werror` | Checked `i64` add/sub/mul/neg/div/mod produce exact results; `print`, `read_int`, `random` work in a small C test | Checked overflow (`INT64_MAX + 1`, `INT64_MIN * -1`), division by zero, and modulo by zero trap cleanly with exit code `1` | Done |
| v0.1-03 | Lexer (`compiler/lexer.py`) | Tokenizes keywords, identifiers, `i64`/`bool`/string literals, operators, `//` comments, CRLF/LF newlines, and braces | Unterminated string literal, unknown character, or `;` produces `file:line:col` lexer error | Done |
| v0.1-04 | AST & Parser (`compiler/ast_nodes.py`, `compiler/parser.py`) | Parses `fn main()`, `let`/`let mut`, assignments, expressions with precedence, `if`/`else if`/`else`, `while`, and calls | Missing closing `}`, missing condition, or malformed expression produces `file:line:col` parser error | Done |
| v0.1-05 | Type checker & mutability/scope analyzer (`compiler/checker.py`) | Checks valid v0.1 programs including type inference, annotations, `i64`/`bool` operators, `print`, `read_int`, `random` | Assigning to immutable `let`, undeclared variable, type mismatch (`if 1 { }`), or wrong arg count to `random` fails with clear fix message | Done |
| v0.1-06 | C11 emitter (`compiler/emitter.py`) | Emits clean `-std=c11 -Wall -Wextra -Werror` code with `jn_` prefixing and left-to-right sequenced temporaries | Program with C keyword as JANUS identifier or nested side-effecting calls does not collide or depend on C evaluation order | Done |
| v0.1-07 | End-to-end compile & run pipeline (`compiler/cli.py`) | Compiles and runs arithmetic, `if`/`else if`/`else`, `while`, `print`, `read_int`, and `random` programs | Invalid `.jn` input fails at compile stage with clean diagnostic; runtime divide-by-zero traps with exit code `1` | Done |
| v0.1-08 | v0.1 Milestone: Number-guessing game (`examples/guessing_game.jn`) | Guessing game compiles cleanly with `-std=c11 -Wall -Wextra -Werror` and completes with scripted stdin guesses (`Too low` / `Too high` / `Correct!`) | Out-of-bounds or invalid `read_int` input fails cleanly with runtime diagnostic (no crash/UB) | Done |
| v0.1-09 | Version wrap-up | All v0.1 tests pass; real test output recorded; coverage score reported; git tag `v0.1` created | Confirm zero regressions against previous passing/failing tests | Done |

## Locked Decisions (OQ-1 through OQ-9)

All open questions were resolved before v0.1 implementation; see `docs/JANUS_LANGUAGE_SPEC.md` Section 12:
1. **OQ-1 (String escapes):** `\n`, `\t`, `\r`, `\\`, `\"` only; unknown escapes rejected at compile time.
2. **OQ-2 (Integer literals):** Decimal digits only; unary `-` on `9223372036854775808` special-cased for `INT64_MIN`.
3. **OQ-3 (`print`):** Single argument (`i64`, `bool`, or string literal), newline-terminated, `bool` printed as `true`/`false`.
4. **OQ-4 (`read_int`):** Traps with stderr message and exit code `1` on EOF, non-integer, or out-of-range input.
5. **OQ-5 (Logical operators & unary `+`):** Omitted in v0.1 (logical operator spelling to be decided in v0.2).
6. **OQ-6 (`random(min, max)`):** Inclusive `[min, max]`, traps if `min > max`, seeded automatically at startup.
7. **OQ-7 (Shadowing):** Forbidden within the same function in v0.1.
8. **OQ-8 (`else` placement):** `} else {` required on the same line.
9. **OQ-9 (Windows C compiler):** Prefer `gcc` (GCC 16.1.0 MSYS2 UCRT64 detected); keep C11 compatible with both `gcc` and `clang` under `-std=c11 -Wall -Wextra -Werror`.

## v0.2 Task-by-Task Plan (Pending Spec Approval)

| Task | Scope | Passing Test | Failing Test | Status |
| --- | --- | --- | --- | --- |
| v0.2-01 | ARC & weak-ref C11 runtime (`runtime/jn_arc.h`, `runtime/jn_arc.c`) + allocation/free counters | Retain/release, weak upgrade while alive, destroy at strong=0, free header at strong=0 & weak=0, `live_allocs == 0` | Upgrading dead weak ref returns `NULL`; parent/child strong-weak cycle leaves `live_allocs == 0` (no double drop) | Done |
| v0.2-02 | ARC-managed `String` runtime (create, concat, len, eq, format `i64`/`bool`) | String creation, concat, equality, `len`, formatting, zero leaks | Null/invalid UTF-8 edge handled cleanly; repeated concat leaves `live_allocs == 0` | Done |
| v0.2-03 | ARC-managed lists `[T]` runtime (checked index read/write, `push`, `pop`, `len`, drop callback) | Dynamic growth, push/pop, read/write, nested element release, zero leaks | Out-of-bounds index and `pop` on empty list trap with stderr message and exit code `1` | Done |
| v0.2-04 | Terminal input & timing runtime (`term_init`/`term_restore`, `read_key`, `sleep_ms`, `clear_screen`, `print_at`) | Compiles cleanly with `-std=c11 -Wall -Wextra -Werror`; `sleep_ms(0)` and `print_at` run cleanly | `sleep_ms(-1)` and negative coordinates trap cleanly | Done |
| v0.2-05 | Lexer & Parser updates (functions, `struct`, `return`, `for`, `in`, `break`, `continue`, `weak`, `[T]`, `.`, logical ops, interpolation `"{expr}"`) | Parses functions, structs, lists, `for` loops, interpolation segments, and `weak` types | Unclosed `{` in interpolation, `break`/`continue` syntax errors, missing `:` in struct literal fail cleanly | Done |
| v0.2-06 | Type checker updates (two-pass top-level symbols, functions, structs, `[T]`, `String`, `weak`, loop control, mutability) | Validates recursion, forward calls, struct fields, list ops, interpolation types, weak upgrade | Missing `return`, `break` outside loop, wrong field name, mismatched list element type, assigning to immutable binding fail with fix messages | Done |
| v0.2-07 | C11 emitter ARC lowering (structs, `String`, interpolation, lists, functions, scope exit, reassignment, self-assignment, early `return`, `break`, `continue`) | Generated C compiles cleanly with `-std=c11 -Wall -Wextra -Werror`; zero leaks across all scenarios | Self-assignment (`x = x`), early `return`, `break`, `continue`, and strong/weak cycle produce `live_allocs == 0` | Done |
| v0.2-08 | Coverage harness (`janus coverage`) & initial v0.2 coverage programs | Runs eligible frozen tasks in `tests/coverage/` and prints score by area (`6/100` passing) | Failing task reports clearly without altering/weakening the task | Done |
| v0.2-09 | v0.2 Milestone: Terminal Snake (`games/snake.jn`) & wrap-up | Snake compiles cleanly with `-std=c11 -Wall -Wextra -Werror`, passes headless tick/logic leak test (`live_allocs == 0`); tag `v0.2` | Clean exit with terminal restored and `live_allocs == 0` | Done |

## v0.3 Task-by-Task Plan (Pending Spec Approval)

| Task | Scope | Passing Test | Failing Test | Status |
| --- | --- | --- | --- | --- |
| v0.3-01 | `f64` & `char` runtime helpers + lexer/parser/checker/emitter | Decimal arithmetic, conversions, `char` literals, `char_at`, formatting in `print`/interpolation | Out-of-bounds `char_at`, implicit `i64`+`f64` mix, invalid `char` literal fail cleanly | Done |
| v0.3-02 | `enum` (ARC-managed, recursive) & exhaustive `match` | Recursive AST enum, unit/payload variants, match as expression and statement, `live_allocs == 0` | Non-exhaustive `match`, wrong payload arity, mismatched arm types fail with fix message | Done |
| v0.3-03 | Optionals `T?`, `none`, `Result<T, E>`, `ok`/`err`, `?` propagation, `weak_upgrade` | `match` on `T?` / `Result`, `?` unwraps and propagates early return with `live_allocs == 0` | Using `?` in incompatible function or unwrapping `none`/`err` fails cleanly | Done |
| v0.3-04 | `Map<K, V>` & `Set<T>` C11 hash-table runtime (`runtime/jn_map.h/.c`) + compiler wiring | Insert/lookup/update/remove/keys/items for `i64`/`String` keys, `live_allocs == 0` | Mutating immutable map/set fails at compile time; bad key type rejected | Done |
| v0.3-05 | Methods (`impl Type`) & Interfaces (`interface`, `impl I for T`, fat-pointer dispatch) | Method calls, heterogeneous `[Shape]` interface list dispatch, `live_allocs == 0` | Missing interface method or wrong method signature fails at compile time | Done |
| v0.3-06 | Generics (`<T>` monomorphization) for functions & structs | Generic `swap`, `Stack<T>`, `Queue<T>` instantiated for `i64` and `String`, `live_allocs == 0` | Wrong type argument count or mismatched generic argument fails cleanly | Done |
| v0.3-07 | Closures (ARC environment capture) + higher-order `filter`/`map` | Capturing locals, passing closures to functions, returning closures, `live_allocs == 0` | Wrong closure parameter/return type fails with clear error | Done |
| v0.3-08 | Coverage expansion for v0.3-unlocked tasks | Added 11 new programs (`F03`, `F04`, `S01`, `S03`, `S04`, `L01`, `L02`, `T05`, `T09`, `E02`, `E04`); score **17 / 100** | Zero weakened tasks; all pass with `live_allocs == 0` | Done |
| v0.3-09 | v0.3 Milestone: Expression Evaluator (`examples/expr_eval.jn`) & tag `v0.3` | Evaluates arithmetic with precedence, parens, unary `-`, floats, and `live_allocs == 0` | Syntax error / div-by-zero / mismatched paren returns clean `err(...)` | Done |

## Post-v0.3 Bug-Fix Pass

| Bug | Fix | Commit | Regression Test | Status |
| --- | --- | --- | --- | --- |
| 1 | Defined `#define _POSIX_C_SOURCE 200809L` under `#ifndef _WIN32` before all includes in `runtime/jn_term.c` so `nanosleep` is visible under `-std=c11` on Linux | `b541a38` | `test_posix_feature_test_macro_before_includes` | Fixed (Windows verified; Linux build not executed locally — WSL not installed) |
| 2 | Added `_push_temp_scope` / `_track_temp` / `_pop_temp_scope` in `compiler/emitter.py` so `?` releases already-initialized partial temps (structs, calls, lists, concat, interpolation, method calls, index/field assign) | `87201b1` | `test_bug2_no_leak_on_try_in_partial_expressions` | Fixed (`live_allocs == 0`) |
| 3 | Replaced recursive `jn_arc_release` with an iterative trampoline worklist in `runtime/jn_arc.c` (covers structs, enums, lists, maps, sets, closures, interfaces) | `069ef36` | `test_bug3_non_recursive_drop_million_nodes` | Fixed (1M nodes, `live_allocs == 0`) |
| 4 | Registered nested `let`, `for`, and `match` arm bindings as closure locals in `compiler/checker.py` so they are never misclassified as captures | `a7c933b` | `test_bug4_closure_nested_locals_for_and_match_not_captured` | Fixed |
| 5 | Stored declared closure signatures in `CheckResult.closure_call_types` and coerced arguments at closure call sites in `compiler/emitter.py` | `d7347c5` | `test_bug5_closure_argument_coercion` | Fixed (`i64 -> i64?`, `Tag -> Label`) |
| 6 | Separated C symbol namespaces: runtime `jn_*`, temps/helpers `jn_tmp_*` / `jn_opt_*` / etc., user vars/fields `jn_u_*`, user free fns `jn_uf_*`, user methods `jn_um_*`, user types `jn_ut_*` | `a8fef69` | `test_bug6_no_name_collisions_with_temps_or_runtime` | Fixed |
| 7 | Escaped `?` as `\?` in `_c_string_literal` in `compiler/emitter.py` to prevent C11 trigraph conversion under `-Werror=trigraphs` | `ea2b30e` | `test_bug7_trigraph_question_mark_escaped` | Fixed |
| 8 | Added `MAX_EXPR_DEPTH = 64` guard in `Parser._parse_expr` (`compiler/parser.py`) to report a `JanusError` diagnostic instead of Python `RecursionError` | `c5bd4d2` | `test_bug8_deeply_nested_parentheses_report_diagnostic` | Fixed |
| 9 | Fixed wildcard-only `match` (`match x { _ => 99 }`) emitting `else {` with no `if` and unused `jn_tmp_0` under `-Werror=unused-variable` in `compiler/emitter.py` | `c60cb15` | `test_wildcard_only_match_compiles_and_runs` | Fixed |
| 10 | Added `MAX_BLOCK_DEPTH = 64` and `MAX_TYPE_DEPTH = 64` guards in `compiler/parser.py` so deep blocks and types report `JanusError` instead of `RecursionError` | `c60cb15` | `test_deeply_nested_blocks_report_diagnostic`, `test_deeply_nested_types_report_diagnostic` | Fixed |
| 11 | Guarded `b->len == SIZE_MAX` before `SIZE_MAX - b->len - 1U` in `runtime/jn_string.c` | `c60cb15` | Code audit + full runtime suite | Fixed |

## Post-v0.3 Compiler Upgrades

| Upgrade | Summary | Tests | Status |
| --- | --- | --- | --- |
| Generic struct literals | Added `type_args` on `StructLit`, balanced `<...>{` parsing in `compiler/parser.py`, monomorphization in `compiler/monomorph.py`, and leftover `type_args` check in `compiler/checker.py` so `Box<i64> { value: 42 }`, `Pair<A, B> { ... }`, and `wrap<T>` work with zero leaks | `tests/test_v03_upgrades.py` (passing + failing) | Done |
| Braceless single-statement `if` / `else` | Made `{ ... }` optional for single-statement `if` / `else if` / `else` branches (same-line or multi-line), binding `else` to the nearest preceding `if` (dangling-else) while keeping braced `} else {` on the same line | `tests/test_parser.py` (passing + failing + e2e) | Done |
| `weak` `none` support | Allowed `none` for `WeakTypeVal` in `compiler/checker.py`, emitted `NULL` in `compiler/emitter.py`, and handled `_WeakVal(None)` in `web/runner.py` (`is_alive` -> `false`, `weak_upgrade` -> `none`, `weak_get` traps cleanly) | `tests/test_v03_upgrades.py` (passing + failing) | Done |
| v0.4 Spec | Locked `docs/JANUS_SPEC_V0_4.md` with `V4-OQ-1`..`V4-OQ-9` | Approved | Locked |

## v0.4 Task-by-Task Plan

| Task | Scope | Passing Test | Failing Test | Status |
| --- | --- | --- | --- | --- |
| v0.4-01 | C11 OS I/O & math runtime (`runtime/jn_fs.h/.c`, math helpers in `runtime/jn_runtime.h/.c`) | Read/write/append/exists, `read_line`, `cli_args`, `now_ms`/`monotonic_ms`, `sqrt`/`pow`/`floor`/`ceil`/`abs_i64` with zero leaks | Missing file, EOF on `read_line`, `abs_i64(INT64_MIN)` trap/err cleanly | Done |
| v0.4-02 | `import` syntax & multi-file loader (`compiler/lexer.py`, `parser.py`, `ast_nodes.py`, `modules.py`) | `import "strings"`, `import "./helpers.jn"`, `import "strings" as s` with qualified calls/types/enums | Missing module, circular import, unknown module alias report `JanusError` | Done |
| v0.4-03 | Wire v0.4 built-ins into `checker.py`, `emitter.py`, `cli.py`, and `web/runner.py` (Pyodide in-memory FS) | `run prog.jn -- a b` passes user args; `-lm` links on POSIX; `read_file`/`write_file` return `Result` with zero leaks | Wrong arg types/counts fail at compile time; missing file returns `err(...)` | Done |
| v0.4-04 | `stdlib/`: `strings.jn`, `collections.jn`, `math.jn`, `files.jn`, `args.jn`, `time.jn` | All module helpers pass native C11 + leak checks | Bad `parse_i64`, missing file return `err(...)` | Done |
| v0.4-05 | `stdlib/`: `csv.jn` and `json.jn` (`Json.Num(f64)`) | RFC-style CSV round-trip; JSON parse/stringify round-trip with nested objects/arrays and zero leaks | Malformed CSV quotes and malformed JSON return `err(...)` | Done |
| v0.4-06 | Expand `tests/coverage/` for v0.4-unlocked tasks | 19 new coverage programs pass with `check_leaks=True` (**36 / 100**) | Zero weakened/altered frozen tasks | Done |
| v0.4-07 | Milestone `examples/todo.jn` (JSON-backed: `add`, `list`, `done`, `delete`) | Full CRUD cycle persisted across runs with zero leaks (native + browser FS) | Invalid command or unknown ID prints clear error message | Done |
| v0.4-08 | Update Playground (`web/`), `README.md`, `docs/PROGRESS.md`, verify all tests & tag `v0.4` | Full suite, web examples, coverage report all green | Zero regressions or compiler warnings | Done |

## v0.5 Task-by-Task Plan

| Task | Scope | Passing Test | Failing Test | Status |
| --- | --- | --- | --- | --- |
| v0.5-01 | Scalar types `i32`, `u8`, `f32` + explicit conversions (`to_i32`, `to_u8`, `to_f32`, `to_i64`, `to_f64`) | Arithmetic, comparisons, `print`, interpolation, conversions (zero leaks) | Out-of-range `to_u8`/`to_i32` trap; implicit mixing rejected | In progress |
| v0.5-02 | `extern fn`, `unsafe { ... }`, and `--include` / `--link` CLI flags | Calling a C function from JANUS inside `unsafe { ... }` with `--include` / `--link` | Calling `extern fn` outside `unsafe` fails with `JanusError` | Pending |
| v0.5-03 | `runtime/jn_game.h` + `runtime/jn_game.c` (raylib + `-DJN_GAME_HEADLESS` stub) | Compiles `-std=c11 -Wall -Wextra -Werror` headless + raylib (if installed); zero leaks | Missing texture/sound returns `err(...)` cleanly | Pending |
| v0.5-04 | Wire `game` built-ins & write `stdlib/game.jn` (`struct Color { r: u8, g: u8, b: u8, a: u8 }`) | Safe JANUS wrapper calls compile and run headless with zero leaks | Bad arg types fail at compile time | Pending |
| v0.5-05 | Milestone `games/pong.jn` (paddle/ball physics, score, reset, sound hooks) | Headless smoke test runs physics/score/reset cleanly with zero leaks; raylib live build when available | Clean exit on window close / frame limit | Pending |
| v0.5-06 | Update `README.md`, CI headless check, `docs/PROGRESS.md`, tag `v0.5`, and push | Full suite + headless `jn_game.c` check + CI green | Zero warnings or regressions | Pending |

## Known Bugs & Open Items

- **v0.4 spec:** Locked and implemented (`docs/JANUS_SPEC_V0_4.md`).
- **v0.5 spec draft:** Wrote `docs/JANUS_SPEC_V0_5.md` (C interop `extern fn`/`unsafe` + `game` module over `raylib`). Waiting on owner answers to `V5-OQ-1` through `V5-OQ-7`. Note: `raylib.h` is not yet installed on this Windows host.
- **Coverage:** **94 / 100 (94.0%)** with `check_leaks=True` — **Basics 15/15, Functions 10/10, Strings 15/15, Lists 15/15, Maps & Sets 8/8, Structs/Enums/Methods/Interfaces 10/10, Generics & Closures 5/5, Errors 4/4, Files & Input 8/8, Games & Projects 4/5 (80%)**, Threads & Networking 0/5.
- **Deterministic JSON:** `stdlib/json.jn` now sorts object keys in `stringify_object` (fixes hash-order sensitivity in `I07`).
- **Coverage runner upgrade:** `compiler/coverage.py` now supports optional `<ID>.args` and runs binaries with `cwd=tmp`.
- **Generic `impl<T>` & generic interfaces:** Not implemented yet.
- **Linux runtime compile verification:** `runtime/jn_term.c` and `runtime/jn_fs.c` compile cleanly in Linux GitHub Actions CI (`-std=c11 -Wall -Wextra -Werror -lm`) on every push to `main`.
- **Test suite:** **72 / 72** passing (`python -m unittest discover -s tests -v`), `-std=c11 -Wall -Wextra -Werror`, zero leaks; **19 / 19** web examples verified; **94 / 100** coverage tasks passing.
- **Note:** `tests/test_emitter.py` was updated in `a8fef69` to assert `jn_u_int` (matching the new collision-free user prefix `jn_u_`).
