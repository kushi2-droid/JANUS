---

## name: janus-compiler description: Builds the JANUS programming language until it can write at least 90% of common programs, games and projects. Use for any work on the JANUS spec, compiler, runtime, memory model, standard library, tools, tests, games or docs. Do not use for unrelated projects.

# JANUS

JANUS is a new statically typed language: readable like Python, safe like Rust, low-level like C. "One language. Two levels of control."

The language is the product. Games and projects prove it works.

## Goal

The project is complete when JANUS can write at least 90% of everyday programs, from a sum or a string function up to games and projects.

"Everyday programs" means the 100-task coverage test below.

## Coverage test

| Area | Examples | Tasks |
| --- | --- | --- |
| Basics | sum, average, even or odd, tables, loops | 15 |
| Functions and recursion | factorial, Fibonacci, greatest common divisor | 10 |
| Strings | join, split, search, reverse, palindrome, convert | 15 |
| Lists | maximum, search, sort, remove duplicates, matrices | 15 |
| Maps and sets | word count, phone book, unique items | 8 |
| Structs, enums, methods, interfaces | student records, shapes, states | 10 |
| Generics and closures | stack, queue, filter, transform | 5 |
| Errors | bad input, missing file | 4 |
| Files and input | read, write, CSV, JSON, arguments | 8 |
| Games and projects | calculator, to-do manager, bank system, tic-tac-toe, 2D game | 5 |
| Threads and networking | parallel sum, fetch a page | 5 |

Rules:

* Before v0.1, list all 100 tasks in `tests/coverage/` and get the owner's approval. Then freeze the list.
* Each task has a JANUS program, input and expected output. Check games by playing them.
* A task passes only if JANUS and its standard library do the work. Hand-written C for that task does not count.
* `janus coverage` prints the score by area.
* Never remove, replace or simplify a task to raise the score.

## How to work

Do not leave stubs or TODOs. After each feature, explain it simply enough that the owner can change it.

## Decisions

Confirmed by the owner:

* Static typing, with type inference.
* Hybrid memory: automatic ARC by default, then controlled, then unsafe.
* Flexible safety policy. Unsafe code must be clearly marked.
* General-purpose and systems programming.
* Compiler language can be **both Python 3 and C (C11)**:
  * Python 3 (standard library only) may be used for the compiler frontend (lexer, parser, AST, type checker), CLI, C emitter, and test/build tooling.
  * C11 (`-std=c11 -Wall -Wextra -Werror`) may be used for the runtime, safety helpers, and any compiler passes or native components where C is a better fit.
  * Backend emits C11, compiled with GCC or Clang.

Working defaults (not yet confirmed, ask before building far beyond them):

* Graphics, input and sound through raylib.
* Source files end in `.jn`. Run with `janus run file.jn`.
* Support the owner's operating system first.

## Data types and syntax

Selected to match JANUS's theme ("readable like Python, safe like Rust, low-level like C"):

* **Blocks & statements:** Curly braces `{ ... }` for blocks. A newline ends a statement; no semicolons. Comments start with `//`.
* **Bindings & inference:** Immutable by default with `let x = 10` or `let x: i64 = 10`; mutable with `let mut count = 0`.
* **Functions:** `fn add(a: i64, b: i64) -> i64 { return a + b }`. Entry point is `fn main()`.
* **Control flow:** No parentheses required around conditions: `if x > 0 { ... } else { ... }`, `while running { ... }`. `for`, `break`, `continue` arrive in v0.2; `match` arrives in v0.3.
* **Core types by version:**
  * **v0.1:** `i64`, `bool`, string literals (plain text + `print`; no interpolation yet).
  * **v0.2:** `String` (ARC-managed), lists `[T]`, `struct`, weak references, string interpolation `"{expr}"`.
  * **v0.3:** `f64`, `char`, `enum`, optionals (`T?` with `none`), error handling (`Result<T, E>` with `?` propagation), maps, sets, methods, interfaces, generics, closures.
  * **Reserved for systems / C interop (v0.5+):** `i8`, `i16`, `i32`, `u8`, `u16`, `u32`, `u64`, `f32`, `usize`, and raw pointers inside `unsafe { ... }`.

Example (v0.1 style):

```
fn main() {
    let mut guess = 0
    let secret = random(1, 100)
    while guess != secret {
        guess = read_int()
        if guess < secret {
            print("Too low")
        } else if guess > secret {
            print("Too high")
        }
    }
    print("Correct!")
}
```

## Every session

1. Read `docs/PROGRESS.md` for the current version and next task. If it is missing, start v0.1.
2. Read the parts of `docs/JANUS_LANGUAGE_SPEC.md` the task touches.
3. Run the tests before changing anything.
4. At the end, update `docs/PROGRESS.md`: done, next, open questions, known bugs.

## Every version

1. Write the spec for its features. Get the owner's approval before coding.
2. Split it into small tasks in `docs/PROGRESS.md`.
3. For each task: add a passing and a failing test, implement, run all tests, show the real output, explain, commit.
4. Keep going through the tasks without waiting, unless the spec is silent or a decision is hard to undo.
5. Meet the "done when" line, tag the version in Git, then report to the owner.

Never delete or weaken a test to make it pass. Never claim a test passed without running it. Never invent syntax or semantics. If the spec is silent, ask.

## Project layout

```
docs/       spec, progress, memory model, decisions, testing
compiler/   lexer, parser, ast, checker, C emitter, cli (Python 3 stdlib and/or C11)
runtime/    ARC, strings, lists, checked-math helpers, platform code (C11)
stdlib/     modules, written in JANUS where possible
tests/
examples/
games/
```

Pipeline: source → lexer → parser → AST → type checker → C11 → executable.

## Roadmap to completion

| Version | Build | Done when |
| --- | --- | --- |
| v0.1 | Spec, lexer, parser, type checker, C output; `fn main`, `print`, `let`, `let mut`, `i64`, `bool`, string literals, arithmetic, `if`, `while`, `read_int`, `random` | Guessing game runs |
| v0.2 | Functions, structs, `String`, lists, `for`, `break`, `continue`, ARC with weak references, key input and timing, string interpolation | Terminal Snake plays, leak tests clean |
| v0.3 | `f64`, `char`, enums, `match`, optional values (`T?`), error handling (`Result<T, E>`), methods, interfaces, generics, closures, maps, sets | A small expression evaluator runs |
| v0.4 | Imports, multiple files; strings, collections, math, files, CSV, JSON, time, arguments | A file-based tool, such as a to-do manager, works |
| v0.5 | Calling C, then a `game` module over raylib: window, drawing, sprites, keyboard, mouse, sound | A 2D game with graphics and sound is playable |
| v0.6 | Clear errors, `janus build`, `run`, `test`; installation steps, tutorial, examples | The owner builds a new program using only the docs |

**Completion:** at least 90 of the 100 coverage tasks pass, every area except threads and networking scores at least 80%, and all other tests pass. Report the score at the end of every version.

## After completion

Ask the owner which to do: ownership and borrowing, custom allocators, `unsafe` and raw pointers, speed work, threads, LLVM, editor support, other targets.

## Compiler rules

* Errors report file, line, column, problem and, if clear, the fix. A Python traceback or native crash on invalid user code is a compiler bug.
* Keep boundaries between Python and C compiler components clean and documented. Use only the Python 3 standard library for Python code.
* Prefix user names in C output with `jn_`.
* Safe JANUS code must never cause undefined behaviour. Check overflow, division by zero and array bounds.
* Do not rely on C's evaluation order.
* Compile generated C and C runtime/compiler code with `-std=c11 -Wall -Wextra -Werror`.
* A newline ends a statement. No semicolons. Comments start with `//`.

## Memory rules

* ARC is single-threaded until threads are designed.
* Destroy at zero strong references; free the header when both counts are zero.
* Test reassignment, self-assignment, early `return`, `break` and nested objects.
* Break reference cycles with weak references.
* Count allocations and frees in tests. Use AddressSanitizer where supported.

## Reference repositories

Read these for ideas. Do not copy code without checking the repo's LICENSE and recording the source.

| Repository | Use it for |
| --- | --- |
| https://github.com/AZHenley/teenytinycompiler | A small Python compiler that emits C (v0.1) |
| https://github.com/munificent/craftinginterpreters | Scanning, parsing, scopes, errors (interpreters, not native compilers) |
| https://github.com/rui314/chibicc | Growing a compiler one small commit at a time (C) |
| https://github.com/aardappel/lobster | Static typing, Python-like syntax, compile-time reference counting |
| https://github.com/koka-lang/koka | Advanced reference counting (after completion) |
| https://github.com/TheRealMichaelWang/NoHoPython | A typed Python-like language that emits readable C |
| https://github.com/raysan5/raylib | The game library for v0.5 |