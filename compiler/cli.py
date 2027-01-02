"""Command-line entry point and build/run driver for the JANUS v0.1 compiler."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from typing import List, Optional

from compiler.checker import TypeChecker
from compiler.coverage import format_coverage_report, run_coverage
from compiler.diagnostics import JanusError, format_cli_error
from compiler.emitter import CEmitter
from compiler.lexer import Lexer
from compiler.modules import load_program
from compiler.monomorph import monomorphize
from compiler.parser import Parser

REPO_ROOT = Path(__file__).resolve().parent.parent
RUNTIME_DIR = REPO_ROOT / "runtime"
RUNTIME_SOURCES = [
    RUNTIME_DIR / "jn_runtime.c",
    RUNTIME_DIR / "jn_arc.c",
    RUNTIME_DIR / "jn_string.c",
    RUNTIME_DIR / "jn_list.c",
    RUNTIME_DIR / "jn_map.c",
    RUNTIME_DIR / "jn_term.c",
    RUNTIME_DIR / "jn_fs.c",
    RUNTIME_DIR / "jn_game.c",
]


def find_c_compiler() -> str:
    """Return 'gcc' if available, otherwise 'clang' (OQ-9)."""
    for candidate in ("gcc", "clang"):
        found = shutil.which(candidate)
        if found:
            return found
    raise RuntimeError(
        format_cli_error(
            "no C11 compiler found (checked 'gcc' and 'clang')",
            "install GCC or Clang and ensure it is on PATH",
        )
    )


def compile_to_c(source: str, file_label: str) -> str:
    """Run module loader -> monomorphize -> type checker -> C11 emitter."""
    program = load_program(file_label, entry_source=source)
    program = monomorphize(program)
    checked = TypeChecker().check(program)
    return CEmitter(checked).emit(program)


def _validate_source_path(raw_path: str) -> Path:
    path = Path(raw_path)
    if path.suffix != ".jn":
        raise ValueError(
            format_cli_error(
                f"expected a .jn source file, got '{raw_path}'",
                "rename the file to end with '.jn'",
            )
        )
    if not path.is_file():
        raise ValueError(
            format_cli_error(
                f"source file not found: '{raw_path}'",
                "check the file path and try again",
            )
        )
    return path


def _default_output_path(source_path: Path) -> Path:
    suffix = ".exe" if os.name == "nt" else ""
    return source_path.with_suffix(suffix)


def _compile_c_to_exe(
    c_code: str,
    output_exe: Path,
    check_leaks: bool = False,
    include_dirs: Optional[List[str]] = None,
    link_libs: Optional[List[str]] = None,
) -> None:
    cc = find_c_compiler()
    if check_leaks:
        c_code = c_code.replace(
            "    jn_uf_main();\n    return 0;",
            "    jn_arc_reset_counters();\n"
            "    jn_uf_main();\n"
            "    if (jn_arc_live_allocs() != 0) {\n"
            '        jn_runtime_trap("memory leak detected at program exit");\n'
            "    }\n"
            "    return 0;",
        )
    with tempfile.TemporaryDirectory() as tmp:
        c_file = Path(tmp) / "janus_out.c"
        c_file.write_text(c_code, encoding="utf-8")
        cmd = [
            cc,
            "-std=c11",
            "-Wall",
            "-Wextra",
            "-Werror",
            f"-I{RUNTIME_DIR}",
        ]
        for inc in include_dirs or []:
            cmd.append(f"-I{inc}")
        use_raylib = "raylib" in (link_libs or [])
        if not use_raylib:
            cmd.append("-DJN_GAME_HEADLESS")
        cmd.extend([str(c_file), *[str(s) for s in RUNTIME_SOURCES], "-o", str(output_exe)])
        for lib in link_libs or []:
            cmd.append(f"-l{lib}")
        if use_raylib and os.name == "nt":
            cmd.extend(["-lopengl32", "-lgdi32", "-lwinmm"])
        if os.name != "nt":
            cmd.append("-lm")
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(
                format_cli_error(
                    f"C11 compilation failed:\n{result.stderr.strip()}",
                    "this is a compiler bug — please report the generated C error",
                )
            )


def _print_usage(stream) -> None:
    stream.write(
        "usage: python -m compiler.cli <command> <file.jn> [options] [-- <args...>]\n"
        "commands:\n"
        "  build <file.jn> [-o <output>] [--include <dir>] [--link <lib>]\n"
        "  run   <file.jn> [--include <dir>] [--link <lib>] [-- <args...>]\n"
        "  coverage                        run frozen coverage tasks and print score\n"
    )


def main(argv: Optional[List[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help"):
        _print_usage(sys.stdout)
        return 0 if args else 1

    command = args[0]
    if command == "coverage":
        results, _ = run_coverage(check_leaks=True)
        sys.stdout.write(format_coverage_report(results) + "\n")
        return 0 if all(r.passed for r in results) else 1

    if command not in ("build", "run"):
        sys.stderr.write(
            format_cli_error(
                f"unknown command '{command}'",
                "use 'build' or 'run'",
            )
            + "\n"
        )
        return 1

    if len(args) < 2:
        sys.stderr.write(
            format_cli_error(
                f"missing source file for '{command}'",
                f"run 'python -m compiler.cli {command} <file.jn>'",
            )
            + "\n"
        )
        return 1

    output_override: Optional[Path] = None
    include_dirs: List[str] = []
    link_libs: List[str] = []
    extra_args: List[str] = []
    i = 2
    while i < len(args):
        flag = args[i]
        if flag == "--" and command == "run":
            extra_args = args[i + 1 :]
            break
        if flag == "-o" and command == "build":
            if i + 1 >= len(args):
                sys.stderr.write(format_cli_error("missing output path after '-o'", "use: build <file.jn> -o <output>") + "\n")
                return 1
            output_override = Path(args[i + 1])
            i += 2
            continue
        if flag == "--include":
            if i + 1 >= len(args):
                sys.stderr.write(format_cli_error("missing directory path after '--include'", "use: --include <dir>") + "\n")
                return 1
            include_dirs.append(args[i + 1])
            i += 2
            continue
        if flag == "--link":
            if i + 1 >= len(args):
                sys.stderr.write(format_cli_error("missing library name after '--link'", "use: --link <lib>") + "\n")
                return 1
            link_libs.append(args[i + 1])
            i += 2
            continue
        if command == "build":
            sys.stderr.write(
                format_cli_error(
                    f"invalid argument '{flag}' for 'build'",
                    "use: build <file.jn> [-o <output>] [--include <dir>] [--link <lib>]",
                )
                + "\n"
            )
            return 1
        sys.stderr.write(
            format_cli_error(
                f"unexpected argument '{flag}' for 'run'",
                "use: run <file.jn> [--include <dir>] [--link <lib>] [-- <args...>]",
            )
            + "\n"
        )
        return 1

    try:
        source_path = _validate_source_path(args[1])
    except ValueError as exc:
        sys.stderr.write(str(exc) + "\n")
        return 1

    try:
        source = source_path.read_text(encoding="utf-8")
    except OSError as exc:
        sys.stderr.write(
            format_cli_error(f"could not read '{source_path}': {exc}") + "\n"
        )
        return 1
    except UnicodeDecodeError:
        sys.stderr.write(
            JanusError(
                str(source_path),
                1,
                1,
                "source file is not valid UTF-8",
                "save the file using UTF-8 encoding",
            ).format()
            + "\n"
        )
        return 1

    try:
        c_code = compile_to_c(source, str(source_path))
    except JanusError as exc:
        sys.stderr.write(exc.format() + "\n")
        return 1

    try:
        if command == "build":
            output_exe = output_override or _default_output_path(source_path)
            _compile_c_to_exe(c_code, output_exe, include_dirs=include_dirs, link_libs=link_libs)
            return 0

        with tempfile.TemporaryDirectory() as tmp:
            exe_name = "janus_run.exe" if os.name == "nt" else "janus_run"
            exe_path = Path(tmp) / exe_name
            _compile_c_to_exe(c_code, exe_path, include_dirs=include_dirs, link_libs=link_libs)
            proc = subprocess.run([str(exe_path), *extra_args])
            return proc.returncode
    except RuntimeError as exc:
        sys.stderr.write(str(exc) + "\n")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
