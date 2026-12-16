"""Actual ARM stop/FIFO/worker lifetime interleavings; platform calls stubbed."""
from pathlib import Path
import struct
import sys
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn import arm_const as a
from rtos_link import BASE, STATE, integrated


class Fixture:
    slot, queue, end = 0xa19ca010, 0xa19c9e80, 0xa2000000

    def __init__(self, data):
        self.u = u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        u.mem_map(BASE, 0x2100000)
        u.mem_write(BASE, data)
        self.sleeps = 0
        self.failures = {}

        def stub(cpu, pc, size, unused):
            if pc == 0xa03bc320:
                self.sleeps += 1
            cpu.reg_write(a.UC_ARM_REG_R0, self.failures.get(pc, 0))
            cpu.reg_write(a.UC_ARM_REG_PC, cpu.reg_read(a.UC_ARM_REG_LR))

        for pc in (0xa03c13b0, 0xa03c1428, 0xa02a70ec, 0xa03bc498,
                   0xa03c0d08, 0xa03c0d4c, 0xa03bc46c, 0xa03bc320,
                   0xa045fef4, 0xa02c1298, 0xa03bc318, 0xa04610b8):
            u.hook_add(UC_HOOK_CODE, stub, begin=pc, end=pc)
        buf = 0xa2002000
        u.mem_write(self.queue, struct.pack('<10I', 0x51554555, 0, 4, 2, 0, 2,
                                           buf, buf+32, buf, buf) + bytes(24))
        self.put(self.slot, self.slot)
        self.put(self.slot+8, 1)
        self.put(self.slot+0x44, 1)

    def put(self, at, value):
        self.u.mem_write(at, struct.pack('<I', value))

    def word(self, at):
        return int.from_bytes(self.u.mem_read(at, 4), 'little')

    @property
    def refs(self):
        return self.word(STATE+52)

    def run(self, start, until):
        stop = self.u.hook_add(UC_HOOK_CODE, lambda cpu, *args: cpu.emu_stop(),
                               begin=until, end=until)
        try:
            self.u.emu_start(start, until, count=200000)
        finally:
            self.u.hook_del(stop)
        assert self.u.reg_read(a.UC_ARM_REG_PC) == until, hex(self.u.reg_read(a.UC_ARM_REG_PC))

    def begin(self, entry, mode=1):
        for reg, value in ((a.UC_ARM_REG_SP, 0xa2100000),
                           (a.UC_ARM_REG_LR, self.end),
                           (a.UC_ARM_REG_R0, self.slot), (a.UC_ARM_REG_R1, mode)):
            self.u.reg_write(reg, value)
        for n in range(4, 12):
            self.u.reg_write(getattr(a, 'UC_ARM_REG_R'+str(n)), 0x12340000+n)

    def result(self):
        assert self.u.reg_read(a.UC_ARM_REG_SP) == 0xa2100000
        for n in range(4, 12):
            assert self.u.reg_read(getattr(a, 'UC_ARM_REG_R'+str(n))) == 0x12340000+n
        return self.u.reg_read(a.UC_ARM_REG_R0)

    def call(self, entry, mode=1):
        saved = self.u.context_save()
        self.begin(entry, mode)
        self.run(entry, self.end)
        value = self.result()
        self.u.context_restore(saved)
        return value

    def worker(self):
        saved = self.u.context_save()
        self.u.reg_write(a.UC_ARM_REG_SP, 0xa2120000)
        self.run(0xa046ec00, 0xa046ec44)
        self.run(0xa046ec44, 0xa046ec54)
        assert self.u.reg_read(a.UC_ARM_REG_R0) == 0
        self.run(0xa046ec54, 0xa046ec44)
        self.u.context_restore(saved)


def check(data):
    f = Fixture(data)
    assert f.call(0xa046e48c) == 0 and f.refs == 1
    assert f.call(0xa04704fc) == 0xffffffff and f.word(f.slot+8) == 1
    f.worker()
    assert f.refs == 0 and f.word(f.queue+16) == 0
    assert f.call(0xa04704fc) == 0 and f.word(f.slot+8) == 0
    print('PASS sender first: queued stop blocks release until actual FIFO completion')
    for mode in (1, 0x80000000):
        f = Fixture(data)
        f.begin(0xa046e48c, mode)
        f.run(0xa046e48c, 0xa046e4c8)
        assert f.refs == 2 and f.word(f.queue+16) == 1
        f.worker()
        assert f.refs == 1 and f.call(0xa04704fc) == 0xffffffff
        f.run(0xa046e4c8, f.end)
        assert f.result() == 0 and f.refs == 0
        assert f.call(0xa04704fc) == 0
        print('PASS worker first: sender remains pinned through actual return', hex(mode))
    f = Fixture(data)
    assert f.call(0xa046e48c) == 0 and f.call(0xa046e48c) == 0
    assert f.refs == 2 and f.word(f.queue+16) == 2
    assert f.call(0xa046e48c) != 0
    assert f.refs == 2 and f.word(f.queue+16) == 2
    f.worker()
    assert f.refs == 1
    f.worker()
    assert f.refs == 0
    print('PASS FIFO full: rejected send unwinds both references')
    f = Fixture(data)
    assert f.call(0xa046e48c, 0x80000000) == 0xffffffff
    assert f.sleeps == 500 and f.refs == 1
    f.worker()
    assert f.refs == 0
    print('PASS timeout: 500 polls, pending stop survives sender timeout')
    f = Fixture(data)
    f.put(STATE+52, 0xffffffff)
    assert f.call(0xa046e48c) == 0xffffffff
    assert f.refs == 0xffffffff and f.word(f.queue+16) == 0
    print('PASS teardown first: stop cannot enqueue')
    f = Fixture(data)
    f.put(f.slot+8, 0)
    assert f.call(0xa046e48c) == 0xffffffff and f.refs == 0
    print('PASS inactive slot: no leaked references or queue entry')
    # Redirect the tag target to this secondary-slot fixture; the actual
    # ticket, send, worker and acknowledgement instructions remain ARM.
    f = Fixture(data)
    f.put(STATE+12, f.slot)
    assert f.call(0xa046e48c, 0xc0000000) == 0xffffffff
    ticket = f.word(STATE+8)
    assert ticket == 1 and f.refs == 1 and f.word(f.queue+16) == 1
    assert f.call(0xa046e48c, 0xc0000000) == 0xffffffff
    assert f.word(STATE) == ticket and f.word(f.queue+16) == 1 and f.refs == 1
    f.worker()
    assert f.word(STATE+4) == ticket and f.refs == 0
    assert f.call(0xa046e48c, 0xc0000000) == 0
    assert f.word(STATE+8) == 0 and f.word(STATE) == ticket
    assert f.word(f.queue+16) == 0 and f.refs == 0
    print('PASS ticket retry: existing pending/acknowledged ticket, no duplicate enqueue')
    f = Fixture(data)
    assert f.call(0xa046e48c) == 0 and f.refs == 1
    f.failures[0xa03bc498] = 13
    f.worker()
    assert f.refs == 0 and f.word(f.queue+16) == 0
    print('PASS worker unlock error: consumed command releases its reference')


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('assertions required')
    check(integrated(Path(sys.argv[1]).read_bytes()))
