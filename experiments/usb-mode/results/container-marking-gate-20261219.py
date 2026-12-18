"""Read-only gate for packaging local-busy v2 with a distinguishable version.

This deliberately does not alter or create a firmware container. It records
the exact inputs and checks the RTOS container entry metadata so packaging is
blocked unless a runtime-visible, updater-compatible marking is evidenced.
"""
import hashlib
import json
import struct
from pathlib import Path

BASE = Path(r"F:\TEMP\opencode\YI-4K-Z16V13L-1.10.52-webcam-429728b6.experimental.bin")
RTOS = Path(r"Z:\opencode\yi-rtos-523634af-localbusy-v2-candidate.a9s")
BASE_SHA = "429728b662e8ef4b4c3b00fdd1e41bd705d28a5991ea394c827cab75e723b37b"
RTOS_SHA = "6b6bffb49acb49c5c2f34b4f3fe978b94eca5525afa414866fd3c401b7fd76cd"
RTOS_HEADER_OFFSET = 423168
RTOS_PAYLOAD_OFFSET = 423424
RTOS_SIZE = 7491432


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    base = BASE.read_bytes()
    rtos = RTOS.read_bytes()
    assert len(base) == 59188220 and sha(base) == BASE_SHA
    assert len(rtos) == RTOS_SIZE and sha(rtos) == RTOS_SHA
    assert base[RTOS_PAYLOAD_OFFSET:RTOS_PAYLOAD_OFFSET + RTOS_SIZE] == (
        Path(r"F:\TEMP\opencode\yi-rtos-523634af.experimental.a9s").read_bytes()
    )

    p = 356
    sections = []
    for index in range(16):
        length = struct.unpack_from("<I", base, 36 + 8 * index)[0]
        if not length:
            continue
        header = base[p:p + 256]
        crc, version, date, size, address, flags, magic, flags2 = struct.unpack_from(
            "<8I", header
        )
        sections.append({
            "index": index,
            "header_offset": p,
            "payload_offset": p + 256,
            "entry_size": length,
            "payload_size": size,
            "version_raw": version,
            "version_major": version >> 16,
            "version_minor": version & 0xFFFF,
            "build_date_raw": date,
            "build_date": f"{date >> 16:04d}-{(date >> 8) & 255:02d}-{date & 255:02d}",
            "load_address": address,
            "magic": magic,
            "payload_sha256": sha(base[p + 256:p + 256 + size]),
        })
        p += length

    rtos_entry = next(x for x in sections if x["index"] == 4)
    assert rtos_entry["header_offset"] == RTOS_HEADER_OFFSET
    assert rtos_entry["payload_offset"] == RTOS_PAYLOAD_OFFSET
    assert rtos_entry["payload_size"] == RTOS_SIZE
    assert rtos_entry["version_raw"] == 0x01000000
    assert rtos_entry["build_date"] == "2018-06-22"

    result = {
        "status": "BLOCKED_NO_CONTAINER_CREATED",
        "base": {"path": str(BASE), "size": len(base), "sha256": sha(base)},
        "replacement_rtos": {"path": str(RTOS), "size": len(rtos), "sha256": sha(rtos)},
        "base_sections": sections,
        "rtos_entry": rtos_entry,
        "marking_requirement": (
            "runtime-visible distinction from stock 1.10.52/other candidates "
            "on camera and successful-update display, while preserving updater compatibility"
        ),
        "safe_marking_mechanism_established": False,
        "reason": (
            "No evidence located that the RTOS container header's version/build_date "
            "is displayed by the camera or update-success screen, nor that changing "
            "those fields preserves updater compatibility. The known fields decode "
            "as section metadata (version 256.0, build_date 2018-06-22); the build "
            "toolchain only documents parse/pack behavior, not UI/update semantics."
        ),
        "signature": {
            "independent_signature_requirement_or_verification": "not established",
            "docs_build_baseline": "independent signature was not performed",
            "no_signature_claim": True,
        },
        "crc": {
            "known_mechanism": (
                "container packer recomputes per-entry, cumulative, main and final CRC32"
            ),
            "container_crc_checked": False,
            "reason": "blocked before packing; no output container exists",
        },
        "action": "Do not patch arbitrary strings or updater version fields. Ask owner to select a proven marking surface or authorize offline analysis of update/display paths.",
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
