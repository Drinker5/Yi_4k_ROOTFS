"""Generate a bounded autoexec for the offline 2752r `u` candidate."""

import argparse
import hashlib
from pathlib import Path

ONCE = r"c:\USERIES\ONCE"
END = r"c:\USERIES\END"
MAX_ROWS = 120


def build(rows: int, pause_ticks: int) -> bytes:
    """Create an offline draft; END is an SD marker, not a shutdown signal."""
    if not 2 <= rows <= MAX_ROWS:
        raise ValueError(f"rows must be in 2..{MAX_ROWS}")
    if not 1 <= pause_ticks <= 10_000:
        raise ValueError("pause_ticks must be in 1..10000")

    def if_ok(command: str) -> str:
        return f"if $?; then {command}; else false; fi"

    lines = [f"rmdir {ONCE}", if_ok("u")]
    for _ in range(rows - 1):
        lines += [if_ok(f"sleep {pause_ticks}"), if_ok("u")]
    lines.append(if_ok(f"mkdir {END}"))
    return ("\n".join(lines) + "\n").encode("ascii")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("offline_output", type=Path)
    parser.add_argument("--rows", type=int, required=True)
    parser.add_argument("--pause-ticks", type=int, required=True)
    args = parser.parse_args()
    try:
        script = build(args.rows, args.pause_ticks)
        with args.offline_output.open("xb") as stream:
            stream.write(script)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(f"OFFLINE DRAFT: {len(script)} bytes; SHA-256 {hashlib.sha256(script).hexdigest()}")


if __name__ == "__main__":
    main()
