"""Run exact RTOS boot MMU activation and FIFO paths with ARM translation enabled.

DRAM low/high physical views share backing storage. A zeroed MMIO fixture and
one hardware-wakeup stub replace board peripherals. CPU1's table setup executes
sequentially between CPU0's handshake points. Cortex-A9 SCTLR RAO bits require
an explicit Unicorn correction; --raw-sctlr preserves the diagnostic failure.
No device access; no cache-coherence, DSP or complete scheduler proof.
"""
import argparse
import ctypes
import hashlib
import json
from pathlib import Path
import struct

from unicorn import Uc, UcError, UC_ERR_EXCEPTION, UC_ARCH_ARM, UC_MODE_ARM, UC_PROT_ALL, UC_HOOK_CODE, UC_HOOK_MEM_INVALID
from unicorn.arm_const import (UC_CPU_ARM_CORTEX_A9, UC_ARM_REG_PC,
                               UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_R3, UC_ARM_REG_R0,
                               UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R5)

SHA = '523634af1198d5929cd7e5542fde6e5e95c16016d26789c72fd21ff56acae4c7'
SCTLR_RAO = 0x00C50078  # Cortex-A9 TRM table 4-35, bits 23:22,18,16,6:3
ARM_TRM = 'https://documentation-service.arm.com/static/5e7e23ffb471823cb9de5920'
CODE_SPANS = ((0xA03D2800, 0xA03D3000), (0xA03D4900, 0xA03D4970),
              (0xA03D4990, 0xA03D4B10), (0xA03D4B30, 0xA03D4D70),
              (0xA03D4DA0, 0xA03D4F80), (0xA064E400, 0xA064E700))


def check(raw, correct_rao=True, kernel=None):
    if hashlib.sha256(raw).hexdigest() != SHA:
        raise ValueError('unexpected patched RTOS')
    u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    u.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A9)
    backing = ctypes.create_string_buffer(0x3000000)
    pointer = ctypes.addressof(backing)
    u.mem_map_ptr(0, 0x3000000, UC_PROT_ALL, pointer)
    u.mem_map_ptr(0xA0000000, 0x3000000, UC_PROT_ALL, pointer)
    u.mem_write(0xA0100000, raw)
    u.mem_map(0xF0000000, 0x3000)
    def invalid_memory(cpu, access, address, size, value, data):
        print(json.dumps(dict(diagnostic='unmapped physical access', access=access,
                              address=hex(address), pc=hex(cpu.reg_read(UC_ARM_REG_PC)), size=size)))
        return False
    u.hook_add(UC_HOOK_MEM_INVALID, invalid_memory)

    def word(at):
        return struct.unpack('<I', u.mem_read(at, 4))[0]

    def cp(crn):
        return u.cpr_read(15, 0, crn, 0, 0, 0, False)

    def state():
        return dict(sctlr=hex(cp(1)), ttbr0=hex(cp(2)), dacr=hex(cp(3)),
                    ttbr1=hex(u.cpr_read(15, 0, 2, 0, 1, 0, False)),
                    ttbcr=hex(u.cpr_read(15, 0, 2, 0, 2, 0, False)))

    def run(start, end):
        stop = u.hook_add(UC_HOOK_CODE, lambda *args: u.emu_stop(), begin=end, end=end)
        u.ctl_remove_cache(0xA0000000, 0xA3000000)
        try:
            u.emu_start(start, end, count=10000000)
        finally:
            u.hook_del(stop)
        if u.reg_read(UC_ARM_REG_PC) != end:
            raise AssertionError(('boundary not reached', hex(u.reg_read(UC_ARM_REG_PC))))

    run(0xA0100000, 0xA04A4340)
    primary_wait = state()
    if word(0xA078C140) != 1:
        raise AssertionError('primary handshake not published')
    primary_context = u.context_save()
    u.reg_write(UC_ARM_REG_SP, 0xA2200000)
    u.reg_write(UC_ARM_REG_LR, 0xA2300000)
    run(0xA04A43FC, 0xA2300000)
    secondary = state()
    if word(0xA078C140) != 2 or secondary != primary_wait:
        raise AssertionError('secondary setup mismatch')
    u.context_restore(primary_context)

    # CPU1 handshake above was real code; this helper's remaining hardware
    # wakeup/clock activity is outside the RAM/MMU question.
    wakeup = u.hook_add(UC_HOOK_CODE,
                        lambda cpu, *args: cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR)),
                        begin=0xA04A28F8, end=0xA04A28F8)
    corrections = []

    def rao(cpu, address, size, data):
        requested = cpu.reg_read(UC_ARM_REG_R3)
        actual = requested | SCTLR_RAO
        cpu.cpr_write(15, 0, 1, 0, 0, 0, False, actual)
        cpu.reg_write(UC_ARM_REG_PC, address+4)
        corrections.append(dict(pc=hex(address), requested=hex(requested), effective=hex(actual)))

    if correct_rao:
        u.hook_add(UC_HOOK_CODE, rao, begin=0xA04A43A4, end=0xA04A43A4)
    try:
        run(0xA04A4340, 0xA04A43C4)
    except Exception:
        print(json.dumps(dict(stage='primary-MMU-activation-failure', cp15=state(),
                              pc=hex(u.reg_read(UC_ARM_REG_PC)), corrections=corrections)))
        raise
    u.hook_del(wakeup)
    enabled = state()
    if cp(1) & 1 != 1 or cp(1) & SCTLR_RAO != SCTLR_RAO:
        raise AssertionError('MMU or Cortex-A9 RAO bits missing')
    if int(enabled['ttbcr'], 16) & 7:
        raise AssertionError('unexpected TTBR1 selection in boot fixture')
    # Existing FIFO/teardown paths execute from exact patched code under MMU.
    from check_queue import exercise
    exercise(u, word, run)
    if cp(1) & 1 != 1 or state() != enabled:
        raise AssertionError('FIFO fixture changed CP15')
    state_after_fifo = bytes(u.mem_read(0xA03D4FC0, 56))
    # Real byte-pool creation touches headers at the beginning/end, not every
    # byte of backing RAM. Map only those otherwise distant physical pages.
    pool_backings = []
    for physical, view in ((0x21100000, 0xC1100000), (0x3BFFF000, 0xDBFFF000),
                           (0x030FF000, 0xA30FF000)):
        page = ctypes.create_string_buffer(0x1000)
        pool_backings.append(page)
        u.mem_map_ptr(physical, 0x1000, UC_PROT_ALL, ctypes.addressof(page))
        u.mem_map_ptr(view, 0x1000, UC_PROT_ALL, ctypes.addressof(page))
    u.reg_write(UC_ARM_REG_SP, 0xA2100000)
    run(0xA018756C, 0xA0187670)  # includes both real A03BC6B0 -> A03C3524 calls
    actual_pools = []
    for control, start, size in ((0xA0FD7114, 0xC1100000, 0x1AF00000),
                                 (0xA0FE7220, 0xA2100000, 0x01000000)):
        if word(control) != 0x42595445 or word(control+24) != start or word(control+28) != size:
            raise AssertionError(('pool creation did not register bounds', hex(control)))
        actual_pools.append(dict(control=hex(control), start=hex(start), size=hex(size),
                                 signature=hex(word(control)), free=hex(word(control+8))))
    # Execute the real backup creator's memory phase with initialized AmbaLink
    # addresses, then restore from what that code produced. Event-taking is a
    # stub and execution stops before the later hardware persistence operations.
    extra_backing = ctypes.create_string_buffer(0x20000)
    extra_pointer = ctypes.addressof(extra_backing)
    u.mem_map_ptr(0x3C440000, 0x20000, UC_PROT_ALL, extra_pointer)
    u.mem_map_ptr(0xDC440000, 0x20000, UC_PROT_ALL, extra_pointer)
    u.mem_map(0x6001C000, 0x1000)  # prepared MMU maps VA E001C000 here
    u.reg_write(UC_ARM_REG_SP, 0xA2100000)
    u.reg_write(UC_ARM_REG_LR, 0xA2000000)
    run(0xA0295B38, 0xA2000000)
    backup_at, metadata = word(0xA1445308), word(0xA1445318)
    if (backup_at, metadata) != (0xDC450000, 0xDC440000):
        raise AssertionError('unexpected initialized backup addresses')
    # Execute the real LinkCtrl control-word supplier and header initializer.
    # The returned pointer slot is a shared-RAM fixture; list base/capacity and
    # callback addresses are produced by firmware, not prefilled by this test.
    u.reg_write(UC_ARM_REG_R5, 0xA14452B0)
    run(0xA03C7A50, 0xA03C7A6C)
    if (word(0xA1796F64), word(0xA1796F68)) != (metadata, 0x10000):
        raise AssertionError('unexpected LinkCtrl header control')
    def signal_success(cpu, *args):
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))
    signal_hook = u.hook_add(UC_HOOK_CODE, signal_success,
                            begin=0xA03C5798, end=0xA03C5798)
    u.reg_write(UC_ARM_REG_R0, 0x3C440800)
    u.reg_write(UC_ARM_REG_LR, 0xA2000000)
    run(0xA03C6578, 0xA2000000)
    u.hook_del(signal_hook)
    record_base = word(metadata+0x3FC)
    record_capacity = word(metadata+0x3F4)
    if (record_base, record_capacity, word(metadata+0x3F8)) != (0x3C440400, 0x1500, 0):
        raise AssertionError('unexpected firmware record list')
    owner, task = 0xA2108000, 0xA2109000
    for at, value in ((owner, task), (owner+8, 0), (task+0xAC, 4), (task+0x10, 0xA210A000)):
        u.mem_write(at, struct.pack('<I', value))
    def event_success(cpu, *args):
        cpu.reg_write(UC_ARM_REG_R0, 0)
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))
    event_hook = u.hook_add(UC_HOOK_CODE, event_success, begin=0xA03BC318, end=0xA03BC318)
    u.reg_write(UC_ARM_REG_R0, owner)
    run(0xA03D02D4, 0xA03D04AC)
    u.hook_del(event_hook)
    table_at = cp(2) & ~0x3FFF
    high_table = (word(table_at+0xFFF*4) & ~0xFFF)+0xA0000000
    originals = [(0xA03D3000, bytes(u.mem_read(0xA03D3000, 0x1000)), 0),
                 (table_at, bytes(u.mem_read(table_at, 0x4000)), 0x1000),
                 (high_table, bytes(u.mem_read(high_table, 0x1000)), 0x5000),
                 (0xA03D4020, bytes(u.mem_read(0xA03D4020, 32)), 0x6000)]
    for at, data, offset in originals:
        if bytes(u.mem_read(backup_at+offset, len(data))) != data:
            raise AssertionError(('actual backup differs', hex(at)))
    record_count = word(metadata+0x3F8)
    records_at = record_base+0xA0000000+12
    records = [struct.unpack('<III', u.mem_read(records_at+i*12, 12))
               for i in range(record_count)]
    expected_records = [(at, backup_at+offset, len(data))
                        for at, data, offset in originals]
    if records != expected_records or record_count != 4:
        raise AssertionError(('unexpected backup records', records))
    if records_at+record_count*12 > metadata+0x10000:
        raise AssertionError('backup records leave configured metadata region')
    # Distinguishable changes prove restoration rather than comparison of
    # untouched source and destination. Executing restore code stays mapped.
    u.mem_write(0xA03D3000, bytes(4))
    u.mem_write(table_at+0xA06*4, bytes(4))
    u.mem_write(high_table+0xFC0, bytes(4))
    u.mem_write(0xA03D4020, bytes(4))
    u.reg_write(UC_ARM_REG_SP, 0xA2100000)
    from unicorn.arm_const import UC_ARM_REG_R7
    u.reg_write(UC_ARM_REG_R7, backup_at)
    run(0xA03D07FC, 0xA03D0898)
    for at, data, offset in originals:
        if bytes(u.mem_read(at, len(data))) != data:
            raise AssertionError(('actual backup restore differs', hex(at)))
    backup_result = dict(backup_at=hex(backup_at), metadata=hex(metadata),
                         record_base=hex(record_base), record_capacity=record_capacity,
                         record_initializer='0xa03c6578',
                         record_count=record_count,
                         records=[[hex(v) for v in row] for row in records],
                         creator_window=['0xa03d02d4', '0xa03d04ac'],
                         restore_window=['0xa03d07fc', '0xa03d0898'],
                         restored_bytes=sum(len(data) for at, data, offset in originals),
                         mutated_targets_restored=4,
                         limits='event-success fixture; stopped before hardware persistence')
    # Fetch from each real patch page; then change only its descriptor. These
    # controls distinguish MMU translation/permissions from a flat execution map.
    controls = []
    saved = u.context_save()
    for entry in (0xA03D2800, 0xA03D4900, 0xA064E400):
        l1 = word((cp(2) & ~0x3FFF)+(entry >> 20)*4)
        pte_at = (l1 & ~1023)+((entry >> 12) & 255)*4
        good = word(pte_at)
        cases = []
        for label, pte in (('valid', good), ('XN', good | 1),
                           ('physical-canary', 0x02800000 | (good & 0xFFF))):
            u.context_restore(saved)
            u.mem_write(pte_at, struct.pack('<I', pte))
            u.mem_write(0x02800000+(entry & 0xFFF), struct.pack('<I', 0xE3A0005A))
            u.reg_write(UC_ARM_REG_SP, 0xA2100000)
            u.reg_write(UC_ARM_REG_LR, 0xA2000000)
            run(0xA03CFBD8, 0xA2000000)  # real DSB + unified/I/D TLB invalidation
            u.reg_write(UC_ARM_REG_R0, 7)
            hits = []
            hook = u.hook_add(UC_HOOK_CODE, lambda cpu, at, size, data: hits.append(at), begin=entry, end=entry)
            u.ctl_remove_cache(0xA0000000, 0xA3000000)
            error = None
            try:
                u.emu_start(entry, entry+4, count=1)
            except UcError as exc:
                error = exc.errno
            finally:
                u.hook_del(hook)
            value = u.reg_read(UC_ARM_REG_R0)
            if label == 'XN':
                if error != UC_ERR_EXCEPTION or hits:
                    raise AssertionError(('XN fetch was not rejected', hex(entry), error, hits))
            elif error is not None or hits != [entry] or value != (0x5A if label == 'physical-canary' else 7):
                raise AssertionError(('fetch control failed', hex(entry), label, error, hits, value))
            cases.append(dict(case=label, error=error, executed=len(hits), r0=value))
        u.mem_write(pte_at, struct.pack('<I', good))
        controls.append(dict(entry=hex(entry), pte=hex(good), cases=cases))
    u.context_restore(saved)
    u.reg_write(UC_ARM_REG_SP, 0xA2100000)
    u.reg_write(UC_ARM_REG_LR, 0xA2000000)
    run(0xA03CFBD8, 0xA2000000)
    # Actual CP15 save and restore windows. The alternate context is a fixture
    # with a genuinely different translation for the last patch page. RTOS's
    # saved values are produced by its own MRC/STR sequence, not injected.
    u.reg_write(UC_ARM_REG_R0, 0xA17E1700)
    run(0xA03D2644, 0xA03D265C)
    captured = [word(0xA17E1700+off) for off in (0x94, 0x98, 0x9C)]
    if captured != [int(enabled[k], 16) for k in ('sctlr', 'ttbr0', 'dacr')]:
        raise AssertionError('stock save window did not capture current CP15')
    alternate_l1, alternate_l2, canary = 0x02800000, 0x02804000, 0x02808000
    u.mem_write(alternate_l1, bytes(u.mem_read(cp(2) & ~0x3FFF, 0x4000)))
    old_l1 = word(alternate_l1+0xA06*4)
    u.mem_write(alternate_l2, bytes(u.mem_read(old_l1 & ~1023, 0x400)))
    u.mem_write(alternate_l1+0xA06*4, struct.pack('<I', alternate_l2 | (old_l1 & 1023)))
    last_pte = word(alternate_l2+0x4E*4)
    u.mem_write(alternate_l2+0x4E*4, struct.pack('<I', canary | (last_pte & 0xFFF)))
    u.mem_write(canary+0x400, struct.pack('<I', 0xE3A0005A))
    for off, value in zip((0x94, 0x98, 0x9C), (captured[0], alternate_l1, captured[2])):
        u.mem_write(0xA17E1520+off, struct.pack('<I', value))

    def last_page_value():
        u.reg_write(UC_ARM_REG_R0, 7)
        u.ctl_remove_cache(0xA0000000, 0xA3000000)
        u.emu_start(0xA064E400, 0xA064E404, count=1)
        return u.reg_read(UC_ARM_REG_R0)

    roundtrips = []
    for start, end in ((0xA03D2678, 0xA03D269C), (0xA03D4704, 0xA03D4728)):
        run(start, end)
        if cp(2) != alternate_l1 or last_page_value() != 0x5A:
            raise AssertionError('alternate context was not activated')
        alternate = state()
        run(0xA03D4454, 0xA03D4478)
        if state() != enabled or last_page_value() != 7:
            raise AssertionError('RTOS context/patch mapping was not restored')
        roundtrips.append(dict(outgoing_window=hex(start), alternate=alternate,
                               return_window='0xa03d4454', restored=state(),
                               alternate_fetch_r0=0x5A, restored_fetch_r0=7))
    kernel_context = None
    if kernel is not None:
        kernel_sha = hashlib.sha256(kernel).hexdigest()
        if kernel_sha != 'd2a56ebe33f42866466b37b4a8ac29cf79a5c60c035ea776c431567ddeec1f7f':
            raise ValueError('unexpected Linux image')
        linux_backing = ctypes.create_string_buffer(0x03600000)
        linux_pointer = ctypes.addressof(linux_backing)
        u.mem_map_ptr(0x3CA00000, 0x03600000, UC_PROT_ALL, linux_pointer)
        u.mem_map_ptr(0x40000000, 0x03600000, UC_PROT_ALL, linux_pointer)
        u.mem_write(0x40008000, kernel)
        u.reg_write(UC_ARM_REG_SP, 0xA2100000)
        u.reg_write(UC_ARM_REG_R2, word(0xA14452BC))
        u.reg_write(UC_ARM_REG_R3, 0xA14452B0)
        run(0xA03D0084, 0xA03CFE24)  # real RTOS Linux window mapping
        u.reg_write(UC_ARM_REG_LR, 0xA2000000)
        run(0xA03CFBD8, 0xA2000000)
        context_at = 0x42010000
        u.reg_write(UC_ARM_REG_SP, 0x42000000)
        u.reg_write(UC_ARM_REG_R0, context_at)
        run(0x400198D0, 0x400198FC)  # actual Linux suspend CP15 snapshot
        saved_selectors = dict(ttbr1=hex(word(context_at+0xC)), ttbcr=hex(word(context_at+0x1C)))
        if saved_selectors != dict(ttbr1=enabled['ttbr1'], ttbcr='0x0'):
            raise AssertionError('Linux save did not capture selectors')
        # A controlled nonzero N makes TTBR1 effective for RTOS's high VAs.
        # Restore code and its context remain in the lower half via TTBR0.
        u.cpr_write(15, 0, 2, 0, 1, 0, False, alternate_l1)
        u.cpr_write(15, 0, 2, 0, 2, 0, False, 1)
        if last_page_value() != 0x5A:
            raise AssertionError('TTBCR negative control did not select TTBR1')
        perturbed = state()
        u.reg_write(UC_ARM_REG_SP, 0x42000000)
        u.reg_write(UC_ARM_REG_R0, context_at)
        u.reg_write(UC_ARM_REG_R1, int(enabled['ttbr0'], 16))
        run(0x40019900, 0x40019960)  # actual Linux resume register writes
        linux_restored = state()
        if linux_restored['ttbcr'] != '0x0' or linux_restored['ttbr1'] != saved_selectors['ttbr1']:
            raise AssertionError('Linux resume did not restore saved selectors')
        if last_page_value() != 7:
            raise AssertionError('Linux resume did not restore TTBR0 selection')
        run(0xA03D4454, 0xA03D4478)
        if state() != enabled or last_page_value() != 7:
            raise AssertionError('RTOS return after Linux resume changed patch mapping')
        kernel_context = dict(kernel_sha256=kernel_sha, save_window=['0x400198d0', '0x400198fc'],
                              restore_window=['0x40019900', '0x40019960'], saved=saved_selectors,
                              perturbed=perturbed, restored=linux_restored, after_rtos_return=state(),
                              control_fetch_r0=0x5A, restored_fetch_r0=7,
                              limits='actual CPU save/resume windows; kernel scheduler and power operations not executed')
    if bytes(u.mem_read(0xA03D4FC0, 56)) != state_after_fifo:
        raise AssertionError('CP15 save/restore overwrote patch state')
    code = []
    for lo, hi in CODE_SPANS:
        expected = raw[lo-0xA0100000:hi-0xA0100000]
        if bytes(u.mem_read(lo, hi-lo)) != expected:
            raise AssertionError(('patch code overwritten', hex(lo)))
        code.append(dict(start=hex(lo), end=hex(hi), sha256=hashlib.sha256(expected).hexdigest()))
    return dict(rtos_sha256=SHA, primary_wait=primary_wait, secondary=secondary,
                enabled=enabled, after_fifo=state(), rao_corrections=corrections,
                real_patch_page_fetch_controls=controls,
                captured_rtos_cp15=[hex(value) for value in captured],
                cp15_roundtrips=roundtrips,
                actual_backup_restore=backup_result,
                actual_created_pools=actual_pools,
                kernel_context=kernel_context,
                preserved_code=code, context_roundtrip_preserved_patch_state=True,
                architectural_reference=ARM_TRM, fifo='four groups passed with MMU enabled',
                limits=__doc__)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rtos', type=Path)
    parser.add_argument('--raw-sctlr', action='store_true', help='diagnose Unicorn without Cortex-A9 RAO correction')
    parser.add_argument('--kernel', type=Path, help='also execute pinned Linux suspend/resume CP15 code')
    args = parser.parse_args()
    print(json.dumps(check(args.rtos.read_bytes(), not args.raw_sctlr,
                           args.kernel.read_bytes() if args.kernel else None), indent=2))
