"""Tests for v0.5-04: stdlib/game.jn safe wrapper API over runtime/jn_game.c."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from compiler.cli import _compile_c_to_exe, compile_to_c
from compiler.diagnostics import JanusError
from web.runner import run_janus

REPO_ROOT = Path(__file__).resolve().parent.parent
STDLIB_DIR = str(REPO_ROOT / "stdlib")


class TestStdlibGame(unittest.TestCase):
    def test_passing_import_game_headless_and_browser(self) -> None:
        src = """
import "game"

fn main() {
    game.open_window(640, 480, "Test")
    game.set_fps(60)
    game.init_audio()
    let bg = game.slate()
    let fg = game.amber()
    let mut frames = 0
    while not game.should_close() {
        game.begin_draw()
        game.clear(bg)
        game.draw_rect(10, 20, 30, 40, fg)
        game.draw_circle(100, 120, 8.0, game.teal())
        game.draw_text("Hello", 20, 20, 20, game.white())
        game.end_draw()
        frames = frames + 1
    }
    let dt = game.delta_time()
    let miss_tex = game.load_texture("does_not_exist.png")
    let tex_err = match miss_tex {
        ok(_) => false,
        err(_) => true,
    }
    let miss_snd = game.load_sound("does_not_exist.wav")
    let snd_err = match miss_snd {
        ok(_) => false,
        err(_) => true,
    }
    game.close_audio()
    game.close_window()
    print(frames)
    print(dt > 0.0)
    print(tex_err)
    print(snd_err)
    print(game.key_w())
    print(game.is_key_down(game.key_w()))
}
"""
        c_code = compile_to_c(src, "game_smoke.jn")
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / ("game_smoke.exe" if os.name == "nt" else "game_smoke")
            _compile_c_to_exe(c_code, exe, check_leaks=True)
            proc = subprocess.run([str(exe)], capture_output=True, text=True, timeout=15)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stdout, "120\ntrue\ntrue\ntrue\n87\nfalse\n")

        bres = run_janus(src, "", "game_smoke.jn", stdlib_dir=STDLIB_DIR)
        self.assertTrue(bres["ok"], bres["stderr"])
        self.assertEqual(bres["stdout"], "120\ntrue\ntrue\ntrue\n87\nfalse\n")

    def test_failing_bad_arg_types_and_radius_trap(self) -> None:
        bad_type = """
import "game"
fn main() {
    game.open_window("800", 600, "Bad")
}
"""
        with self.assertRaises(JanusError):
            compile_to_c(bad_type, "bad_type.jn")

        bad_radius = """
import "game"
fn main() {
    game.draw_circle(10, 10, -5.0, game.red())
}
"""
        c_code = compile_to_c(bad_radius, "bad_radius.jn")
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / ("bad_radius.exe" if os.name == "nt" else "bad_radius")
            _compile_c_to_exe(c_code, exe, check_leaks=False)
            proc = subprocess.run([str(exe)], capture_output=True, text=True, timeout=15)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("radius", proc.stderr)

        bres = run_janus(bad_radius, "", "bad_radius.jn", stdlib_dir=STDLIB_DIR)
        self.assertFalse(bres["ok"])
        self.assertIn("radius", bres["stderr"])


if __name__ == "__main__":
    unittest.main()
