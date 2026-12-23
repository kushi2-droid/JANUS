# JANUS Language Specification — v0.3 (Draft)

Status: **Draft — awaiting owner approval before coding v0.3.**

This document extends the locked v0.1 ([JANUS_LANGUAGE_SPEC.md](JANUS_LANGUAGE_SPEC.md)) and v0.2 ([JANUS_SPEC_V0_2.md](JANUS_SPEC_V0_2.md)) specifications with the **v0.3** features defined in `SKILL.md`:
- `f64` (64-bit IEEE-754 floating-point) and `char` (character type)
- `enum` (tagged unions, ARC-managed so recursive enums work) and exhaustive `match`
- Optional values `T?` with `none`
- Error handling `Result<T, E>` with `ok(v)`, `err(e)`, and `?` propagation
- Methods (`impl`) and `interface`s (including dynamic dispatch for heterogeneous collections)
- Generics (`<T>`, monomorphized at compile time)
- Closures (ARC-managed environment structs)
- `Map<K, V>` and `Set<T>` (ARC-managed hash tables in C11)

Anything not specified by `SKILL.md` is flagged in [Section 9: Open Questions](#9-open-questions-for-owner-approval).

### v0.3 Completion Milestone
v0.3 is done when a **small expression evaluator** (`examples/expr_eval.jn`) compiles and runs cleanly with zero ARC leaks, and all v0.1–v0.3 tests pass.

---

## 1. New Core Types in v0.3

All v0.1/v0.2 types (`i64`, `bool`, `String`, `[T]`, `struct`, `weak T`) remain unchanged.

| Type | Memory | Description |
| --- | --- | --- |
| `f64` | Value (`double`) | 64-bit IEEE-754 floating-point. Arithmetic `+`, `-`, `*`, `/`, unary `-`, comparisons `<`, `<=`, `>`, `>=`, `==`, `!=`. No implicit conversion to/from `i64`. |
| `char` | Value (`uint32_t`) | Unicode scalar value (ASCII + BMP/full Unicode range). Single-quoted literals `'a'`, `'\n'`, etc. |
| `enum Name` | ARC-managed | Tagged union with zero or more payload types per variant (supports recursive enums such as `Expr`). |
| `T?` | Value / tagged wrapper | Optional value: either holds a `T` or `none`. |
| `Result<T, E>` | Tagged wrapper | Fallible value: either `ok(v: T)` or `err(e: E)`. Supports postfix `?` propagation. |
| `Map<K, V>` | ARC-managed | Hash map with keys `i64`, `bool`, `char`, or `String` and values of any non-weak type `V`. |
| `Set<T>` | ARC-managed | Hash set of `i64`, `bool`, `char`, or `String`. |
| `fn(A, ...) -> R` | ARC-managed | Closure/function value carrying a function pointer and ARC-managed captured environment. |

---

## 2. Proposed Grammar Additions (EBNF Delta)

```ebnf
top_item       = fn_decl | struct_decl | enum_decl | interface_decl | impl_block ;

enum_decl      = "enum" IDENT [ type_params ] "{" { NEWLINE } { variant { NEWLINE } } "}" ;
variant        = IDENT [ "(" type { "," type } ")" ] ;

interface_decl = "interface" IDENT "{" { NEWLINE } { method_sig { NEWLINE } } "}" ;
method_sig     = "fn" IDENT "(" [ param_list ] ")" [ "->" type ] NEWLINE_OR_EOF_BEFORE_BRACE ;

impl_block     = "impl" [ IDENT "for" ] IDENT [ type_params ] "{" { NEWLINE } { fn_decl { NEWLINE } } "}" ;

type_params    = "<" IDENT { "," IDENT } ">" ;
type_args      = "<" type { "," type } ">" ;

match_expr     = "match" expr "{" { NEWLINE } { match_arm { NEWLINE } } "}" ;
match_arm      = pattern "=>" ( block | expr ) ;
```

*(Exact spellings for closures, method `self`, `impl` syntax, and optional/result constructors are confirmed in Section 9.)*

### New Keywords in v0.3
```text
enum    match    none    ok    err    impl    interface    self
```
*(Plus `some` if selected in V3-OQ-3.)*

---

## 3. Enums & Exhaustive `match`

- Recursive enums (e.g., `Add(Expr, Expr)`) are natively supported because enum values are ARC-managed heap objects.
- Each enum instance stores a `JnHeader`, an `int32_t tag`, and a `union` of variant payload structs; its generated `drop_fn` switches on `tag` and releases only the active variant's ARC fields.
- `match` checks exhaustiveness at compile time unless a wildcard arm `_` is provided.
- Arms may return values (all arms must share the same type) or execute blocks as statements.

---

## 4. Optionals (`T?`) and `Result<T, E>` with `?`

- `T?`: `none` represents absence; a `T` value wraps into `T?`.
- `Result<T, E>`: `ok(val)` and `err(e)` construct success and failure variants.
- Postfix `?` unwraps `Result<T, E>` (or `T?`):
  - On `ok(v)` (or present value), evaluates to `v`.
  - On `err(e)` (or `none`), releases **all active ARC locals** in the current function (reverse order) and returns `err(e)` (or `none`).
  - Using `?` in a function whose return type is not compatible (`Result<_, E>` or `U?`) is a compile-time error.

---

## 5. Generics, Methods, Interfaces, and Closures

- **Generics:** Compile-time monomorphization. Each unique instantiation (e.g., `Stack<i64>`, `Stack<String>`) generates its own specialized C11 struct and functions — zero boxing, full static type checking, full ARC cleanup.
- **Methods:** Defined inside `impl Type { ... }` and called with `obj.method(args...)`.
- **Interfaces:** Define method contracts. Concrete types implement them via `impl InterfaceName for TypeName { ... }`. Interface values use a fat pointer `{ void *obj; const VTable *vt; }` where retaining/releasing delegates through `JnHeader *`, allowing heterogeneous lists like `[Shape]` with zero leaks!
- **Closures:** Capture referenced outer variables into an ARC-managed environment struct. Passing a closure to higher-order functions like `filter` or `map` retains/releases the closure cleanly.

---

## 6. `Map<K, V>` and `Set<T>`

- Implemented in pure portable C11 (`runtime/jn_map.h`, `runtime/jn_map.c`) as open-addressed hash tables with dynamic resizing and tombstone handling (or Robin Hood probing).
- Keys/elements supported in v0.3: `i64`, `bool`, `char`, `String` (hashing + equality callbacks).
- ARC elements/values are retained on insert, retain-before-release on overwrite, and released on remove/drop.
- Every allocation goes through `jn_mem_alloc` / `jn_mem_realloc` / `jn_mem_free`, so `live_allocs == 0` catches map/set leaks automatically.

---

## 7. Safety & Evaluation Order

- All v0.1/v0.2 safety rules remain mandatory (`-std=c11 -Wall -Wextra -Werror`, `jn_` prefixing, left-to-right sequenced temporaries, checked `i64` arithmetic, checked list bounds, mandatory ARC leak checks).
- Floating-point division by zero follows IEEE-754 (or traps if desired — see V3-OQ-1).
- `char_at(s, i)` traps cleanly on out-of-bounds index.

---

## 8. Milestone: Expression Evaluator (`examples/expr_eval.jn`)

Compiles and runs a tokenizer + recursive-descent parser + evaluator over `String` input producing `Result<f64, String>`:
- Uses `enum` (`Token`, `Expr`), `match`, `f64`, `char`, `Result<T, E>`, `?`, `[T]`, and `String`.
- Handles `+`, `-`, `*`, `/`, unary `-`, parentheses, multi-digit integer/decimal numbers, whitespace skipping, and clean errors (unexpected character, mismatched paren, division by zero).

---

## 9. Open Questions for Owner Approval

Please confirm (or adjust) these before coding v0.3:

- **V3-OQ-1 (`f64` & `char` details):**
  - Require decimal point in `f64` literals (`3.14`), explicit `to_f64(n)` / `to_i64(x)` conversions (no implicit mixing), and `f64` division by zero returning IEEE-754 `inf`/`nan` or trapping cleanly?
  - Support `char` literals `'a'` with escapes `\n`, `\t`, `\r`, `\\`, `\'`, plus `char_at(s, i) -> char`, `len(s)` (byte length for ASCII / UTF-8), and `is_digit(c)` / `char_to_i64(c)` helpers?
- **V3-OQ-2 (`enum` & `match` syntax):** Confirm `enum Name { Variant(T1, T2), UnitVariant }` and `match val { Name.Variant(a, b) => expr, _ => expr }` with compile-time exhaustiveness checking.
- **V3-OQ-3 (`T?` optional & `weak` interop):** Use `none` for empty `T?`, implicit wrap of `T` into `T?`, `match x { some(v) => ..., none => ... }` (plus `is_some(x)` / `unwrap(x)`). Keep existing `weak_get(w) -> T` (trapping) and add `weak_upgrade(w) -> T?`?
- **V3-OQ-4 (`Result<T, E>` & `?`):** Confirm `ok(val)` / `err(e)` constructors, `match r { ok(v) => ..., err(e) => ... }`, and postfix `?` propagation on both `Result<T, E>` and `T?`.
- **V3-OQ-5 (Methods `impl`):** Confirm Rust-style `impl Type { fn name(self, ...) -> R { ... } }` called via `obj.name(...)`, requiring `let mut obj` when a method mutates `self` fields (or `mut self` marker on mutating methods).
- **V3-OQ-6 (Interfaces):** Confirm `interface Name { fn method(self) -> R }` and `impl Name for Type { ... }` with fat-pointer dynamic dispatch so heterogeneous `[Shape]` lists work cleanly (coverage tasks `T08`/`T09`).
- **V3-OQ-7 (Generics):** Confirm compile-time monomorphization (`fn f<T>(...)`, `struct Box<T> { ... }`) without runtime boxing.
- **V3-OQ-8 (Closure syntax):** Choose:
  - Option A (Rust-like, compact): `|x: i64| x * 2` and `|x: i64| -> i64 { return x * 2 }`
  - Option B (keyword-based): `fn(x: i64) -> i64 { return x * 2 }`
- **V3-OQ-9 (`Map<K, V>` & `Set<T>` API):** Confirm built-ins `map_new`, `map_set`, `map_get` (`V?`), `map_has`, `map_remove`, `map_keys`, and `set_new`, `set_add`, `set_has`, `set_remove`, `set_items` (plus `len` on both), with `let mut` required for mutations.
- **V3-OQ-10 (Scope of `examples/expr_eval.jn`):** Confirm expression evaluator supports `+`, `-`, `*`, `/`, unary `-`, parentheses, `f64` numbers, and returns `Result<f64, String>` with clean error messages.
