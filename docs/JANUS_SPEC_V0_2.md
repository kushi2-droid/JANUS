# JANUS Language Specification — v0.2 (Draft)

Status: **Draft — awaiting owner approval before coding v0.2.**

This document extends the locked v0.1 spec ([JANUS_LANGUAGE_SPEC.md](JANUS_LANGUAGE_SPEC.md)) with the **v0.2** features defined in `SKILL.md`:
- User-defined functions (`fn name(a: T) -> R { ... }`, `return`)
- `struct` declarations, construction, field access, and field mutation
- ARC-managed `String` and string interpolation `"{expr}"`
- ARC-managed lists `[T]` with bounds-checked indexing
- `for`, `break`, and `continue`
- Automatic reference counting (ARC) with `weak` references ([MEMORY_MODEL.md](MEMORY_MODEL.md))
- Minimal terminal key input & timing built-ins for **terminal Snake**

Anything not specified by `SKILL.md` is explicitly listed in [Section 9: Open Questions](#9-open-questions-for-owner-approval) rather than silently invented.

### v0.2 Completion Milestone
v0.2 is done when **Terminal Snake** plays cleanly in the terminal and **all ARC leak tests report zero leaks** (plus ASan where supported).

---

## 1. Types Added in v0.2

All v0.1 types (`i64`, `bool`) remain unchanged.

| Type | Memory | Description |
| --- | --- | --- |
| `String` | ARC-managed | Heap-allocated UTF-8 text (replaces v0.1's restricted string-literal rule; string literals now have type `String`). |
| `[T]` | ARC-managed | Growable dynamic list of elements of type `T`. Bounds-checked on every index read/write. |
| `Name` (`struct`) | Proposed: ARC-managed (see V2-OQ-3) | User-defined record type with named typed fields. |
| `weak T` | Weak ARC ref (see V2-OQ-4) | Non-owning reference to an ARC-managed `struct` (or ARC object) used to break reference cycles. |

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
break_stmt     = "break" NEWLINE_OR_EOF_BEFORE_BRACE ;
continue_stmt  = "continue" NEWLINE_OR_EOF_BEFORE_BRACE ;
return_stmt    = "return" [ expr ] NEWLINE_OR_EOF_BEFORE_BRACE ;

type           = "i64" | "bool" | "String" | "[" type "]" | "weak" type | IDENT ;

struct_lit     = IDENT "{" { NEWLINE } [ field_init { "," { NEWLINE } field_init } ] { NEWLINE } "}" ;
field_init     = IDENT ":" expr ;
list_lit       = "[" { NEWLINE } [ expr { "," { NEWLINE } expr } ] { NEWLINE } "]" ;
```

*(Exact spelling of `for_source`, logical operators, and `weak` access syntax are confirmed via Open Questions V2-OQ-1, V2-OQ-2, and V2-OQ-4.)*

### New Keywords in v0.2
```text
struct    return    for    in    break    continue    weak
```
*(Plus logical operator keywords if Python-style `and`, `or`, `not` are selected in V2-OQ-1.)*

---

## 3. Functions & Scoping

- Any number of top-level functions may be declared; `fn main()` remains the entry point (0 parameters, no return type).
- Parameters are immutable bindings unless copied into a `let mut` local (exact mutability rule follows `let` default).
- Functions without `-> T` return nothing (`unit`). Using `return` with a value in a void function, or omitting a required return value in a non-void function, is a compile-time error.
- Shadowing within the same function remains forbidden (preserving v0.1 OQ-7). Two different functions may freely use the same local variable names.
- All user-defined function names, struct names, field names, and locals are prefixed with `jn_` in generated C11.

---

## 4. `struct`, `String`, String Interpolation, and Lists `[T]`

### `struct`
- Declared at top level with named fields and types.
- Constructed with named field initializers: `Point { x: 1, y: 2 }`. Missing, extra, or duplicate fields are compile-time errors.
- Field access uses `p.x`. Field mutation (`p.x = 5`) requires `p` to be a `let mut` binding (or mutable reference path; see V2-OQ-3).

### `String` & String Interpolation `"{expr}"`
- String literals now have type `String` and can be stored in `let`/`let mut` bindings, passed to functions, returned, and stored in structs/lists.
- Interpolation embeds expressions inside `{...}` within `"..."` (e.g., `"Score: {score}"`).
- Supported interpolated types in v0.2: `i64`, `bool`, `String` (using the same formatting as `print`).
- Malformed interpolation (unclosed `{`, empty `{}`) is a compile-time error.
- Escaping literal `{` and `}` is covered in V2-OQ-6.

### Lists `[T]`
- Homogeneous dynamic arrays: `[1, 2, 3]` has type `[i64]`.
- Every index read `xs[i]` and write `xs[i] = val` checks `0 <= i && i < len(xs)` in C11 runtime and traps with a clear stderr error + exit code `1` on out-of-bounds index (zero undefined behavior).
- Modifying list elements (`xs[i] = val`) or appending requires `xs` to be mutable (`let mut`) or explicitly allowed via container semantics — see V2-OQ-5.

---

## 5. Loops & Loop Control (`for`, `break`, `continue`)

- `break` exits the innermost enclosing `while` or `for` loop after releasing ARC locals declared inside the loop body.
- `continue` skips to the next iteration of the innermost enclosing `while` or `for` loop after releasing ARC locals declared inside the loop body.
- Using `break` or `continue` outside a loop is a compile-time error.

---

## 6. Memory Management (ARC + Weak References)

Full specification lives in [MEMORY_MODEL.md](MEMORY_MODEL.md). Highlights:
- Single-threaded ARC with `strong_count` and `weak_count`.
- Destroy payload & child references when `strong_count == 0`.
- Free header when `strong_count == 0 && weak_count == 0`.
- Safe self-assignment/reassignment ordering (retain new, overwrite slot, release old).
- Exact cleanup on scope exit, early `return`, `break`, and `continue`.
- Runtime allocation/free counters checked in every leak test.

---

## 7. Built-in Additions for v0.2 & Terminal Snake

Core v0.1 built-ins (`print`, `read_int`, `random`) continue to work (`print` now accepts `String` values too). Proposed additions are confirmed in V2-OQ-5, V2-OQ-6, and V2-OQ-7.

---

## 8. C11 Emission & Safety Rules

- Same strict compiler flags: `-std=c11 -Wall -Wextra -Werror`.
- All user symbols prefixed with `jn_`.
- Left-to-right sequenced evaluation order for all binary ops, calls, list literals, struct field initializers, and interpolation segments.
- Checked `i64` arithmetic remains active everywhere.
- Checked list bounds on every index access.
- Single boundary header: `runtime/jn_runtime.h` (plus `runtime/jn_arc.h` / `runtime/jn_arc.c` or unified cleanly under `runtime/`).

---

## 9. Open Questions for Owner Approval

Please confirm (or adjust) these before coding v0.2:

- **V2-OQ-1 (Logical operators):** Choose spelling and precedence:
  - Option A (Python-style, recommended to match theme): `and`, `or`, `not` (with short-circuiting for `and`/`or`)
  - Option B (Rust/C-style): `&&`, `||`, `!` (with short-circuiting)
- **V2-OQ-2 (`for` loop syntax):** Support both `for i in start..end { ... }` (exclusive `end`) and `for item in list { ... }`?
- **V2-OQ-3 (`struct` memory model):** Make all `struct` instances **ARC-managed** by default so `weak` references work uniformly on any struct (and structs match `String`/`[T]` semantics with zero dangling pointers)? Also confirm: should `p.x = 5` require `let mut p` or be allowed whenever the struct field itself is accessed (e.g., `let mut p = ...` only, matching Rust-like safety)?
- **V2-OQ-4 (`weak` reference syntax & access before `T?` arrives in v0.3):** Proposed minimal safe API for v0.2:
  - Declare with `weak Node` (e.g., field `weak parent: Node` or binding `let mut w: weak Node = ...`).
  - Built-ins `is_alive(w) -> bool` and `weak_get(w) -> Node` (which traps cleanly if the target was already destroyed). In v0.3, `weak_get` / upgrading transitions cleanly to `Node?`.
- **V2-OQ-5 (List operations):** Proposed v0.2 built-ins on `[T]`: `len(xs) -> i64`, `push(xs, val)`, `pop(xs) -> T` (traps on empty list), indexing `xs[i]` / `xs[i] = val` (bounds-checked), and empty list syntax requiring a type annotation (`let mut xs: [i64] = []`). Also confirm: should `push`/`pop`/`xs[i] = val` require `let mut xs`?
- **V2-OQ-6 (`String` operations & interpolation escapes):**
  - Support `{{` and `}}` for literal braces inside interpolated strings?
  - Support `s1 + s2` (concatenation), `len(s) -> i64` (byte length in v0.2), `s1 == s2` / `s1 != s2` (content equality)?
- **V2-OQ-7 (Terminal Snake I/O built-ins):** Proposed minimal cross-platform/Windows-first built-ins in `runtime/`:
  - `term_init()` / `term_restore()` (or automatic cleanup on exit via `atexit`)
  - `read_key() -> String` (non-blocking: returns `""` if no key pressed, or `"up"`/`"down"`/`"left"`/`"right"`/single ASCII key like `"q"`)
  - `sleep_ms(ms: i64)` (traps if negative)
  - `clear_screen()` and `print_at(x: i64, y: i64, text: String)` (or ANSI cursor positioning enabled on Windows console)
- **V2-OQ-8 (Forward calls & recursion):** Allow calling any top-level function declared anywhere in the file (two-pass signature collection in the type checker), enabling recursion and mutual recursion naturally?
- **V2-OQ-9 (AddressSanitizer on Windows GCC):** Checked on this machine — MSYS2 UCRT64 GCC 16.1.0 reports `cannot find -lasan: No such file or directory`. Confirm it is acceptable to rely on our mandatory allocation/free leak counters + bounds checks on Windows while enabling `-fsanitize=address` automatically on hosts where ASan is available.
- **V2-OQ-10 (`janus coverage` harness):** Should we build a lightweight `janus coverage` runner as part of v0.2 wrap-up so we can report the real coverage score out of 100 at the end of v0.2?
