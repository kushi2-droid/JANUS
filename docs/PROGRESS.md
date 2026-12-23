# JANUS Progress

## Current Status

- **Phase:** v0.1 implementation (all decisions locked)
- **Active Milestone:** v0.1 — Guessing game compiles and runs cleanly
- **Coverage Score:** 0 / 100 (pending v0.1 implementation)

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
| v0.1-01 | Diagnostics module & CLI skeleton (`janus run` / `janus build`) | Print formatted `file:line:col: error: ...` and return non-zero exit code without traceback | Missing source file or unsupported extension produces clean CLI diagnostic (no Python traceback) | Pending |
| v0.1-02 | C11 runtime (`runtime/jn_runtime.h`, `runtime/jn_runtime.c`) compiled with `-std=c11 -Wall -Wextra -Werror` | Checked `i64` add/sub/mul/neg/div/mod produce exact results; `print`, `read_int`, `random` work in a small C test | Checked overflow (`INT64_MAX + 1`, `INT64_MIN * -1`), division by zero, and modulo by zero trap cleanly with exit code `1` | Pending |
| v0.1-03 | Lexer (`compiler/lexer.py`) | Tokenizes keywords, identifiers, `i64`/`bool`/string literals, operators, `//` comments, CRLF/LF newlines, and braces | Unterminated string literal, unknown character, or `;` produces `file:line:col` lexer error | Pending |
| v0.1-04 | AST & Parser (`compiler/ast_nodes.py`, `compiler/parser.py`) | Parses `fn main()`, `let`/`let mut`, assignments, expressions with precedence, `if`/`else if`/`else`, `while`, and calls | Missing closing `}`, missing condition, or malformed expression produces `file:line:col` parser error | Pending |
| v0.1-05 | Type checker & mutability/scope analyzer (`compiler/checker.py`) | Checks valid v0.1 programs including type inference, annotations, `i64`/`bool` operators, `print`, `read_int`, `random` | Assigning to immutable `let`, undeclared variable, type mismatch (`if 1 { }`), or wrong arg count to `random` fails with clear fix message | Pending |
| v0.1-06 | C11 emitter (`compiler/emitter.py`) | Emits clean `-std=c11 -Wall -Wextra -Werror` code with `jn_` prefixing and left-to-right sequenced temporaries | Program with C keyword as JANUS identifier or nested side-effecting calls does not collide or depend on C evaluation order | Pending |
| v0.1-07 | End-to-end compile & run pipeline (`compiler/cli.py`) | Compiles and runs arithmetic, `if`/`else if`/`else`, `while`, `print`, `read_int`, and `random` programs | Invalid `.jn` input fails at compile stage with clean diagnostic; runtime divide-by-zero traps with exit code `1` | Pending |
| v0.1-08 | v0.1 Milestone: Number-guessing game (`examples/guessing_game.jn`) | Guessing game compiles cleanly with `-std=c11 -Wall -Wextra -Werror` and completes with scripted stdin guesses (`Too low` / `Too high` / `Correct!`) | Out-of-bounds or invalid `read_int` input fails cleanly with runtime diagnostic (no crash/UB) | Pending |
| v0.1-09 | Version wrap-up | All v0.1 tests pass; real test output recorded; coverage score reported; git tag `v0.1` created | Confirm zero regressions against previous passing/failing tests | Pending |

## Open Questions (Awaiting Owner Approval)

See `docs/JANUS_LANGUAGE_SPEC.md` Section 12 for full context:
1. **OQ-1 (String escapes):** Accept `\n`, `\t`, `\r`, `\\`, `\"` only in v0.1?
2. **OQ-2 (Integer literals):** Decimal only in v0.1 (no underscores/hex/binary)? Special-case `-92233720368546875808` (`INT64_MIN`)?
3. **OQ-3 (`print`):** Single argument (`i64`, `bool`, or string literal), always newline-terminated, `bool` printed as `true`/`false`?
4. **OQ-4 (`read_int`):** Trap with clear stderr message and exit code `1` on EOF, non-integer, or overflow?
5. **OQ-5 (Logical operators & unary `+`):** Omit in v0.1 until needed, or add a specific spelling now?
6. **OQ-6 (`random(min, max)`):** Inclusive `[min, max]`, trap if `min > max`, seed automatically at startup?
7. **OQ-7 (Shadowing):** Allow inner block to shadow outer block variable, or forbid shadowing?
8. **OQ-8 (`else` placement):** Require `} else {` on same line, or allow newline between `}` and `else`?
9. **OQ-9 (Windows C compiler):** Confirm `gcc` or `clang` to target first on this machine.

## Known Bugs

None (no compiler or runtime code exists yet).
