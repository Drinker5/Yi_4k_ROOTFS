"""Replay both manager deliveries and trace REC -> UVC on RTOS 523634af."""
import hashlib
import sys
from pathlib import Path

from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0 as R0, UC_ARM_REG_R1 as R1, UC_ARM_REG_PC as PC, UC_ARM_REG_LR as LR
from check_manager import trial, flags
from unicorn.arm_const import UC_ARM_REG_R7, UC_ARM_REG_SP, UC_ARM_REG_R2, UC_ARM_REG_R4, UC_ARM_REG_R6


def init_pool(u, read, put):
    """Run application config, FIFO init and ThreadX byte pool on a relocated arena."""
    ctx = u.context_save()
    u.mem_map(0xa3000000, 0x500000)
    sp = 0xa1ffe000
    u.reg_write(UC_ARM_REG_SP, sp)
    u.reg_write(UC_ARM_REG_R7, sp+0x28)
    requests = []
    def platform(cpu, pc, size, data):
        if pc == 0xa03bc6dc:
            assert cpu.reg_read(R0) == 0xa19661a8
            requests.append(cpu.reg_read(UC_ARM_REG_R2))
            return
        if pc == 0xa029a7d8 and cpu.reg_read(LR) == 0xa0187a30:
            put(cpu.reg_read(R1), 0xa3000000)  # outer 5 MiB reservation
        elif pc not in (0xa03bc458, 0xa03bc49c, 0xa03bc534, 0xa03bc2bc,
                        0xa03bc7d8, 0xa03bc31c, 0xa03c0d08, 0xa03c16e4):
            return
        cpu.reg_write(R0, 0)
        cpu.reg_write(PC, cpu.reg_read(LR))
    handle = u.hook_add(UC_HOOK_CODE, platform)
    u.ctl_flush_tb()
    u.emu_start(0xa01879fc, 0xa0187a78, count=100000)
    assert u.reg_read(PC) == 0xa0187a78 and u.reg_read(R0) == 0, (hex(u.reg_read(PC)),hex(u.reg_read(R0)))
    assert read(0xa19661a8) == 0x42595445
    assert (read(0xa19661e0), read(0xa19661dc)) == (14,22)
    base, virtual = read(0xa1966190), read(0xa1966194)
    assert base == 0xa3000000 and virtual == base + 14*248
    free = sum(read(virtual+i*248+12)==0 for i in range(22))
    print('init base=14 virtual=22 free=', free, 'pool bytes=',read(0xa19661a8+28))
    assert free == 22
    # Execute the encoder's FIFO configuration and real allocation for slot zero.
    channel = read(0xa13c82d8)
    assert channel == 0xa19c9ec0
    u.reg_write(UC_ARM_REG_R4, channel)
    u.reg_write(UC_ARM_REG_R6, 0xa19c9d80)
    u.emu_start(0xa0470188, 0xa0470208, count=100000)
    assert u.reg_read(PC) == 0xa0470208 and u.reg_read(R0) == 0
    assert read(0xa19ca388) == base and read(base+8) == channel
    assert read(base+0x84) == 327680 and requests == [327744]
    print('producer handle=', hex(base), 'remaining=',read(0xa19661ac))
    u.hook_del(handle)
    u.context_restore(ctx)
    return base, virtual, requests


def replay(raw, usb, pool='free', rollback=False, fail_alloc=False):
    u = trial('ready', True, guarded=True, propagate=True, bounded=True, image=raw)
    def read(addr):
        return int.from_bytes(u.mem_read(addr, 4), 'little')
    def put(addr, val):
        u.mem_write(addr, val.to_bytes(4, 'little'))
    assert u.reg_read(R0) == 0x10010001 and read(flags) == 0x100000
    u.mem_write(0xa1600077, b'\x03')
    u.mem_write(0xa1055cdf, bytes([usb]))
    if pool == 'boot':
        base, virtual, requests = init_pool(u, read, put)
    else:
        base, virtual = 0xa1810000, 0xa1800000
        put(0xa19661dc, int(pool != 'empty'))
        put(0xa1966194, virtual)
        put(virtual+12, int(pool == 'busy'))
        put(0xa19661e0, 1)
        put(0xa1966190, base)
        put(base+8, read(0xa13c82d8))
        put(base+12, 1)
    selectors, paths, registrations, history, results = [], [], [], [], []
    def hook(cpu, pc, size, data):
        history.append(pc)
        a, b = cpu.reg_read(R0), cpu.reg_read(R1)
        result = 0
        if pool == 'boot' and pc == 0xa03bc6dc:
            assert a == 0xa19661a8
            requests.append(cpu.reg_read(UC_ARM_REG_R2))
            return
        if rollback and pc == 0xa0451284:
            # Proposed cleanup on descriptor allocation failure, before unlock.
            assert read(0xa180000c) == 1 and read(0xa1800010) == 0xa1810000
            put(0xa1800010, 0)
            put(0xa180000c, 0)
            return
        if rollback and pc == 0xa02335f8 and not read(0xa142fb60):
            cpu.reg_write(R0, 0)  # model withholding enable on failed subscription
            return
        if pc == 0xa01282e0:
            selectors.append(a)
            return
        if pc == 0xa02335c8:
            results.append(hex(a))
            return
        if pc == 0xa029a7d8 and cpu.reg_read(LR) == 0xa0450c4c:
            assert read(virtual+0x84) == 262144
            if pool == 'boot' and fail_alloc and not results:
                result = 0xffffffff
            elif pool in ('boot','uninitialized'):
                return  # execute the allocator with the selected pool state
            if pool == 'alloc_error' and not results:
                result = 0xffffffff
            else:
                put(b, 0xa1820000)
        elif pc in (0xa02207e8, 0xa0220fe4):
            paths.append(pc)
        elif pc == 0xa04509dc:
            assert b == 0xa142fb60
            registrations.append((hex(read(a)), hex(read(a+12))))
            return
        elif pc not in (0xa03c0d08, 0xa0296834, 0xa0124348, 0xa01e6acc, 0xa0126fa8,
                        0xa021e7e8, 0xa01228a4, 0xa011d5e0, 0xa0211a38,
                        0xa021e7f8, 0xa0204d58, 0xa011802c,
                        0xa0192944, 0xa011fe04, 0xa01ee2a8, 0xa01f47cc,
                        0xa01f6340, 0xa01f4b8c, 0xa0211408, 0xa01f4bc8,
                        0xa01196c4, 0xa0204800, 0xa019aa20, 0xa01f4908, 0xa019a988):
            return
        cpu.reg_write(R0, result)
        cpu.reg_write(PC, cpu.reg_read(LR))
    u.hook_add(UC_HOOK_CODE, hook)
    u.ctl_flush_tb()
    try:
        u.emu_start(0xa0113808, 0xa011c0a0, count=20000)
        assert u.reg_read(PC) == 0xa011c0a0
    except Exception:
        print('last PCs', *map(hex, history[-12:]), 'lr', hex(u.reg_read(LR)))
        raise
    print(f'usb={usb:#x} pool={pool} selectors={selectors} paths={list(map(hex,paths))}'
          f' register={registrations} FB50={read(0xa142fb50)} FB60={read(0xa142fb60):#x}'
          f' active={read(virtual+12)} bytes={read(virtual+0x84)} rc={results}')
    assert selectors == [5, 6, 0x12]
    assert read(flags) & 0x100000 == 0 and read(0xa142fb50) == int(not rollback)
    assert bool(read(0xa142fb60)) == bool(usb and pool in ('free','boot') and not fail_alloc)
    assert registrations == ([(hex(read(0xa13c82d8)), '0xa0233434')] if usb else [])
    if pool in ('empty', 'busy'):
        assert 0xa0450d84 in history
    if fail_alloc or pool in ('alloc_error', 'uninitialized'):
        assert 0xa0451284 in history and results == ['0xffffffff']
        assert read(virtual+12) == int(not rollback)
        history.clear()
        u.reg_write(LR, 0xa2000100)
        u.ctl_flush_tb()
        u.emu_start(0xa0233508, 0xa2000100, count=5000)
        assert u.reg_read(PC) == 0xa2000100
        if rollback:
            assert results == ['0xffffffff', '0x0'] and read(0xa142fb60) == 0xa1800000
            assert read(0xa1800010) == 0xa1810000 and read(0xa180000c) == 1
            print('PASS modeled rollback: retry subscribed, FB60=0xa1800000')
            return
        retry_fb60 = read(0xa142fb60)
        print("RETRY_TRACE pcs=", [hex(pc) for pc in history if pc in
              (0xa04509dc,0xa0451050,0xa0450d84,0xa0450c48,0xa02335f8)],
              "FB60", hex(retry_fb60), "slot0", hex(read(virtual+12)),
              "slot1", hex(read(virtual+248+12)))
        if pool == 'boot' and fail_alloc:
            assert 0xa0450c48 in history
            assert retry_fb60 == virtual + 248
            assert read(virtual+12) == 1 and read(virtual+248+12) == 1
            print('PASS retry: occupied failed slot skipped; next free slot subscribed')
        else:
            assert 0xa0450d84 in history and 0xa0450c48 not in history
            print('PASS retry: occupied slot, no second allocation, FB60=0')
            assert read(0xa142fb60) == 0
    if usb and pool in ('free','boot') and not fail_alloc:
        assert results == ['0x0'] and read(virtual+16) == base
        assert read(virtual+8) == read(0xa13c82d8)
    if pool == 'boot':
        assert requests == ([327744,262208] if usb else [327744])
        free = sum(read(virtual+i*248+12)==0 for i in range(22))
        expected_allocations = (2 if usb and fail_alloc else int(bool(usb)))
        assert free == 22-expected_allocations
        print('PASS requests=',requests,'virtual free=',free,'remaining=',read(0xa19661ac))


if __name__ == '__main__':
    raw = Path(sys.argv[1]).read_bytes()
    if not __debug__ or hashlib.sha256(raw).hexdigest() != '523634af1198d5929cd7e5542fde6e5e95c16016d26789c72fd21ff56acae4c7':
        raise ValueError('Expected 523634af RTOS and assertions')
    replay(raw, 0x20, 'boot')
    replay(raw, 0, 'boot')
    replay(raw, 0x20)
    replay(raw, 0)
    replay(raw, 0x20, 'empty')
    replay(raw, 0x20, 'busy')
    replay(raw, 0x20, 'alloc_error')
    replay(raw, 0x20, 'uninitialized')
    replay(raw, 0x20, 'alloc_error', rollback=True)
