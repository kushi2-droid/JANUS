"""Tests for v0.3-04 runtime: ARC-managed hash map and set (runtime/jn_map.c)."""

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
    RUNTIME_DIR / "jn_map.c",
]


def _compile_and_run(source: str) -> subprocess.CompletedProcess:
    with tempfile.TemporaryDirectory() as tmp:
        c_file = Path(tmp) / "map_test.c"
        exe_file = Path(tmp) / ("map_test.exe" if os.name == "nt" else "map_test")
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


class TestMapRuntime(unittest.TestCase):
    def test_passing_map_and_set_crud_rehash_and_zero_leaks(self) -> None:
        source = """
#include <assert.h>
#include <stdio.h>
#include "jn_map.h"
#include "jn_string.h"

int main(void) {
    jn_arc_reset_counters();

    JnMap *m = jn_map_new(
        sizeof(JnString *), sizeof(int64_t),
        jn_hash_string, jn_eq_string,
        jn_elem_arc_retain, jn_elem_arc_release,
        NULL, NULL
    );
    for (int64_t i = 0; i < 40; i++) {
        JnString *k = jn_string_from_i64(i);
        jn_map_set(m, &k, &i);
        jn_arc_release(&k->header);
    }
    assert(jn_map_len(m) == 40);

    JnString *k10 = jn_string_from_i64(10);
    int64_t out = 0;
    assert(jn_map_get(m, &k10, &out) && out == 10);
    int64_t updated = 999;
    jn_map_set(m, &k10, &updated);
    assert(jn_map_get(m, &k10, &out) && out == 999);
    jn_map_remove(m, &k10);
    assert(!jn_map_has(m, &k10));
    assert(jn_map_len(m) == 39);
    jn_arc_release(&k10->header);

    JnList *keys = jn_map_keys(m);
    assert(jn_list_len(keys) == 39);
    jn_arc_release(&keys->header);
    jn_arc_release(&m->header);
    assert(jn_arc_live_allocs() == 0);

    /* Set test (val_size == 0) */
    JnMap *s = jn_map_new(
        sizeof(int64_t), 0,
        jn_hash_i64, jn_eq_i64,
        NULL, NULL, NULL, NULL
    );
    int64_t v = 7;
    jn_map_set(s, &v, NULL);
    jn_map_set(s, &v, NULL);
    assert(jn_map_len(s) == 1);
    assert(jn_map_has(s, &v));
    jn_map_remove(s, &v);
    assert(jn_map_len(s) == 0);
    jn_arc_release(&s->header);
    assert(jn_arc_live_allocs() == 0);

    puts("MAP_OK");
    return 0;
}
"""
        res = _compile_and_run(source)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout.strip(), "MAP_OK")

    def test_failing_invalid_map_config_traps(self) -> None:
        source = """
#include "jn_map.h"
int main(void) {
    (void)jn_map_new(0, 0, NULL, NULL, NULL, NULL, NULL, NULL);
    return 0;
}
"""
        res = _compile_and_run(source)
        self.assertEqual(res.returncode, 1)
        self.assertIn("invalid map configuration", res.stderr)


if __name__ == "__main__":
    unittest.main()
