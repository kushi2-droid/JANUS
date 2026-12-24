"""Tests for v0.4-04 core stdlib modules."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from compiler.cli import _compile_c_to_exe, compile_to_c
from web.runner import run_janus


def _run_both(src: str, expected: str, stdin_text: str = "", args=None) -> None:
    c_code = compile_to_c(src, "stdlib_test.jn")
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / ("stdlib_test.exe" if os.name == "nt" else "stdlib_test")
        _compile_c_to_exe(c_code, exe, check_leaks=True)
        proc = subprocess.run([str(exe), *(args or [])], input=stdin_text, capture_output=True, text=True, timeout=15)
        assert proc.returncode == 0, f"native failed: {proc.stderr}"
        assert proc.stdout == expected, f"native mismatch:\n{proc.stdout!r}\nvs\n{expected!r}"

    bres = run_janus(src, stdin_text, "stdlib_test.jn", cli_args=args, mem_fs={})
    assert bres["ok"], f"browser failed: {bres['stderr']}"
    assert bres["stdout"] == expected, f"browser mismatch:\n{bres['stdout']!r}\nvs\n{expected!r}"


class TestStdlibCore(unittest.TestCase):
    def test_passing_strings_and_parse_i64(self) -> None:
        src = """
import "strings"

fn main() {
    print(strings.trim("  hello janus  "))
    print(strings.starts_with("janus lang", "janus"))
    print(strings.ends_with("todo.json", ".json"))
    print(strings.find("hello world", "world"))
    print(strings.find("hello world", "xyz"))
    let parts = strings.split("a,b,c", ",")
    print(strings.join(parts, " | "))
    print(strings.replace_all("one-two-one", "one", "1"))
    print(strings.to_upper("Hello!"))
    print(strings.to_lower("HeLLo!"))
    print(strings.reverse("abcde"))
    match strings.parse_i64(" -42 ") {
        ok(n) => print(n)
        err(e) => print("err: " + e)
    }
    match strings.parse_i64("abc") {
        ok(n) => print(n)
        err(_) => print("bad_int_ok")
    }
}
"""
        _run_both(
            src,
            "hello janus\ntrue\ntrue\n6\n-1\na | b | c\n1-two-1\nHELLO!\nhello!\nedcba\n-42\nbad_int_ok\n",
        )

    def test_passing_collections_math_args_time_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fpath = str((Path(tmp) / "f.txt").resolve()).replace("\\", "/")
            src = f"""
import "collections" as col
import "math"
import "args"
import "time"
import "files"

fn is_even(n: i64) -> bool {{
    return n % 2 == 0
}}

fn double_it(n: i64) -> i64 {{
    return n * 2
}}

fn main() {{
    let sorted = col.sort_i64([5, 2, 9, 1, 5])
    for x in sorted {{
        print(x)
    }}
    let rev = col.reverse_i64([1, 2, 3])
    print(rev[0])
    let uniq = col.unique_i64([3, 1, 3, 2, 1])
    print(len(uniq))
    let evens = col.filter_i64([1, 2, 3, 4], |x: i64| x % 2 == 0)
    print(len(evens))
    let doubled = col.map_i64([1, 2, 3], |x: i64| x * 2)
    print(doubled[2])

    let mut st = col.stack_new<i64>()
    st = col.stack_push<i64>(st, 10)
    st = col.stack_push<i64>(st, 20)
    let p1 = col.stack_pop<i64>(st)
    match p1.value {{
        some(v) => print(v)
        none => print("empty")
    }}

    print(math.sqrt_f64(25.0))
    print(math.abs_i64_val(-7))
    print(args.count())
    print(time.unix_ms() > 1000000000000)

    match files.write("{fpath}", "saved") {{
        ok(_) => print("w_ok")
        err(e) => print(e)
    }}
    match files.read("{fpath}") {{
        ok(t) => print(t)
        err(e) => print(e)
    }}
    match files.read("{fpath}.nope") {{
        ok(_) => print("unexpected")
        err(_) => print("miss_ok")
    }}
}}
"""
            _run_both(
                src,
                "1\n2\n5\n5\n9\n3\n3\n2\n6\n20\n5\n7\n2\ntrue\nw_ok\nsaved\nmiss_ok\n",
                args=["x", "y"],
            )


if __name__ == "__main__":
    unittest.main()
