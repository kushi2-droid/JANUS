"""Tests for v0.4-02: imports, aliasing, qualified access, and cycle detection."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from compiler.checker import TypeChecker
from compiler.cli import _compile_c_to_exe
from compiler.diagnostics import JanusError
from compiler.emitter import CEmitter
from compiler.modules import load_program
from compiler.monomorph import monomorphize


def _compile_entry(entry_path: Path, stdlib_dir: Path) -> str:
    prog = load_program(str(entry_path), stdlib_dir=stdlib_dir)
    prog = monomorphize(prog)
    checked = TypeChecker().check(prog)
    return CEmitter(checked).emit(prog)


class TestModules(unittest.TestCase):
    def test_passing_relative_import_alias_types_enums_and_zero_leaks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            std = root / "stdlib"
            std.mkdir()

            (std / "greetings.jn").write_text(
                """
fn format_name(name: String) -> String {
    return "Hi, " + name
}

fn pick<T>(a: T, b: T) -> T {
    return a
}
""",
                encoding="utf-8",
            )
            (root / "math_util.jn").write_text(
                """
struct Pair {
    a: i64
    b: i64
}

enum Mode {
    Add
    Mul
}

fn compute(p: Pair, m: Mode) -> i64 {
    return match m {
        Mode.Add => p.a + p.b
        Mode.Mul => p.a * p.b
    }
}

fn main() {
    print("unused module main must not collide")
}
""",
                encoding="utf-8",
            )
            entry = root / "app.jn"
            entry.write_text(
                """
import "greetings" as g
import "./math_util.jn"

fn main() {
    print(g.format_name("Ada"))
    print(g.pick<String>("first", "second"))
    let p = math_util.Pair { a: 6, b: 7 }
    let m: math_util.Mode = math_util.Mode.Mul
    match m {
        math_util.Mode.Add => print(math_util.compute(p, math_util.Mode.Add))
        math_util.Mode.Mul => print(math_util.compute(p, m))
    }
}
""",
                encoding="utf-8",
            )

            c_code = _compile_entry(entry, std)
            exe = root / ("app.exe" if os.name == "nt" else "app")
            _compile_c_to_exe(c_code, exe, check_leaks=True)
            proc = subprocess.run([str(exe)], capture_output=True, text=True, timeout=15)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stdout, "Hi, Ada\nfirst\n42\n")

    def test_failing_missing_circular_duplicate_and_unknown_symbol(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            std = root / "stdlib"
            std.mkdir()

            missing = root / "missing.jn"
            missing.write_text('import "./does_not_exist.jn"\nfn main() {\n}\n', encoding="utf-8")
            with self.assertRaises(JanusError) as ctx:
                load_program(str(missing), stdlib_dir=std)
            self.assertIn("cannot find imported module", ctx.exception.message)

            (root / "a.jn").write_text('import "./b.jn"\nfn fa() -> i64 { return 1 }\n', encoding="utf-8")
            (root / "b.jn").write_text('import "./a.jn"\nfn fb() -> i64 { return 2 }\n', encoding="utf-8")
            with self.assertRaises(JanusError) as ctx:
                load_program(str(root / "a.jn"), stdlib_dir=std)
            self.assertIn("circular import", ctx.exception.message)

            (std / "s.jn").write_text("fn ok_fn() -> i64 { return 1 }\n", encoding="utf-8")
            dup = root / "dup.jn"
            dup.write_text('import "s" as x\nimport "s" as x\nfn main() {\n}\n', encoding="utf-8")
            with self.assertRaises(JanusError) as ctx:
                load_program(str(dup), stdlib_dir=std)
            self.assertIn("duplicate import alias", ctx.exception.message)

            bad_sym = root / "bad_sym.jn"
            bad_sym.write_text('import "s"\nfn main() {\n    print(s.nope())\n}\n', encoding="utf-8")
            with self.assertRaises(JanusError) as ctx:
                load_program(str(bad_sym), stdlib_dir=std)
            self.assertIn("has no symbol 'nope'", ctx.exception.message)


if __name__ == "__main__":
    unittest.main()
