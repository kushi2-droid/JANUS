"""Tests for v0.2-01: Single-threaded ARC and weak-reference runtime."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNTIME_DIR = ROOT / "runtime"
RUNTIME_SOURCES = [RUNTIME_DIR / "jn_runtime.c", RUNTIME_DIR / "jn_arc.c"]


def _compile_and_run(source: str) -> subprocess.CompletedProcess:
    with tempfile.TemporaryDirectory() as tmp:
        c_file = Path(tmp) / "arc_test.c"
        exe_file = Path(tmp) / ("arc_test.exe" if os.name == "nt" else "arc_test")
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


class TestArcRuntime(unittest.TestCase):
    def test_passing_two_phase_teardown_and_cycle_breaking(self) -> None:
        source = """
#include <assert.h>
#include <stdio.h>
#include "jn_arc.h"

static int g_drops = 0;

typedef struct Node {
    JnHeader header;
    struct Node *child;       /* strong */
    struct Node *weak_parent; /* weak */
} Node;

static void node_drop(void *ptr) {
    Node *n = (Node *)ptr;
    g_drops++;
    if (n->child != NULL) {
        jn_arc_release(&n->child->header);
        n->child = NULL;
    }
    if (n->weak_parent != NULL) {
        jn_arc_weak_release(&n->weak_parent->header);
        n->weak_parent = NULL;
    }
}

static Node *node_new(void) {
    return (Node *)jn_arc_alloc(sizeof(Node), node_drop);
}

int main(void) {
    jn_arc_reset_counters();

    /* Two-phase teardown with surviving weak ref */
    Node *a = node_new();
    Node *w = a;
    jn_arc_weak_retain(&w->header);
    assert(jn_arc_weak_is_alive(&w->header));
    Node *up = (Node *)jn_arc_weak_upgrade(&w->header);
    assert(up == a);
    jn_arc_release(&up->header);

    jn_arc_release(&a->header);
    /* Destroyed at strong == 0, header still allocated because weak == 1 */
    assert(g_drops == 1);
    assert(!jn_arc_weak_is_alive(&w->header));
    assert(jn_arc_weak_upgrade(&w->header) == NULL);
    assert(jn_arc_live_allocs() == 1);

    /* Free header when weak reaches 0 */
    jn_arc_weak_release(&w->header);
    assert(jn_arc_live_allocs() == 0);

    /* Parent (strong) -> Child (weak) -> Parent cycle breaks cleanly */
    Node *parent = node_new();
    Node *child = node_new();
    parent->child = child;       /* transfer ownership */
    child->weak_parent = parent;
    jn_arc_weak_retain(&parent->header);

    jn_arc_release(&parent->header);
    assert(g_drops == 3);
    assert(jn_arc_live_allocs() == 0);

    puts("ARC_OK");
    return 0;
}
"""
        res = _compile_and_run(source)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout.strip(), "ARC_OK")

    def test_failing_underflow_traps_cleanly(self) -> None:
        source = """
#include "jn_arc.h"

int main(void) {
    JnHeader *h = (JnHeader *)jn_arc_alloc(sizeof(JnHeader), NULL);
    jn_arc_weak_retain(h);
    jn_arc_release(h);
    /* Double strong release must trap instead of UB */
    jn_arc_release(h);
    return 0;
}
"""
        res = _compile_and_run(source)
        self.assertEqual(res.returncode, 1)
        self.assertIn("underflow", res.stderr)


if __name__ == "__main__":
    unittest.main()
