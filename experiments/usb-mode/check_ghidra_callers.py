"""Reproduce Ghidra's direct teardown references from the exact stock ARM bytes.

No device or firmware writes. A direct-reference scan does not cover indirect
calls, Thumb code, or prove that every word scanned is an instruction.
"""
import hashlib
from pathlib import Path
import struct
import sys

from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM

BASE = 0xa0100000
SHA = 'c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141'


def check(raw):
    if hashlib.sha256(raw).hexdigest() != SHA:
        raise ValueError('unexpected stock RTOS')
    expected = {
        0xa021e658: {0xa011d6a4, 0xa01290f8, 0xa0174a60, 0xa0174bf8,
                     0xa0174f04, 0xa0174f6c, 0xa0175044, 0xa01b0f00,
                     0xa01a2400, 0xa01a3734, 0xa01a37cc},
        0xa04704fc: {0xa021e6b0, 0xa021e6d4},
        0xa046eaa4: {0xa0470a3c},
    }
    found = {target: set() for target in expected}
    for offset, (word,) in enumerate(struct.iter_unpack('<I', raw)):
        # ARM B/BL only. Condition 0xf encodes BLX, not this instruction.
        if word >> 25 & 7 != 5 or word >> 28 == 15:
            continue
        at = BASE + offset * 4
        target = at + 8 + (((word & 0xffffff) ^ 0x800000) - 0x800000) * 4
        if target in found:
            found[target].add(at)
    assert found == expected, found
    cs = Cs(CS_ARCH_ARM, CS_MODE_ARM)
    # In each ordinary caller the result is overwritten before it is tested.
    after = {
        0xa01b0f00: [('mov', 'r0, #2'), ('bl', '#0xa020fe50')],
        0xa01a2400: [('mov', 'r0, r5'), ('bl', '#0xa020ffb4')],
        0xa01a3734: [('bl', '#0xa02134fc')],
        0xa01a37cc: [('bl', '#0xa021d998')],
        0xa0470a3c: [('movw', 'r0, #0x3b60'), ('movt', 'r0, #0xa062')],
    }
    for at, instructions in after.items():
        offset = at + 4 - BASE
        actual = [(i.mnemonic, i.op_str) for i in
                  cs.disasm(raw[offset:offset + 4 * len(instructions)], at + 4)]
        assert actual == instructions, (hex(at), actual)
        print('PASS result not tested at', hex(at), actual)
    tail = BASE + 0x1d6a4
    offset = tail - BASE
    instruction = next(cs.disasm(raw[offset:offset+4], tail))
    assert instruction.mnemonic == 'b' and instruction.op_str == '#0xa021e658'
    print('PASS tail teardown at', hex(tail), 'propagates result to its caller')
    for target, sites in found.items():
        print('PASS direct references', hex(target), ', '.join(map(hex, sorted(sites))))
    # Ghidra has not defined containing functions at these six addresses.
    # Preserve the surrounding raw disassembly without treating it as proof
    # of reachability or function boundaries.
    for at in (0xa01290f8, 0xa0174a60, 0xa0174bf8, 0xa0174f04,
               0xa0174f6c, 0xa0175044):
        print('UNDEFINED IN GHIDRA', hex(at))
        offset = at - 8 - BASE
        for i in cs.disasm(raw[offset:offset+32], at-8):
            print(' ', hex(i.address), i.mnemonic, i.op_str)


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('assertions required')
    check(Path(sys.argv[1]).read_bytes())
