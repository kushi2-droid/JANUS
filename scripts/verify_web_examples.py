"""Verify every web playground and lesson .jn example against both:
1. The native C11 compiler (gcc/clang with -std=c11 -Wall -Wextra -Werror + leak check)
2. The browser AST runner (web/runner.py)

CI runs this before deploying GitHub Pages and fails deployment if any example breaks.
"""

from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from compiler.cli import _compile_c_to_exe, compile_to_c, find_c_compiler
from compiler.diagnostics import JanusError
from web.runner import compile_only, run_janus

EXAMPLES_DIR = ROOT / "web" / "examples"


def _check_expected(label: str, jn_path: Path, expected_out: Path, expected_err: Path, stdin_text: str, run_native: bool) -> list[str]:
    errors: list[str] = []
    source = jn_path.read_text(encoding="utf-8")

    # 1. Browser runner check
    if jn_path.name == "infinite_loop.jn":
        bres = compile_only(source, jn_path.name)
        if not bres["ok"]:
            errors.append(f"[{label}] browser compile failed: {bres['stderr']}")
    else:
        bres = run_janus(source, stdin_text, jn_path.name)
        if expected_err.exists():
            needle = expected_err.read_text(encoding="utf-8").strip()
            if bres["ok"]:
                errors.append(f"[{label}] browser runner unexpectedly succeeded (expected error '{needle}')")
            elif needle not in bres["stderr"]:
                errors.append(f"[{label}] browser error mismatch: expected '{needle}' in '{bres['stderr']}'")
        else:
            exp = expected_out.read_text(encoding="utf-8")
            if not bres["ok"]:
                errors.append(f"[{label}] browser runner failed ({bres['stage']}): {bres['stderr']}")
            elif bres["stdout"] != exp:
                errors.append(f"[{label}] browser stdout mismatch:\n  expected: {exp!r}\n  got:      {bres['stdout']!r}")

    # 2. Native C11 compiler + runtime check (with ARC leak verification)
    if run_native:
        with tempfile.TemporaryDirectory() as tmp:
            out_bin = Path(tmp) / ("prog.exe" if sys.platform == "win32" else "prog")
            try:
                c_code = compile_to_c(source, jn_path.name)
                _compile_c_to_exe(c_code, out_bin, check_leaks=True)
            except JanusError as exc:
                if expected_err.exists():
                    needle = expected_err.read_text(encoding="utf-8").strip()
                    if needle not in exc.format():
                        errors.append(f"[{label}] native compile error mismatch: expected '{needle}' in '{exc.format()}'")
                    return errors
                errors.append(f"[{label}] native compile failed: {exc.format()}")
                return errors
            except RuntimeError as exc:
                errors.append(f"[{label}] native C11 compile failed: {exc}")
                return errors

            if jn_path.name == "infinite_loop.jn":
                return errors

            proc = subprocess.run(
                [str(out_bin)],
                input=stdin_text,
                capture_output=True,
                text=True,
                timeout=10,
                encoding="utf-8",
            )
            if expected_err.exists():
                needle = expected_err.read_text(encoding="utf-8").strip()
                if proc.returncode == 0:
                    errors.append(f"[{label}] native run unexpectedly exited 0 (expected error '{needle}')")
                elif needle not in proc.stderr:
                    errors.append(f"[{label}] native runtime error mismatch: expected '{needle}' in '{proc.stderr}'")
            else:
                exp = expected_out.read_text(encoding="utf-8")
                if proc.returncode != 0:
                    errors.append(f"[{label}] native run failed (exit {proc.returncode}): {proc.stderr}")
                elif proc.stdout != exp:
                    errors.append(f"[{label}] native stdout mismatch:\n  expected: {exp!r}\n  got:      {proc.stdout!r}")

    return errors


def main() -> int:
    run_native = find_c_compiler() is not None
    if not run_native:
        print("ERROR: no C11 compiler (gcc/clang) found; native verification required.", file=sys.stderr)
        return 1

    all_errors: list[str] = []
    targets = sorted(EXAMPLES_DIR.glob("*.jn"))
    # Also verify examples/expr_eval.jn against web/examples/expr_eval.out
    expr_eval = ROOT / "examples" / "expr_eval.jn"
    if not targets:
        print("ERROR: no .jn files found in web/examples/", file=sys.stderr)
        return 1

    for jn in targets:
        exp_out = jn.with_suffix(".out")
        exp_err = jn.with_suffix(".err")
        in_file = jn.with_suffix(".in")
        stdin_text = in_file.read_text(encoding="utf-8") if in_file.exists() else ""
        if jn.name != "infinite_loop.jn" and not exp_out.exists() and not exp_err.exists():
            all_errors.append(f"[{jn.name}] missing expected .out or .err file")
            continue
        errs = _check_expected(jn.name, jn, exp_out, exp_err, stdin_text, run_native)
        all_errors.extend(errs)
        print(f"  {'FAIL' if errs else 'PASS'}  {jn.name}")

    if expr_eval.exists():
        errs = _check_expected(
            "examples/expr_eval.jn",
            expr_eval,
            EXAMPLES_DIR / "expr_eval.out",
            EXAMPLES_DIR / "expr_eval.nonexistent",
            "",
            run_native,
        )
        all_errors.extend(errs)
        print(f"  {'FAIL' if errs else 'PASS'}  examples/expr_eval.jn")

    total = len(targets) + (1 if expr_eval.exists() else 0)
    if all_errors:
        print("\nVerification failures:", file=sys.stderr)
        for e in all_errors:
            print(f"  - {e}", file=sys.stderr)
        print(f"\nFailed ({len(all_errors)} issue(s) across {total} example(s)).", file=sys.stderr)
        return 1

    print(f"\nOK: {total}/{total} examples verified (native C11 + leak check + browser runner).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
