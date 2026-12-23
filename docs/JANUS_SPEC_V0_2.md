# JANUS Language Specification — v0.2

Status: **Approved — locked for v0.2.**

This document extends the locked v0.1 spec ([JANUS_LANGUAGE_SPEC.md](JANUS_LANGUAGE_SPEC.md)) with the **v0.2** features defined in `SKILL.md`:
- User-defined functions (`fn name(a: T) -> R { ... }`, `return`, two-pass forward calls & recursion)
- `struct` declarations, construction, field access, and field mutation (ARC-managed)
- ARC-managed `String` and string interpolation `"{expr}"` (`{{` / `}}` literal braces)
- ARC-managed lists `[T]` with bounds-checked indexing (`len`, `push`, `pop`)
- `for` (`start..end` and `item in list`), `break`, and `continue`
- Logical operators `and`, `or`, `not` (short-circuiting)
- Automatic reference counting (ARC) with `weak` references ([MEMORY_MODEL.md](MEMORY_MODEL.md))
- Minimal terminal key input & timing built-ins for **terminal Snake**

### v0.2 Completion Milestone
v0.2 is done when **Terminal Snake** plays cleanly in the terminal, **all ARC leak tests report zero leaks**, and **`janus coverage`** reports the current score out of 100.

---

## 1. Types in v0.2

All v0.1 types (`i64`, `bool`) remain unchanged.

| Type | Memory | Description |
| --- | --- | --- |
| `String` | ARC-managed | Heap-allocated UTF-8 text (`s1 + s2`, `len(s)` byte length, `==`/`!=` content equality). String literals have type `String`. |
| `[T]` | ARC-managed | Growable dynamic list of `T`. Bounds-checked `xs[i]` / `xs[i] = val`, `len(xs)`, `push(xs, val)`, `pop(xs)`. |
| `Name` (`struct`) | ARC-managed | User-defined record type with named typed fields. Field mutation (`p.x = 5`) requires `let mut p`. |
| `weak T` | Weak ARC ref | Non-owning reference to an ARC-managed `struct`. Declare with `weak parent: Node`; inspect with `is_alive(w) -> bool` and `weak_get(w) -> Node` (traps if destroyed; upgrades to `T?` in v0.3). |

> Out of scope until v0.3: `f64`, `char`, `enum`, `match`, `T?`, `Result<T, E>`, `?`, methods, interfaces, generics, closures, maps, sets.

---

## 2. Syntax & Grammar Additions (EBNF Delta)

```ebnf
program        = { NEWLINE } { top_item { NEWLINE } } EOF ;
top_item       = fn_decl | struct_decl ;

fn_decl        = "fn" IDENT "(" [ param_list ] ")" [ "->" type ] block ;
param_list     = param { "," param } ;
param          = IDENT ":" type ;

struct_decl    = "struct" IDENT "{" { NEWLINE } { field_decl { NEWLINE } } "}" ;
field_decl     = [ "weak" ] IDENT ":" type NEWLINE_OR_EOF_BEFORE_BRACE ;

statement      = let_stmt
               | assign_stmt
               | if_stmt
               | while_stmt
               | for_stmt
               | break_stmt
               | continue_stmt
               | return_stmt
               | expr_stmt ;

assign_stmt    = lvalue "=" expr NEWLINE_OR_EOF_BEFORE_BRACE ;
lvalue         = IDENT { "." IDENT | "[" expr "]" } ;

for_stmt       = "for" IDENT "in" for_source block ;
for_source     = expr [ ".." expr ] ;
break_stmt     = "break" NEWLINE_OR_EOF_BEFORE_BRACE ;
continue_stmt  = "continue" NEWLINE_OR_EOF_BEFORE_BRACE ;
return_stmt    = "return" [ expr ] NEWLINE_OR_EOF_BEFORE_BRACE ;

type           = "i64" | "bool" | "String" | "[" type "]" | "weak" type | IDENT ;

struct_lit     = IDENT "{" { NEWLINE } [ field_init { "," { NEWLINE } field_init } ] { NEWLINE } "}" ;
field_init     = IDENT ":" expr ;
list_lit       = "[" { NEWLINE } [ expr { "," { NEWLINE } expr } ] { NEWLINE } "]" ;
```

### New Keywords in v0.2
```text
struct    return    for    in    break    continue    weak    and    or    not
```

### Operator Precedence (Lowest to Highest)
1. `or` (left-to-right, short-circuiting)
2. `and` (left-to-right, short-circuiting)
3. `not` (unary prefix)
4. `==`, `!=`
5. `<`, `<=`, `>`, `>=`
6. `+`, `-`
7. `*`, `/`, `%`
8. Unary `-`
9. Postfix calls `f(...)`, field access `x.f`, indexing `x[i]`, grouping `(expr)`, literals, `struct_lit`, `list_lit`

---

## 3. Functions & Scoping

- Two-pass top-level symbol collection: all `struct` definitions and `fn` signatures are collected before checking bodies, allowing forward calls, recursion, and mutual recursion.
- `fn main()` remains the entry point (0 parameters, no return type).
- Parameters are immutable bindings unless copied into a `let mut` local.
- Void functions cannot `return <expr>`; non-void functions must return a value of the declared type on every control-flow path.
- Shadowing within the same function remains forbidden (preserving v0.1 OQ-7).
- All user-defined names are prefixed with `jn_` in generated C11.

---

## 4. `struct`, `String`, Interpolation, Lists `[T]`, and `weak`

### `struct`
- ARC-managed heap objects created with named field initializers: `Point { x: 1, y: 2 }`.
- Missing, extra, or duplicate fields are compile-time errors.
- Field mutation (`p.x = 5`) requires the root binding `p` to be `let mut`.

### `String` & Interpolation `"{expr}"`
- String literals have type `String` and are ARC-managed.
- Interpolation embeds `{expr}` inside `"..."` for types `i64`, `bool`, and `String`.
- `{{` and `}}` produce literal `{` and `}` characters.
- `s1 + s2` concatenates strings; `len(s) -> i64` returns byte length; `s1 == s2` / `s1 != s2` compare contents.

### Lists `[T]`
- Dynamic ARC-managed arrays of homogeneous type `T`.
- Empty list requires a type annotation: `let mut xs: [i64] = []`.
- Indexing `xs[i]` and `xs[i] = val` are bounds-checked (`0 <= i < len(xs)`); traps on out-of-bounds.
- Built-ins: `len(xs) -> i64`, `push(xs, val)`, `pop(xs) -> T` (traps on empty list).
- Mutations (`push`, `pop`, `xs[i] = val`) require a `let mut` root binding.

### `weak` References
- Field declaration: `weak parent: Node` (struct fields holding weak refs store a non-owning ARC pointer).
- Built-ins:
  - `is_alive(w) -> bool`
  - `weak_get(w) -> Node` (returns a strong retained reference, or traps if target was already destroyed; transitions to `Node?` in v0.3)

---

## 5. Loops (`for`, `break`, `continue`)

- `for i in start..end { ... }` iterates `i64` from `start` through `end - 1` (exclusive `end`). Runs 0 times if `start >= end`.
- `for item in list { ... }` iterates elements of `[T]` in order `0 .. len(list) - 1`.
- `break` and `continue` release all active ARC locals declared inside the loop body before jumping.
- Using `break` or `continue` outside a loop is a compile-time error.

---

## 6. Terminal Snake Built-ins

- `term_init()` — configures non-blocking raw input and enables ANSI cursor handling on Windows (registers `atexit` restore handler).
- `term_restore()` — restores terminal state cleanly.
- `read_key() -> String` — non-blocking read returning `""`, `"up"`, `"down"`, `"left"`, `"right"`, or single ASCII character string.
- `sleep_ms(ms: i64)` — sleeps `ms` milliseconds (traps if `ms < 0`).
- `clear_screen()` — clears the terminal and moves cursor to top-left.
- `print_at(x: i64, y: i64, text: String)` — moves cursor to column `x`, row `y` (0-based, traps if negative) and writes `text` (flushed).

---

## 7. Memory Management (ARC + Weak References)

Full specification lives in [MEMORY_MODEL.md](MEMORY_MODEL.md). Highlights:
- Single-threaded ARC with `strong_count` and `weak_count`.
- Destroy payload & child references when `strong_count == 0`.
- Free header when `strong_count == 0 && weak_count == 0`.
- Retain-before-release ordering on reassignment and self-assignment.
- Cleanup on scope exit, early `return`, `break`, and `continue`.
- Runtime allocation/free leak counters checked in every leak test.

---

## 8. C11 Emission & Safety Rules

- Strict flags: `-std=c11 -Wall -Wextra -Werror`.
- All user symbols prefixed with `jn_`.
- Left-to-right sequenced evaluation order for all operators, calls, literals, and interpolation segments.
- Checked `i64` math and checked list bounds everywhere.
- Runtime files: `runtime/jn_runtime.h/.c`, `runtime/jn_arc.h/.c`, `runtime/jn_string.h/.c`, `runtime/jn_list.h/.c`, `runtime/jn_term.h/.c`.

---

## 9. Locked Design Decisions (V2-OQ-1 through V2-OQ-10)

All open questions were approved and locked before coding v0.2:

- **V2-OQ-1 (Logical operators):** Python-style `and`, `or`, `not` (short-circuiting).
- **V2-OQ-2 (`for` loop syntax):** Both `for i in start..end { ... }` (exclusive `end`) and `for item in list { ... }`.
- **V2-OQ-3 (`struct` memory & mutability):** All `struct` instances are ARC-managed in v0.2; require `let mut` for field mutation (`p.x = 5`).
- **V2-OQ-4 (`weak` references):** Declare weak fields with `weak parent: Node`, with `is_alive(w) -> bool` and `weak_get(w) -> Node` (traps if destroyed; transitions to `T?` in v0.3).
- **V2-OQ-5 (List operations):** `len(xs) -> i64`, `push(xs, val)`, `pop(xs) -> T` (traps on empty list), bounds-checked `xs[i]` / `xs[i] = val`, typed empty list `let mut xs: [i64] = []`, and require `let mut xs` for mutations.
- **V2-OQ-6 (`String` ops & interpolation):** Support `{{` / `}}` literal braces inside `"{expr}"`, `s1 + s2` concatenation, `len(s) -> i64` (byte length), and `==` / `!=` content equality.
- **V2-OQ-7 (Terminal Snake built-ins):** `term_init()` / `term_restore()` (with automatic `atexit` restore), non-blocking `read_key() -> String`, `sleep_ms(ms: i64)`, `clear_screen()`, and `print_at(x: i64, y: i64, text: String)`.
- **V2-OQ-8 (Forward calls & recursion):** Two-pass top-level signature collection for forward calls and recursion.
- **V2-OQ-9 (ASan on Windows):** Rely on mandatory allocation/free leak counters + bounds checks on Windows where `libasan` is unavailable (MSYS2 UCRT64 GCC 16.1.0 lacks `-lasan`), and auto-enable `-fsanitize=address` where supported.
- **V2-OQ-10 (`janus coverage` harness):** Include a lightweight `janus coverage` runner in v0.2 wrap-up to report the real score out of 100.
