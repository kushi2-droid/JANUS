# JANUS Memory Model — v0.2 (Draft)

Status: **Draft — awaiting owner approval before coding v0.2.**

This document specifies the **automatic reference counting (ARC)** and **weak reference** model for JANUS v0.2, matching the Memory Rules in `SKILL.md`.

---

## 1. Core Principles

- **Single-threaded in v0.2:** Strong and weak reference counts use plain non-atomic counters until threads are designed (after completion).
- **Two-phase teardown (per `SKILL.md`):**
  1. When `strong_count` reaches `0`, run the object's **destructor** (which releases all strong/weak references held in its fields/elements and frees any owned inner payload buffer such as a list backing array or string bytes).
  2. When **both** `strong_count == 0` **and** `weak_count == 0`, **free the ARC header itself**.
- **No dangling pointers:** As long as at least one weak reference exists, the header stays alive with `strong_count == 0`, so checking/upgrading a weak reference safely detects that the object has been destroyed.
- **Zero hidden leaks:** Compiler-generated scope cleanup releases every local ARC binding on normal block exit, early `return`, `break`, and `continue`.

---

## 2. Object Header Layout (C11)

Every ARC-managed object begins with a common `JnHeader`:

```c
typedef void (*JnDropFn)(void *header);

typedef struct JnHeader {
    size_t strong_count;
    size_t weak_count;
    JnDropFn drop_fn;   /* Releases payload & child refs when strong_count hits 0 */
    bool destroyed;     /* True once drop_fn has run (guards against double-drop) */
} JnHeader;
```

- Allocation creates a header with `strong_count = 1`, `weak_count = 0`, `destroyed = false`, and increments the global allocation counter (`jn_arc_alloc_count`).
- `drop_fn` runs **at most once**, exactly when `strong_count` transitions `1 -> 0` and `destroyed == false`.
- The header is freed via `jn_arc_free_raw` (incrementing `jn_arc_free_count`) only when `strong_count == 0 && weak_count == 0`.

---

## 3. Runtime Operations

| Operation | Behavior |
| --- | --- |
| `jn_arc_retain(JnHeader *h)` | If `h != NULL`, increments `h->strong_count` (traps on overflow). |
| `jn_arc_release(JnHeader *h)` | If `h == NULL`, returns. Decrements `h->strong_count`. If it reaches `0` and `!h->destroyed`, sets `h->destroyed = true`, calls `h->drop_fn(h)`. If `h->weak_count == 0`, frees `h`. |
| `jn_arc_weak_retain(JnHeader *h)` | If `h != NULL`, increments `h->weak_count` (traps on overflow). |
| `jn_arc_weak_release(JnHeader *h)` | If `h == NULL`, returns. Decrements `h->weak_count`. If `h->strong_count == 0 && h->weak_count == 0`, frees `h`. |
| `jn_arc_weak_upgrade(JnHeader *h)` | If `h == NULL` or `h->strong_count == 0` or `h->destroyed`, returns `NULL`. Otherwise increments `h->strong_count` and returns `h`. |

### Self-Assignment & Reassignment Rule (Mandatory Order)
When reassigning an ARC variable or field `slot = new_val`:
1. Evaluate `new_val` into a temporary (which already owns `+1` strong count, or retain it if borrowed).
2. **Retain the new value FIRST** (if not already owned).
3. Save `old_val = slot`, store `slot = new_val`.
4. **Release `old_val` LAST.**

This prevents premature destruction on self-assignment (`x = x` or `node.next = node.next`) and on overwriting a parent with its own child (`root = root.child`).

### Scope Exit, Early `return`, `break`, and `continue`
The C11 emitter tracks active ARC-managed local bindings per lexical scope (stack of scope frames inside each function):
- **Normal block exit (`}`):** release all ARC locals declared in that block in reverse declaration order.
- **`return expr`:** evaluate `expr` into a temporary (retaining it if it is a variable/field borrow so it survives cleanup), then release **all** active ARC locals in every scope of the current function (reverse order), then return the temporary.
- **`break` / `continue`:** release all active ARC locals declared in scopes inside the innermost enclosing loop (up to and including the loop body scope, reverse order), then emit `break;` or `continue;`.
- **Function parameters:** callers retain arguments when passing a borrowed value, or callee owns a parameter and releases it on function exit (exact convention: **caller-owned / callee-retains** on entry, callee releases on exit — simple, uniform, immune to aliasing bugs when the same variable is passed twice like `f(x, x)`!).

### Temporaries
Any expression that produces an owned ARC value (e.g., string literal promoted to `String`, string interpolation result, concatenation, struct construction, list construction, function call return) is bound to a named C temporary `jn_tmp_<n>` and released at the end of the enclosing statement if not moved into a `let`, assignment, or outer owner.

---

## 4. Cycle Breaking with Weak References

Example (parent/child cycle):
- `parent` holds a **strong** reference to `child`.
- `child` holds a **weak** reference to `parent`.
- Dropping the external reference to `parent`:
  1. `parent.strong_count` hits `0` → `parent.drop_fn` releases `child`.
  2. `child.strong_count` hits `0` → `child.drop_fn` releases weak ref to `parent` (`parent.weak_count` hits `0` → `parent` header freed!), then frees `child` header.
- Result: zero leaked headers, zero double-frees, zero dangling reads.

---

## 5. Leak Verification & Counters

The runtime exposes test inspection functions:
- `int64_t jn_arc_live_allocs(void)` — returns `alloc_count - free_count` (also tracking inner payload buffers via the same raw allocator wrappers `jn_mem_alloc` / `jn_mem_realloc` / `jn_mem_free` so string/list buffer leaks are caught too!).
- `uint64_t jn_arc_alloc_count(void)` / `uint64_t jn_arc_free_count(void)`

Every ARC test suite verifies `jn_arc_live_allocs() == 0` at program end for:
1. Simple creation and scope exit
2. Reassignment (`x = y`)
3. Self-assignment (`x = x`) and field self-assignment (`n.next = n.next`)
4. Early `return` from nested blocks
5. `break` and `continue` from nested loops with ARC locals
6. Nested objects (lists of structs, structs containing `String` and lists)
7. Parent/child cycle broken with `weak` references
8. AddressSanitizer (`-fsanitize=address`) where supported by the host compiler (checked during v0.2 setup)
