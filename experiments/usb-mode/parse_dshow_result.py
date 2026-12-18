"""Read saved probe output only; never opens devices or starts subprocesses."""
import argparse
import hashlib
import json
import re
from pathlib import Path

SUMMARY = re.compile(r"exit=(timeout|\d+|-?\d+) packets=(\d+) decoded=(\d+) unique=(\d+)")


def parse(data):
    text = data.decode("utf-8-sig", errors="replace")
    matches = SUMMARY.findall(text)
    if len(matches) != 1:
        return {"classification": "ambiguous", "summary_count": len(matches)}
    rc, packets, decoded, unique = matches[0]
    graph_failure = "Could not run graph" in text
    open_failure = graph_failure or "Error opening input" in text
    if open_failure and (rc == "timeout" or int(decoded) != 0):
        state = "ambiguous"
    elif open_failure:
        state = "input_open_failure"
    elif rc == "timeout":
        state = "timeout_unknown_input_state"
    else:
        state = "completed_unknown_input_state"
    return {
        "classification": state,
        "ffmpeg_exit": rc if rc == "timeout" else int(rc),
        "streamcopy_framehash_lines": int(packets),
        "decoded_framehash_lines": int(decoded),
        "unique_decoded_hashes": int(unique),
        "graph_run_error_present": graph_failure,
        "underlying_hresult": None,
        "usb_payload_observed": None,
        "warning": "summary counters are framehash records, not USB packets",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("saved_output", type=Path)
    args = parser.parse_args()
    data = args.saved_output.read_bytes()
    result = parse(data)
    result["input_sha256"] = hashlib.sha256(data).hexdigest()
    result["input_path"] = str(args.saved_output)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
