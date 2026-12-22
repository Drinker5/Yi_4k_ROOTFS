"""One bounded DirectShow probe with local USB-UCX header tracing."""

import argparse
import ctypes
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import subprocess
from uuid import uuid4

from run_dshow_stage_probe import run_probe

EXE_SHA = "806e682d7f78b91b6ac81264a148fb1a593e322a3770db617e817cbb2684e7d1"
RUNNER_SHA = "dcc9f52a16c3c5d95e0b0bbd3e6b40c329e0d02df6e2801263840f45a79a88c8"
PROVIDER = "Microsoft-Windows-USB-UCX"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def trace_probe(exe, out, *, logman="logman.exe", invoke=subprocess.run, probe=run_probe):
    out.mkdir()
    session = "YI-UVC-" + uuid4().hex
    records = []

    def event(name, **fields):
        records.append({"event": name, "utc": datetime.now(timezone.utc).isoformat(), **fields})
        (out / "trace-report.json").write_text(json.dumps(records, indent=2) + "\n", encoding="utf-8")

    def trace(label, args):
        event(label + "_begin", argv=args)
        with (out / (label + ".txt")).open("xb") as log:
            result = invoke(args, stdin=subprocess.DEVNULL, stdout=log,
                            stderr=subprocess.STDOUT, timeout=8, check=False)
        event(label + "_end", exit_code=result.returncode)
        return result.returncode

    try:
        # A failed or timed-out start may have created the named session.
        started = trace("start", [
            logman, "start", session, "-p", PROVIDER, "0x8040", "0x04",
            "-bs", "64", "-nb", "16", "64", "-f", "bin", "-max", "64",
            "-ct", "perf", "-o", str(out / "usb-headers.etl"), "-ets",
        ])
        if started != 0:
            return 2
        event("probe_begin")
        report = probe([str(exe), "--run"], out / "host", timeout=12)
        event("probe_end", **report)
    finally:
        if trace("stop", [logman, "stop", session, "-ets"]) != 0:
            event("stop_not_confirmed", session=session)
    if records[-1]["event"] == "stop_not_confirmed":
        return 2
    return 124 if report["timed_out"] else report["exit_code"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("probe", type=Path)
    parser.add_argument("new_report_directory", type=Path)
    parser.add_argument("--live", action="store_true", required=True)
    args = parser.parse_args()
    if not ctypes.windll.shell32.IsUserAnAdmin():
        parser.error("an elevated Windows terminal is required; no trace or capture was started")
    try:
        exe = args.probe.resolve(strict=True)
        if digest(exe) != EXE_SHA or digest(Path(__file__).with_name("run_dshow_stage_probe.py")) != RUNNER_SHA:
            parser.error("unexpected EXE or watchdog bytes")
        return trace_probe(exe, args.new_report_directory.resolve())
    except (OSError, subprocess.TimeoutExpired) as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
