"""Reproduce the exact generator's 52-hook interval map; no firmware writes."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RAW = Path(r"F:\TEMP\opencode\yi-rtos-523634af.experimental.a9s")
STOCK = Path(r"F:\TEMP\opencode\yi-stock-fw-extract-e76327547efd4a2db71210b8a6bc2ed5\out\parts\_part_lrtos.a9s")
EXPECTED_SHA = "523634af1198d5929cd7e5542fde6e5e95c16016d26789c72fd21ff56acae4c7"
STOCK_SHA = "c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141"
BASE = 0xA0100000
REGIONS = (
    (0xA03D2800, 0xA03D3000),
    (0xA03D4900, 0xA03D4970),
    (0xA03D4990, 0xA03D4B10),
    (0xA03D4B30, 0xA03D4D70),
    (0xA03D4DA0, 0xA03D4F80),
    (0xA064E400, 0xA064E700),
)
SITES = (0xA03D4EDC, 0xA03D4C38, 0xA03D4C30)
ADAPTOR_BYTES = 0x6C


def main() -> None:
    raw = RAW.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    assert sha == EXPECTED_SHA, sha

    sys.path.insert(0, str(ROOT / "experiments" / "usb-mode"))
    from rtos_link import BASE as LINK_BASE, REGIONS as LINK_REGIONS, link
    assert LINK_BASE == BASE and tuple(LINK_REGIONS) == REGIONS
    stock = STOCK.read_bytes()
    stock_sha = hashlib.sha256(stock).hexdigest()
    assert stock_sha == STOCK_SHA, stock_sha
    # Invoke the exact existing production linker in memory; no output file
    # option and no section serialization are used.
    section = link(stock, recovery=True, teardown=True, automatic=True,
                   pool_guard=True)
    assert set(section.blocks) == set(range(52)), sorted(section.blocks)

    text_start, text_end = 0xA0100000, 0xA064F000
    windows = []
    bodies = sorted((addr, size) for addr, size in section.blocks.values())
    for index, (lo, hi) in enumerate(REGIONS):
        bodylist = [(a, n) for a, n in bodies if lo <= a < hi]
        cursor = lo
        items = []
        for start, size in bodylist:
            assert start == cursor, (index, hex(cursor), hex(start))
            assert start % 4 == 0 and size % 4 == 0
            items.append({
                "start": start, "end": start + size, "length": size,
                "expected_bytes_hex": section.data[
                    start - BASE:start - BASE + size
                ].hex(),
                "expected_bytes_sha256": hashlib.sha256(
                    section.data[start - BASE:start - BASE + size]
                ).hexdigest(),
            })
            cursor += size
        windows.append({
            "id": index, "start": lo, "end": hi, "length": hi - lo,
            "raw_start": lo - BASE, "raw_end": hi - BASE,
            "alignment": 4, "hooks": items,
            "occupied_length": cursor - lo,
            "last_hook_end": cursor,
            "tail_start": cursor, "tail_end": hi, "tail_length": hi - cursor,
            "inside_verified_text": text_start <= lo and hi <= text_end,
            "adaptor_fits_exact_tail_without_moving_hooks": hi - cursor >= ADAPTOR_BYTES,
        })

    # Verify body/redirect store intervals reported by actual linker are disjoint.
    writes = sorted((a, n) for a, n in section.writes.items())
    overlaps = []
    for i, (a, n) in enumerate(writes):
        for b, m in writes[i + 1:]:
            if a < b + m and b < a + n:
                overlaps.append([a, a + n, b, b + m])
    assert not overlaps, overlaps

    # Layout constraints from v2: A32 words and PC+8 signed imm24 branch reach.
    branch_tests = []
    for source in SITES:
        test = {}
        for wi, w in enumerate(windows):
            target = (w["tail_start"] + 3) & ~3
            delta = target - source - 8
            test[str(wi)] = {
                "first_aligned_target": target,
                "delta_from_pc_plus_8": delta,
                "in_A32_B_BL_range": (
                    delta % 4 == 0 and -(1 << 25) <= delta <= (1 << 25) - 4
                ),
            }
        branch_tests.append({"source": source, "targets": test})

    # The v2 source explicitly specifies 0x6c/27 words and branch sites.
    body_match = []
    for addr, size in sorted(section.blocks.values()):
        actual = raw[addr - BASE:addr - BASE + size]
        generated = section.data[addr - BASE:addr - BASE + size]
        body_match.append({
            "start": addr, "length": size,
            "matches_experimental_raw": actual == generated,
            "experimental_sha256": hashlib.sha256(actual).hexdigest(),
            "generated_sha256": hashlib.sha256(generated).hexdigest(),
        })

    v2_site = 0xA03D4EDC
    v2_slot = windows[5]["tail_start"]
    v2_slot_offset = v2_slot - BASE
    v2_slot_bytes = raw[v2_slot_offset:v2_slot_offset + ADAPTOR_BYTES]
    original_site = raw[v2_site - BASE:v2_site - BASE + 4]
    occupied_v2 = [
        {"start": a, "end": a + n, "length": n}
        for a, n in writes
        if a < v2_slot + ADAPTOR_BYTES and v2_slot < a + n
    ]
    branch_edges = [
        (v2_site, v2_slot, "BL callsite"),
        (v2_slot + 0x10, v2_slot + 0x50, "conditional branch"),
        (v2_slot + 0x20, v2_slot + 0x50, "conditional branch"),
        (v2_slot + 0x34, 0xA03D4C40, "B acquired continuation"),
        (v2_slot + 0x68, 0xA0128560, "B busy/fatal continuation"),
    ]
    v2_branch_edges = []
    for source, target, label in branch_edges:
        delta = target - source - 8
        v2_branch_edges.append({
            "label": label, "source": source, "target": target,
            "delta_from_pc_plus_8": delta,
            "source_aligned": source % 4 == 0,
            "target_aligned": target % 4 == 0,
            "in_A32_range": (
                delta % 4 == 0 and -(1 << 25) <= delta <= (1 << 25) - 4
            ),
        })

    result = {
        "raw_path": str(RAW),
        "raw_size": len(raw),
        "raw_sha256": sha,
        "generator_base_path": str(STOCK),
        "generator_base_size": len(stock),
        "generator_base_sha256": stock_sha,
        "generator_path": str(ROOT / "experiments/usb-mode/rtos_link.py"),
        "hook_count": len(section.blocks),
        "generated_body_vs_experimental_raw": {
            "all_match": all(x["matches_experimental_raw"] for x in body_match),
            "blocks": body_match,
        },
        "v2_exact_slot_test": {
            "site": v2_site,
            "site_raw_offset": v2_site - BASE,
            "site_expected_bytes": original_site.hex(),
            "site_expected_v2": "dd25f9eb",
            "site_is_current_generator_write": v2_site in section.writes,
            "slot_va": v2_slot,
            "slot_raw_offset": v2_slot_offset,
            "slot_end_va": v2_slot + ADAPTOR_BYTES,
            "slot_end_raw_offset": v2_slot_offset + ADAPTOR_BYTES,
            "slot_length": ADAPTOR_BYTES,
            "slot_alignment": v2_slot % 4,
            "slot_raw_bytes_all_zero": v2_slot_bytes == bytes(ADAPTOR_BYTES),
            "slot_raw_bytes_sha256": hashlib.sha256(v2_slot_bytes).hexdigest(),
            "overlaps_current_linker_writes": occupied_v2,
            "branch_edges": v2_branch_edges,
        },
        "windows": windows,
        "overlap_check": {"writes": len(writes), "overlaps": overlaps},
        "text_mapping": {
            "start": text_start, "end": text_end, "length": text_end - text_start,
            "source": "results/memory-inventory-20261216/late-maps-fdt.json",
        },
        "adaptor_v2": {
            "source": "results/local-busy-adaptor-v2-20261219.py/.md",
            "measured_or_declared_bytes": ADAPTOR_BYTES,
            "words": ADAPTOR_BYTES // 4,
            "alignment": 4,
            "busy_entry_offset": 0x50,
            "branch_sites": list(SITES),
            "rule": "A32 B/BL uses signed imm24<<2 from PC+8; -0x2000000..+0x1fffffc inclusive; destination and instruction word aligned.",
            "branch_targets": branch_tests,
            "exact_tail_fits": [w["adaptor_fits_exact_tail_without_moving_hooks"] for w in windows],
        },
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
