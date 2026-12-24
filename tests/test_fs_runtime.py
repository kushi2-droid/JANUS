"""Tests for v0.4-01: C11 OS I/O (jn_fs.h/.c) and math helpers."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from compiler.cli import find_c_compiler

REPO_ROOT = Path(__file__).resolve().parent.parent
RUNTIME_DIR = REPO_ROOT / "runtime"
RUNTIME_SOURCES = [
    RUNTIME_DIR / "jn_runtime.c",
    RUNTIME_DIR / "jn_arc.c",
    RUNTIME_DIR / "jn_string.c",
    RUNTIME_DIR / "jn_list.c",
    RUNTIME_DIR / "jn_map.c",
    RUNTIME_DIR / "jn_term.c",
    RUNTIME_DIR / "jn_fs.c",
]


def _compile_and_run_c(c_source: str, args=None, stdin_text: str = "") -> subprocess.CompletedProcess:
    cc = find_c_compiler()
    with tempfile.TemporaryDirectory() as tmp:
        c_file = Path(tmp) / "test_fs.c"
        exe = Path(tmp) / ("test_fs.exe" if os.name == "nt" else "test_fs")
        c_file.write_text(c_source, encoding="utf-8")
        cmd = [cc, "-std=c11", "-Wall", "-Wextra", "-Werror", f"-I{RUNTIME_DIR}", str(c_file), *[str(s) for s in RUNTIME_SOURCES], "-o", str(exe)]
        if os.name != "nt":
            cmd.append("-lm")
        build = subprocess.run(cmd, capture_output=True, text=True)
        assert build.returncode == 0, f"C compile failed:\n{build.stderr}"
        return subprocess.run([str(exe), *(args or [])], input=stdin_text, capture_output=True, text=True, timeout=15)


class TestFsRuntime(unittest.TestCase):
    def test_passing_files_lines_args_time_math_and_zero_leaks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fpath = str((Path(tmp) / "sample.txt").resolve()).replace("\\", "/")
            c_src = f"""
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "jn_arc.h"
#include "jn_fs.h"
#include "jn_runtime.h"

int main(int argc, char **argv) {{
    jn_runtime_init();
    jn_arc_reset_counters();
    jn_set_cli_args(argc, argv);

    JnString *path = jn_string_from_cstr("{fpath}");
    JnString *body = jn_string_from_cstr("line1\\n");
    JnString *more = jn_string_from_cstr("line2");
    JnString *err = NULL;
    JnString *out = NULL;

    assert(!jn_file_exists(path));
    assert(jn_fs_write_file(path, body, &err));
    assert(err == NULL);
    assert(jn_file_exists(path));
    assert(jn_fs_append_file(path, more, &err));
    assert(err == NULL);
    assert(jn_fs_read_file(path, &out, &err));
    assert(strcmp(jn_string_cstr(out), "line1\\nline2") == 0);
    jn_arc_release((JnHeader *)out);

    JnString *l1 = NULL;
    JnString *l2 = NULL;
    assert(jn_fs_read_line(&l1, &err));
    assert(strcmp(jn_string_cstr(l1), "hello") == 0);
    assert(jn_fs_read_line(&l2, &err));
    assert(strcmp(jn_string_cstr(l2), "world") == 0);
    JnString *eof = NULL;
    assert(!jn_fs_read_line(&eof, &err));
    assert(strcmp(jn_string_cstr(err), "EOF") == 0);
    jn_arc_release((JnHeader *)l1);
    jn_arc_release((JnHeader *)l2);
    jn_arc_release((JnHeader *)err);

    JnList *args = jn_cli_args();
    assert(jn_list_len(args) == 2);
    JnString *a0 = NULL;
    jn_list_get(args, 0, &a0);
    assert(strcmp(jn_string_cstr(a0), "add") == 0);
    jn_arc_release((JnHeader *)a0);
    jn_arc_release((JnHeader *)args);

    assert(jn_now_ms() > 1000000000000LL);
    assert(jn_monotonic_ms() >= 0);
    assert(jn_abs_i64(-9) == 9);
    assert(jn_min_i64(4, 7) == 4);
    assert(jn_max_i64(4, 7) == 7);
    assert(jn_sqrt(9.0) == 3.0);
    assert(jn_pow(2.0, 5.0) == 32.0);
    assert(jn_floor(3.9) == 3.0);
    assert(jn_ceil(3.1) == 4.0);

    jn_arc_release((JnHeader *)path);
    jn_arc_release((JnHeader *)body);
    jn_arc_release((JnHeader *)more);
    assert(jn_arc_live_allocs() == 0);
    puts("FS_OK");
    return 0;
}}
"""
            proc = _compile_and_run_c(c_src, args=["add", "milk"], stdin_text="hello\r\nworld\n")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stdout.strip(), "FS_OK")

    def test_failing_missing_file_and_abs_int64_min(self) -> None:
        c_missing = """
#include <assert.h>
#include <stdio.h>
#include "jn_arc.h"
#include "jn_fs.h"

int main(void) {
    jn_arc_reset_counters();
    JnString *path = jn_string_from_cstr("definitely_missing_janus_file_12345.txt");
    JnString *ok = NULL;
    JnString *err = NULL;
    assert(!jn_fs_read_file(path, &ok, &err));
    assert(ok == NULL);
    assert(err != NULL);
    jn_arc_release((JnHeader *)err);
    jn_arc_release((JnHeader *)path);
    assert(jn_arc_live_allocs() == 0);
    puts("MISSING_OK");
    return 0;
}
"""
        proc = _compile_and_run_c(c_missing)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.strip(), "MISSING_OK")

        c_trap = """
#include <limits.h>
#include "jn_runtime.h"
int main(void) {
    (void)jn_abs_i64(INT64_MIN);
    return 0;
}
"""
        proc_trap = _compile_and_run_c(c_trap)
        self.assertNotEqual(proc_trap.returncode, 0)
        self.assertIn("abs_i64", proc_trap.stderr)


if __name__ == "__main__":
    unittest.main()
