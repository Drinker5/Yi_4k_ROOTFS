"""Rebuild marked raw into an offline container using the pinned existing packer."""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "experiments" / "usb-mode"))
from check_image_container import inspect

PARENT_SHA = "429728b662e8ef4b4c3b00fdd1e41bd705d28a5991ea394c827cab75e723b37b"
MARKED_SHA = "38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9"
PACKER_SHA = "239d7831d8bfe9dd72a19f977c6e3c6317aafa22bbc99abdf14cff2caafd8fc2"
PARENT_PATH = Path(
    r"F:\TEMP\opencode\YI-4K-Z16V13L-1.10.52-webcam-429728b6.experimental.bin"
)
MARKED_PATH = Path(r"Z:\opencode\yi-localbusy-v2-2749r-marked.a9s")
PACKER = Path(
    r"F:\TEMP\opencode\yi-stock-fw-extract-e76327547efd4a2db71210b8a6bc2ed5"
    r"\src\amba_fwpak_yi.py"
)
RTOS_INDEX = 4
RTOS_HEADER_OFFSET = 423168
RTOS_PAYLOAD_OFFSET = 423424
RTOS_SIZE = 7491432


def sha(data):
    return hashlib.sha256(data).hexdigest()


def run(args, cwd, log):
    with log.open("wb") as stream:
        proc = subprocess.run(args, cwd=cwd, stdout=stream, stderr=subprocess.STDOUT)
    if proc.returncode:
        raise SystemExit(f"command failed ({proc.returncode}): {args}; log={log}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", type=Path, required=True,
                        help="new, nonexistent isolated output/staging directory on Z:")
    parser.add_argument("--out", type=Path, required=True,
                        help="new, nonexistent final container path on Z:")
    args = parser.parse_args()
    if args.stage.exists() or args.out.exists():
        raise SystemExit("refusing existing stage or output")

    parent = PARENT_PATH.read_bytes()
    marked = MARKED_PATH.read_bytes()
    packer_hash = sha(PACKER.read_bytes())
    if sha(parent) != PARENT_SHA or len(parent) != 59188220:
        raise SystemExit("parent container identity mismatch")
    if sha(marked) != MARKED_SHA or len(marked) != RTOS_SIZE:
        raise SystemExit("marked raw identity mismatch")
    if marked[0x441ADC:0x441AE2] != b"2749r\x00":
        raise SystemExit("expected approved visible Build marker is absent")
    source_candidate = Path(
        r"Z:\opencode\yi-rtos-523634af-localbusy-v2-candidate.a9s"
    ).read_bytes()
    if (len(source_candidate) != RTOS_SIZE
            or sha(source_candidate) !=
            "6b6bffb49acb49c5c2f34b4f3fe978b94eca5525afa414866fd3c401b7fd76cd"):
        raise SystemExit("unmarked candidate identity mismatch")
    if sum(a != b for a, b in zip(source_candidate, marked)) != 1:
        raise SystemExit("marked raw must differ from verified source at one byte only")
    if any(source_candidate[i] != marked[i]
           for i in range(RTOS_SIZE) if i != 0x441ADF):
        raise SystemExit("marked raw diff escaped approved one-digit byte")
    if packer_hash != PACKER_SHA:
        raise SystemExit(f"packer identity mismatch: {packer_hash}")

    args.stage.mkdir(parents=True)
    (args.stage / "parts").mkdir()
    base_copy = args.stage / "parent.bin"
    base_copy.write_bytes(parent)
    parts_prefix = args.stage / "parts"
    run([sys.executable, "-B", str(PACKER), "-vvv", "-x", "-f",
         str(base_copy), "-d", str(parts_prefix)],
        args.stage, args.stage / "unpack-parent.log")

    source_parts = {
        p.name: p.read_bytes()
        for p in parts_prefix.glob("*.a9s")
    }
    if "_part_lrtos.a9s" not in source_parts:
        raise SystemExit("RTOS section absent after unpack")
    if len(source_parts) != 9:
        raise SystemExit(f"unexpected non-empty section count {len(source_parts)}")

    control = args.stage / "control.bin"
    run([sys.executable, "-B", str(PACKER), "-vvv", "-p", "-f",
         str(control), "-d", str(parts_prefix)],
        args.stage, args.stage / "control-pack.log")
    control_bytes = control.read_bytes()
    if control_bytes != parent:
        raise SystemExit("control repack is not byte-identical to exact parent")

    (parts_prefix / "_part_lrtos.a9s").write_bytes(marked)
    final = args.stage / "candidate.bin"
    run([sys.executable, "-B", str(PACKER), "-vvv", "-p", "-f",
         str(final), "-d", str(parts_prefix)],
        args.stage, args.stage / "candidate-pack.log")
    final_bytes = final.read_bytes()
    if len(final_bytes) != len(parent):
        raise SystemExit("container size changed")
    verify_prefix = args.stage / "verify"
    verify_prefix.mkdir()
    run([sys.executable, "-B", str(PACKER), "-vvv", "-x", "-f",
         str(final), "-d", str(verify_prefix)],
        args.stage, args.stage / "unpack-candidate.log")
    extracted_parts = {p.name: p.read_bytes() for p in verify_prefix.glob("*.a9s")}
    expected_parts = dict(source_parts)
    expected_parts["_part_lrtos.a9s"] = marked
    if extracted_parts.keys() != expected_parts.keys():
        raise SystemExit("extracted section name set differs")
    section_comparison = {}
    for name in sorted(expected_parts):
        equal = extracted_parts[name] == expected_parts[name]
        section_comparison[name] = {
            "equal": equal,
            "expected_size": len(expected_parts[name]),
            "extracted_size": len(extracted_parts[name]),
            "expected_sha256": sha(expected_parts[name]),
            "extracted_sha256": sha(extracted_parts[name]),
        }
        if not equal:
            raise SystemExit(f"byte comparison failed for extracted section {name}")

    parent_parts = inspect(parent)
    candidate_parts = inspect(final_bytes)
    if [p["index"] for p in parent_parts] != [p["index"] for p in candidate_parts]:
        raise SystemExit("partition index list changed")
    for before, after in zip(parent_parts, candidate_parts):
        for field in ("index", "header_offset", "payload_offset",
                      "payload_size", "entry_size"):
            if before[field] != after[field]:
                raise SystemExit(f"partition metadata changed: {field} {before} {after}")
    rtos = next(p for p in candidate_parts if p["index"] == RTOS_INDEX)
    if rtos["payload_offset"] != RTOS_PAYLOAD_OFFSET or rtos["payload_size"] != RTOS_SIZE:
        raise SystemExit("RTOS entry coordinates changed")
    if final_bytes[RTOS_PAYLOAD_OFFSET:RTOS_PAYLOAD_OFFSET + RTOS_SIZE] != marked:
        raise SystemExit("packed RTOS bytes do not equal marked raw")
    for before, after in zip(parent_parts, candidate_parts):
        if before["index"] != RTOS_INDEX and before["sha256"] != after["sha256"]:
            raise SystemExit(f"non-RTOS section changed: index {before['index']}")
    for part in parent_parts:
        start = part["header_offset"]
        old_header = parent[start:start + 256]
        new_header = final_bytes[start:start + 256]
        if old_header[4:] != new_header[4:]:
            raise SystemExit(
                f"section header metadata/padding changed at entry {part['index']}"
            )

    allowed_crc = [(32, 4), (RTOS_HEADER_OFFSET, 4), (len(parent) - 4, 4)]
    allowed_crc += [(40 + 8 * i, 4) for i in (4, 5, 6, 7, 8)]
    normalized = bytearray(final_bytes)
    changed_crc = 0
    for offset, length in allowed_crc:
        changed_crc += sum(a != b for a, b in zip(
            parent[offset:offset + length], final_bytes[offset:offset + length]
        ))
        normalized[offset:offset + length] = parent[offset:offset + length]
    normalized[RTOS_PAYLOAD_OFFSET:RTOS_PAYLOAD_OFFSET + RTOS_SIZE] = (
        parent[RTOS_PAYLOAD_OFFSET:RTOS_PAYLOAD_OFFSET + RTOS_SIZE]
    )
    if normalized != parent:
        raise SystemExit("container diff escaped RTOS payload + documented CRC fields")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("xb") as f:
        f.write(final_bytes)
    if args.out.read_bytes() != final_bytes:
        raise SystemExit("final output readback mismatch")

    manifest = {
        "status": "OFFLINE_CONTAINER_BUILT_AND_STRUCTURALLY_VERIFIED",
        "parent": {"path": str(PARENT_PATH), "size": len(parent), "sha256": sha(parent)},
        "marked_raw": {"path": str(MARKED_PATH), "size": len(marked), "sha256": sha(marked)},
        "owner_approval": "«да меняй цифру и всё» — same-length one-digit visible-version change authorized",
        "visible_marker": {
            "raw_offset": "0x441adc",
            "runtime_va": "0xa0541adc",
            "old_ascii": "2748r",
            "new_ascii": "2749r",
            "expected_bytes": "323734387200",
            "replacement_bytes": "323734397200",
            "changed_byte_offset": "0x441adf",
            "only_one_changed_byte_vs_verified_unmarked_raw": True,
            "section_header_256_0_and_build_date_unchanged": True,
            "unrelated_1_10_52_log_literal_modified": False,
        },
        "packer": {"path": str(PACKER), "sha256": packer_hash,
                   "python": sys.version},
        "control_repack_byte_identical": True,
        "output": {"path": str(args.out), "size": len(final_bytes),
                   "sha256": sha(final_bytes)},
        "rtos_entry": {"index": RTOS_INDEX, "header_offset": RTOS_HEADER_OFFSET,
                       "payload_offset": RTOS_PAYLOAD_OFFSET,
                       "payload_size": RTOS_SIZE, "sha256": sha(marked)},
        "sections": candidate_parts,
        "non_rtos_sections_byte_identical": True,
        "unpacked_candidate_sections_byte_compared": section_comparison,
        "all_section_header_fields_except_crc_unchanged": True,
        "container_crc_validation": {
            "method": "existing check_image_container.inspect using independent zlib CRC32",
            "all_partition_and_cumulative_crcs": True,
            "main_and_final_crc": True,
            "changed_crc_byte_count": changed_crc,
            "allowed_crc_ranges": allowed_crc,
        },
        "diff": {
            "only_rtos_payload_and_crc_fields": True,
            "signature": (
                "The known Ambarella container/payload header has CRC fields, "
                "version/date/size/load/flags/magic and padding; no signature "
                "field or signing step exists in the pinned packer format. "
                "No cryptographic signature was added or bypassed. End-to-end "
                "authenticity behavior of every device boot/update stage is not "
                "claimed; the exact parent 429728b6 image was previously reported "
                "as accepted by the update flow, but this new image is not device-tested."
            ),
        },
        "device_or_camera_access": False,
    }
    (args.stage / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
