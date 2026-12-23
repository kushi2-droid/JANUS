# JANUS Progress

## Current Status

- **Phase:** v0.2 spec draft (awaiting owner approval before coding v0.2)
- **Active Milestone:** Approve `docs/JANUS_SPEC_V0_2.md` & `docs/MEMORY_MODEL.md` (V2-OQ-1 through V2-OQ-10)
- **Coverage Score:** 0 / 100 automated (`janus coverage` harness not built yet; frozen list in `tests/coverage/COVERAGE_TASKS.md`)
- **Latest Tag:** `v0.1` (`bbbdf67`), pushed to `https://github.com/kushi2-droid/JANUS`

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
| v0.2-01 | ARC & weak-ref C11 runtime (`runtime/jn_arc.h`, `runtime/jn_arc.c`) + allocation/free counters | Retain/release, weak upgrade while alive, destroy at strong=0, free header at strong=0 & weak=0, `live_allocs == 0` | Upgrading dead weak ref returns `NULL`; parent/child strong-weak cycle leaves `live_allocs == 0` (no double drop) | Pending |
| v0.2-02 | ARC-managed `String` runtime (create, concat, len, eq, format `i64`/`bool`) | String creation, concat, equality, `len`, formatting, zero leaks | Null/invalid UTF-8 edge handled cleanly; repeated concat leaves `live_allocs == 0` | Pending |
| v0.2-03 | ARC-managed lists `[T]` runtime (checked index read/write, `push`, `pop`, `len`, drop callback) | Dynamic growth, push/pop, read/write, nested element release, zero leaks | Out-of-bounds index and `pop` on empty list trap with stderr message and exit code `1` | Pending |
| v0.2-04 | Terminal input & timing runtime (`term_init`/`term_restore`, `read_key`, `sleep_ms`, `clear_screen`, `print_at`) | Compiles cleanly with `-std=c11 -Wall -Wextra -Werror`; `sleep_ms(0)` and `print_at` run cleanly | `sleep_ms(-1)` and negative coordinates trap cleanly | Pending |
| v0.2-05 | Lexer & Parser updates (functions, `struct`, `return`, `for`, `in`, `break`, `continue`, `weak`, `[T]`, `.`, logical ops, interpolation `"{expr}"`) | Parses functions, structs, lists, `for` loops, interpolation segments, and `weak` types | Unclosed `{` in interpolation, `break`/`continue` syntax errors, missing `:` in struct literal fail cleanly | Pending |
| v0.2-06 | Type checker updates (two-pass top-level symbols, functions, structs, `[T]`, `String`, `weak`, loop control, mutability) | Validates recursion, forward calls, struct fields, list ops, interpolation types, weak upgrade | Missing `return`, `break` outside loop, wrong field name, mismatched list element type, assigning to immutable binding fail with fix messages | Pending |
| v0.2-07 | C11 emitter ARC lowering (structs, `String`, interpolation, lists, functions, scope exit, reassignment, self-assignment, early `return`, `break`, `continue`) | Generated C compiles cleanly with `-std=c11 -Wall -Wextra -Werror`; zero leaks across all scenarios | Self-assignment (`x = x`), early `return`, `break`, `continue`, and strong/weak cycle produce `live_allocs == 0` | Pending |
| v0.2-08 | Coverage harness (`janus coverage`) & initial v0.2 coverage programs | Runs eligible frozen tasks in `tests/coverage/` and prints score by area | Failing task reports clearly without altering/weakening the task | Pending |
| v0.2-09 | v0.2 Milestone: Terminal Snake (`games/snake.jn`) & wrap-up | Snake compiles cleanly with `-std=c11 -Wall -Wextra -Werror`, passes headless tick/logic leak test, and plays in terminal; tag `v0.2` | Clean exit on quit key (`q`) with terminal restored and `live_allocs == 0` | Pending |

## Known Bugs

None.
