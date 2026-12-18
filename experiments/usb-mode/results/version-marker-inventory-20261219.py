"""Inventory exact version-like byte strings in the verified parent container."""
import hashlib
import json
import struct
from pathlib import Path

PARENT = Path(
    r"F:\TEMP\opencode\YI-4K-Z16V13L-1.10.52-webcam-429728b6.experimental.bin"
)
CANDIDATE = Path(r"Z:\opencode\yi-rtos-523634af-localbusy-v2-candidate.a9s")
PARENT_SHA = "429728b662e8ef4b4c3b00fdd1e41bd705d28a5991ea394c827cab75e723b37b"
CANDIDATE_SHA = "6b6bffb49acb49c5c2f34b4f3fe978b94eca5525afa414866fd3c401b7fd76cd"
MARKER_OFFSET = 0x441ADC


def sha(b):
    return hashlib.sha256(b).hexdigest()


def occurrences(data, needle):
    found = []
    cursor = 0
    while True:
        cursor = data.find(needle, cursor)
        if cursor < 0:
            return found
        found.append(cursor)
        cursor += 1


def main():
    image = PARENT.read_bytes()
    candidate = CANDIDATE.read_bytes()
    assert len(image) == 59188220 and sha(image) == PARENT_SHA
    assert len(candidate) == 7491432 and sha(candidate) == CANDIDATE_SHA

    p = 356
    parts = []
    for index in range(16):
        size = struct.unpack_from("<I", image, 36 + 8 * index)[0]
        if not size:
            continue
        payload_size = struct.unpack_from("<I", image, p + 12)[0]
        payload_start = p + 256
        payload = image[payload_start:payload_start + payload_size]
        parts.append({"index": index, "offset": payload_start, "payload": payload})
        p += size

    result = {
        "parent": {"path": str(PARENT), "size": len(image), "sha256": sha(image)},
        "candidate_rtos": {"path": str(CANDIDATE), "size": len(candidate),
                           "sha256": sha(candidate)},
        "needle_results": {},
        "rtos_ui_context": {
            "format_raw_offset": "0x441acc",
            "format_runtime_va": "0xa0541acc",
            "format_bytes": candidate[0x441ACC:0x441ACC + 13].hex(),
            "format_ascii": candidate[0x441ACC:0x441ACC + 13].decode("ascii"),
            "marker_raw_offset": hex(MARKER_OFFSET),
            "marker_runtime_va": hex(0xA0100000 + MARKER_OFFSET),
            "marker_bytes": candidate[MARKER_OFFSET:MARKER_OFFSET + 6].hex(),
            "marker_ascii": candidate[MARKER_OFFSET:MARKER_OFFSET + 6].decode("ascii"),
        },
        "untouched_logger_context": {
            "raw_offset": "0x439ff4",
            "bytes": candidate[0x439FF4:0x439FF4 + 8].hex(),
            "ascii": candidate[0x439FF4:0x439FF4 + 8].decode("ascii"),
        },
    }

    for name, needle in (
        ("ascii_1.10.52_nul", b"1.10.52\x00"),
        ("utf16le_1.10.52_nul", "1.10.52\x00".encode("utf-16le")),
        ("ascii_2748r_nul", b"2748r\x00"),
        ("utf16le_2748r_nul", "2748r\x00".encode("utf-16le")),
        ("ascii_2749r_nul", b"2749r\x00"),
    ):
        result["needle_results"][name] = {
            "per_section": [
                {"index": part["index"], "offset_in_section": hex(x),
                 "container_payload_offset": hex(part["offset"] + x)}
                for part in parts for x in occurrences(part["payload"], needle)
            ],
            "candidate_rtos_offsets": [hex(x) for x in occurrences(candidate, needle)],
        }

    # Explicitly require the observed exact marker/string locations. This is
    # inventory, not an instruction to replace all matches.
    assert occurrences(candidate, b"2748r\x00") == [MARKER_OFFSET]
    assert occurrences(candidate, b"1.10.52\x00") == [0x439FF4]
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
