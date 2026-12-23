"""Command-line entry point for the JANUS v0.1 compiler."""

from pathlib import Path
import sys
from typing import List, Optional

from compiler.diagnostics import JanusError, format_cli_error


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


def _print_usage(stream) -> None:
    stream.write(
        "usage: python -m compiler.cli <command> <file.jn>\n"
        "commands:\n"
        "  build <file.jn> [-o <output>]   compile to a native executable\n"
        "  run   <file.jn>                 compile and run immediately\n"
    )


def main(argv: Optional[List[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help"):
        _print_usage(sys.stdout)
        return 0 if args else 1

    command = args[0]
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

    try:
        source_path = _validate_source_path(args[1])
    except ValueError as exc:
        sys.stderr.write(str(exc) + "\n")
        return 1

    try:
        source_path.read_text(encoding="utf-8")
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

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
