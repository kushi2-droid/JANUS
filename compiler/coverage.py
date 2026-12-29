"""Lightweight coverage test runner for JANUS (reports score by area out of 100)."""

from dataclasses import dataclass
import os
from pathlib import Path
import subprocess
import tempfile
from typing import Dict, List, Tuple

from compiler.diagnostics import JanusError

COVERAGE_DIR = Path(__file__).resolve().parent.parent / "tests" / "coverage"

AREAS: List[Tuple[str, str, int]] = [
    ("B", "Basics", 15),
    ("F", "Functions and recursion", 10),
    ("S", "Strings", 15),
    ("L", "Lists", 15),
    ("M", "Maps and sets", 8),
    ("T", "Structs, enums, methods, interfaces", 10),
    ("G", "Generics and closures", 5),
    ("E", "Errors", 4),
    ("I", "Files and input", 8),
    ("P", "Games and projects", 5),
    ("N", "Threads and networking", 5),
]


@dataclass(frozen=True)
class TaskResult:
    task_id: str
    passed: bool
    reason: str = ""


def _parse_task_cases() -> Dict[str, Tuple[Path, str, List[str], str]]:
    """Find tests/coverage/<ID>.jn paired with optional <ID>.in, <ID>.args, and <ID>.out."""
    cases: Dict[str, Tuple[Path, str, List[str], str]] = {}
    if not COVERAGE_DIR.is_dir():
        return cases
    for jn_path in sorted(COVERAGE_DIR.glob("*.jn")):
        task_id = jn_path.stem
        in_path = COVERAGE_DIR / f"{task_id}.in"
        args_path = COVERAGE_DIR / f"{task_id}.args"
        out_path = COVERAGE_DIR / f"{task_id}.out"
        if not out_path.is_file():
            continue
        stdin_text = in_path.read_text(encoding="utf-8") if in_path.is_file() else ""
        cli_args = (
            [line for line in args_path.read_text(encoding="utf-8").replace("\r\n", "\n").splitlines()]
            if args_path.is_file()
            else []
        )
        expected = out_path.read_text(encoding="utf-8").replace("\r\n", "\n").strip()
        cases[task_id] = (jn_path, stdin_text, cli_args, expected)
    return cases


def run_coverage(check_leaks: bool = True) -> Tuple[List[TaskResult], int]:
    from compiler.cli import _compile_c_to_exe, compile_to_c

    cases = _parse_task_cases()
    results: List[TaskResult] = []
    for task_id, (jn_path, stdin_text, cli_args, expected) in cases.items():
        try:
            src = jn_path.read_text(encoding="utf-8")
            c_code = compile_to_c(src, str(jn_path))
            with tempfile.TemporaryDirectory() as tmp:
                exe = Path(tmp) / ("cov.exe" if os.name == "nt" else "cov")
                _compile_c_to_exe(c_code, exe, check_leaks=check_leaks)
                proc = subprocess.run(
                    [str(exe), *cli_args],
                    input=stdin_text,
                    cwd=tmp,
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
            actual = proc.stdout.replace("\r\n", "\n").strip()
            if proc.returncode != 0:
                results.append(TaskResult(task_id, False, f"exit {proc.returncode}: {proc.stderr.strip()}"))
            elif actual != expected:
                results.append(TaskResult(task_id, False, f"expected {expected!r}, got {actual!r}"))
            else:
                results.append(TaskResult(task_id, True))
        except (JanusError, RuntimeError, subprocess.TimeoutExpired) as exc:
            results.append(TaskResult(task_id, False, str(exc)))

    passed_total = sum(1 for r in results if r.passed)
    return results, passed_total


def format_coverage_report(results: List[TaskResult]) -> str:
    by_prefix: Dict[str, int] = {prefix: 0 for prefix, _, _ in AREAS}
    failures: List[TaskResult] = []
    for r in results:
        if r.passed and r.task_id[:1] in by_prefix:
            by_prefix[r.task_id[:1]] += 1
        elif not r.passed:
            failures.append(r)

    lines = ["JANUS Coverage Report", "-" * 52]
    total_passed = 0
    for prefix, label, count in AREAS:
        score = by_prefix[prefix]
        total_passed += score
        pct = (score * 100.0) / count
        lines.append(f"  {label:<36} {score:>2} / {count:<2} ({pct:5.1f}%)")
    lines.append("-" * 52)
    lines.append(f"  {'Total':<36} {total_passed:>2} / 100 ({total_passed:5.1f}%)")
    if failures:
        lines.append("\nFailures:")
        for f in failures:
            lines.append(f"  {f.task_id}: {f.reason}")
    return "\n".join(lines)
