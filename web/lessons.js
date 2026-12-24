/* Curriculum data for the Learn JANUS guide and playground example list.
 * Every example file lives in web/examples/*.jn with expected .out or .err files
 * checked in CI by scripts/verify_web_examples.py.
 */

window.JANUS_PLAYGROUND_EXAMPLES = [
  {
    id: "01_hello_world",
    label: "Hello world",
    file: "./examples/01_hello_world.jn",
    stdin: ""
  },
  {
    id: "expr_eval",
    label: "Expression evaluator",
    file: "./examples/expr_eval.jn",
    stdin: ""
  },
  {
    id: "todo",
    label: "Todo manager (v0.4 JSON + files)",
    file: "./examples/todo.jn",
    stdin: ""
  },
  {
    id: "08_enums_and_match",
    label: "Expression tree (enum and match)",
    file: "./examples/08_enums_and_match.jn",
    stdin: ""
  },
  {
    id: "11_methods_and_interfaces",
    label: "Areas (methods and interfaces)",
    file: "./examples/11_methods_and_interfaces.jn",
    stdin: ""
  },
  {
    id: "10_maps_and_sets",
    label: "Menu prices (Map and Set)",
    file: "./examples/10_maps_and_sets.jn",
    stdin: ""
  },
  {
    id: "stdin_sum",
    label: "Read input (read_int)",
    file: "./examples/stdin_sum.jn",
    stdin: "14\n28\n"
  },
  {
    id: "error_immutable",
    label: "Compile error: immutable variable",
    file: "./examples/error_immutable.jn",
    stdin: ""
  },
  {
    id: "error_div_zero",
    label: "Runtime error: division by zero",
    file: "./examples/error_div_zero.jn",
    stdin: ""
  },
  {
    id: "infinite_loop",
    label: "Long loop (test Stop / timeout)",
    file: "./examples/infinite_loop.jn",
    stdin: ""
  }
];

window.JANUS_LESSONS = [
  {
    id: "01_hello_world",
    title: "Hello world",
    file: "./examples/01_hello_world.jn",
    body: [
      "Every JANUS program starts in `fn main()`. Blocks use curly braces, comments start with `//`, and a newline ends a statement. There are no semicolons.",
      "`print` takes one value and adds a newline at the end. Inside double quotes, `{name}` inserts the value of an expression. Write `{{` or `}}` if you want a literal brace."
    ],
    note: "In the browser, `print` writes to the output panel. Locally, the generated C11 calls `printf` and flushes stdout after every line.",
    tryIt: "Change `city` to another place name and add a third `print` line."
  },
  {
    id: "02_variables",
    title: "Variables",
    file: "./examples/02_variables.jn",
    body: [
      "`let` creates an immutable variable. Add `mut` when the value needs to change later. The compiler infers the type from the right-hand side, or you can write it after a colon like `let tax: i64 = 18`.",
      "JANUS forbids reusing the same variable name in the same function (no shadowing). Different functions can use the same names."
    ],
    tryIt: "Remove `mut` from `let mut total = 350` and run it to see the compile error and suggested fix."
  },
  {
    id: "03_types",
    title: "Types",
    file: "./examples/03_types.jn",
    body: [
      "The basic value types are `i64` (checked 64-bit integer), `f64` (decimal float), `char` (single-quoted Unicode scalar), `bool` (`true` or `false`), and `String` (UTF-8 text).",
      "JANUS never mixes `i64` and `f64` silently. Use `to_f64` and `to_i64` to convert. Integer literals accept decimal digits only (no underscores or `0x` hex yet). Float literals require a decimal point such as `32.0`. Integer overflow and division by zero stop the program; float division by zero produces `inf` or `nan`."
    ],
    tryIt: "Change `celsius` to `0` and `100` to check freezing and boiling points."
  },
  {
    id: "04_if_and_loops",
    title: "If and loops",
    file: "./examples/04_if_and_loops.jn",
    body: [
      "Conditions do not need parentheses, and they must be `bool`. For multi-line `{ ... }` blocks, put `else` on the same line as the closing brace: `} else {`. Single-statement `if`, `else if`, and `else` branches may omit braces (e.g. `if x > 0 return x`), and `else` binds to the nearest preceding `if`. Combine checks with `and`, `or`, and `not`. `and` and `or` short-circuit left to right.",
      "`for day in 1..6` stops before `6`. `while` repeats while its condition stays true. Both loops support `break` and `continue`."
    ],
    tryIt: "Change `member` to `true` and skip day `5` instead of day `3`."
  },
  {
    id: "05_functions",
    title: "Functions",
    file: "./examples/05_functions.jn",
    body: [
      "Write parameter types and the return type after `->`. Functions with no `->` return nothing. The compiler collects every top-level signature before checking function bodies, so `main` can call functions declared below it, and two functions can call each other.",
      "Parameters are immutable inside the function body. Every branch of a function with a return type must return a value."
    ],
    tryIt: "Call `fib(12)` and `is_even(9)` from `main`."
  },
  {
    id: "06_strings_and_lists",
    title: "Strings and lists",
    file: "./examples/06_strings_and_lists.jn",
    body: [
      "Strings concatenate with `+`, compare contents with `==` and `!=`, and report UTF-8 byte length with `len(s)`. `char_at(s, i)` reads a character at a checked index.",
      "Lists `[T]` hold one type and check bounds on every read and write. Empty lists need a type annotation. Calling `push`, `pop`, or assigning `items[i] = ...` requires `let mut items`. `pop` stops the program if the list is empty."
    ],
    tryIt: "Change the loop to print `items[0]` and try reading `items[9]` to see the bounds error."
  },
  {
    id: "07_structs",
    title: "Structs",
    file: "./examples/07_structs.jn",
    body: [
      "A `struct` groups named fields, one field per line in the declaration. In a struct literal (`LineItem { ... }`), separate fields with commas. Every field must be supplied when you create a value.",
      "Structs are reference-counted on the heap. Updating a field like `paper.qty = 3` requires `let mut paper` on the variable."
    ],
    tryIt: "Add a `discount_cents: i64` field to `LineItem` and subtract it inside `line_total`."
  },
  {
    id: "08_enums_and_match",
    title: "Enums and match",
    file: "./examples/08_enums_and_match.jn",
    body: [
      "An `enum` lists variants that can carry data, including recursive references to the same enum. No manual pointer boxing is needed.",
      "`match` checks at compile time that you handled every variant. Use `_ => ...` as a fallback arm if you do not list them all."
    ],
    tryIt: "Remove the `Expr.Neg` arm and run to see the exhaustiveness error."
  },
  {
    id: "09_optionals_and_errors",
    title: "Optionals and errors",
    file: "./examples/09_optionals_and_errors.jn",
    body: [
      "`T?` represents a value that may be absent (`none`) or present (`some(v)` or a plain `T`, which wraps automatically). Inspect it with `match`, `is_some(x)`, or `unwrap(x)`.",
      "`Result<T, E>` returns `ok(value)` or `err(reason)`. Postfix `?` unwraps `ok` or `some` and returns early on `err` or `none`, releasing active reference-counted locals and partially built temporaries. There are no exceptions."
    ],
    tryIt: "Change `split_twice(40, 4)` to `split_twice(40, 1)` and trace how `?` passes the value through."
  },
  {
    id: "10_maps_and_sets",
    title: "Maps and sets",
    file: "./examples/10_maps_and_sets.jn",
    body: [
      "`Map<K, V>` and `Set<T>` are hash tables keyed by `i64`, `bool`, `char`, or `String`. Create them with `map_new()` or `set_new()` and a type annotation.",
      "`map_get(m, key)` returns `V?` so missing keys cannot crash silently. Use `map_set`, `map_remove`, `map_keys`, `set_add`, `set_has`, `set_remove`, and `set_items`. Any mutation requires `let mut`."
    ],
    tryIt: "Add a call to `map_remove(prices, \"coffee\")` and print `len(prices)` after."
  },
  {
    id: "11_methods_and_interfaces",
    title: "Methods and interfaces",
    file: "./examples/11_methods_and_interfaces.jn",
    body: [
      "Put methods in an `impl Type` block. Use `self` for read-only methods and `mut self` when a method updates fields; calling a `mut self` method requires a `let mut` variable.",
      "An `interface` lists method signatures. `impl Area for Room` wires up dynamic dispatch so `[Area]` can store both `Room` and `RoundTable` values. Interfaces cannot be generic yet."
    ],
    tryIt: "Add a `Square` struct with a `side: f64` field and implement `Area` for it."
  },
  {
    id: "12_generics",
    title: "Generics",
    file: "./examples/12_generics.jn",
    body: [
      "Functions, structs, and enums accept type parameters in `<T>`. The compiler duplicates and specializes each concrete type at compile time (monomorphization), so there is no runtime boxing.",
      "Pass explicit type arguments such as `Reading<f64> { ... }` and `pick_first<String>(...)`. Generic interfaces and generic `impl<T>` blocks are not supported yet."
    ],
    tryIt: "Add a `Reading<i64>` for a counter and print its label and value."
  },
  {
    id: "13_closures",
    title: "Closures",
    file: "./examples/13_closures.jn",
    body: [
      "Write short closures as `|x: i64| x * 2` or block closures as `|x: i64| -> i64 { return x * 2 }`. Their type is `fn(i64) -> i64`.",
      "Outer variables referenced inside a closure are captured into a reference-counted environment, so closures can be stored in variables, passed to functions, and returned safely. Nested `let`, `for`, and `match` bindings stay local."
    ],
    tryIt: "Change the closure to `|price: i64| price - discount` (expression form) and verify it prints the same output."
  },
  {
    id: "14_memory_and_weak_refs",
    title: "Memory and weak references",
    file: "./examples/14_memory_and_weak_refs.jn",
    body: [
      "Strings, lists, maps, sets, structs, enums, interfaces, and closure environments use automatic reference counting (ARC). Dropping a value destroys its payload at zero strong references and frees its header once weak references also reach zero. Dropping deep chains uses a non-recursive worklist so long lists do not overflow the C stack.",
      "To avoid reference cycles, mark back-links with `weak`. A `weak` field can start as `none` or reference an existing struct. Check it with `is_alive(w)`, convert safely with `weak_upgrade(w) -> T?`, or call `weak_get(w)` (which stops the program if the target is missing or already gone)."
    ],
    note: "Current limits: JANUS is single-threaded with no manual allocators, C interop, or networking yet. File I/O uses a temporary in-memory filesystem in this browser playground. Live keyboard functions (`term_init`, `read_key`) only work in a local terminal. Expression, block, and type nesting are capped at 64 levels.",
    tryIt: "Replace `weak_upgrade(w)` with `weak_get(w).name` inside `show_parent` and run it to see the runtime error on `cleared`."
  }
];
