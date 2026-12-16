"""Reproduce a queued asynchronous stop crossing secondary-slot reuse."""
from pathlib import Path
import struct
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn import arm_const as arm
from rtos_link import BASE, STATE, integrated


def check(data):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(BASE, 0x2100000)
    cpu.mem_write(BASE, data)
    end, slot, queue, buf = 0xa2000000, 0xa19ca010, 0xa19c9e80, 0xa2002000

    def put(at, value):
        cpu.mem_write(at, struct.pack('<I', value))

    def word(at):
        return int.from_bytes(cpu.mem_read(at, 4), 'little')

    def stub(u, pc, size, user):
        u.reg_write(arm.UC_ARM_REG_R0, 0)
        u.reg_write(arm.UC_ARM_REG_PC, u.reg_read(arm.UC_ARM_REG_LR))

    for pc in (0xa03c13b0, 0xa03c1428, 0xa02a70ec, 0xa03bc498,
               0xa03c0d08, 0xa03c0d4c, 0xa03bc46c):
        cpu.hook_add(UC_HOOK_CODE, stub, begin=pc, end=pc)
    cpu.mem_write(queue, struct.pack('<10I', 0x51554555, 0, 4, 2, 0, 2,
                                     buf, buf+32, buf, buf) + bytes(24))
    put(slot, slot)
    put(slot+8, 1)
    put(slot+0x44, 1)

    def run(start, until):
        hook = cpu.hook_add(UC_HOOK_CODE, lambda u, *args: u.emu_stop(),
                            begin=until, end=until)
        try:
            cpu.emu_start(start, until, count=100000)
        finally:
            cpu.hook_del(hook)
        assert cpu.reg_read(arm.UC_ARM_REG_PC) == until

    def call(entry):
        cpu.reg_write(arm.UC_ARM_REG_SP, 0xa2100000)
        cpu.reg_write(arm.UC_ARM_REG_LR, end)
        cpu.reg_write(arm.UC_ARM_REG_R0, slot)
        cpu.reg_write(arm.UC_ARM_REG_R1, 1)
        run(entry, end)
        return cpu.reg_read(arm.UC_ARM_REG_R0)

    assert call(0xa046e48c) == 0
    assert word(queue+16) == 1
    outstanding = word(STATE+52)
    freed = call(0xa04704fc)
    if outstanding:
        assert freed == 0xffffffff and word(slot+8) == 1
        print('PASS pending stop blocks slot release', outstanding)
    else:
        assert freed == 0 and word(slot+8) == 0
        put(slot+8, 0x201)  # model reuse and new readiness before old stop
    cpu.reg_write(arm.UC_ARM_REG_SP, 0xa2120000)
    run(0xa046ec00, 0xa046ec44)
    run(0xa046ec44, 0xa046ec54)
    assert word(cpu.reg_read(arm.UC_ARM_REG_SP)+0x18) == 1
    run(0xa046ec54, 0xa046ec44)
    if outstanding:
        print('PASS old stop delivered while slot remained allocated')
    else:
        assert word(slot+8) == 1
        print('RACE queued stop was uncounted, release allowed, old stop cleared reused readiness')
    return outstanding != 0


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('assertions required')
    assert check(integrated(Path(sys.argv[1]).read_bytes())), 'late-stop race remains'
