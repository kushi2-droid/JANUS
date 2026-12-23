# JANUS Programming Language — Complete Guide & Chronicle (Pre-v0.1 to v0.3)

> *"One language. Two levels of control."*
> **Readable like Python. Safe like Rust. Low-level like C.**

![JANUS Roadmap Banner](./images/janus_roadmap_banner.jpg)

<!-- PAGE 1 -->

## Page 1 — Overview, Vision & Project Snapshot

Welcome to the complete handbook and engineering history of **JANUS** from its pre-v0.1 planning gate through the tagged **v0.3** release. This guide covers both:

1. **Everything that happened so far** — every design decision, milestone, commit, bug caught, leak prevented, test result, and coverage score.
2. **How to write programs in JANUS** — complete v0.1–v0.3 syntax, types, built-ins, memory rules, safety guarantees, flowcharts, and full runnable programs.

### Project Snapshot (at Tag `v0.3`)

| Property | Value |
| --- | --- |
| Repository | `https://github.com/kushi2-droid/JANUS` |
| Current Release Tag | `v0.3` (commit `7f973bb`) |
| Previous Tags | `v0.1` (`bbbdf67`), `v0.2` (`3b9d886`) |
| Compiler Frontend | Python 3.12 (standard library only, zero external packages) |
| Backend Target | Portable C11 compiled with `-std=c11 -Wall -Wextra -Werror` |
| Host Toolchain Verified | Python 3.12.10, MSYS2 UCRT64 GCC 16.1.0 (`clang` supported as fallback) |
| Source File Extension | `.jn` |
| Memory Model | Single-threaded Automatic Reference Counting (ARC) + `weak` references |
| Safety Policy | Checked `i64` math, checked list/string bounds, zero C evaluation-order reliance |
| Automated Coverage | **17 / 100** tasks passing with `check_leaks=True` |
| Test Suite | 41 test methods across 13 test files |

### Codebase Size Summary

| Layer | Files | Approx. Lines |
| --- | --- | ---: |
| Compiler Frontend & Emitter (`compiler/`) | 10 `.py` files | 5,639 |
| C11 Runtime (`runtime/`) | 6 `.c` + 6 `.h` files | 1,411 |
| Milestone Programs (`examples/`, `games/`) | 3 `.jn` files | 349 |
| Coverage Programs (`tests/coverage/*.jn`) | 17 `.jn` files | 213 |
| Automated Tests (`tests/test_*.py`) | 13 `.py` files | 1,410 |

### Table of Contents

1. **Page 1** — Overview, Vision & Project Snapshot
2. **Page 2** — Project Chronicle: Pre-v0.1 to v0.3
3. **Page 3** — Compiler Architecture & Pipeline
4. **Page 4** — Getting Started, CLI & Diagnostics
5. **Page 5** — Lexical Rules, Literals, Operators & Evaluation Order
6. **Page 6** — Variables, Mutability, Scoping & Functions
7. **Page 7** — Control Flow (`if`, `while`, `for`, `break`, `continue`)
8. **Page 8** — Collections & Text (`String`, `[T]`, `Map<K, V>`, `Set<T>`)
9. **Page 9** — Structs, Enums, `match`, Methods & Interfaces
10. **Page 10** — Optionals (`T?`), `Result<T, E>`, `?`, Generics & Closures
11. **Page 11** — Memory Model: Two-Phase ARC & Weak References
12. **Page 12** — Milestone Programs Walkthrough (Guessing Game, Snake, Expr Eval)
13. **Page 13** — Testing, Coverage Score, Built-In Cheat Sheet & Bugs Caught
14. **Page 14** — Quick-Reference Cheat Sheet, Grammar Summary & Roadmap (`v0.4`–`v0.6`)

---

<!-- PAGE 2 -->

## Page 2 — Project Chronicle: Pre-v0.1 to v0.3

JANUS followed a strict engineering discipline defined in `SKILL.md`:
1. Never invent syntax or semantics silently — flag unclear decisions as open questions and lock them with the owner first.
2. Freeze the 100-task coverage test before `v0.1` so progress is always measured honestly.
3. For every task: add a passing and a failing test, implement, run tests, show real output, explain simply, and commit.
4. Keep every generated C file and runtime file warning-free under `-std=c11 -Wall -Wextra -Werror`.

### Evolution Flowchart

```mermaid
flowchart LR
    P0["Pre-v0.1 Gate<br/>Freeze 100 Tasks<br/>Lock OQ-1..OQ-9"] --> V1["v0.1<br/>i64, bool, if/while<br/>Checked Math<br/>Guessing Game"]
    V1 --> GH["GitHub Sync<br/>origin: kushi2-droid/JANUS<br/>.gitignore + main branch"]
    GH --> V2["v0.2<br/>ARC + weak refs<br/>String, [T], struct, for<br/>Terminal Snake + Coverage"]
    V2 --> V3["v0.3<br/>f64, char, enum/match<br/>T?, Result/?, Map/Set<br/>Interfaces, Generics, Closures<br/>Expression Evaluator"]
    V3 --> V4["v0.4 (Next)<br/>Imports, Files<br/>CSV, JSON, Args<br/>To-Do Manager"]
```

### Complete Commit History

| Commit | Milestone | Summary |
| --- | --- | --- |
| `a7a0a81` | Pre-v0.1 | Froze 100-task coverage list, v0.1 spec, and progress plan |
| `4cb6e7e` | `v0.1-01` | Structured `file:line:col` diagnostics and CLI skeleton |
| `be44fc1` | `v0.1-02` | Checked C11 math, `print`, `read_int`, `random` runtime |
| `b565f8a` | `v0.1-03` | Lexer with CRLF/LF normalization, `//` comments, escapes |
| `93d57b4` | `v0.1-04` | AST and recursive-descent parser (`INT64_MIN` special case) |
| `c1dad99` | `v0.1-05` | Static type checker, no-shadowing, and mutability enforcement |
| `266eb37` | `v0.1-06` | C11 emitter with `jn_` prefixing and sequenced temporaries |
| `bbbdf67` | `v0.1-07..09` | CLI compile/run driver, `fflush(stdout)`, guessing game, tag **`v0.1`** |
| `351bd5b` | Housekeeping | Added `.gitignore`, renamed `master` → `main`, pushed to GitHub |
| `0d8f752` | v0.2 Spec | Drafted `JANUS_SPEC_V0_2.md`, `MEMORY_MODEL.md`, task plan |
| `f59e443` | `v0.2-01` | Locked v0.2 spec + single-threaded ARC & weak-ref runtime |
| `2cd2a91` | `v0.2-02` | ARC-managed `String` runtime |
| `42e5c5f` | `v0.2-03` | ARC-managed bounds-checked generic list runtime |
| `cb3ec50` | `v0.2-04` | Terminal input, timing, and ANSI cursor runtime |
| `3c5c15e` | `v0.2-05..07` | Functions, structs, `String`, `[T]`, loops, weak refs, ARC emitter |
| `3b9d886` | `v0.2-08..09` | `coverage` runner, 6 initial tasks, Terminal Snake, tag **`v0.2`** |
| `92a496e` | Housekeeping | Updated `.gitignore` (`!tests/coverage/*.out`) and tracked fixtures |
| `600f1c8` | v0.3 Spec | Drafted `JANUS_SPEC_V0_3.md` and task plan |
| `0a949ce` | `v0.3-01` | Locked v0.3 spec + `f64` and `char` types & helpers |
| `ae9d408` | `v0.3-04` | ARC-managed `Map<K, V>` / `Set<T>` hash-table runtime |
| `7f973bb` | `v0.3-02..09` | `enum`/`match`, `T?`, `Result`/`?`, methods, interfaces, generics, closures, 11 more coverage tasks, `expr_eval.jn`, tag **`v0.3`** |

### Summary of All Locked Design Decisions (29 Total)

| Phase | IDs | Key Locked Decisions |
| --- | --- | --- |
| **v0.1** | `OQ-1`..`OQ-9` | Escapes `\n \t \r \\ \"`; decimal ints with `-92233720368546875808` special case; 1-arg newline `print`; `read_int` traps on bad/EOF input; inclusive auto-seeded `random(min, max)`; no shadowing within a function; same-line `} else {`; prefer `gcc`, compatible with `clang`. |
| **v0.2** | `V2-OQ-1`..`V2-OQ-10` | Python-style `and`/`or`/`not`; `for i in start..end` and `for item in list`; ARC-managed `struct` with `let mut` required to mutate; `weak field: Node` + `is_alive`/`weak_get`; `len`/`push`/`pop`/`xs[i]`, typed empty `[]`; `{{`/`}}` interpolation escapes, `+`, `len`, `==`; terminal Snake built-ins with `atexit` restore; two-pass forward calls & recursion; leak counters on Windows (`-lasan` missing in MSYS2 GCC 16.1.0); built `janus coverage`. |
| **v0.3** | `V3-OQ-1`..`V3-OQ-10` | Decimal point in `f64` literals, explicit `to_f64`/`to_i64`, IEEE-754 `/ 0.0`; `'a'` `char` literals + `char_at`/`is_digit`/`char_to_i64`; `enum` + exhaustive `match`; `none`, `some(v)`, `is_some`, `unwrap`, `weak_upgrade`; `ok`/`err` + `?` for `Result` and `T?`; `impl Type` with `mut self`; `interface` + fat-pointer dispatch; compile-time monomorphization `<T>`; Rust-style closures `\|x: i64\| x * 2`; `Map`/`Set` built-ins; `expr_eval.jn` returning `Result<f64, String>`. |

---

<!-- PAGE 3 -->

## Page 3 — Compiler Architecture & Pipeline

JANUS uses a clean two-language split: **Python 3 standard library** for the entire compiler frontend, analyzer, monomorphizer, C emitter, and CLI; **portable C11** for the runtime and safety helpers.

![JANUS Compiler Pipeline](./images/janus_pipeline.jpg)

### Pipeline Flowchart

```mermaid
flowchart TD
    SRC["source.jn (UTF-8)"] --> LEX["compiler/lexer.py<br/>Token stream + interpolation"]
    LEX --> PAR["compiler/parser.py<br/>Recursive-descent parser -> AST"]
    PAR --> MONO["compiler/monomorph.py<br/>Clone & specialize generic T items"]
    MONO --> CHK["compiler/checker.py<br/>2-pass types, scopes, mutability,<br/>exhaustiveness, captures"]
    CHK --> EMIT["compiler/emitter.py<br/>C11 codegen, jn_ prefix,<br/>ARC lowering, left-to-right temps"]
    EMIT --> GCC["GCC / Clang<br/>-std=c11 -Wall -Wextra -Werror"]
    RT["runtime/*.c + *.h<br/>runtime, arc, string, list, map, term"] --> GCC
    GCC --> EXE["Native Executable"]
```

### The Python / C Boundary

| Component | Language | File | Lines | Responsibility |
| --- | --- | --- | ---: | --- |
| Diagnostics | Python 3 | `compiler/diagnostics.py` | 49 | `JanusError` (`file:line:col: error: ...` + `fix:`) |
| Lexer | Python 3 | `compiler/lexer.py` | 474 | Keywords, literals, `//` comments, `"{expr}"` sub-lexing |
| AST Nodes | Python 3 | `compiler/ast_nodes.py` | 480 | Immutable dataclasses for all expressions, statements, declarations |
| Parser | Python 3 | `compiler/parser.py` | 964 | Recursive-descent parser with precedence & lookahead |
| Monomorphizer | Python 3 | `compiler/monomorph.py` | 302 | Fixed-point specialization of `<T>` structs/enums/functions |
| Type Checker | Python 3 | `compiler/checker.py` | 1,385 | Two-pass resolution, `match` exhaustiveness, `?`, captures |
| C11 Emitter | Python 3 | `compiler/emitter.py` | 1,560 | `jn_` prefixing, ARC retain/release, vtables, closures |
| CLI Driver | Python 3 | `compiler/cli.py` | 230 | `build`, `run`, `coverage`, compiler discovery (`gcc` → `clang`) |
| Coverage Runner | Python 3 | `compiler/coverage.py` | 102 | Runs `tests/coverage/*.jn` with leak checking enabled |
| Core Runtime | C11 | `runtime/jn_runtime.h/.c` | 260 | Checked `i64` math, traps, `print`, `read_int`, `random`, `f64`/`char` |
| ARC Runtime | C11 | `runtime/jn_arc.h/.c` | 171 | `JnHeader`, two-phase teardown, weak refs, leak counters |
| String Runtime | C11 | `runtime/jn_string.h/.c` | 216 | UTF-8 `JnString`, concat, len, eq, formatting, `char_at` |
| List Runtime | C11 | `runtime/jn_list.h/.c` | 168 | Bounds-checked dynamic `JnList` with ARC element hooks |
| Map/Set Runtime | C11 | `runtime/jn_map.h/.c` | 385 | Open-addressed hash table with tombstones and rehashing |
| Terminal Runtime | C11 | `runtime/jn_term.h/.c` | 211 | Non-blocking `read_key`, `sleep_ms`, ANSI cursor, `atexit` |

### Key Compiler Invariants

1. **No Python tracebacks on invalid user code.** Every lexical, syntax, type, scope, or mutability failure raises `JanusError` and prints cleanly with exit code `1`.
2. **`jn_` prefixing.** Every user identifier is emitted in C as `jn_<name>` (so naming a variable `int`, `while`, or `register` never collides with C keywords).
3. **Strict C11 warning policy.** Both generated code and runtime code compile with `-std=c11 -Wall -Wextra -Werror`.
4. **No reliance on C's evaluation order.** Binary operators, call arguments, list literals, struct initializers, and interpolation segments are hoisted into sequenced temporaries `jn_tmp_0`, `jn_tmp_1`, ... in strict left-to-right order.
5. **Mandatory leak verification.** When `check_leaks=True`, `cli.py` wraps `jn_main()` with `jn_arc_reset_counters()` and traps if `jn_arc_live_allocs() != 0` at exit.

---

<!-- PAGE 4 -->

## Page 4 — Getting Started, CLI & Diagnostics

### Prerequisites

- **Python 3.12+** (only standard library modules are used — no `pip install` needed).
- **GCC** or **Clang** supporting `-std=c11`.
  - On Windows, MSYS2 UCRT64 GCC (`c:\msys64\ucrt64\bin\gcc.exe`) is detected and preferred automatically.
  - Note: MSYS2 UCRT64 GCC 16.1.0 does not ship `libasan` (`cannot find -lasan`), so JANUS relies on its built-in allocation/free leak counters and runtime bounds checks on Windows.

### CLI Commands

```powershell
# Compile and run a JANUS program immediately
python -m compiler.cli run examples/guessing_game.jn
python -m compiler.cli run games/snake.jn
python -m compiler.cli run examples/expr_eval.jn

# Compile to a native executable
python -m compiler.cli build examples/expr_eval.jn
python -m compiler.cli build examples/expr_eval.jn -o expr_eval.exe

# Run the frozen 100-task coverage harness (with ARC leak checking)
python -m compiler.cli coverage

# Run the entire automated test suite
python -m unittest discover -s tests -v
```

### CLI Execution Flowchart

```mermaid
flowchart TD
    CMD["python -m compiler.cli cmd"] --> CHECK{"Command?"}
    CHECK -->|coverage| COV["Run tests/coverage/*.jn<br/>with check_leaks=True"]
    COV --> REPORT["Print score by area / 100"]
    CHECK -->|build / run| VAL["Validate .jn extension,<br/>file exists, valid UTF-8"]
    VAL -->|invalid| ERR["Print clean CLI error<br/>exit 1 (no traceback)"]
    VAL -->|ok| PIPE["Lexer -> Parser -> Monomorph<br/>-> TypeChecker -> CEmitter"]
    PIPE -->|JanusError| DERR["file:line:col: error: ...<br/>  fix: ... (exit 1)"]
    PIPE -->|C11 code| CC["Compile with gcc/clang<br/>-std=c11 -Wall -Wextra -Werror"]
    CC -->|build| OUT["Write executable"]
    CC -->|run| EXEC["Execute temp binary,<br/>return process exit code"]
```

### Structured Error Diagnostics

Every compile error follows the exact contract:

```text
<file>:<line>:<col>: error: <plain-language problem>
  fix: <actionable suggestion when clear>
```

Examples produced by the real compiler:

```text
semi.jn:1:10: error: semicolons are not used in JANUS
  fix: remove ';' — a newline ends a statement

bad.jn:3:2: error: cannot assign to immutable variable 'x'
  fix: change 'let x' to 'let mut x'

match.jn:6:14: error: non-exhaustive match on 'E', missing: B
  fix: add the missing arms or a '_' wildcard arm
```

Runtime safety traps print to `stderr` and exit cleanly with code `1`:

```text
runtime error: division by zero
runtime error: integer overflow in '+'
runtime error: list index out of bounds
runtime error: weak_get failed: referenced object has been destroyed
runtime error: unwrap failed: optional value is none
runtime error: read_int failed: expected an integer
runtime error: memory leak detected at program exit
```

---

<!-- PAGE 5 -->

## Page 5 — Lexical Rules, Literals, Operators & Evaluation Order

### Formatting Rules

- Source files are **UTF-8** and end in **`.jn`**.
- **Curly braces `{ ... }`** delimit blocks.
- **Newlines end statements.** There are **no semicolons** (`;` is a lexical error).
- **Comments** start with `//` and extend to the end of the line.
- Both `LF` (`\n`) and `CRLF` (`\r\n`) are accepted and normalized to a single `NEWLINE`.
- `else` must appear on the **same line** as the closing brace: `} else {` or `} else if cond {`.
- Inside `(...)`, `[...]`, and `{...}` literals, newlines are ignored so multi-line calls/lists/structs format freely.

### Keywords (v0.1 – v0.3)

```text
fn       let      mut      if       else     while    true     false
struct   return   for      in       break    continue weak     and
or       not      enum     match    none     some     ok       err
impl     interface self
```

### Built-In Primitive & Special Types

| Type | Literal Examples | Notes |
| --- | --- | --- |
| `i64` | `0`, `42`, `-9223372036854775808` | Decimal digits only; no underscores/hex yet; checked overflow & div-by-zero |
| `f64` | `3.14`, `0.0`, `-1.5` | Decimal point required; IEEE-754 arithmetic & `/ 0.0` (`inf`/`nan`) |
| `char` | `'a'`, `'\n'`, `'\''`, `'\\'` | Single Unicode scalar value; escapes: `\n`, `\t`, `\r`, `\\`, `\'` |
| `bool` | `true`, `false` | Prints as `true` / `false`; never converts implicitly to/from `i64` |
| `String` | `"hello"`, `"Score: {score}"`, `"{{ok}}"` | ARC-managed UTF-8; escapes: `\n`, `\t`, `\r`, `\\`, `\"`; `{{`/`}}` for literal braces |

### Operator Precedence (Highest to Lowest)

| Level | Operators | Associativity | Notes |
| ---: | --- | --- | --- |
| 1 | `(...)`, `f(...)`, `obj.f`, `obj.m(...)`, `xs[i]`, `x?` | Left-to-right | Postfix calls, field/method access, indexing, `?` |
| 2 | Unary `-` | Right-to-left | `i64` (checked) and `f64` (no unary `+`) |
| 3 | `*`, `/`, `%` | Left-to-right | `%` is `i64` only; `/` on `i64` traps on 0 and `INT64_MIN / -1` |
| 4 | `+`, `-` | Left-to-right | `+` also concatenates `String + String` |
| 5 | `<`, `<=`, `>`, `>=` | Left-to-right | Matching `i64`, `f64`, or `char` operands |
| 6 | `==`, `!=` | Left-to-right | Matching `i64`, `f64`, `char`, `bool`, or `String` |
| 7 | `not` | Right-to-left | Boolean negation (`bool` only) |
| 8 | `and` | Left-to-right | **Short-circuiting** logical AND |
| 9 | `or` | Left-to-right | **Short-circuiting** logical OR |

### Guaranteed Left-to-Right Evaluation

In C, the evaluation order of `f() - g()` is unspecified. JANUS **never** relies on C's order:

```janus
let diff = read_int() - read_int()
```

```mermaid
flowchart LR
    A["1. jn_tmp_0 = jn_read_int()"] --> B["2. jn_tmp_1 = jn_read_int()"]
    B --> C["3. jn_tmp_2 = jn_i64_sub(jn_tmp_0, jn_tmp_1)"]
    C --> D["4. jn_diff = jn_tmp_2"]
```

If stdin is `10` then `3`, `diff` is guaranteed to be `7` on every compiler, OS, and optimization level.

---

<!-- PAGE 6 -->

## Page 6 — Variables, Mutability, Scoping & Functions

### Immutable by Default (`let` vs `let mut`)

```janus
fn main() {
    let x = 10            // inferred i64, immutable
    let y: f64 = 2.5      // explicit type annotation, immutable
    let mut count = 0     // mutable i64
    count = count + x     // OK
    // x = 20             // COMPILE ERROR: immutable variable
    print("count={count}, y={y}")
}
```

### Scoping & No-Shadowing Rule (`OQ-7`)

- Every `{ ... }` block introduces a lexical scope.
- Variables declared inside a block disappear at its closing `}` (and any ARC values are released automatically in reverse order).
- **Shadowing inside the same function is forbidden** (including `for` loop variables and match bindings that conflict with outer locals). Different functions may freely reuse the same variable names.
- Disjoint `match` arms may reuse the same binding names (e.g., `Add(l, r)` and `Sub(l, r)`).

### Functions, Forward Calls & Recursion

```janus
fn main() {
    // Forward call works even though fib is declared below main()
    print("fib(10) = {fib(10)}")
    print("is_even(6) = {is_even(6)}")
}

fn fib(n: i64) -> i64 {
    if n <= 1 {
        return n
    }
    return fib(n - 1) + fib(n - 2)
}

// Mutual recursion supported by two-pass signature collection
fn is_even(n: i64) -> bool {
    if n == 0 {
        return true
    }
    return is_odd(n - 1)
}

fn is_odd(n: i64) -> bool {
    if n == 0 {
        return false
    }
    return is_even(n - 1)
}
```

### Two-Pass Type & Mutability Checking Flowchart

```mermaid
flowchart TD
    P1A["Pass 1a: Register type names<br/>struct, enum, interface"] --> P1B["Pass 1b: Resolve fields,<br/>enum variants, interface methods"]
    P1B --> P1C["Pass 1c: Register all fn & impl<br/>signatures (enables recursion)"]
    P1C --> P1D["Verify fn main() exists<br/>(0 params, unit return)"]
    P1D --> P2["Pass 2: Check every function<br/>and method body"]
    P2 --> RET{"Non-void fn?"}
    RET -->|yes| PATH["Verify return guaranteed<br/>on all control-flow paths"]
    RET -->|no| OK["Ready for C11 emission"]
    PATH -->|missing| ERR["Compile Error + fix suggestion"]
    PATH -->|complete| OK
```

### Rules to Remember

- Entry point is always `fn main()` (0 parameters, no return type).
- Parameters are immutable unless copied into a `let mut` local (exception: `mut self` in `impl` methods).
- Non-void functions must return a value of the declared type on every branch.
- Functions with no `-> Type` cannot return a value (`return` without an expression is allowed).

---

<!-- PAGE 7 -->

## Page 7 — Control Flow (`if`, `while`, `for`, `break`, `continue`)

### `if` / `else if` / `else`

Conditions require type `bool` and **do not require parentheses**:

```janus
fn classify(n: i64) -> String {
    if n < 0 {
        return "negative"
    } else if n == 0 {
        return "zero"
    } else {
        return "positive"
    }
}
```

Remember: `} else {` and `} else if ... {` must sit on the **same line** as `}`.

### Short-Circuiting Boolean Logic (`and`, `or`, `not`)

```janus
// Safe: division by zero is never evaluated when b == 0
if b != 0 and a / b > 2 {
    print("big quotient")
}

if is_admin or not is_locked {
    print("access allowed")
}
```

```mermaid
flowchart LR
    L["Evaluate left (a)"] --> C{"a is true?"}
    C -->|false| F["Result = false<br/>(right b SKIPPED)"]
    C -->|true| R["Evaluate right (b)<br/>Result = b"]
```

### Loops: `while`, Range `for`, and List `for`

```janus
fn main() {
    // 1. while loop
    let mut n = 3
    while n > 0 {
        print(n)
        n = n - 1
    }

    // 2. Range for loop (exclusive end: 0, 1, 2, 3, 4)
    for i in 0..5 {
        if i == 2 {
            continue
        }
        print("i={i}")
    }

    // 3. List for loop
    let words = ["alpha", "beta", "stop", "gamma"]
    for w in words {
        if w == "stop" {
            break
        }
        print(w)
    }
}
```

### Loop Exit & ARC Cleanup Flowchart

```mermaid
flowchart TD
    ENTER["Enter loop body<br/>(push loop scope base)"] --> BODY["Execute statements<br/>(declare ARC locals)"]
    BODY -->|normal end| CLN1["Release body ARC locals<br/>in reverse order"] --> NEXT["Next iteration"]
    BODY -->|continue| CLN2["Release locals down to<br/>loop scope base"] --> NEXT
    BODY -->|break| CLN3["Release locals down to<br/>loop scope base"] --> EXIT["Exit loop"]
    BODY -->|return / ?| CLN4["Release ALL active locals<br/>in current function"] --> RET["Return from function"]
```

---

<!-- PAGE 8 -->

## Page 8 — Collections & Text (`String`, `[T]`, `Map<K, V>`, `Set<T>`)

### `String`

Strings are **ARC-managed UTF-8** values. Plain string literals, interpolation, concatenation, length, equality, and character access all work out of the box.

| Operation | Example | Result Type | Notes |
| --- | --- | --- | --- |
| Literal | `"hello\n"` | `String` | Escapes: `\n`, `\t`, `\r`, `\\`, `\"` |
| Interpolation | `"score={s} {{ok}}"` | `String` | Embeds `i64`, `f64`, `char`, `bool`, `String`; `{{`/`}}` escape braces |
| Concatenation | `a + b` | `String` | Allocates new ARC `String`; originals untouched |
| Byte length | `len(s)` | `i64` | UTF-8 byte length |
| Content equality | `a == b`, `a != b` | `bool` | Compares contents, not pointer addresses |
| Character read | `char_at(s, i)` | `char` | Bounds-checked; traps on invalid index |

### Lists `[T]`

Dynamic, homogeneous, ARC-managed arrays. Every index read/write is **bounds-checked** in C11.

| Operation | Example | Mutability | Notes |
| --- | --- | --- | --- |
| Literal | `[1, 2, 3]` | — | Type inferred from first element |
| Empty literal | `let mut xs: [i64] = []` | — | Requires type annotation |
| Length | `len(xs)` | immutable ok | Returns `i64` |
| Append | `push(xs, 4)` | `let mut` required | Doubles capacity safely with overflow check |
| Pop last | `pop(xs)` | `let mut` required | Traps cleanly if list is empty |
| Read element | `xs[i]` | immutable ok | Traps if `i < 0` or `i >= len(xs)` |
| Write element | `xs[i] = 99` | `let mut` required | Retain-before-release (self-assign safe!) |
| Iterate | `for x in xs { ... }` | immutable ok | Retains each ARC element for loop body |

### `Map<K, V>` & `Set<T>`

Backed by `runtime/jn_map.c` — an ARC-managed **open-addressed hash table** with FNV-1a (for `String`) and splitmix-style mixing (for `i64`, `bool`, `char`), tombstones on delete, and automatic rehashing at 70% load factor.

```mermaid
flowchart LR
    K["Key (i64 / bool / char / String)"] --> H["hash_fn(key) & (cap - 1)"]
    H --> P{"Entry state?"}
    P -->|EMPTY| NF["Not found / insert here<br/>(or first tombstone seen)"]
    P -->|TOMBSTONE| N1["Remember tombstone,<br/>probe idx = (idx + 1) & mask"]
    P -->|OCCUPIED| EQ{"eq_fn(entry.key, key)?"}
    EQ -->|true| HIT["Found! Retain-before-release<br/>on overwrite"]
    EQ -->|false| N2["Probe idx = (idx + 1) & mask"]
```

| Built-In | Type Signature | Mutability |
| --- | --- | --- |
| `map_new()` | `-> Map<K, V>` (from annotation) | — |
| `map_set(m, k, v)` | `-> unit` | `let mut m` required |
| `map_get(m, k)` | `-> V?` | immutable ok |
| `map_has(m, k)` | `-> bool` | immutable ok |
| `map_remove(m, k)` | `-> unit` | `let mut m` required |
| `map_keys(m)` | `-> [K]` | immutable ok |
| `set_new()` | `-> Set<T>` (from annotation) | — |
| `set_add(s, e)` | `-> unit` | `let mut s` required |
| `set_has(s, e)` | `-> bool` | immutable ok |
| `set_remove(s, e)` | `-> unit` | `let mut s` required |
| `set_items(s)` | `-> [T]` | immutable ok |
| `len(m)` / `len(s)` | `-> i64` | immutable ok |

```janus
fn main() {
    let mut scores: Map<String, i64> = map_new()
    map_set(scores, "ada", 95)
    map_set(scores, "linus", 90)
    match map_get(scores, "ada") {
        some(v) => print("ada: {v}")
        none => print("not found")
    }

    let mut tags: Set<String> = set_new()
    set_add(tags, "safe")
    set_add(tags, "fast")
    set_add(tags, "safe")
    print("unique tags: {len(tags)}")
}
```

---

<!-- PAGE 9 -->

## Page 9 — Structs, Enums, `match`, Methods & Interfaces

### Structs (ARC-Managed Records)

```janus
struct Point {
    x: f64
    y: f64
}

fn main() {
    let mut p = Point { x: 1.0, y: 2.0 }
    p.x = 5.0                  // requires 'let mut p'
    print("({p.x}, {p.y})")
}
```

All fields must be initialized by name. Missing, duplicate, or unknown fields are compile-time errors.

### Recursive Enums & Exhaustive `match`

Because enum instances are ARC-managed heap objects, **recursive enums** like AST trees work directly with zero manual boxing:

```janus
enum Expr {
    Num(i64)
    Add(Expr, Expr)
    Neg(Expr)
}

fn eval(e: Expr) -> i64 {
    return match e {
        Expr.Num(n) => n
        Expr.Add(a, b) => eval(a) + eval(b)
        Expr.Neg(x) => -eval(x)
    }
}
```

```mermaid
flowchart TD
    S["Evaluate match subject<br/>(track subj_tmp on scope_stack!)"] --> TAG{"Check tag / has_value / is_ok"}
    TAG -->|Variant 0| A0["Bind fields (retained)<br/>Run arm 0<br/>Release arm 0 bindings"]
    TAG -->|Variant 1| A1["Bind fields (retained)<br/>Run arm 1<br/>Release arm 1 bindings"]
    TAG -->|wildcard _| AW["Run fallback arm"]
    A0 --> END["Release subj_tmp<br/>(even on return / break / ?)"]
    A1 --> END
    AW --> END
```

Omitting a variant without a `_` wildcard arm is a **compile-time exhaustiveness error**.

### Methods (`impl Type`)

```janus
struct Counter {
    value: i64
}

impl Counter {
    fn get(self) -> i64 {
        return self.value
    }

    fn inc(mut self, step: i64) {
        self.value = self.value + step
    }
}

fn main() {
    let mut c = Counter { value: 0 }
    c.inc(5)                   // requires 'let mut c' because inc takes 'mut self'
    print(c.get())             // 5
}
```

### Interfaces & Dynamic Dispatch (Fat Pointers)

Interfaces let different structs or enums share behavior inside a single **heterogeneous list** like `[Shape]`:

```janus
interface Shape {
    fn area(self) -> f64
}

struct Rect {
    w: f64
    h: f64
}

struct Circle {
    r: f64
}

impl Shape for Rect {
    fn area(self) -> f64 {
        return self.w * self.h
    }
}

impl Shape for Circle {
    fn area(self) -> f64 {
        return 3.14 * self.r * self.r
    }
}

fn main() {
    let shapes: [Shape] = [Rect { w: 3.0, h: 4.0 }, Circle { r: 2.0 }]
    for s in shapes {
        print(s.area())        // 12, then 12.56
    }
}
```

How dynamic dispatch lowers to C11:

```mermaid
flowchart LR
    FAT["jn_iface_Shape<br/>obj: JnHeader*<br/>vt: const jn_vt_Shape*"] -->|points to| OBJ["jn_Rect / jn_Circle<br/>(ARC heap object)"]
    FAT -->|points to| VT["jn_vt_Shape_Rect / Circle<br/>{ jn_wrap_Shape_..._area }"]
    VT -->|calls| IMPL["jn_Rect__Shape__area(obj)"]
```

Retaining or releasing an interface value automatically delegates to `jn_arc_retain(w->obj)` / `jn_arc_release(w->obj)`, so heterogeneous lists clean up with zero leaks.

---

<!-- PAGE 10 -->

## Page 10 — Optionals (`T?`), `Result<T, E>`, `?`, Generics & Closures

### Optionals (`T?`)

Represent a value that may be absent without null-pointer crashes:

- `none` creates an empty `T?` (requires type context).
- Any `T` value implicitly wraps into `T?` (or explicitly via `some(v)`).
- Inspect with `match x { some(v) => ..., none => ... }`, `is_some(x) -> bool`, or `unwrap(x) -> T` (traps on `none`).
- For weak references, `weak_upgrade(w) -> T?` returns `some(obj)` if alive or `none` if destroyed.

### Error Handling (`Result<T, E>`) & Postfix `?`

```janus
fn safe_div(a: i64, b: i64) -> Result<i64, String> {
    if b == 0 {
        return err("division by zero")
    }
    return ok(a / b)
}

fn pipeline(a: i64, b: i64) -> Result<i64, String> {
    let q = safe_div(a, b)?        // early-returns err(...) if b == 0
    let r = safe_div(q, 2)?        // releases all active ARC locals on err
    return ok(r + 1)
}
```

### Postfix `?` Propagation Flowchart

```mermaid
flowchart TD
    EVAL["Evaluate operand expr<br/>-> jn_res tmp"] --> CHK{"tmp.is_ok?"}
    CHK -->|true| OK["Unwrap tmp.ok_val<br/>(ownership transferred)"]
    CHK -->|false| ERR["Build return err(tmp.err_val)<br/>(ownership transferred)"]
    ERR --> CLN["Release ALL active ARC locals<br/>in current function (reverse order)"]
    CLN --> RET["return ret_tmp"]
```

Postfix `?` also works identically on `T?` inside any function returning `U?`.

### Generics (Compile-Time Monomorphization)

`compiler/monomorph.py` clones and specializes every unique `<T>` instantiation into its own concrete C11 type and function before type checking — **zero runtime boxing**, full static type safety:

```janus
struct Box<T> {
    value: T
}

fn pick_first<T>(a: T, b: T) -> T {
    return a
}

fn main() {
    print(pick_first<i64>(10, 20))         // -> jn_pick_first__i64
    print(pick_first<String>("yes", "no")) // -> jn_pick_first__String
}
```

Because each instantiation uses `copy.deepcopy(decl)`, AST node IDs never collide across `i64` and `String` specializations.

### Closures (ARC-Captured Environments)

Closures use compact Rust-style syntax: `|x: i64| x * 2` or block form `|x: i64| -> i64 { return x * 2 }`.

```janus
fn apply_all(xs: [i64], f: fn(i64) -> i64) -> [i64] {
    let mut out: [i64] = []
    for x in xs {
        push(out, f(x))
    }
    return out
}

fn main() {
    let mult = 3
    let scaled = apply_all([1, 2, 3, 4], |n: i64| n * mult)
    for v in scaled {
        print(v)               // 3, 6, 9, 12
    }
}
```

Under the hood, every closure is a two-word struct `{ JnHeader *env; R (*call)(JnHeader *, ...); }`. Outer variables referenced inside the closure are copied (and ARC-retained if heap-managed) into a generated `jn_env_N` heap struct with its own `drop_fn`. Closures can be stored in variables, passed to higher-order functions, and returned safely without dangling references.

---

<!-- PAGE 11 -->

## Page 11 — Memory Model: Two-Phase ARC & Weak References

JANUS guarantees memory safety without a tracing garbage collector pause using **single-threaded Automatic Reference Counting (ARC)** with **two-phase teardown** and **weak references**.

![JANUS ARC Memory Model](./images/janus_arc_memory.jpg)

### Object Header (`runtime/jn_arc.h`)

```c
typedef struct JnHeader {
    size_t strong_count;
    size_t weak_count;
    JnDropFn drop_fn;   /* Releases payload & child refs when strong hits 0 */
    bool destroyed;     /* Prevents double-drop */
} JnHeader;
```

### Two-Phase Teardown State Diagram

```mermaid
stateDiagram-v2
    [*] --> Alive: jn_arc_alloc (strong=1, weak=0)
    Alive --> Alive: retain / release (strong > 0)
    Alive --> Destroying: strong reaches 0 (destroyed=true)
    Destroying --> Destroying: temporary weak pin (+1)<br/>run drop_fn(header)
    Destroying --> Tombstone: weak pin released,<br/>other weak refs remain (weak > 0)
    Destroying --> Freed: weak reaches 0
    Tombstone --> Tombstone: weak_is_alive() == false<br/>weak_upgrade() == NULL
    Tombstone --> Freed: last weak_release (weak == 0)
    Freed --> [*]
```

### Subtle Bug Prevented: The Temporary Weak Pin

Suppose `parent` (strong) owns `child` (strong), and `child` holds a `weak` reference back to `parent`. When `parent`'s strong count hits `0`:
1. Without a guard, `parent->drop_fn` releases `child`, whose `drop_fn` releases its weak ref to `parent` — freeing `parent`'s header *while `parent->drop_fn` is still executing*!
2. **JANUS's fix in `runtime/jn_arc.c`:** `jn_arc_release` calls `jn_arc_weak_retain(header)` *before* invoking `drop_fn`, and `jn_arc_weak_release(header)` *after* `drop_fn` returns. The header can **never** be freed mid-destructor.

### Reassignment & Self-Assignment Sequence

When assigning `slot = new_val` (for `x = x`, `n.field = n.field`, `xs[0] = xs[0]`, or map overwrite):

```mermaid
sequenceDiagram
    participant Expr as Evaluate RHS (new_val)
    participant Slot as Variable / Field / Slot
    participant Old as Previous Object (old_val)
    Expr->>Expr: Produce owned +1 temporary (retain FIRST)
    Slot->>Old: Save old_tmp = slot
    Slot->>Slot: Overwrite slot = new_tmp
    Slot->>Old: Release old_tmp LAST
    Note over Slot,Old: Safe even when new_val IS old_val!
```

### ARC Leak Verification Matrix (All Passing)

| Scenario | Tested In | Status |
| --- | --- | --- |
| Simple scope exit | `test_arc.py`, `test_v02.py` | `live_allocs == 0` |
| Reassignment (`x = y`) | `test_v02.py` | `live_allocs == 0` |
| Self-assignment (`x = x`, `xs[0] = xs[0]`) | `test_list.py`, `test_v02.py` | `live_allocs == 0` |
| Early `return` from nested blocks | `test_v02.py` | `live_allocs == 0` |
| `break` & `continue` inside `for`/`while` | `test_v02.py`, `test_expr_eval.py` | `live_allocs == 0` |
| `break` & `return` inside `match` arms | `test_expr_eval.py` | `live_allocs == 0` |
| `?` early propagation on `Result` & `T?` | `test_v03_features.py`, `test_expr_eval.py` | `live_allocs == 0` |
| Strong/weak parent-child cycle | `test_arc.py`, `test_v02.py` | `live_allocs == 0` |
| Nested lists of structs / interfaces / maps | `test_v03_features.py`, `test_map.py` | `live_allocs == 0` |
| Closures capturing outer values | `test_v03_features.py` | `live_allocs == 0` |

---

<!-- PAGE 12 -->

## Page 12 — Milestone Programs Walkthrough

Each released version of JANUS had to prove itself by compiling and running a real milestone program.

### Milestone v0.1 — Number Guessing Game (`examples/guessing_game.jn`)

```janus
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

Verified live transcript:
```text
turn 1: guess=50 -> Too high
turn 2: guess=25 -> Too high
turn 3: guess=12 -> Too high
turn 4: guess=6 -> Too low
turn 5: guess=9 -> Correct!
exit_code=0 stderr=''
```

### Milestone v0.2 — Terminal Snake (`games/snake.jn`, 110 lines)

Uses `struct Point`, `[Point]`, `for`, `String` interpolation, `and`/`or`/`not`, `term_init()`, `term_restore()`, `read_key()`, `sleep_ms(120)`, `clear_screen()`, and `print_at()`.

```mermaid
flowchart LR
    INIT["term_init()<br/>spawn snake + food"] --> DRAW["draw_frame()<br/>clear + borders + @/o/*"]
    DRAW --> WAIT["sleep_ms(120)<br/>read_key()"]
    WAIT --> Q{"'q'?"}
    Q -->|yes| END["term_restore()<br/>Game Over"]
    Q -->|no| MOVE["Compute next head<br/>Check wall / self hit"]
    MOVE -->|hit| END
    MOVE -->|ok| GROW["Rebuild next_snake<br/>grow if ate food"] --> DRAW
```

Real ANSI output rendered to ASCII (headless run, `exit_code=0`, `live_allocs == 0`):

```text
Frame 1:                    Frame 6:                    Final Frame (11):
########################    ########################    ########################
#                      #    #                      #    #                      #
#                      #    #                      #    #                      #
#                      #    #                      #    #                      #
#                      #    #                      #    #                      #
#                      #    #                      #    #                      #
#                      #    #                      #    #                      #
#         oo@          #    #              oo@     #    #                   oo@#
#*                     #    #*                     #    #*                     #
#                      #    #                      #    #                      #
#                      #    #                      #    #                      #
#                      #    #                      #    #                      #
#                      #    #                      #    #                      #
########################    ########################    ########################
Score: 0                    Score: 0                    Game Over! Final Score: 0
```

### Milestone v0.3 — Expression Evaluator (`examples/expr_eval.jn`, 226 lines)

A real tokenizer + recursive-descent parser + evaluator written **100% in JANUS**, combining `enum Token`, `struct Parser`, `impl Parser` (`mut self`), `match`, `f64`, `char`, `String` interpolation, `Result<f64, String>`, and postfix `?`:

```mermaid
flowchart LR
    IN["Input String<br/>e.g. '-1.5 + 4.5 * 2'"] --> TOK["tokenize()<br/>Result<[Token], String>"]
    TOK -->|'?' error| ERR["error: unexpected char"]
    TOK -->|ok| PE["parse_expr()<br/>(+ / -)"]
    PE --> PT["parse_term()<br/>(* / /)"]
    PT --> PU["parse_unary()<br/>(unary -)"]
    PU --> PP["parse_primary()<br/>(f64 / '( expr )')"]
    PP --> OK["ok(7.5)"]
```

Verified live output (`check_leaks=True`, `exit_code=0`):
```text
2 + 3 * 4 = 14
(2 + 3) * 4 = 20
-1.5 + 4.5 * 2 = 7.5
10 / (2 + 3) = 2
10 / 0 -> error: division by zero
(1 + 2 -> error: mismatched parentheses: expected ')'
1 + $ -> error: unexpected character '$'
```

---

<!-- PAGE 13 -->

## Page 13 — Testing, Coverage Score, Built-In Cheat Sheet & Bugs Caught

### Real Coverage Progress (`python -m compiler.cli coverage`)

```mermaid
xychart-beta
    title "JANUS Coverage Tasks Passing (Out of 100)"
    x-axis ["Pre-v0.1", "v0.1", "v0.2", "v0.3", "Goal"]
    y-axis "Tasks Passing" 0 --> 100
    bar [0, 0, 6, 17, 90]
```

| Area | Tasks | v0.2 | v0.3 | 80% Target |
| --- | ---: | ---: | ---: | ---: |
| Basics | 15 | 4 | 4 | 12 |
| Functions and recursion | 10 | 2 | 4 | 8 |
| Strings | 15 | 0 | 3 | 12 |
| Lists | 15 | 0 | 2 | 12 |
| Maps and sets | 8 | 0 | 0 | 7 |
| Structs, enums, methods, interfaces | 10 | 0 | 2 | 8 |
| Generics and closures | 5 | 0 | 0 | 4 |
| Errors | 4 | 0 | 2 | 4 |
| Files and input | 8 | 0 | 0 | 7 |
| Games and projects | 5 | 0 | 0 | 4 |
| Threads and networking | 5 | 0 | 0 | N/A |
| **Total** | **100** | **6 (6%)** | **17 (17%)** | **≥ 90 (90%)** |

*(Note: 17 programs are currently implemented in `tests/coverage/`, and all 17 pass with `check_leaks=True`. Many more Basics, Strings, Lists, Maps/Sets, Structs, and Generics programs are already supported by v0.3 and can be added next!)*

### Real Bugs Caught & Fixed (Proof the Tests Work)

| # | Bug | Caught By | Fix |
| ---: | --- | --- | --- |
| 1 | `INT64_MIN` digit typo (`...6875808` instead of `...775808`) | `test_parser.py` | Fixed constant in spec and parser test |
| 2 | Missing message arg in `Parser._expect("LPAREN")` | `test_parser.py` | Added clear diagnostic message |
| 3 | Windows piped `stdout` block-buffered in guessing game | `test_e2e.py` | Added `fflush(stdout)` in `jn_print_*` |
| 4 | `.gitignore` `*.out` rule hid `tests/coverage/*.out` | `git commit` output | Added `!tests/coverage/*.out` exception |
| 5 | `games/snake.jn` reused `for i` twice in `main()` | Type checker (`OQ-7`) | Refactored to single `for i in 0..copy_count` |
| 6 | Generic AST nodes shared `id()` across specializations | `test_v03_features.py` | Added `copy.deepcopy(decl)` in `monomorph.py` |
| 7 | Unused wrapper helper warnings under `-Werror` | GCC `-Werror` | Changed wrapper helpers to `static inline` + `(void)` params |
| 8 | **Real ARC leak** when `break`/`return`/`?` exited a `match` arm | `check_leaks=True` on `expr_eval.jn` | Tracked `subj_tmp` on `self.scope_stack` inside `_emit_match` |
| 9 | Unused `for` loop variable warning (`jn_i`) | Coverage `F04`, `L01`, `L02` | Emitted `(void)jn_var;` after loop variable declaration |

### Complete Built-In Functions Cheat Sheet (v0.3)

| Built-In | Signature | Purpose |
| --- | --- | --- |
| `print(x)` | `i64\|f64\|char\|bool\|String -> unit` | Print value + newline (flushed) |
| `read_int()` | `-> i64` | Strict base-10 read from stdin (traps on bad/EOF) |
| `random(min, max)` | `(i64, i64) -> i64` | Inclusive unbiased random integer |
| `to_f64(n)` / `to_i64(x)` | `i64 <-> f64` | Explicit conversion (`to_i64` traps on NaN/Inf/range) |
| `char_at(s, i)` | `(String, i64) -> char` | Bounds-checked UTF-8 character access |
| `is_digit(c)` / `char_to_i64(c)` | `char -> bool / i64` | Character classification & codepoint value |
| `len(x)` | `String\|[T]\|Map\|Set -> i64` | Length / element count |
| `push(xs, v)` / `pop(xs)` | mut `[T]` | Append / remove last (traps on empty) |
| `is_alive(w)` / `weak_get(w)` / `weak_upgrade(w)` | `weak T -> bool / T / T?` | Weak reference checks & upgrades |
| `some(v)` / `is_some(o)` / `unwrap(o)` | `T?` helpers | Optional construction & access |
| `ok(v)` / `err(e)` | `Result<T, E>` constructors | Result construction (contextually typed) |
| `map_new`, `map_set`, `map_get`, `map_has`, `map_remove`, `map_keys` | `Map<K, V>` ops | Hash map operations (`map_get` returns `V?`) |
| `set_new`, `set_add`, `set_has`, `set_remove`, `set_items` | `Set<T>` ops | Hash set operations |
| `term_init`, `term_restore`, `read_key`, `sleep_ms`, `clear_screen`, `print_at` | Terminal I/O | Non-blocking input, timing, ANSI cursor |

---

<!-- PAGE 14 -->

## Page 14 — Quick-Reference Cheat Sheet, Grammar Summary & Roadmap

### Condensed v0.3 Grammar (EBNF)

```ebnf
program        = { NEWLINE } { top_item { NEWLINE } } EOF ;
top_item       = fn_decl | struct_decl | enum_decl | interface_decl | impl_block ;

fn_decl        = "fn" IDENT [ "<" type_params ">" ] "(" [ param_list ] ")" [ "->" type ] block ;
struct_decl    = "struct" IDENT [ "<" type_params ">" ] "{" { [ "weak" ] IDENT ":" type } "}" ;
enum_decl      = "enum" IDENT [ "<" type_params ">" ] "{" { IDENT [ "(" type_list ")" ] } "}" ;
interface_decl = "interface" IDENT "{" { "fn" IDENT "(" [ self_params ] ")" [ "->" type ] } "}" ;
impl_block     = "impl" [ IDENT "for" ] IDENT "{" { fn_decl } "}" ;

statement      = let_stmt | assign_stmt | if_stmt | while_stmt | for_stmt
               | "break" | "continue" | "return" [ expr ] | expr ;

type           = "i64" | "f64" | "char" | "bool" | "String" | IDENT [ "<" type_args ">" ]
               | "[" type "]" | "weak" type | "fn" "(" [ type_list ] ")" [ "->" type ] | type "?" ;

match_expr     = "match" expr "{" { pattern "=>" ( block | expr ) } "}" ;
closure_expr   = "|" [ param_list ] "|" [ "->" type ] ( block | expr ) ;
```

### One-Page Starter Template

```janus
// Save as hello.jn and run: python -m compiler.cli run hello.jn

interface Greetable {
    fn greet(self) -> String
}

struct User {
    name: String
}

impl Greetable for User {
    fn greet(self) -> String {
        return "Welcome to JANUS, {self.name}!"
    }
}

fn divide(a: f64, b: f64) -> Result<f64, String> {
    if b == 0.0 {
        return err("cannot divide by zero")
    }
    return ok(a / b)
}

fn main() {
    let u = User { name: "Builder" }
    print(u.greet())

    let nums = [1, 2, 3, 4]
    let double = |x: i64| x * 2
    for n in nums {
        print("{n} -> {double(n)}")
    }

    match divide(21.0, 2.0) {
        ok(v) => print("half = {v}")
        err(e) => print("error: {e}")
    }
}
```

### Roadmap to Completion (`SKILL.md`)

```mermaid
flowchart LR
    V3["v0.3 (DONE)<br/>17/100<br/>Expr Evaluator"] --> V4["v0.4 (NEXT)<br/>Imports, Files,<br/>CSV, JSON, Time, Args<br/>To-Do Manager"]
    V4 --> V5["v0.5<br/>C Interop + raylib<br/>Window, Sprites, Sound<br/>Playable 2D Game"]
    V5 --> V6["v0.6<br/>janus build/run/test<br/>Tutorial & Docs<br/>Goal: >= 90/100"]
    V6 --> POST["Post-Completion<br/>Borrowing, Allocators,<br/>unsafe, Threads, LLVM"]
```

| Version | Focus | Done When |
| --- | --- | --- |
| **v0.1** ✅ | Core syntax, checked math, `if`/`while`, `read_int`, `random` | Guessing game runs |
| **v0.2** ✅ | Functions, `struct`, `String`, `[T]`, `for`/`break`/`continue`, ARC + `weak`, term I/O | Terminal Snake plays, leak tests clean |
| **v0.3** ✅ | `f64`, `char`, `enum`/`match`, `T?`, `Result`/`?`, methods, interfaces, generics, closures, `Map`/`Set` | Expression evaluator runs |
| **v0.4** ⏭️ | Imports, multi-file, stdlib (`strings`, `collections`, `math`, `files`, `csv`, `json`, `time`, `args`) | File-based to-do manager works |
| **v0.5** | Calling C + `game` module over `raylib` (window, drawing, sprites, keyboard, mouse, sound) | Playable 2D game with sound |
| **v0.6** | Polished errors, `janus build`/`run`/`test`, installation guide, tutorial, examples | Owner builds a new app from docs alone |

**Completion Criterion:** At least **90 of 100** coverage tasks pass, every area except *Threads and networking* scores at least **80%**, and all other tests pass with zero leaks and zero warnings.

---

*Generated directly from the JANUS repository at tag `v0.3` (`7f973bb`).*
