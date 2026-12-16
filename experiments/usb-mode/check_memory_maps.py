"""Execute identified pool, Linux FDT and late mapping paths on pinned patched RTOS.

No device access. MMU stays disabled: this proves table bytes and write extents
for these paths, not hardware translation, arbitrary writers or all firmware paths.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import (UC_CPU_ARM_CORTEX_A9, UC_ARM_REG_PC,
                               UC_ARM_REG_SP, UC_ARM_REG_R4, UC_ARM_REG_R6,
                               UC_ARM_REG_R7, UC_ARM_REG_LR, UC_ARM_REG_R0,
                               UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)

SHA = '523634af1198d5929cd7e5542fde6e5e95c16016d26789c72fd21ff56acae4c7'
BASE = 0xA0100000
SPANS = ((0xA03D2800, 0xA03D3000), (0xA03D4900, 0xA03D4970),
         (0xA03D4990, 0xA03D4B10), (0xA03D4B30, 0xA03D4D70),
         (0xA03D4DA0, 0xA03D4F80), (0xA064E400, 0xA064E700),
         (0xA03D4FC0, 0xA03D4FF8))
PAGES = (0xA03D2000, 0xA03D4000, 0xA064E000)


def check(raw, fdt=None):
    if hashlib.sha256(raw).hexdigest() != SHA:
        raise ValueError('unexpected patched RTOS')
    u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    u.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A9)
    u.mem_map(0xA0000000, 0x3000000)
    u.mem_write(BASE, raw)
    u.mem_map(0xF0002000, 4096)  # same zeroed peripheral fixture as boot test
    writes = []
    phases = []

    def word(at):
        return struct.unpack('<I', u.mem_read(at, 4))[0]

    def run(start, end):
        stop = u.hook_add(UC_HOOK_CODE, lambda *args: u.emu_stop(), begin=end, end=end)
        # New hooks must apply to previously translated reset/helper blocks too.
        u.ctl_remove_cache(0xA0000000, 0xA3000000)
        try:
            u.emu_start(start, end, count=10000000)
        finally:
            u.hook_del(stop)
        if u.reg_read(UC_ARM_REG_PC) != end:
            raise AssertionError(('did not reach boundary', hex(u.reg_read(UC_ARM_REG_PC))))

    def mapping(va):
        l1 = word(0xA0B9C000 + (va >> 20) * 4)
        if l1 & 3 != 1:
            raise AssertionError(('expected coarse L1', hex(va), hex(l1)))
        pte_at = 0xA0000000 + (l1 & ~1023) + ((va >> 12) & 255)*4
        pte = word(pte_at)
        if pte & 3 != 2 or pte != ((va-0xA0000000) | 0x43E):
            raise AssertionError(('changed patch mapping', hex(va), hex(pte)))
        return dict(va=hex(va), l1=hex(l1), pte=hex(pte), pte_at=hex(pte_at))

    def preserve(label, expected):
        for (lo, hi), data in zip(SPANS, expected):
            if bytes(u.mem_read(lo, hi-lo)) != data:
                raise AssertionError(('patch overwritten', label, hex(lo)))
        phases.append(dict(phase=label, mappings=[mapping(va) for va in PAGES]))

    original = [raw[lo-BASE:hi-BASE] for lo, hi in SPANS]
    run(BASE, 0xA04A42AC)
    preserve('reset-built-tables', original)
    descriptors = [list(struct.unpack('<4I', u.mem_read(0xA14453B0+16*i, 16)))
                   for i in range(10)]
    if descriptors[1] != [BASE, 0x00100000, 0x0054F000, 0x1060F]:
        raise AssertionError('unexpected text mapping bounds')
    for lo, hi in SPANS:
        if not BASE <= lo < hi <= BASE+descriptors[1][2]:
            raise AssertionError('patch outside text descriptor')

    # Distinguishable state catches an accidental zero/reset during later paths.
    state = bytes(range(56))
    u.mem_write(0xA03D4FC0, state)
    expected = original[:-1]+[state]
    u.hook_add(UC_HOOK_MEM_WRITE,
               lambda cpu, access, at, size, value, data: writes.append((at, size)))
    u.reg_write(UC_ARM_REG_SP, 0xA2200000)
    # Inspect the actual application pool creation arguments before each call.
    # No claim about allocator internals: the first creation is deliberately not
    # executed because its virtual backing extends beyond this fixture's RAM.
    run(0xA018756C, 0xA0187650)
    pools = []
    def pool_arguments():
        pools.append(dict(control=hex(u.reg_read(UC_ARM_REG_R0)),
                          start=hex(u.reg_read(UC_ARM_REG_R1)),
                          size=hex(u.reg_read(UC_ARM_REG_R2))))
    pool_arguments()
    run(0xA0187654, 0xA018766C)
    pool_arguments()
    if pools != [dict(control='0xa0fd7114', start='0xc1100000', size='0x1af00000'),
                 dict(control='0xa0fe7220', start='0xa2100000', size='0x1000000')]:
        raise AssertionError(('unexpected pool arguments', pools))
    for pool in pools:
        start = int(pool['start'], 16)
        end = start+int(pool['size'], 16)
        if any(start < hi and lo < end for lo, hi in SPANS):
            raise AssertionError('pool overlaps patch VA')
    preserve('application-pool-creation-arguments-only', expected)
    u.reg_write(UC_ARM_REG_SP, 0xA2200000)
    u.reg_write(UC_ARM_REG_LR, 0xA2300000)
    run(0xA0295B38, 0xA2300000)  # real configuration initializer, no substitutes
    config = {hex(off): hex(word(0xA14452B0+off)) for off in (0xC, 0x1C, 0x78, 0x84)}
    if config != {'0xc': '0x3600000', '0x1c': '0x3ca00000', '0x78': '0x0', '0x84': '0x40000000'}:
        raise AssertionError(('unexpected configuration', config))
    preserve('ambalink-config-initializer', expected)
    u.reg_write(UC_ARM_REG_R3, 0xA14452B0)
    u.reg_write(UC_ARM_REG_R2, word(0xA14452BC))
    run(0xA03D0084, 0xA03CFE24)  # actual dynamic mapping branch through wrapper
    preserve('dynamic-linux-window', expected)
    linux_window = []
    for va in range(0x40000000, 0x43600000, 0x100000):
        l1 = word(0xA0B9C000+(va >> 20)*4)
        if l1 & 3 != 2 or l1 & 0xFFF00000 != 0x3CA00000+(va-0x40000000):
            raise AssertionError(('bad Linux window', hex(va), hex(l1)))
        linux_window.append(dict(va=hex(va), l1=hex(l1)))

    fdt_result = None
    if fdt is not None:
        from inspect_fdt import memory_summary
        if hashlib.sha256(fdt).hexdigest() != '3c0ecea9d98f0f60051811bbf58a41ab049f73335b53eafb70cedf9a28454e9f':
            raise ValueError('unexpected stock FDT')
        fdt_at = 0xA2100000
        u.mem_write(fdt_at, fdt)
        # Actual bootargs setter, using the initialized configuration's string.
        u.reg_write(UC_ARM_REG_R0, fdt_at)
        u.reg_write(UC_ARM_REG_R1, word(0xA1445320))
        u.reg_write(UC_ARM_REG_LR, 0xA2300000)
        run(0xA03CE114, 0xA2300000)
        if u.reg_read(UC_ARM_REG_R0) != 0:
            raise AssertionError('bootargs fixup failed')
        u.reg_write(UC_ARM_REG_R0, 0xA0100000)
        u.reg_write(UC_ARM_REG_LR, 0xA2300000)
        run(0xA04A3B24, 0xA2300000)
        rtos_pa = u.reg_read(UC_ARM_REG_R0)
        if rtos_pa != 0x100000:
            raise AssertionError('unexpected RTOS physical base')
        # AAPCS fifth argument goes at SP, as in the actual caller.
        u.mem_write(0xA2200000, struct.pack('<I', 0x3BF00000))
        for reg, value in ((UC_ARM_REG_R0, fdt_at), (UC_ARM_REG_R1, word(0xA14452CC)),
                           (UC_ARM_REG_R2, word(0xA14452BC)), (UC_ARM_REG_R3, rtos_pa),
                           (UC_ARM_REG_LR, 0xA2300000)):
            u.reg_write(reg, value)
        run(0xA03CDFD8, 0xA2300000)
        if u.reg_read(UC_ARM_REG_R0) != 0:
            raise AssertionError('memory fixup failed')
        after = bytes(u.mem_read(fdt_at, len(fdt)))
        summary = memory_summary(after)
        memory_nodes = [entry for entry in summary.values()
                        if isinstance(entry, dict) and entry['device_type'] == 'memory']
        if memory_nodes != [dict(device_type='memory', start='0x3ca00000', size='0x3600000', end='0x40000000')]:
            raise AssertionError(('unexpected Linux memory', summary))
        for lo, hi in SPANS:
            if any(lo-0xA0000000 < int(entry['end'], 16) and int(entry['start'], 16) < hi-0xA0000000
                   for entry in memory_nodes):
                raise AssertionError('Linux allocator overlaps patch')
        fdt_result = dict(before=memory_summary(fdt), after=summary,
                          after_sha256=hashlib.sha256(after).hexdigest(),
                          input_header_was_not_expanded=True,
                          note='ppm2 is a separate non-system-RAM node, not an allocator exclusion proof for its driver')
        preserve('actual-fdt-bootargs-and-memory-fixups', expected)

    # A03CFDD4..FDF0 computes page count from [A03D3000,A03D4848].
    u.reg_write(UC_ARM_REG_R4, 2)
    run(0xA03CFE24, 0xA03CFE98)
    preserve('late-high-vector-aliases', expected)
    for va, physical in ((0xFFFF0000, 0x3D3000), (0xFFFF1000, 0x3D4000),
                         (0xFFE00000, 0x3D3000)):
        l1 = word(0xA0B9C000+(va >> 20)*4)
        pte = word(0xA0000000+(l1 & ~1023)+((va >> 12) & 255)*4)
        if pte != physical | 0x43E:
            raise AssertionError(('unexpected vector alias', hex(va), hex(pte)))

    u.reg_write(UC_ARM_REG_R6, 0xA2101000)  # context owner output structure
    run(0xA03CFE98, 0xA03CFF40)  # dispatch arrays + real memset of two contexts
    preserve('dispatch-and-context-initialization', expected)

    # Feed the exact current tables to the actual restore code. The backup buffer
    # is a fixture; this does not establish that every caller created it correctly.
    backup = 0xA2000000
    u.mem_write(backup, bytes(u.mem_read(0xA03D3000, 0x1000)))
    u.mem_write(backup+0x1000, bytes(u.mem_read(0xA0B9C000, 0x4000)))
    high_l2 = 0xA0000000+(word(0xA0B9C000+0xFFF*4) & ~0xFFF)
    u.mem_write(backup+0x5000, bytes(u.mem_read(high_l2, 0x1000)))
    u.mem_write(backup+0x6000, bytes(u.mem_read(0xA03D4020, 32)))
    u.reg_write(UC_ARM_REG_R7, backup)
    run(0xA03D07FC, 0xA03D0898)
    preserve('vector-L1-L2-and-dispatch-restore', expected)
    overlapping = [(hex(at), size) for at, size in writes
                   if any(at < hi and lo < at+size for lo, hi in SPANS)]
    if overlapping:
        raise AssertionError(('writes overlap patch', overlapping))

    # Negative controls ensure mapping assertions catch execute/physical changes.
    pte_at = int(phases[-1]['mappings'][2]['pte_at'], 16)
    good = word(pte_at)
    rejected = []
    for label, bad in [('XN', good | 1), ('physical-page', good ^ 0x1000)]:
        u.mem_write(pte_at, struct.pack('<I', bad))
        try:
            mapping(PAGES[2])
        except AssertionError:
            rejected.append(label)
        else:
            raise AssertionError('mapping negative control accepted')
    u.mem_write(pte_at, struct.pack('<I', good))
    return dict(rtos_sha256=SHA, text_descriptor=[hex(x) for x in descriptors[1]],
                descriptors=[[hex(x) for x in entry] for entry in descriptors],
                application_pool_arguments=pools,
                configuration=config, linux_window=linux_window, fdt=fdt_result,
                phases=phases, observed_patch_overlapping_writes=overlapping,
                mapping_negative_controls_rejected=rejected,
                limits=__doc__)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rtos', type=Path)
    parser.add_argument('--fdt', type=Path, help='execute fixups on pinned original DTB')
    args = parser.parse_args()
    print(json.dumps(check(args.rtos.read_bytes(), args.fdt.read_bytes() if args.fdt else None), indent=2))
