"""Tests for v0.2-03: ARC-managed dynamic list runtime."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNTIME_DIR = ROOT / "runtime"
RUNTIME_SOURCES = [
    RUNTIME_DIR / "jn_runtime.c",
    RUNTIME_DIR / "jn_arc.c",
    RUNTIME_DIR / "jn_string.c",
    RUNTIME_DIR / "jn_list.c",
]


def _compile_and_run(source: str) -> subprocess.CompletedProcess:
    with tempfile.TemporaryDirectory() as tmp:
        c_file = Path(tmp) / "list_test.c"
        exe_file = Path(tmp) / ("list_test.exe" if os.name == "nt" else "list_test")
        c_file.write_text(source, encoding="utf-8")
        cmd = [
            "gcc",
            "-std=c11",
            "-Wall",
            "-Wextra",
            "-Werror",
            f"-I{RUNTIME_DIR}",
            str(c_file),
            *[str(s) for s in RUNTIME_SOURCES],
            "-o",
            str(exe_file),
        ]
        comp = subprocess.run(cmd, capture_output=True, text=True)
        if comp.returncode != 0:
            raise AssertionError(f"C compile failed:\n{comp.stderr}")
        return subprocess.run([str(exe_file)], capture_output=True, text=True)


class TestListRuntime(unittest.TestCase):
    def test_passing_push_pop_get_set_nested_strings_and_zero_leaks(self) -> None:
        source = """
#include <assert.h>
#include <stdio.h>
#include "jn_list.h"
#include "jn_string.h"

int main(void) {
    jn_arc_reset_counters();

    JnList *nums = jn_list_new(sizeof(int64_t), NULL, NULL);
    for (int64_t i = 0; i < 20; i++) {
        jn_list_push(nums, &i);
    }
    assert(jn_list_len(nums) == 20);
    int64_t v = 0;
    jn_list_get(nums, 5, &v);
    assert(v == 5);
    int64_t replacement = 99;
    jn_list_set(nums, 5, &replacement);
    jn_list_get(nums, 5, &v);
    assert(v == 99);
    jn_list_pop(nums, &v);
    assert(v == 19);
    jn_arc_release(&nums->header);
    assert(jn_arc_live_allocs() == 0);

    /* Nested ARC Strings + self-assignment */
    JnList *words = jn_list_new(sizeof(JnString *), jn_elem_arc_retain, jn_elem_arc_release);
    JnString *hello = jn_string_from_cstr("hello");
    jn_list_push(words, &hello);
    jn_arc_release(&hello->header);

    JnString *same = NULL;
    jn_list_get(words, 0, &same);
    jn_list_set(words, 0, &same);
    jn_arc_release(&same->header);

    JnString *popped = NULL;
    jn_list_pop(words, &popped);
    jn_print_string(popped);
    jn_arc_release(&popped->header);
    jn_arc_release(&words->header);
    assert(jn_arc_live_allocs() == 0);
    return 0;
}
"""
        res = _compile_and_run(source)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout.strip(), "hello")

    def test_failing_oob_index_and_empty_pop_trap(self) -> None:
        cases = [
            ("int64_t out = 0; jn_list_get(xs, 0, &out);", "out of bounds"),
            ("int64_t out = 0; jn_list_get(xs, -1, &out);", "out of bounds"),
            ("int64_t out = 0; jn_list_pop(xs, &out);", "empty list"),
        ]
        for stmt, expected in cases:
            with self.subTest(stmt=stmt):
                source = f"""
#include "jn_list.h"
int main(void) {{
    JnList *xs = jn_list_new(sizeof(int64_t), NULL, NULL);
    {stmt}
    jn_arc_release(&xs->header);
    return 0;
}}
"""
                res = _compile_and_run(source)
                self.assertEqual(res.returncode, 1)
                self.assertIn(expected, res.stderr)


if __name__ == "__main__":
    unittest.main()
