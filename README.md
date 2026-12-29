# JANUS

JANUS is a small, statically typed programming language that compiles to portable C11. The compiler frontend is written in Python 3 (standard library only), and the runtime is C11 compiled with `-std=c11 -Wall -Wextra -Werror`.

## Try it in the browser

Open the **[JANUS Playground](https://kushi2-droid.github.io/JANUS/)** on GitHub Pages.

- Runs the real JANUS lexer, parser, monomorphizer, type checker, and C11 emitter inside a Pyodide Web Worker.
- Includes a 14-lesson **Learn JANUS** guide next to the editor (a separate tab on phones).
- Shows `Output` alongside the `Generated C11` tab, with `Stop` and a 10-second timeout for long loops.
- Because GitHub Pages is static-only, browser execution uses the AST runner in `web/runner.py` with matching checked `i64` arithmetic, bounds checks, and reference-count semantics. Copy the **Generated C11** tab or use the local CLI to compile native binaries.

Every push to `main` runs `scripts/verify_web_examples.py` in GitHub Actions against both native GCC and `web/runner.py`, and blocks deployment if any example fails.

## Example

```janus
fn main() {
    let city = "Lisbon"
    print("Hello from JANUS.")
    print("Next stop: {city}")
}
```

Statements end at a newline (no semicolons), blocks use `{ ... }`, variables are immutable by default (`let` / `let mut`), and comments start with `//`.

## Run locally

Requirements:
- Python 3.12 or newer (no third-party packages required)
- GCC or Clang with `-std=c11` support (GCC is preferred when both are installed)

```bash
git clone https://github.com/kushi2-droid/JANUS.git
cd JANUS

# Compile and run a program
python3 -m compiler.cli run web/examples/01_hello_world.jn
python3 -m compiler.cli run examples/guessing_game.jn
python3 -m compiler.cli run games/snake.jn
python3 -m compiler.cli run examples/expr_eval.jn

# Build a native executable
python3 -m compiler.cli build examples/expr_eval.jn -o expr_eval

# Run the v0.4 JSON-backed to-do manager with CLI arguments
python3 -m compiler.cli run examples/todo.jn -- add "Buy milk"
python3 -m compiler.cli run examples/todo.jn -- list

# Run the coverage suite (with ARC leak checks)
python3 -m compiler.cli coverage

# Run compiler and runtime tests
python3 -m unittest discover -s tests -v

# Verify all Playground and lesson examples (native GCC + browser runner)
python3 scripts/verify_web_examples.py
```

On Windows, replace `python3` with `python`.

## What works today (v0.4)

- **Types:** `i64` (checked overflow and division by zero), `f64` (decimal point required, IEEE-754 division), `char`, `bool`, `String` (UTF-8 with `{expr}` interpolation), lists `[T]`, `Map<K, V>`, and `Set<T>`.
- **Control flow:** `if` / `else if` / `else` (`} else {` on the same line for braced blocks; optional braces for single-statement branches with standard dangling-`else`), `and` / `or` / `not`, `while`, `for i in start..end`, `for item in list`, `break`, and `continue`.
- **Modules and stdlib:** `import "strings"`, `import "./helpers.jn"`, and `import "strings" as s` with qualified access (`strings.trim`, `json.Json.Num`). Standard library modules in `stdlib/`: `strings`, `collections` (including free generic `Stack<T>` and `Queue<T>`), `math`, `files`, `args`, `time`, `csv`, and `json`.
- **Functions and abstraction:** top-level forward calls and recursion, `struct` (comma-separated in literals, one field per line in declarations), recursive `enum` with exhaustive `match`, `T?` optionals, `Result<T, E>` with postfix `?`, `impl` methods (`self` / `mut self`), `interface` dynamic dispatch, generic functions and struct literals (`fn f<T>`, `Box<T> { ... }`), and closures (`|x: i64| x * 2`).
- **Memory:** single-threaded automatic reference counting (ARC) with `weak` references (`none`, `is_alive`, `weak_upgrade`, `weak_get`) and a non-recursive worklist drop so long chains do not overflow the C stack.
- **Diagnostics:** compile errors report `file:line:col`, the problem, and a suggested fix when clear. Generated C uses disjoint prefixes (`jn_u_*`, `jn_uf_*`, `jn_um_*`, `jn_ut_*`, `jn_tmp_*`) to avoid collisions with C keywords, temporaries, or the runtime.

Current test status: **72/72** unit/integration/regression tests passing, **19/19** Playground/lesson examples verified on Linux GCC and the browser runner, and **94/100** frozen coverage tasks passing with leak checking enabled (every area except Threads and networking scores 80%–100%).

## Current limits

- No C interop or 2D game library yet (planned for v0.5).
- No threads, networking, manual allocators, or `unsafe` blocks.
- Generic interfaces and generic `impl<T>` method blocks are not supported yet.
- Variable shadowing within the same function is forbidden, integer literals are decimal only (no underscores or `0x` hex), and expression/block/type nesting is capped at 64 levels.
- In the browser Playground, file I/O uses a temporary in-memory Pyodide filesystem, and live terminal functions (`term_init`, `term_restore`, `read_key`) only work locally (`games/snake.jn`).

## Repository layout

```text
compiler/                 Python 3 frontend, monomorphizer, checker, C11 emitter, CLI
runtime/                  C11 runtime (checked math, ARC, String, List, Map/Set, terminal)
web/                      GitHub Pages Playground, Pyodide worker, 14-lesson guide
web/examples/             Standalone .jn lesson and playground examples with .out/.err/.in
scripts/                  CI verification script (native GCC + web/runner.py)
examples/                 Milestone programs (guessing_game.jn, expr_eval.jn)
games/                    Terminal Snake (snake.jn)
tests/                    Unit, integration, regression, and 100-task coverage suite
docs/                     Language specs, memory model, progress log, and complete guide
.github/workflows/        GitHub Pages build, example verification, and deploy workflow
```

## Documentation

- [docs/JANUS_COMPLETE_GUIDE.md](docs/JANUS_COMPLETE_GUIDE.md) — walkthrough of pre-v0.1 through v0.3 with diagrams
- [docs/JANUS_LANGUAGE_SPEC.md](docs/JANUS_LANGUAGE_SPEC.md) — v0.1 core spec
- [docs/JANUS_SPEC_V0_2.md](docs/JANUS_SPEC_V0_2.md) — v0.2 spec (ARC, collections, loops, terminal I/O)
- [docs/JANUS_SPEC_V0_3.md](docs/JANUS_SPEC_V0_3.md) — v0.3 spec (`f64`, `char`, `enum`/`match`, `Result`, interfaces, generics, closures, `Map`/`Set`)
- [docs/JANUS_SPEC_V0_4.md](docs/JANUS_SPEC_V0_4.md) — v0.4 spec (imports, multi-file, stdlib, files, CSV, JSON, time, args, to-do manager)
- [docs/JANUS_SPEC_V0_5.md](docs/JANUS_SPEC_V0_5.md) — v0.5 draft spec (C interop and `game` module over raylib)
- [docs/MEMORY_MODEL.md](docs/MEMORY_MODEL.md) — two-phase ARC teardown and weak-reference rules
- [docs/PROGRESS.md](docs/PROGRESS.md) — task history, bug fixes, and open items
- [tests/coverage/COVERAGE_TASKS.md](tests/coverage/COVERAGE_TASKS.md) — frozen 100-task coverage list
