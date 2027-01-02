"""Tests for v0.5-05: games/pong.jn headless smoke + raylib build verification."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from compiler.cli import _compile_c_to_exe, compile_to_c
from web.runner import run_janus

REPO_ROOT = Path(__file__).resolve().parent.parent
PONG_PATH = REPO_ROOT / "games" / "pong.jn"
STDLIB_DIR = str(REPO_ROOT / "stdlib")


class TestPong(unittest.TestCase):
    def test_pong_headless_runs_cleanly_with_zero_leaks(self) -> None:
        src = PONG_PATH.read_text(encoding="utf-8")
        c_code = compile_to_c(src, str(PONG_PATH))
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / ("pong.exe" if os.name == "nt" else "pong")
            _compile_c_to_exe(c_code, exe, check_leaks=True)
            proc = subprocess.run([str(exe)], capture_output=True, text=True, timeout=20)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("pong frames=120 score=", proc.stdout)

        bres = run_janus(src, "", str(PONG_PATH), stdlib_dir=STDLIB_DIR)
        self.assertTrue(bres["ok"], bres["stderr"])
        self.assertIn("pong frames=120 score=", bres["stdout"])

    def test_pong_builds_with_raylib_if_installed(self) -> None:
        if os.name != "nt" or not Path("C:/msys64/ucrt64/include/raylib.h").is_file():
            self.skipTest("raylib not installed on this runner")
        src = PONG_PATH.read_text(encoding="utf-8")
        c_code = compile_to_c(src, str(PONG_PATH))
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "pong_raylib.exe"
            _compile_c_to_exe(c_code, exe, check_leaks=True, link_libs=["raylib"])
            self.assertTrue(exe.is_file())
            self.assertGreater(exe.stat().st_size, 0)


if __name__ == "__main__":
    unittest.main()
