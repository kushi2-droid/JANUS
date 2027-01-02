"""Tests for v0.5-03: runtime/jn_game.h/.c (headless stub + raylib compile check)."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from compiler.cli import RUNTIME_DIR, RUNTIME_SOURCES, find_c_compiler


class TestGameRuntime(unittest.TestCase):
    def _build_and_run(self, body_c: str, expect_ok: bool = True) -> subprocess.CompletedProcess:
        src = f"""
#include <stdio.h>
#include "jn_arc.h"
#include "jn_game.h"
#include "jn_runtime.h"
#include "jn_string.h"

int main(void) {{
    jn_runtime_init();
    jn_arc_reset_counters();
{body_c}
    if (jn_arc_live_allocs() != 0) {{
        jn_runtime_trap("memory leak detected");
    }}
    return 0;
}}
"""
        cc = find_c_compiler()
        with tempfile.TemporaryDirectory() as tmp:
            main_c = Path(tmp) / "test_game.c"
            exe = Path(tmp) / ("test_game.exe" if os.name == "nt" else "test_game")
            main_c.write_text(src, encoding="utf-8")
            cmd = [
                cc, "-std=c11", "-Wall", "-Wextra", "-Werror", "-DJN_GAME_HEADLESS",
                f"-I{RUNTIME_DIR}", str(main_c), *[str(s) for s in RUNTIME_SOURCES],
                "-o", str(exe),
            ]
            if os.name != "nt":
                cmd.append("-lm")
            res = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, res.stderr)
            run = subprocess.run([str(exe)], capture_output=True, text=True, timeout=15)
            if expect_ok:
                self.assertEqual(run.returncode, 0, run.stderr)
            else:
                self.assertNotEqual(run.returncode, 0)
            return run

    def test_passing_headless_lifecycle_and_handles(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dummy = (Path(tmp) / "asset.bin").as_posix()
            Path(dummy).write_bytes(b"ok")
            run = self._build_and_run(f"""
    JnString *title = jn_string_from_cstr("Pong");
    JnString *path = jn_string_from_cstr("{dummy}");
    jn_game_open_window(800, 600, title);
    jn_game_set_fps(60);
    int frames = 0;
    while (!jn_game_should_close()) {{
        jn_game_begin_draw();
        jn_game_clear(15, 20, 28, 255);
        jn_game_draw_rect(10, 10, 20, 80, 255, 255, 255, 255);
        jn_game_draw_circle(400, 300, 8.0f, 255, 190, 90, 255);
        jn_game_draw_text(title, 20, 20, 20, 255, 255, 255, 255);
        jn_game_end_draw();
        frames++;
    }}
    int32_t tex = -1;
    JnString *err = NULL;
    if (!jn_game_load_texture(path, &tex, &err)) {{
        jn_runtime_trap("expected dummy texture load to succeed");
    }}
    jn_game_draw_texture(tex, 0, 0);
    jn_game_unload_texture(tex);

    jn_game_init_audio();
    int32_t snd = -1;
    if (!jn_game_load_sound(path, &snd, &err)) {{
        jn_runtime_trap("expected dummy sound load to succeed");
    }}
    jn_game_play_sound(snd);
    jn_game_unload_sound(snd);
    jn_game_close_audio();

    jn_game_close_window();
    jn_arc_release((JnHeader *)path);
    jn_arc_release((JnHeader *)title);
    printf("%d\\n", frames);
""")
            self.assertEqual(run.stdout, "120\n")

    def test_failing_invalid_window_and_unloaded_handles(self) -> None:
        run_win = self._build_and_run("""
    JnString *title = jn_string_from_cstr("Bad");
    jn_game_open_window(0, 600, title);
    jn_arc_release((JnHeader *)title);
""", expect_ok=False)
        self.assertIn("positive", run_win.stderr)

        run_tex = self._build_and_run("""
    jn_game_draw_texture(99, 0, 0);
""", expect_ok=False)
        self.assertIn("invalid or unloaded texture", run_tex.stderr)

        run_snd = self._build_and_run("""
    jn_game_play_sound(0);
""", expect_ok=False)
        self.assertIn("invalid or unloaded sound", run_snd.stderr)

    def test_raylib_backend_compiles_if_installed(self) -> None:
        cc = find_c_compiler()
        raylib_h = Path("C:/msys64/ucrt64/include/raylib.h")
        if os.name == "nt" and not raylib_h.is_file():
            self.skipTest("raylib not installed locally")
        if os.name != "nt":
            self.skipTest("CI checks headless backend")
        with tempfile.TemporaryDirectory() as tmp:
            obj = Path(tmp) / "jn_game.o"
            cmd = [
                cc, "-std=c11", "-Wall", "-Wextra", "-Werror",
                f"-I{RUNTIME_DIR}", "-c", str(RUNTIME_DIR / "jn_game.c"),
                "-o", str(obj),
            ]
            res = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, res.stderr)


if __name__ == "__main__":
    unittest.main()
