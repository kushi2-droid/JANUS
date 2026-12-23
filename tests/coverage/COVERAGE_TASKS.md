# JANUS 100-Task Coverage Test

Status: **FROZEN (approved before v0.1).** Do not remove, replace, or simplify any task.

## Rules

- Each task will have a JANUS program (`.jn`), defined input, and expected output. Interactive games are verified by playing them.
- A task passes only if JANUS and its standard library do the work. Hand-written C for that task does not count.
- `janus coverage` prints the score by area.
- Never remove, replace, or simplify a task to raise the score.
- **Completion criteria:** at least 90 of the 100 tasks pass, every area except *Threads and networking* scores at least 80%, and all other tests pass.

## Summary by Area

| # | Area | Tasks | 80% Threshold |
| --- | --- | ---: | ---: |
| 1 | Basics | 15 | 12 |
| 2 | Functions and recursion | 10 | 8 |
| 3 | Strings | 15 | 12 |
| 4 | Lists | 15 | 12 |
| 5 | Maps and sets | 8 | 7 |
| 6 | Structs, enums, methods, interfaces | 10 | 8 |
| 7 | Generics and closures | 5 | 4 |
| 8 | Errors | 4 | 4 |
| 9 | Files and input | 8 | 7 |
| 10 | Games and projects | 5 | 4 |
| 11 | Threads and networking | 5 | N/A |
| | **Total** | **100** | **≥ 90 overall** |

---

## 1. Basics (15 tasks)

| ID | Short Name | Input | Expected Output Format |
| --- | --- | --- | --- |
| B01 | Hello World | None | Single line: `Hello, World!` |
| B02 | Sum of two integers | Two integers `a`, `b` on stdin | Single integer `a + b` |
| B03 | Difference, product, quotient, remainder | Two integers `a`, `b` (`b != 0`) | Four lines: `a - b`, `a * b`, `a / b`, `a % b` |
| B04 | Average of N integers | `N`, followed by `N` integers | Average value formatted as a number |
| B05 | Even or odd | One integer `n` | `even` or `odd` |
| B06 | Sign check | One integer `n` | `positive`, `negative`, or `zero` |
| B07 | Maximum of three | Three integers `a`, `b`, `c` | Single integer `max(a, b, c)` |
| B08 | Leap year check | One year integer `y` | `leap` or `common` |
| B09 | Multiplication table | One integer `n` | 10 lines: `n x i = prod` for `i` in `1..10` |
| B10 | Sum 1 to N | One non-negative integer `N` | Single integer `N * (N + 1) / 2` |
| B11 | Count down loop | One positive integer `N` | `N` down to `1` (one per line), then `Done` |
| B12 | FizzBuzz | One positive integer `N` | `N` lines: `Fizz`, `Buzz`, `FizzBuzz`, or the integer |
| B13 | Sum of digits | One non-negative integer `n` | Single integer sum of base-10 digits |
| B14 | Reverse integer digits | One non-negative integer `n` | Single integer with digits reversed |
| B15 | Simple prime test | One integer `n` | `prime` or `composite` |

## 2. Functions and recursion (10 tasks)

| ID | Short Name | Input | Expected Output Format |
| --- | --- | --- | --- |
| F01 | Add and multiply helpers | Two integers `a`, `b` | Two lines: `add(a, b)` and `mul(a, b)` |
| F02 | Factorial (recursive) | One integer `n` (`0 <= n <= 20`) | Single integer `n!` |
| F03 | Fibonacci (recursive) | One integer `n` (`0 <= n <= 30`) | Single integer `fib(n)` |
| F04 | Fibonacci (iterative) | One integer `n` (`0 <= n <= 90`) | Single integer `fib(n)` |
| F05 | Greatest common divisor (Euclid) | Two integers `a`, `b` | Single integer `gcd(a, b)` |
| F06 | Least common multiple | Two positive integers `a`, `b` | Single integer `lcm(a, b)` |
| F07 | Fast integer power | Base `b`, non-negative exponent `e` | Single integer `b^e` |
| F08 | Recursive sum of 1..N | One non-negative integer `N` | Single integer sum |
| F09 | Recursive binary search helper | Sorted sequence + target integer | Index of target, or `-1` |
| F10 | Tower of Hanoi | Disk count `n` (`1 <= n <= 6`) | Lines `move A -> C` plus final move count |

## 3. Strings (15 tasks)

| ID | Short Name | Input | Expected Output Format |
| --- | --- | --- | --- |
| S01 | String length | One line of text | Single integer character/length count |
| S02 | String concatenation | Two lines of text | Combined line |
| S03 | Reverse string | One line of text | Reversed text on one line |
| S04 | Palindrome check | One line of text | `true` or `false` |
| S05 | Count vowels | One line of text | Single integer vowel count |
| S06 | To uppercase | One line of ASCII text | Uppercased line |
| S07 | To lowercase | One line of ASCII text | Lowercased line |
| S08 | Trim whitespace | One line with leading/trailing spaces | Trimmed line |
| S09 | Split by delimiter | Delimiter and text line | One token per line |
| S10 | Join list with separator | Separator and `N` lines | Single joined line |
| S11 | Substring search | Haystack line and needle line | First index, or `-1` |
| S12 | Replace all occurrences | Text, target, replacement | Updated text line |
| S13 | Starts with / ends with | Text, prefix, suffix | Two lines: `true`/`false` each |
| S14 | String to integer | Numeric string (e.g. `"-42"`) | Parsed integer value |
| S15 | Integer to string | One integer `n` | Formatted decimal string and length |

## 4. Lists (15 tasks)

| ID | Short Name | Input | Expected Output Format |
| --- | --- | --- | --- |
| L01 | Sum of list | `N`, then `N` integers | Single integer sum |
| L02 | Minimum and maximum | `N`, then `N` integers | Two lines: `min` and `max` |
| L03 | Linear search | `N`, `N` integers, target | First index, or `-1` |
| L04 | Binary search | `N`, `N` sorted integers, target | Index, or `-1` |
| L05 | Reverse list | `N`, then `N` integers | Space-separated reversed list |
| L06 | Count occurrences | `N`, `N` integers, target | Single integer count |
| L07 | Sort ascending (bubble/insertion) | `N`, then `N` integers | Space-separated sorted list |
| L08 | Sort ascending (merge/quick) | `N`, then `N` integers | Space-separated sorted list |
| L09 | Remove duplicates (preserve order) | `N`, then `N` integers | Space-separated unique list |
| L10 | Filter evens | `N`, then `N` integers | Space-separated even integers |
| L11 | Rotate list left by K | `N`, `N` integers, `K` | Space-separated rotated list |
| L12 | Merge two sorted lists | Two sorted integer lists | Single space-separated merged sorted list |
| L13 | Matrix addition | Dimensions `R C`, two `R x C` matrices | `R` lines of `C` space-separated sums |
| L14 | Matrix transpose | Dimensions `R C`, one `R x C` matrix | `C` lines of `R` space-separated values |
| L15 | Matrix multiplication | `R K`, `R x K` matrix, `K C`, `K x C` matrix | `R` lines of `C` space-separated products |

## 5. Maps and sets (8 tasks)

| ID | Short Name | Input | Expected Output Format |
| --- | --- | --- | --- |
| M01 | Word frequency count | Text line of space-separated words | Sorted `word: count` lines |
| M02 | Phone book lookup | `N` name/number pairs, query name | Number, or `not found` |
| M03 | Phone book update and delete | Initial entries + add/update/delete ops | Resulting sorted `name: number` lines |
| M04 | Unique items count | `N`, then `N` strings | Single integer count of unique items |
| M05 | Set union and intersection | Two lists of integers | Two sorted space-separated lines: union, intersection |
| M06 | Set difference | Two lists of integers | Sorted space-separated elements in first but not second |
| M07 | First non-repeating character | One string | Character, or `none` |
| M08 | Group anagrams | `N`, then `N` lowercase words | Sorted groups, one group per line |

## 6. Structs, enums, methods, interfaces (10 tasks)

| ID | Short Name | Input | Expected Output Format |
| --- | --- | --- | --- |
| T01 | Student record struct | Name, age, grade | Formatted summary line |
| T02 | Student average across records | `N` student records | Class average |
| T03 | Point 2D struct and distance | Two points `(x1, y1)`, `(x2, y2)` | Distance value |
| T04 | Rectangle methods (area/perimeter) | Width and height | Two lines: area, perimeter |
| T05 | Traffic light enum and transition | Current state (`Red`, `Yellow`, `Green`) | Next state name |
| T06 | Shape enum with `match` | Shape tag + dimensions | Computed area |
| T07 | Optional lookup (`T?`) | Key list + query | Found value, or `none` |
| T08 | Interface `Printable` | Mixed values implementing interface | One formatted line per item |
| T09 | Interface `Shape` dispatch | List of circle/rectangle values | Area of each shape and total |
| T10 | Simple state machine enum | Sequence of event tokens | Final state name |

## 7. Generics and closures (5 tasks)

| ID | Short Name | Input | Expected Output Format |
| --- | --- | --- | --- |
| G01 | Generic `swap` or `pair` | Two ints and two strings | Swapped / paired outputs |
| G02 | Generic `Stack<T>` | Sequence of push/pop/peek ops | Popped/peeked values in LIFO order |
| G03 | Generic `Queue<T>` | Sequence of enqueue/dequeue ops | Dequeued values in FIFO order |
| G04 | Higher-order `filter` with closure | List of integers + predicate closure | Filtered space-separated list |
| G05 | Higher-order `map` (transform) with closure | List of integers + transform closure | Transformed space-separated list |

## 8. Errors (4 tasks)

| ID | Short Name | Input | Expected Output Format |
| --- | --- | --- | --- |
| E01 | Invalid integer input recovery | Non-numeric string (e.g. `"abc"`) | Clear error result handled via `Result<T, E>` (no crash) |
| E02 | Safe division with error | Two integers `a`, `b` (`b == 0` case) | Quotient on valid input, or handled error message |
| E03 | Missing file error handling | Non-existent file path | Clean error message via `Result<T, E>` (no crash) |
| E04 | Error propagation with `?` | Chain of fallible parse/compute calls | Final value on success, or propagated error message |

## 9. Files and input (8 tasks)

| ID | Short Name | Input | Expected Output Format |
| --- | --- | --- | --- |
| I01 | Write text file | Path and text lines | File created with exact content; `ok` printed |
| I02 | Read text file | Existing file path | Exact file contents printed |
| I03 | Count lines and words in file | Existing file path | Two lines: `lines: L`, `words: W` |
| I04 | Copy file | Source path and destination path | Identical destination file; byte/line count printed |
| I05 | Parse CSV file | CSV file with header + rows | Formatted rows or column summary |
| I06 | Write CSV file | Structured records | Valid RFC-style CSV file |
| I07 | Read and write JSON | JSON file path | Parsed field values and re-serialized JSON |
| I08 | Command-line arguments | Args passed to `janus run prog.jn -- a b` | Printed argument count and each argument |

## 10. Games and projects (5 tasks)

| ID | Short Name | Input | Expected Output Format |
| --- | --- | --- | --- |
| P01 | CLI Calculator | Arithmetic expression or menu commands | Computed result or clean error message |
| P02 | To-do Manager (file-backed) | Add/list/done/delete commands + storage file | Updated list persisted across runs |
| P03 | Bank Account System | Deposit/withdraw/balance/transfer commands | Balances and rejected overdraft messages |
| P04 | Tic-Tac-Toe | Sequence of player moves (playable) | Board states, valid turn handling, win/draw result |
| P05 | 2D Game (raylib) | Interactive keyboard/mouse play | Playable window with drawing, input, and sound |

## 11. Threads and networking (5 tasks)

| ID | Short Name | Input | Expected Output Format |
| --- | --- | --- | --- |
| N01 | Spawn and join worker threads | Thread count `T` | Confirmation lines and clean completion |
| N02 | Parallel sum | Large integer range + thread count `T` | Exact sum matching sequential sum |
| N03 | Shared counter with mutex | Thread count `T` and increments `M` | Exact final value `T * M` |
| N04 | Local TCP echo server/client | Message string over loopback | Echoed message matching input |
| N05 | HTTP GET fetch a page | Target HTTP URL | Status code and body snippet |
