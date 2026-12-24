"""Tests for v0.4-07 milestone: examples/todo.jn (native C11 + leak check + browser FS)."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from compiler.cli import _compile_c_to_exe, compile_to_c
from web.runner import run_janus

REPO_ROOT = Path(__file__).resolve().parent.parent
TODO_PATH = REPO_ROOT / "examples" / "todo.jn"


class TestTodoMilestone(unittest.TestCase):
    def test_passing_full_crud_cycle_native_and_browser(self) -> None:
        src = TODO_PATH.read_text(encoding="utf-8")
        c_code = compile_to_c(src, str(TODO_PATH))

        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / ("todo.exe" if os.name == "nt" else "todo")
            _compile_c_to_exe(c_code, exe, check_leaks=True)

            def run_native(*cmd_args: str) -> str:
                proc = subprocess.run([str(exe), *cmd_args], cwd=tmp, capture_output=True, text=True, timeout=15)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                return proc.stdout

            self.assertEqual(run_native("list"), "No tasks.\n")
            self.assertEqual(run_native("add", "Buy", "milk"), "added 1: Buy milk\n")
            self.assertEqual(run_native("add", "Write tests"), "added 2: Write tests\n")
            self.assertEqual(run_native("list"), "[ ] 1: Buy milk\n[ ] 2: Write tests\n")
            self.assertEqual(run_native("done", "1"), "done 1\n")
            self.assertEqual(run_native("list"), "[x] 1: Buy milk\n[ ] 2: Write tests\n")
            self.assertEqual(run_native("delete", "1"), "deleted 1\n")
            self.assertEqual(run_native("list"), "[ ] 2: Write tests\n")
            self.assertIn("error:", run_native("done", "99"))
            self.assertIn("error:", run_native("bogus"))

        # Browser runner parity with persistent in-memory FS dict.
        mem_fs: dict[str, str] = {}

        def run_browser(*cmd_args: str) -> str:
            res = run_janus(src, "", str(TODO_PATH), cli_args=list(cmd_args), mem_fs=mem_fs)
            self.assertTrue(res["ok"], res["stderr"])
            return res["stdout"]

        self.assertEqual(run_browser("list"), "No tasks.\n")
        self.assertEqual(run_browser("add", "Buy", "milk"), "added 1: Buy milk\n")
        self.assertEqual(run_browser("done", "1"), "done 1\n")
        self.assertEqual(run_browser("list"), "[x] 1: Buy milk\n")
        self.assertEqual(run_browser("delete", "1"), "deleted 1\n")
        self.assertEqual(run_browser("list"), "No tasks.\n")
        self.assertIn("todo.json", mem_fs)


if __name__ == "__main__":
    unittest.main()
