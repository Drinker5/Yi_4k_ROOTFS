"""Audit generated linker bodies for removable logging, on pinned stock/2749r.

Usage: python test_diag_optional_emission.py STOCK_RAW 2749R_RAW
No production modifications or output image. Requires Keystone and Capstone.
"""
import collections
import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path

from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM
import rtos_link

STOCK = "c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141"
EXACT = "38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9"


def main(stock_path, exact_path):
    stock, exact = Path(stock_path).read_bytes(), Path(exact_path).read_bytes()
    assert hashlib.sha256(stock).hexdigest() == STOCK and len(stock) == 7491432
    assert hashlib.sha256(exact).hexdigest() == EXACT and len(exact) == len(stock)
    calls = {}
    original = rtos_link.Section.redirect

    def intercept(self, index, at, source, op="b"):
        calls[index] = (at, source, op)
        return original(self, index, at, source, op)

    rtos_link.Section.redirect = intercept
    try:
        layout = rtos_link.link(stock, recovery=True, teardown=True,
                                automatic=True, pool_guard=True)
    finally:
        rtos_link.Section.redirect = original
    assert set(calls) == set(layout.blocks) == set(range(52))
    path = Path(__file__).parent / "results/local-busy-adaptor-v2-raw-patch-20261219.py"
    spec = importlib.util.spec_from_file_location("adaptor", path)
    a = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(a)
    generated = bytearray(layout.data)
    generated[a.SLOT_RAW:a.SLOT_RAW+a.SLOT_SIZE] = a.payload()
    generated[a.SITE_RAW:a.SITE_RAW+4] = a.a32_branch(a.SITE_VA, a.SLOT_VA, link=True)
    assert generated[0x441adc:0x441ae2] == b"2748r\0"
    generated[0x441adf] = ord("9")
    assert generated == exact

    cs = Cs(CS_ARCH_ARM, CS_MODE_ARM)
    targets = collections.defaultdict(list)
    string_directives, indirect_calls, blocks = [], [], []
    for index, (addr, size) in sorted(layout.blocks.items()):
        source = calls[index][1]
        if re.search(r"\.(?:asciz|ascii|string|byte|incbin)\b", source, re.I):
            string_directives.append(index)
        blob = exact[addr-rtos_link.BASE:addr-rtos_link.BASE+size]
        insns = list(cs.disasm(blob, addr))
        assert sum(i.size for i in insns) == size
        for insn in insns:
            if insn.mnemonic in ("bl", "blx"):
                if insn.op_str.startswith("#"):
                    targets[insn.op_str].append([index, hex(insn.address)])
                else:
                    indirect_calls.append([index, hex(insn.address), insn.op_str])
        blocks.append(dict(index=index, va=hex(addr), bytes=size))
    adaptor_insns = list(cs.disasm(a.payload(), a.SLOT_VA))
    assert sum(i.size for i in adaptor_insns) == a.SLOT_SIZE
    assert not any(i.mnemonic in ("bl", "blx") for i in adaptor_insns)
    # 0xa02a70ec is the known firmware logger; report any matching target.
    logger = targets.get("#0xa02a70ec", [])
    print(json.dumps({
        "pinned_2749r_rebuilt": hashlib.sha256(generated).hexdigest(),
        "blocks": blocks, "bytes_in_52_bodies": sum(size for _, size in layout.blocks.values()),
        "adaptor_bytes": a.SLOT_SIZE, "source_string_directive_blocks": string_directives,
        "indirect_bl_blx": indirect_calls, "known_log_calls": logger,
        "direct_call_targets": dict(targets),
        "projected_removal": {"optional_blocks": [], "source_owned_string_bytes": 0,
                              "bytes_proven_removable": 0},
        "scope": "52 generated bodies and 108-byte source-owned adaptor only; "
                 "direct external calls can have unclassified side effects; "
                 "tail branches and other stock loggers are not exhaustively classified",
    }, indent=2))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
