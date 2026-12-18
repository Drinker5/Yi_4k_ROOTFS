"""Change only the confirmed GUI Build-row marker in the verified raw candidate."""
import argparse
import hashlib
import json
from pathlib import Path

EXPECTED_INPUT_SHA256 = "6b6bffb49acb49c5c2f34b4f3fe978b94eca5525afa414866fd3c401b7fd76cd"
EXPECTED_INPUT_SIZE = 7_491_432
OFFSET = 0x441ADC
OLD = b"2748r\x00"
NEW = b"2749r\x00"
EXPECTED_CONTEXT = b"   Build  %s\x00\x00\x00\x002748r\x00"
EXPECTED_CONTEXT_OFFSET = 0x441ACC


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    raw = args.source.read_bytes()
    source_sha = sha(raw)
    if len(raw) != EXPECTED_INPUT_SIZE or source_sha != EXPECTED_INPUT_SHA256:
        raise SystemExit(f"source identity mismatch size={len(raw)} sha256={source_sha}")
    if raw[OFFSET:OFFSET + len(OLD)] != OLD:
        raise SystemExit(f"expected marker mismatch at {OFFSET:#x}")
    if raw[EXPECTED_CONTEXT_OFFSET:EXPECTED_CONTEXT_OFFSET + len(EXPECTED_CONTEXT)] != EXPECTED_CONTEXT:
        raise SystemExit("expected Build-row context mismatch")
    if raw.count(OLD) != 1:
        raise SystemExit(f"expected exactly one exact marker, found {raw.count(OLD)}")

    output = bytearray(raw)
    output[OFFSET:OFFSET + len(OLD)] = NEW
    changed = [i for i, (a, b) in enumerate(zip(raw, output)) if a != b]
    allowed = set(range(OFFSET, OFFSET + len(OLD)))
    if changed != [OFFSET + 3] or not set(changed) <= allowed:
        raise SystemExit(f"unexpected diff offsets: {[hex(x) for x in changed]}")
    if args.out.exists():
        raise SystemExit(f"refusing to overwrite {args.out}")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("xb") as f:
        f.write(output)
    check = args.out.read_bytes()
    if check != bytes(output):
        raise SystemExit("readback mismatch")

    print(json.dumps({
        "source": str(args.source),
        "source_size": len(raw),
        "source_sha256": source_sha,
        "output": str(args.out),
        "output_size": len(check),
        "output_sha256": sha(check),
        "marker_raw_offset": hex(OFFSET),
        "old": OLD.hex(),
        "new": NEW.hex(),
        "diff_whitelist": [{"raw_start": hex(OFFSET), "length": len(OLD)}],
        "changed_raw_offsets": [hex(x) for x in changed],
        "changed_bytes": len(changed),
        "one_digit_same_length": True,
        "other_1_10_52_log_string_changed": False,
    }, indent=2))


if __name__ == "__main__":
    main()
