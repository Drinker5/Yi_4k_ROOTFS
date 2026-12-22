"""Run one stage probe with a deadline and retain its partial output."""

import argparse
import json
from pathlib import Path
import subprocess


def run_probe(command, directory, timeout):
    directory.mkdir()
    report = {"timed_out": False, "exit_code": None}
    with (directory / "stdout.txt").open("xb") as stdout, (
        directory / "stderr.txt"
    ).open("xb") as stderr:
        try:
            result = subprocess.run(
                command, stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr,
                timeout=timeout, check=False,
            )
        except subprocess.TimeoutExpired:
            report["timed_out"] = True
        else:
            report["exit_code"] = result.returncode
    (directory / "report.json").write_text(json.dumps(report) + "\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("probe", type=Path)
    parser.add_argument("new_report_directory", type=Path)
    parser.add_argument("--live", action="store_true", required=True)
    args = parser.parse_args()
    try:
        probe = args.probe.resolve(strict=True)
        report = run_probe([str(probe), "--run"], args.new_report_directory, timeout=12)
    except OSError as error:
        parser.error(str(error))
    print(json.dumps(report))
    return 124 if report["timed_out"] else report["exit_code"]


if __name__ == "__main__":
    raise SystemExit(main())
