"""Pinned stock ARM CP15 candidates for manual Ghidra memory-lifetime review.

This is an inventory, not a proof of code reachability or runtime preservation.
Each aligned word is decoded independently: literal pools can look like code.
Candidate decoding does not establish ARM/Thumb mode or instruction boundaries.
Generated code and external writers require separate investigation.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB

BASE = 0xA0100000
STOCK_SHA = 'c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141'


def inventory(raw):
    if hashlib.sha256(raw).hexdigest() != STOCK_SHA:
        raise ValueError('unexpected stock RTOS')
    cs = Cs(CS_ARCH_ARM, CS_MODE_ARM)
    candidates = []
    for offset in range(0, len(raw) - 3, 4):
        word = struct.unpack_from('<I', raw, offset)[0]
        # ARM coprocessor register transfer, p15, write, excluding cond=1111.
        if word >> 28 == 15 or word & 0x0F100F10 != 0x0E000F10:
            continue
        crn = (word >> 16) & 15
        if crn not in (1, 2, 3, 8):
            continue
        decoded = list(cs.disasm(raw[offset:offset+4], BASE+offset))
        if len(decoded) != 1:
            continue
        ins = decoded[0]
        candidates.append(dict(offset=f'0x{offset:08x}',
                               va=f'0x{BASE+offset:08x}',
                               word=f'{word:08x}', instruction=ins.mnemonic+' '+ins.op_str,
                               crn=crn, crm=word & 15,
                               opc1=(word >> 21) & 7, opc2=(word >> 5) & 7))
    thumb_cs = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    thumb_candidates = []
    for offset in range(0, len(raw) - 3, 2):
        high, low = struct.unpack_from('<HH', raw, offset)
        word = (high << 16) | low
        if word & 0xFF100F10 != 0xEE000F10 or (word >> 16) & 15 not in (1, 2, 3, 8):
            continue
        decoded = list(thumb_cs.disasm(raw[offset:offset+4], BASE+offset))
        if len(decoded) == 1 and decoded[0].size == 4:
            ins = decoded[0]
            thumb_candidates.append(dict(offset=hex(offset), va=hex(BASE+offset),
                                         instruction=ins.mnemonic+' '+ins.op_str))
    targets = {0xA04A41E8, 0xA04A3FB0, 0xA04A44E8, 0xA04A43FC,
               0xA0295CF8, 0xA14453B0, 0xA06F22F0,
               0xA064E214, 0xA064F000, 0xA0FB3000,
               0xA1445200, 0xA14452B0, 0xA14452BC, 0xA14452CC,
               0xA1445328, 0xA14452D4, 0xA14452D0,
               0xA0FD7114, 0xA0FE7220, 0xA1B00000, 0xA2100000}
    strings = {}
    for token in (b'/memory\0', b'bootargs\0', b'reserved-memory\0',
                  b'device_type\0', b'    HEAP    : Available size  = %10d bytes = %4d Mbyte\n\r\0'):
        at = raw.find(token)
        while at != -1:
            strings[BASE+at] = token.rstrip(b'\0').decode('ascii')
            at = raw.find(token, at+1)
    targets.update(strings)
    references = []
    low = {}
    for offset in range(0, len(raw) - 3, 4):
        word = struct.unpack_from('<I', raw, offset)[0]
        va = BASE + offset
        reg = (word >> 12) & 15
        imm16 = ((word >> 4) & 0xF000) | (word & 0xFFF)
        if word & 0x0FF00000 == 0x03000000:
            low[reg] = (va, imm16)
        if word & 0x0FF00000 == 0x03400000 and reg in low:
            start, bottom = low[reg]
            target = (imm16 << 16) | bottom
            if va-start <= 64 and target in targets:
                references.append(dict(at=hex(va), low_at=hex(start), target=hex(target),
                                       kind='nearby MOVW/MOVT candidate'))
        if word in targets:
            references.append(dict(at=hex(va), target=hex(word), kind='literal'))
        if word >> 25 & 7 == 5 and word >> 28 != 15:
            imm = word & 0xFFFFFF
            if imm & 0x800000:
                imm -= 0x1000000
            target = (va + 8 + imm * 4) & 0xFFFFFFFF
            if target in targets:
                references.append(dict(at=hex(va), target=hex(target), kind='ARM B/BL candidate'))
    return dict(stock_sha256=STOCK_SHA, load_base=f'0x{BASE:x}',
                caveat='ARM and Thumb MCR candidates only; not reachability or runtime proof.',
                cp15_writes=candidates, thumb_cp15_writes=thumb_candidates,
                targeted_references=references,
                searched_strings={hex(k): v for k, v in strings.items()})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stock', type=Path)
    args = parser.parse_args()
    print(json.dumps(inventory(args.stock.read_bytes()), indent=2))
