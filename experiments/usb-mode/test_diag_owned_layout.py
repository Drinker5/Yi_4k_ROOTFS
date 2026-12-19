"""Audit only already source-owned 2749r linker windows; no image output.

Usage: python test_diag_owned_layout.py STOCK_RAW 2749R_RAW
Requires Keystone. The result is a fixed-build layout audit, not a proof that
arbitrary zero bytes outside these windows are available.
"""
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import rtos_link as link

STOCK = "c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141"
EXACT = "38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9"


def minus(lo, hi, occupied):
    free = [(lo, hi)]
    for left, right in occupied:
        result = []
        for a, b in free:
            if left >= b or right <= a:
                result.append((a, b))
            else:
                if a < left:
                    result.append((a, left))
                if right < b:
                    result.append((right, b))
        free = result
    return free


def main(stock_path, exact_path):
    stock, exact = Path(stock_path).read_bytes(), Path(exact_path).read_bytes()
    assert len(stock) == len(exact) == 7491432
    assert hashlib.sha256(stock).hexdigest() == STOCK
    assert hashlib.sha256(exact).hexdigest() == EXACT
    built = link.link(stock, recovery=True, teardown=True, automatic=True, pool_guard=True)
    assert set(built.blocks) == set(range(52))
    path = Path(__file__).parent / "results/local-busy-adaptor-v2-raw-patch-20261219.py"
    spec = importlib.util.spec_from_file_location("adaptor", path)
    adaptor = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(adaptor)
    assert (adaptor.SLOT_VA, adaptor.SLOT_VA + adaptor.SLOT_SIZE) == link.BUSY_ADAPTOR
    rebuilt = bytearray(built.data)
    rebuilt[adaptor.SLOT_RAW:adaptor.SLOT_RAW + adaptor.SLOT_SIZE] = adaptor.payload()
    rebuilt[adaptor.SITE_RAW:adaptor.SITE_RAW + 4] = adaptor.a32_branch(
        adaptor.SITE_VA, adaptor.SLOT_VA, link=True)
    assert rebuilt[0x441adc:0x441ae2] == b"2748r\0"
    rebuilt[0x441adf] = ord("9")
    assert rebuilt == exact, "generator/adaptor does not recreate exact 2749r"

    occupied = [(at, at + size) for at, size in built.writes.items()]
    occupied += [link.BUSY_ADAPTOR, link.DIAG_STATE]
    regions = []
    gaps = []
    for lo, hi in link.REGIONS:
        region_gaps = minus(lo, hi, occupied)
        gaps.extend(region_gaps)
        regions.append({
            "window": [hex(lo), hex(hi)],
            "free": [[hex(a), hex(b), b-a] for a, b in region_gaps],
        })
    assert all(not any(exact[a-link.BASE:b-link.BASE]) for a, b in gaps)
    assert all(a % 4 == b % 4 == 0 for a, b in gaps)
    free = sum(b-a for a, b in gaps)
    largest = max(b-a for a, b in gaps)
    assert link.DIAG_STATE == (0xA064E600, 0xA064E700)
    print(json.dumps({
        "exact_reconstructed_sha256": hashlib.sha256(rebuilt).hexdigest(),
        "free_owned_code_bytes": free,
        "largest_contiguous_gap": largest,
        "required_recorder_snapshot": 388+316,
        "diagnostic_state_va": [hex(x) for x in link.DIAG_STATE],
        "regions": regions,
        "limitations": "fixed current build; gaps not reserved for diagnostics; "
        "no assertion of freedom outside Section windows or of all runtime writers",
    }, indent=2))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
