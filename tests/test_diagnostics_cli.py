"""Tests for v0.1-01: diagnostics formatting and CLI skeleton."""

import io
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

from compiler.cli import main
from compiler.diagnostics import JanusError


class TestDiagnosticsAndCLI(unittest.TestCase):
    def test_passing_diagnostic_format_and_valid_file(self) -> None:
        err = JanusError(
            "hello.jn",
            3,
            5,
            "cannot assign to immutable variable 'x'",
            "change 'let x' to 'let mut x'",
        )
        self.assertEqual(
            err.format(),
            "hello.jn:3:5: error: cannot assign to immutable variable 'x'\n"
            "  fix: change 'let x' to 'let mut x'",
        )

        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "ok.jn")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("fn main() {\n}\n")
            out = io.StringIO()
            err_buf = io.StringIO()
            with redirect_stdout(out), redirect_stderr(err_buf):
                code = main(["build", path])
            self.assertEqual(code, 0)
            self.assertEqual(err_buf.getvalue(), "")

    def test_failing_missing_file_and_bad_extension_no_traceback(self) -> None:
        err_buf = io.StringIO()
        with redirect_stderr(err_buf):
            code = main(["run", "does_not_exist.jn"])
        self.assertEqual(code, 1)
        output = err_buf.getvalue()
        self.assertIn("source file not found", output)
        self.assertNotIn("Traceback", output)

        err_buf2 = io.StringIO()
        with redirect_stderr(err_buf2):
            code2 = main(["build", "notes.txt"])
        self.assertEqual(code2, 1)
        output2 = err_buf2.getvalue()
        self.assertIn("expected a .jn source file", output2)
        self.assertNotIn("Traceback", output2)


if __name__ == "__main__":
    unittest.main()
