# JANUS Language Specification — v0.3

Status: **Approved — locked for v0.3.**

This document extends v0.1 ([JANUS_LANGUAGE_SPEC.md](JANUS_LANGUAGE_SPEC.md)) and v0.2 ([JANUS_SPEC_V0_2.md](JANUS_SPEC_V0_2.md)) with the locked **v0.3** features defined in `SKILL.md`:
- `f64` (IEEE-754 double, decimal point required, explicit `to_f64`/`to_i64`, IEEE-754 div-by-zero)
- `char` (Unicode scalar value, single-quoted literals, `char_at`, `is_digit`, `char_to_i64`)
- `enum` (ARC-managed, recursive) and exhaustive `match`
- Optionals `T?` with `none`, implicit wrap, `some(v)`, `is_some(x)`, `unwrap(x)`, `weak_upgrade(w) -> T?`
- `Result<T, E>` with `ok(v)`, `err(e)`, `match`, and postfix `?` propagation (for both `Result` and `T?`)
- Methods (`impl Type { fn name(self, ...) -> R { ... } }`, requiring `mut self` + `let mut obj` for mutations)
- Interfaces (`interface Name { ... }`, `impl Name for Type { ... }`, fat-pointer dynamic dispatch)
- Generics (`<T>`, compile-time monomorphization for functions and structs)
- Closures (`|x: i64| x * 2` and `|x: i64| -> i64 { return x * 2 }`, ARC-managed env)
- `Map<K, V>` and `Set<T>` (`map_new`, `map_set`, `map_get` -> `V?`, `map_has`, `map_remove`, `map_keys`, `set_new`, `set_add`, `set_has`, `set_remove`, `set_items`, `len`)
- Milestone: **Expression Evaluator** (`examples/expr_eval.jn`) returning `Result<f64, String>`

---

## 1. Core Types Added in v0.3

| Type | Memory | Description |
| --- | --- | --- |
| `f64` | Value (`double`) | Decimal-point literals (`3.14`). Explicit `to_f64(n)` / `to_i64(x)` (traps on NaN/Inf/out-of-range). IEEE-754 `/ 0.0`. |
| `char` | Value (`uint32_t`) | Single-quoted `'a'` with escapes `\n`, `\t`, `\r`, `\\`, `\'`. Helpers: `char_at(s, i) -> char`, `is_digit(c) -> bool`, `char_to_i64(c) -> i64`. |
| `enum Name` | ARC-managed | `enum Name { Variant(T1, T2), UnitVariant }`. Supports recursive enums. |
| `T?` | Tagged value | Optional: `none` or implicitly wrapped `T`. Match with `some(v)` / `none`, or `is_some(x)` / `unwrap(x)`. |
| `Result<T, E>` | Tagged value | `ok(v)` or `err(e)`. Match with `ok(v)` / `err(e)`. Postfix `?` propagates `err(e)` / `none` with full ARC cleanup. |
| `Map<K, V>` | ARC-managed | Hash map keyed by `i64`, `bool`, `char`, or `String`. |
| `Set<T>` | ARC-managed | Hash set of `i64`, `bool`, `char`, or `String`. |
| `fn(A, ...) -> R` | ARC-managed | Closure / function value capturing outer variables in an ARC environment struct. |

---

## 2. Locked Design Decisions (V3-OQ-1 through V3-OQ-10)

- **V3-OQ-1 (`f64` & `char`):** Require decimal point in `f64` literals (`3.14`), explicit `to_f64(n)` / `to_i64(x)`, IEEE-754 float division by zero (`inf`/`nan`). `'a'` char literals with escapes `\n`, `\t`, `\r`, `\\`, `\'`, plus `char_at(s, i) -> char`, `is_digit(c)`, `char_to_i64(c)`.
- **V3-OQ-2 (`enum` & `match`):** `enum Name { Variant(T1, T2), UnitVariant }` and `match val { Name.Variant(a, b) => expr, _ => expr }` with compile-time exhaustiveness checking.
- **V3-OQ-3 (`T?` & `weak`):** `none`, implicit wrap of `T` into `T?`, `match x { some(v) => ..., none => ... }`, `is_some(x)`, `unwrap(x)`. Keep `weak_get(w) -> T` and add `weak_upgrade(w) -> T?`.
- **V3-OQ-4 (`Result<T, E>` & `?`):** `ok(val)` / `err(e)`, `match r { ok(v) => ..., err(e) => ... }`, and postfix `?` propagation on both `Result<T, E>` and `T?`.
- **V3-OQ-5 (Methods):** `impl Type { fn name(self, ...) -> R { ... } }` called as `obj.name(...)`, requiring `mut self` (and `let mut obj` at call site) for mutations.
- **V3-OQ-6 (Interfaces):** `interface Name { fn method(self) -> R }` and `impl Name for Type { ... }` with fat-pointer dynamic dispatch so heterogeneous `[Shape]` lists work.
- **V3-OQ-7 (Generics):** Compile-time monomorphization for `fn f<T>(...)` and `struct Box<T> { ... }`.
- **V3-OQ-8 (Closure syntax):** `|x: i64| x * 2` and `|x: i64| -> i64 { return x * 2 }`.
- **V3-OQ-9 (`Map<K, V>` & `Set<T>`):** `map_new`, `map_set`, `map_get` (returning `V?`), `map_has`, `map_remove`, `map_keys`, and `set_new`, `set_add`, `set_has`, `set_remove`, `set_items` (plus `len`), requiring `let mut` for mutations.
- **V3-OQ-10 (`examples/expr_eval.jn`):** Supports `+`, `-`, `*`, `/`, unary `-`, parentheses, and `f64` numbers, returning `Result<f64, String>` with clean error messages.
