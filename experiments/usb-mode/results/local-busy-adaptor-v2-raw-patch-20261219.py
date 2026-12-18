"""Deterministically patch the pinned experimental RTOS raw only.

This writes a separate raw-section candidate, never a firmware container.
"""
import argparse
import hashlib
import json
import struct
from pathlib import Path

BASE = 0xA0100000
EXPECTED_BASE_SHA256 = "523634af1198d5929cd7e5542fde6e5e95c16016d26789c72fd21ff56acae4c7"
EXPECTED_BASE_SIZE = 7_491_432
SITE_VA = 0xA03D4EDC
SITE_RAW = SITE_VA - BASE
SITE_EXPECTED = bytes.fromhex("dd25f9eb")
SLOT_VA = 0xA064E48C
SLOT_RAW = SLOT_VA - BASE
SLOT_SIZE = 0x6C
SLOT_EXPECTED = bytes(SLOT_SIZE)
BUSY_ENTRY_OFFSET = 0x50
BRANCHES = (
    (0x10, SLOT_VA + 0x50, 1, False),
    (0x20, SLOT_VA + 0x50, 1, False),
    (0x34, 0xA03D4C40, 14, False),
    (0x68, 0xA0128560, 14, False),
)


def a32_branch(pc, target, cond=14, link=False):
    delta = target - pc - 8
    if pc & 3 or target & 3 or delta & 3:
        raise ValueError(f"unaligned A32 branch {pc:#x}->{target:#x}")
    if not -(1 << 25) <= delta <= (1 << 25) - 4:
        raise ValueError(f"A32 branch out of range {pc:#x}->{target:#x}: {delta:#x}")
    word = (cond << 28) | 0x0A000000 | (0x01000000 if link else 0)
    word |= (delta // 4) & 0xFFFFFF
    return struct.pack("<I", word)


def payload():
    words = [
        0xE304CFF4,  # MOVW ip,#0x4ff4
        0xE34AC03D,  # MOVT ip,#0xa03d
        0xE19C2F9F,  # LDREX r2,[ip]
        0xE3520000,  # CMP r2,#0
        None,        # BNE busy
        0xE3E02000,  # MVN r2,#0
        0xE18C3F92,  # STREX r3,r2,[ip]
        0xE3530000,  # CMP r3,#0
        None,        # BNE busy
        0xF57FF05B,  # DMB
        0xE92D4010,  # PUSH {r4,lr}
        0xE304EC1C,  # MOVW lr,#0x4c1c
        0xE34AE03D,  # MOVT lr,#0xa03d
        None,        # B A03D4C40
    ]
    words.extend([0xE1A00000] * 6)  # NOP fill through busy entry +0x50
    words.extend([
        0xF57FF01F,  # CLREX
        0xE3E00000,  # MVN r0,#0
        0xE304CFC0,  # MOVW ip,#0x4fc0
        0xE34AC03D,  # MOVT ip,#0xa03d
        0xE3500000,  # CMP r0,#0
        0x13E04000,  # MVNNE r4,#0
        None,        # B A0128560
    ])
    if len(words) != SLOT_SIZE // 4:
        raise AssertionError(f"unexpected word count {len(words)}")
    targets = {offset // 4: (target, cond, link)
               for offset, target, cond, link in BRANCHES}
    for index, value in enumerate(words):
        if value is None:
            target, cond, link = targets[index]
            words[index] = struct.unpack(
                "<I", a32_branch(SLOT_VA + index * 4, target, cond, link)
            )[0]
    return b"".join(struct.pack("<I", value) for value in words)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("base", type=Path)
    parser.add_argument("--out", type=Path, required=True,
                        help="new raw output path; must not already exist")
    args = parser.parse_args()

    original = args.base.read_bytes()
    digest = hashlib.sha256(original).hexdigest()
    if len(original) != EXPECTED_BASE_SIZE or digest != EXPECTED_BASE_SHA256:
        raise SystemExit(f"base identity mismatch size={len(original)} sha256={digest}")
    if original[SITE_RAW:SITE_RAW + 4] != SITE_EXPECTED:
        raise SystemExit(f"callsite expected bytes mismatch: {original[SITE_RAW:SITE_RAW+4].hex()}")
    if original[SLOT_RAW:SLOT_RAW + SLOT_SIZE] != SLOT_EXPECTED:
        raise SystemExit("reserved-tail expected bytes are not all zero")

    code = payload()
    call = a32_branch(SITE_VA, SLOT_VA, cond=14, link=True)
    out = bytearray(original)
    out[SLOT_RAW:SLOT_RAW + SLOT_SIZE] = code
    out[SITE_RAW:SITE_RAW + 4] = call

    changed = [i for i, (a, b) in enumerate(zip(original, out)) if a != b]
    allowed = set(range(SITE_RAW, SITE_RAW + 4)) | set(range(SLOT_RAW, SLOT_RAW + SLOT_SIZE))
    if not set(changed) <= allowed:
        raise SystemExit("diff escaped whitelist")
    if call == SITE_EXPECTED:
        raise SystemExit("callsite branch unexpectedly unchanged")
    if args.out.exists():
        raise SystemExit(f"refusing to overwrite {args.out}")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("xb") as stream:
        stream.write(out)
    readback = args.out.read_bytes()
    if readback != bytes(out):
        raise SystemExit("readback mismatch")

    print(json.dumps({
        "base": str(args.base),
        "base_size": len(original),
        "base_sha256": digest,
        "output": str(args.out),
        "output_size": len(readback),
        "output_sha256": hashlib.sha256(readback).hexdigest(),
        "slot_va": hex(SLOT_VA),
        "slot_raw_offset": hex(SLOT_RAW),
        "slot_size": hex(SLOT_SIZE),
        "slot_payload_sha256": hashlib.sha256(code).hexdigest(),
        "callsite_va": hex(SITE_VA),
        "callsite_raw_offset": hex(SITE_RAW),
        "callsite_expected": SITE_EXPECTED.hex(),
        "callsite_replacement": call.hex(),
        "diff_whitelist": [
            {"raw_start": hex(SITE_RAW), "length": 4},
            {"raw_start": hex(SLOT_RAW), "length": SLOT_SIZE},
        ],
        "changed_bytes": len(changed),
        "candidate_is_container": False,
    }, indent=2))


if __name__ == "__main__":
    main()
