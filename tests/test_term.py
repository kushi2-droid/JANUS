"""Tests for v0.2-04: Terminal input, timing, and cursor runtime."""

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
    RUNTIME_DIR / "jn_term.c",
]


def _compile_and_run(source: str) -> subprocess.CompletedProcess:
    with tempfile.TemporaryDirectory() as tmp:
        c_file = Path(tmp) / "term_test.c"
        exe_file = Path(tmp) / ("term_test.exe" if os.name == "nt" else "term_test")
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


class TestTermRuntime(unittest.TestCase):
    def test_passing_sleep_clear_print_at_and_restore(self) -> None:
        source = """
#include <assert.h>
#include "jn_term.h"

int main(void) {
    jn_arc_reset_counters();
    jn_sleep_ms(0);
    JnString *msg = jn_string_from_cstr("X");
    jn_clear_screen();
    jn_print_at(2, 1, msg);
    jn_arc_release(&msg->header);
    assert(jn_arc_live_allocs() == 0);
    return 0;
}
"""
        res = _compile_and_run(source)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("\x1b[2;3HX", res.stdout)

    def test_failing_negative_sleep_and_coords_trap(self) -> None:
        res1 = _compile_and_run('#include "jn_term.h"\nint main(void) { jn_sleep_ms(-1); return 0; }\n')
        self.assertEqual(res1.returncode, 1)
        self.assertIn("negative", res1.stderr)

        res2 = _compile_and_run(
            '#include "jn_term.h"\n'
            'int main(void) { JnString *s = jn_string_from_cstr("a"); jn_print_at(-1, 0, s); return 0; }\n'
        )
        self.assertEqual(res2.returncode, 1)
        self.assertIn("negative", res2.stderr)

    def test_posix_feature_test_macro_before_includes(self) -> None:
        term_c = (RUNTIME_DIR / "jn_term.c").read_text(encoding="utf-8")
        first_include = term_c.find("#include")
        macro_pos = term_c.find("#define _POSIX_C_SOURCE 200809L")
        self.assertNotEqual(macro_pos, -1, "missing '#define _POSIX_C_SOURCE 200809L' in jn_term.c")
        self.assertLess(macro_pos, first_include, "_POSIX_C_SOURCE must be defined before any #include")


if __name__ == "__main__":
    unittest.main()
