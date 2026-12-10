"""Verify the raw frames, including blank background, digit order and EOF."""

import argparse
from pathlib import Path


FONT = (
    "###/#.#/#.#/#.#/###", ".#./##./.#./.#./###",
    "###/..#/###/#../###", "###/..#/###/..#/###",
    "#.#/#.#/###/..#/..#", "###/#../###/..#/###",
    "###/#../###/#.#/###", "###/..#/..#/..#/..#",
    "###/#.#/###/#.#/###", "###/#.#/###/..#/###",
)


def expected_luma(number):
    digits = [FONT[int(c)].split("/") for c in f"{number % 10000:04d}"]
    lines = []
    for row in zip(*digits):
        dots = ".".join(row)
        scaled = b"".join(bytes([235 if dot == "#" else 16]) * 6 for dot in dots)
        lines.extend([scaled.center(160, b"\x10")] * 6)
    padding = b"\x10" * (45 * 160)
    return padding + b"".join(lines) + padding


def check(path, count):
    with path.open("rb") as stream:
        for number in range(count):
            frame = stream.read(38400)
            if len(frame) != 38400:
                raise ValueError(f"frame {number}: expected 38400 bytes, got {len(frame)}")
            if frame[::2] != expected_luma(number):
                raise ValueError(f"frame {number}: wrong luma or counter")
            if frame[1::2] != b"\x80" * 19200:
                raise ValueError(f"frame {number}: wrong chroma")
        if stream.read(1):
            raise ValueError("unexpected data after last frame")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("count", type=int)
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    if args.count < 1:
        parser.error("count must be positive")
    check(args.path, args.count)
    print(f"OK: {args.count} consecutive YUY2 frames")
