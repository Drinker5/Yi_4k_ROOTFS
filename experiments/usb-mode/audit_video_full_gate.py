"""FAIL-closed offline feasibility gate, not a candidate or executable test.

The required start-return/handle and USB-submit-return hook contracts are not
established by the checked evidence. Consequently this audit deliberately
does not link a partial diagnostic block or pretend its size represents the
requested combined module. Run with stock raw, exact marked 2749r raw, and a
new JSON report path; no raw output or device access.
"""
import argparse
import hashlib
import json
from pathlib import Path

import rtos_link

STOCK = "c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141"
INTEGRATED = "523634af1198d5929cd7e5542fde6e5e95c16016d26789c72fd21ff56acae4c7"
EXACT = "38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9"
BASE = 0xa0100000


def sha(b):
    return hashlib.sha256(b).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stock", type=Path)
    p.add_argument("exact", type=Path)
    p.add_argument("--report", type=Path, required=True)
    a = p.parse_args()
    if a.report.exists():
        raise FileExistsError(a.report)
    stock, exact = a.stock.read_bytes(), a.exact.read_bytes()
    if len(stock) != 7491432 or sha(stock) != STOCK:
        raise ValueError("stock identity mismatch")
    if len(exact) != 7491432 or sha(exact) != EXACT:
        raise ValueError("exact 2749r identity mismatch")
    section = rtos_link.link(stock, recovery=True, teardown=True,
                             automatic=True, pool_guard=True)
    if sha(section.data) != INTEGRATED or set(section.blocks) != set(range(52)):
        raise ValueError("tracked generator baseline mismatch")
    reservations = [rtos_link.BUSY_ADAPTOR, rtos_link.DIAG_CODE, rtos_link.DIAG_STATE]
    for lo, hi in reservations:
        if any(at < hi and lo < at + n for at, n in section.writes.items()):
            raise ValueError("existing generated write overlaps reservation")
    if any(exact[rtos_link.DIAG_CODE[0]-BASE:rtos_link.DIAG_STATE[1]-BASE]):
        raise ValueError("exact diagnostic reservation is not zero")
    points = {}
    for name, addr, expected in (
        ("post_attempt_bl", 0xa02333ac, "79ccfeeb"),
        ("fifo_create_bl", 0xa02335c4, "047508eb"),
        ("peek_bl", 0xa0233470, "3a7908eb"),
    ):
        observed = exact[addr-BASE:addr-BASE+4].hex()
        if observed != expected:
            raise ValueError(f"{name} instruction mismatch: {observed}")
        points[name] = {"va":hex(addr), "bytes":observed}
    out = {
        "decision": "FAIL",
        "scope": "one linked useful module; no candidate emitted",
        "stock_sha256": sha(stock), "exact_2749r_sha256": sha(exact),
        "generated_baseline_sha256": sha(section.data),
        "base_hook_count": len(section.blocks),
        "generated_writes_overlap_busy_diag_reservations": False,
        "exact_diagnostic_reservations_zero": True,
        "reserved_raw_code": [hex(rtos_link.DIAG_CODE[0]-BASE),
                              hex(rtos_link.DIAG_CODE[1]-BASE)],
        "reserved_code_bytes": rtos_link.DIAG_CODE[1]-rtos_link.DIAG_CODE[0],
        "reserved_state_bytes": rtos_link.DIAG_STATE[1]-rtos_link.DIAG_STATE[0],
        "other_linker_tail_bytes": [end-cursor for cursor,(_,end)
                                    in zip(section.cursor[:-1],rtos_link.REGIONS[:-1])],
        "guarded_points_on_exact_2749r": points,
        "linked_module_size": None,
        "estimated_bound": "at least 228 bytes for existing attempt-only linked block; no defensible bound for required complete module",
        "missing": [
            "A02333AC returns from event post A01E6598; no evidence here of a start-operation return and correlated handle, or its safe post-return hook ABI.",
            "USB submit A04C9488 is observed at entry by the older 523634af harness; an exact 2749r callsite, post-return result semantics, context and displaced-instruction ABI for the requested submit-result event are not established by 091.",
            "Peek A0233470 has a guarded BL and reported Ghidra type/length interpretation, but current 523634af harness models descriptor +0x18 as a pointer and +0x1c as a length; equivalence or distinction of these structures must be resolved on exact 2749r before claiming a metadata-only length.",
            "A combined source-built, correctly synchronized module for all required observations is absent; the existing 228-byte 2750d block logs only two attempts and does not implement this contract.",
        ],
        "stop": "Do not build another reduced candidate or treat attempt-only instrumentation as this gate.",
        "sources": [
            "docs/experiments/091-diagnostic-firmware-baseline.md:156-158,216-245",
            "experiments/usb-mode/check_uvc_fifo_link.py:24-30,134-142,215-218",
            "experiments/usb-mode/video_diag_attempt_candidate.py",
            "experiments/usb-mode/test_diag_writable_window.py",
        ],
    }
    text = json.dumps(out, indent=2) + "\n"
    with a.report.open("x", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("FAIL useful diagnostic module: required hook/descriptor contracts unverified")
    print(f"baseline={sha(section.data)} exact={sha(exact)}")
    print(f"owned code={out['reserved_code_bytes']} state={out['reserved_state_bytes']} "
          f"other tails={out['other_linker_tail_bytes']}; overlap=none")
    print("linked useful module size=NOT BUILT; executable coverage PASS=NOT CLAIMED")
    print(f"report={a.report}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
