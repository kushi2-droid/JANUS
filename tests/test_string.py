"""Tests for v0.2-02: ARC-managed String runtime."""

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
]


def _compile_and_run(source: str) -> subprocess.CompletedProcess:
    with tempfile.TemporaryDirectory() as tmp:
        c_file = Path(tmp) / "str_test.c"
        exe_file = Path(tmp) / ("str_test.exe" if os.name == "nt" else "str_test")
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


class TestStringRuntime(unittest.TestCase):
    def test_passing_concat_format_eq_len_and_zero_leaks(self) -> None:
        source = """
#include <assert.h>
#include <stdio.h>
#include "jn_string.h"

int main(void) {
    jn_arc_reset_counters();
    JnString *a = jn_string_from_cstr("Score: ");
    JnString *b = jn_string_from_i64(42);
    JnString *c = jn_string_concat(a, b);
    JnString *expected = jn_string_from_cstr("Score: 42");
    JnString *t = jn_string_from_bool(true);
    JnString *f = jn_string_from_bool(false);

    assert(jn_string_eq(c, expected));
    assert(jn_string_neq(a, b));
    assert(jn_string_len(c) == 9);
    assert(jn_string_len(t) == 4);
    assert(jn_string_len(f) == 5);
    jn_print_string(c);

    jn_arc_release(&a->header);
    jn_arc_release(&b->header);
    jn_arc_release(&c->header);
    jn_arc_release(&expected->header);
    jn_arc_release(&t->header);
    jn_arc_release(&f->header);
    assert(jn_arc_live_allocs() == 0);
    return 0;
}
"""
        res = _compile_and_run(source)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout.strip(), "Score: 42")

    def test_failing_null_concat_traps(self) -> None:
        source = """
#include "jn_string.h"

int main(void) {
    JnString *a = jn_string_from_cstr("hi");
    (void)jn_string_concat(a, NULL);
    return 0;
}
"""
        res = _compile_and_run(source)
        self.assertEqual(res.returncode, 1)
        self.assertIn("null String", res.stderr)


if __name__ == "__main__":
    unittest.main()
