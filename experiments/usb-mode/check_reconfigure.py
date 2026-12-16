"""Actual ARM restart continuation: refusals, bounded waits and ABI restore."""
from pathlib import Path
import struct
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn import arm_const as arm
from unicorn.arm_const import (UC_ARM_REG_FPEXC, UC_ARM_REG_R0 as R0,
                               UC_ARM_REG_R9 as R9, UC_ARM_REG_LR as LR,
                               UC_ARM_REG_SP as SP, UC_ARM_REG_PC as PC)
from rtos_link import BASE, integrated


def check(raw):
    patched = integrated(raw)
    cases = (
        ('refused', 0xffffffff, None, 0, 0),
        ('send_error', 11, None, 0, 0),
        ('never_ready', 0, None, 0, 0),
        ('ready', 0, 1, 0, 0),
        ('late_ready', 0, 3, 0, 0),
        ('last_ready', 0, 500, 0, 0),
        ('after_last_sample', 0, None, 0, 0),
        ('mutex_error', 0, None, 13, 0),
        ('unlock_error', 0, None, 0, 13),
    )
    for fixed, data in ((False, raw), (True, patched)):
        for case, result, ready_at, mutex_error, unlock_error in cases:
            u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
            u.reg_write(UC_ARM_REG_FPEXC, 1 << 30)
            u.mem_map(BASE, 0x2100000)
            u.mem_write(BASE, data)
            stack, end, channel = 0xa2100000, 0xa2000000, 0xa19c9ec0
            # At A0470A40 the function's 0x10c local frame and saved VFP/
            # integer registers already exist. Give the real epilogue a PC.
            saved = [0x44440000 + i for i in range(8)]
            vectors = [0x123456789abcdef0, 0x0fedcba987654321]
            u.mem_write(stack + 0x10c, struct.pack('<2Q', *vectors))
            u.mem_write(stack + 0x10c + 16, struct.pack('<9I', *saved, end))
            u.mem_write(channel + 9, bytes(1))
            u.reg_write(SP, stack)
            u.reg_write(R9, channel - 0x140)
            u.reg_write(R0, result)
            polls, releases, sleeps = [], [], []

            def hook(cpu, pc, size, user):
                if pc == 0xa0470a54:
                    polls.append(pc)
                    if not fixed and len(polls) == 4:
                        cpu.emu_stop()
                        return
                    assert cpu.reg_read(arm.UC_ARM_REG_R1) == (10 if fixed else 0xffffffff)
                    if ready_at == len(polls):
                        cpu.mem_write(channel + 9, bytes([2]))
                if pc == 0xa03bc498:
                    releases.append(pc)
                if pc == 0xa03bc320:
                    sleeps.append(pc)
                    if case == 'after_last_sample' and len(polls) == 500:
                        cpu.mem_write(channel + 9, bytes([2]))
                if pc in (0xa02a70ec, 0xa03bc46c, 0xa03bc498, 0xa03bc320):
                    status = mutex_error if pc == 0xa03bc46c else unlock_error if pc == 0xa03bc498 else 0
                    cpu.reg_write(R0, status)
                    cpu.reg_write(PC, cpu.reg_read(LR))

            u.hook_add(UC_HOOK_CODE, hook)
            u.emu_start(0xa0470a40, end, count=100000)
            stopped = u.reg_read(PC)
            if stopped == end:
                assert u.reg_read(SP) == stack + 0x140
                assert [u.reg_read(getattr(arm, 'UC_ARM_REG_R' + str(i)))
                        for i in range(4, 12)] == saved
                assert [u.reg_read(arm.UC_ARM_REG_D8), u.reg_read(arm.UC_ARM_REG_D9)] == vectors
            if fixed:
                expected = result or mutex_error or unlock_error or (0 if ready_at else 0xffffffff)
                assert stopped == end and u.reg_read(R0) == expected
                expected_polls = 0 if result else 1 if mutex_error or unlock_error else ready_at or 500
                assert len(polls) == expected_polls
                acquired = 0 if mutex_error else expected_polls
                assert len(releases) == acquired
                assert len(sleeps) == (0 if unlock_error else acquired)
                if case == 'after_last_sample':
                    assert bytes(u.mem_read(channel + 9, 1)) == bytes([2])
                print('PASS', case, 'polls', len(polls), 'result', hex(expected), 'ABI restored')
            elif ready_at is not None and ready_at < 4:
                assert stopped == end and u.reg_read(R0) == 0 and len(polls) == ready_at
                print('PASS stock success', case)
            else:
                assert stopped == 0xa0470a54 and len(polls) == 4
                print('OBSERVED stock wait persists', case, hex(result))


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('assertions required')
    check(Path(sys.argv[1]).read_bytes())
