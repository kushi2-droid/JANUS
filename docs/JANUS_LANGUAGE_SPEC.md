# JANUS Language Specification — v0.1

Status: **Approved — locked for v0.1.**

This document specifies **v0.1** of the JANUS programming language strictly within the scope defined by `SKILL.md` and the confirmed project decisions (including locked decisions OQ-1 through OQ-9 in [Section 12](#12-locked-design-decisions-oq-1-through-oq-9)).

---

## 1. Overview & v0.1 Scope

JANUS is a statically typed programming language designed to be *readable like Python, safe like Rust, low-level like C*.

### Included in v0.1
- Entry point: `fn main() { ... }`
- Statements: immutable binding (`let`), mutable binding (`let mut`), assignment (`=`), expression statements (calls such as `print(...)`), `if` / `else if` / `else`, `while`
- Types: `i64`, `bool`, and plain string literals (for `print`; no interpolation yet)
- Arithmetic, comparison, and grouping with parentheses
- Safety checks: checked `i64` overflow, checked division/modulo by zero
- Built-ins: `print`, `read_int`, `random`
- Pipeline: `.jn` source → Python 3 lexer → parser → AST → type checker → C11 emitter → GCC/Clang (`-std=c11 -Wall -Wextra -Werror`) + C11 runtime → executable

### Explicitly Out of Scope for v0.1
- User-defined functions with parameters or return values other than `fn main()` (arrives in v0.2, though the grammar shape `fn name(a: i64) -> i64 { ... }` is reserved for consistency)
- `for`, `break`, `continue` (v0.2)
- `String` (ARC-managed), string interpolation `"{expr}"`, lists `[T]`, `struct`, weak references (v0.2)
- `f64`, `char`, `enum`, `match`, `T?`, `Result<T, E>`, `?`, methods, interfaces, generics, closures, maps, sets (v0.3)
- Imports / multi-file programs, file I/O, CSV, JSON, args (v0.4)
- C interop, raylib `game` module (v0.5)
- Low-level integer types (`i8`, `i16`, `i32`, `u8`, `u16`, `u32`, `u64`, `f32`, `usize`) and `unsafe` raw pointers (v0.5+)

### v0.1 Completion Milestone
v0.1 is done when the number-guessing game in [Section 11](#11-complete-v01-guessing-game-example) compiles and runs cleanly.

---

## 2. Lexical Rules

### 2.1 Source Encoding & Line Endings
- Source files use UTF-8 encoding and end in `.jn`.
- Both LF (`\n`) and CRLF (`\r\n`) are accepted as line endings; CRLF is normalized to a single `NEWLINE` token.

### 2.2 Whitespace & Comments
- Spaces (` `) and horizontal tabs (`\t`) separate tokens and are otherwise ignored.
- Comments start with `//` and run to the end of the line (not including the line ending). Comments produce no tokens.
- A newline ends a statement. There are **no semicolons**; `;` is a lexical error reporting that statements are ended by newlines.
- Consecutive blank lines and comment-only lines are collapsed so empty statements are ignored.

### 2.3 Keywords
v0.1 keywords:
```text
fn    let    mut    if    else    while    true    false
```

Type names recognized in v0.1 annotations:
```text
i64    bool
```

### 2.4 Identifiers
- An identifier starts with an ASCII letter (`a`–`z`, `A`–`Z`) or underscore (`_`), followed by zero or more ASCII letters, digits (`0`–`9`), or underscores (`_`).
- Identifiers are case-sensitive.
- Keywords cannot be used as variable names.

### 2.5 Literals
- **Integer literals:** One or more ASCII decimal digits (`0`–`9`), representing a value of type `i64`. No underscores, hex, or binary prefixes in v0.1. Valid range is `0` to `9223372036854775807` (`INT64_MAX`), with unary `-` on literal `9223372036854775808` special-cased to produce `INT64_MIN` (`-9223372036854775808`).
- **Boolean literals:** `true` and `false`, of type `bool`.
- **String literals:** Plain text enclosed in double quotes `"..."`.
  - No string interpolation (`"{expr}"` is plain literal text in v0.1; interpolation arrives in v0.2).
  - Unterminated string literals (reaching newline or EOF before closing `"`) are lexical errors.
  - Supported escape sequences: `\n`, `\t`, `\r`, `\\`, `\"`. Any other escape sequence (`\x`) is a compile-time lexical error.

### 2.6 Operators & Punctuation
| Category | Tokens |
| --- | --- |
| Arithmetic | `+`, `-`, `*`, `/`, `%` |
| Comparison | `==`, `!=`, `<`, `<=`, `>`, `>=` |
| Assignment | `=` |
| Delimiters | `(`, `)`, `{`, `}`, `:`, `,` |
| Terminators | `NEWLINE`, `EOF` |

> Boolean logical operators (`and`/`or`/`not` or `&&`/`||`/`!`) and unary `+` are omitted in v0.1 (logical operator spelling will be decided in v0.2).

### 2.7 Newline Handling Rules
- A `NEWLINE` ends a simple statement (`let`, `let mut`, assignment, expression statement).
- Newlines immediately after `{` or before `}` are skipped as formatting whitespace.
- Newlines inside parentheses `(` ... `)` are ignored so multi-line expressions or calls parse naturally.
- `else` must follow `}` on the same line: `} else {` or `} else if ... {`. A newline between `}` and `else` is a syntax error.

---

## 3. Exact Grammar (EBNF) for v0.1

```ebnf
program        = { NEWLINE } main_fn { NEWLINE } EOF ;

main_fn        = "fn" "main" "(" ")" block ;

block          = "{" { NEWLINE } { statement { NEWLINE } } "}" ;

statement      = let_stmt
               | assign_stmt
               | if_stmt
               | while_stmt
               | expr_stmt ;

let_stmt       = "let" [ "mut" ] IDENT [ ":" type ] "=" expr NEWLINE_OR_EOF_BEFORE_BRACE ;
assign_stmt    = IDENT "=" expr NEWLINE_OR_EOF_BEFORE_BRACE ;

if_stmt        = "if" expr if_branch { "else" "if" expr if_branch } [ "else" if_branch ] ;
if_branch      = block | { NEWLINE } statement ;
while_stmt     = "while" expr block ;

expr_stmt      = expr NEWLINE_OR_EOF_BEFORE_BRACE ;

type           = "i64" | "bool" ;

expr           = equality ;
equality       = comparison { ( "==" | "!=" ) comparison } ;
comparison     = term { ( "<" | "<=" | ">" | ">=" ) term } ;
term           = factor { ( "+" | "-" ) factor } ;
factor         = unary { ( "*" | "/" | "%" ) unary } ;
unary          = "-" unary | primary ;
primary        = INT_LIT
               | BOOL_LIT
               | STRING_LIT
               | IDENT
               | call
               | "(" expr ")" ;

call           = IDENT "(" [ arg_list ] ")" ;
arg_list       = expr { "," expr } ;
```

Notes:
- `NEWLINE_OR_EOF_BEFORE_BRACE` means a simple statement must be terminated by a `NEWLINE` (or immediately followed by the closing `}` of its enclosing block).
- Parentheses around `if` and `while` conditions are **not required** (though allowed as a grouped expression).
- The `main_fn` rule matches v0.1 scope (`fn main()`). In v0.2, `program` will generalize to `fn_decl` with typed parameters and return type: `fn name(a: i64) -> i64 { ... }`.

---

## 4. Static Typing & Type Inference Rules

### 4.1 Types in v0.1
- `i64`: signed 64-bit two's-complement integer (`-9223372036854775808` to `9223372036854775807`, i.e., `INT64_MIN` to `INT64_MAX`).
- `bool`: boolean (`true` or `false`).
- String literal (`<str_lit>`): compile-time constant plain text allowed **only** as an argument to `print(...)` in v0.1. It cannot be stored in a `let` variable or assigned in v0.1 until `String` arrives in v0.2. (Any attempt to bind a string literal in v0.1 produces a clear diagnostic pointing to v0.2.)

### 4.2 `let` and `let mut`
- `let x = expr`: immutable binding; type is inferred from `expr`.
- `let x: T = expr`: immutable binding; `expr` must have exact type `T`.
- `let mut x = expr`: mutable binding; type is inferred from `expr`.
- `let mut x: T = expr`: mutable binding; `expr` must have exact type `T`.
- No implicit numeric or boolean conversions exist (`i64` cannot be used as a condition where `bool` is expected, and `bool` cannot be used in arithmetic).

### 4.3 Assignment & Mutability
- `x = expr` requires:
  1. `x` is already declared in the current or an enclosing scope.
  2. `x` was declared with `let mut`. Assigning to an immutable `let` binding is a compile-time error with a fix suggestion: `change 'let x' to 'let mut x'`.
  3. `expr` has the exact same type as `x`.

### 4.4 Scoping Rules
- Each block `{ ... }` introduces a lexical scope.
- Variables declared inside a block are visible only after their declaration and until the closing `}` of that block.
- Accessing an undeclared variable is a compile-time error.
- Redeclaring or shadowing an already-declared variable name anywhere within the same function (including inner blocks) is a compile-time error in v0.1.

### 4.5 Expression Type Rules
| Expression | Operand Types | Result Type |
| --- | --- | --- |
| `INT_LIT` | — | `i64` |
| `true`, `false` | — | `bool` |
| `STRING_LIT` | — | string literal (valid only in `print`) |
| Unary `-x` | `x: i64` | `i64` |
| `a + b`, `a - b`, `a * b`, `a / b`, `a % b` | `a: i64`, `b: i64` | `i64` |
| `a < b`, `a <= b`, `a > b`, `a >= b` | `a: i64`, `b: i64` | `bool` |
| `a == b`, `a != b` | same type (`i64` & `i64`, or `bool` & `bool`) | `bool` |
| `if cond { ... }` / `while cond { ... }` | `cond: bool` | statement |

---

## 5. Operator Precedence & Evaluation Order

### 5.1 Precedence (Highest to Lowest)
| Level | Operators | Associativity |
| --- | --- | --- |
| 1 | `( expr )`, literals, identifiers, calls | — |
| 2 | Unary `-` | Right-to-left |
| 3 | `*`, `/`, `%` | Left-to-right |
| 4 | `+`, `-` | Left-to-right |
| 5 | `<`, `<=`, `>`, `>=` | Left-to-right |
| 6 | `==`, `!=` | Left-to-right |

### 5.2 Guaranteed Evaluation Order
JANUS **must not rely on C's unspecified evaluation order**.
- Binary operators evaluate their **left** operand completely before their **right** operand.
- Function/built-in call arguments evaluate **left to right**.
- In generated C11, whenever an expression contains subexpressions that could have side effects (e.g., calls to `read_int()` or `random(...)`) or checked arithmetic calls, the emitter hoists each subexpression into its own sequenced temporary variable (`jn_t0`, `jn_t1`, ...) in exact left-to-right order.

---

## 6. Control Flow

- **`if` / `else if` / `else`:** Condition must have type `bool`. Only the first branch whose condition evaluates to `true` executes. `else` is optional.
- **`while`:** Condition must have type `bool`. Re-evaluated before every iteration. The body runs zero or more times while the condition is `true`.
- Parentheses around conditions are not required: `if guess < secret { ... }` and `while guess != secret { ... }`.

---

## 7. Safety Rules

Safe JANUS code must never trigger undefined behavior in C. All `i64` arithmetic in v0.1 uses checked C11 runtime helpers:

- **Addition (`jn_i64_add`):** traps on signed 64-bit overflow or underflow.
- **Subtraction (`jn_i64_sub`):** traps on signed 64-bit overflow or underflow.
- **Multiplication (`jn_i64_mul`):** traps on signed 64-bit overflow or underflow.
- **Unary negation (`jn_i64_neg`):** traps on `-INT64_MIN`.
- **Division (`jn_i64_div`):** traps on `b == 0` and on `INT64_MIN / -1`.
- **Modulo (`jn_i64_mod`):** traps on `b == 0` and on `INT64_MIN % -1`.

### Runtime Trap Behavior
On any checked arithmetic failure:
1. Write a clear diagnostic message to `stderr` describing the error (e.g., `runtime error: integer overflow in '+'`, `runtime error: division by zero`).
2. Terminate the process with a non-zero exit code (`1`).

All checked arithmetic helpers are implemented in pure portable C11 (no compiler-specific UB reliance, no signed overflow in C itself) and compiled with `-std=c11 -Wall -Wextra -Werror`.

---

## 8. Built-in Functions (v0.1)

Only the built-ins listed in `SKILL.md` for v0.1 are defined:

| Built-in | v0.1 Signature | Behavior |
| --- | --- | --- |
| `print` | `print(value)` where `value` is a string literal, `i64`, or `bool` | Writes the single value to `stdout` followed by `\n`. Booleans print as `true` or `false`. |
| `read_int` | `read_int() -> i64` | Reads a base-10 signed 64-bit integer from `stdin`. On EOF, non-integer text, or out-of-range input, prints a clear runtime error to `stderr` and exits with code `1`. |
| `random` | `random(min: i64, max: i64) -> i64` | Returns a pseudo-random `i64` in the inclusive range `[min, max]`. Traps with a runtime error if `min > max`. Seeded automatically at startup. |

Calling an unknown function or passing the wrong argument count or types is a compile-time error.

---

## 9. Compiler Diagnostics Contract

Every compile-time error must report:
1. **File** path
2. **Line** number (1-based)
3. **Column** number (1-based)
4. **Problem** description in plain language
5. **Fix** suggestion when clear

Format:
```text
<file>:<line>:<col>: error: <problem>
  fix: <suggestion>
```

A Python traceback or native crash on invalid user code is a **compiler bug** and must be treated as a failing test.

---

## 10. C11 Emission Contract

### 10.1 Naming & Prefixing
- Every user-defined identifier emitted into C11 is prefixed with `jn_` (e.g., `guess` → `jn_guess`, `secret` → `jn_secret`).
- Compiler-generated temporaries use `jn_tmp_<n>` (cannot collide with user identifiers that follow normal naming; the emitter guarantees disjointness).
- The generated C entry point is standard `int main(void)`, which initializes the runtime and invokes `jn_main()`.

### 10.2 Compiler Flags
All generated C11 files and the C11 runtime are compiled with:
```text
-std=c11 -Wall -Wextra -Werror
```
Using GCC or Clang (whichever is available on the host platform).

### 10.3 Python / C Boundary
| Layer | Language | Responsibility |
| --- | --- | --- |
| `compiler/` | Python 3 (stdlib only) | CLI driver, lexer, parser, AST, type checker, diagnostic formatting, C11 code emitter, build/test runner |
| `runtime/` | C11 (`-std=c11 -Wall -Wextra -Werror`) | `jn_runtime.h` / `jn_runtime.c`: checked `i64` math helpers, `print` helpers, `read_int`, `random`, runtime trap helper |

The contract between `compiler/` and `runtime/` is the single public C header `runtime/jn_runtime.h`. Generated C code includes only standard C11 headers and `"jn_runtime.h"`, and calls only the documented `jn_*` runtime functions.

---

## 11. Complete v0.1 Guessing-Game Example

From `SKILL.md`:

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

---

## 12. Locked Design Decisions (OQ-1 through OQ-9)

All open questions were approved and locked before coding v0.1:

- **OQ-1 (String escapes):** Support only `\n`, `\t`, `\r`, `\\`, `\"` in v0.1 and reject unknown escapes at compile time.
- **OQ-2 (Integer literals):** Decimal digits only in v0.1, with unary `-` on `9223372036854775808` special-cased for `INT64_MIN`.
- **OQ-3 (`print`):** Single-argument `print` (`i64`, `bool`, or string literal), always newline-terminated, printing booleans as `true` / `false`.
- **OQ-4 (`read_int`):** On EOF, non-integer text, or out-of-range input, print a clear runtime error to `stderr` and exit with code `1`.
- **OQ-5 (Logical operators & unary `+`):** Omit boolean logical operators and unary `+` in v0.1 (spelling will be decided in v0.2).
- **OQ-6 (`random(min, max)`):** Inclusive `[min, max]`, traps if `min > max`, seeded automatically at startup.
- **OQ-7 (Shadowing):** Forbid variable shadowing within the same function in v0.1.
- **OQ-8 (`else` placement):** Require `} else {` on the same line for braced blocks. Single-statement `if` / `else if` / `else` branches may omit `{ ... }` (same-line or multi-line), and `else` binds to the nearest preceding `if` (dangling-else rule).
- **OQ-9 (Host C compiler):** Prefer `gcc` when both `gcc` and `clang` are present (`gcc` 16.1.0 via MSYS2 UCRT64 is installed on this machine; `clang` is not installed). Keep generated C11 compatible with both under `-std=c11 -Wall -Wextra -Werror`.
