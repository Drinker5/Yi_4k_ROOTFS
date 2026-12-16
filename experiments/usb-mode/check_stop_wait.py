"""Exercise video channel stop polling, with a stub worker and no hardware."""
import hashlib
from pathlib import Path
import sys
import struct
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_SP

raw = Path(sys.argv[1]).read_bytes()
assert hashlib.sha256(raw).hexdigest() == 'c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141'
channel, end = 0xa1512000, 0xa2000000


def run(clear_at, rec=False, initial=3):
    u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    u.mem_map(0xa0100000, 0x2000000)
    u.mem_write(0xa0100000, raw)
    u.mem_write(channel, struct.pack('<I', channel))
    u.mem_write(channel+9, bytes([initial]))
    polls = 0
    reached = []
    if rec:
        def word(addr, value):
            u.mem_write(addr, struct.pack('<I', value))
        handle, pipe = 0xa1510000, 0xa1511000
        word(0xa1055cd4, 0xa1600000)
        word(0xa0fb3364, 0xa01282e0)
        word(0xa069b3c4, 4)
        word(0xa13c8224, handle)
        word(0xa13c82d8, channel)
        word(handle, pipe)
        word(pipe, pipe)
        word(pipe+4, 0x01010100)
        word(pipe+0x40, 1)
        word(pipe+0x44, channel)
        word(channel+4, 0xa078a824)
        # One synthetic channel, no audio or callback.

    def hook(cpu, addr, size, data):
        nonlocal polls
        if rec and addr in (0xa01290a8, 0xa021e218, 0xa045c32c, 0xa046e48c, 0xa021e658):
            reached.append(addr)
            if addr == 0xa021e658:
                cpu.emu_stop()
            return
        if addr == 0xa03bc320:
            assert cpu.reg_read(UC_ARM_REG_R0) == 1
            polls += 1
            if polls == clear_at:
                cpu.mem_write(channel+9, b'\0')
            if polls == 1000:
                cpu.emu_stop()
                return
        elif addr == 0xa03bc598:
            assert cpu.reg_read(UC_ARM_REG_R0) == 0xa19c9e80
            msg = cpu.reg_read(UC_ARM_REG_R0+1)
            assert struct.unpack('<III', cpu.mem_read(msg,12)) == (1,channel,0xc0000000)
        elif addr not in (0xa03bc46c,0xa03bc498,0xa045fef4,
                          0xa02a70ec, 0xa03b0ce0, 0xa0203d24, 0xa0203dc4, 0xa0203c88,
                          0xa01e2ad0, 0xa039777c, 0xa03977a0, 0xa01d9064, 0xa0466c78):
            return
        cpu.reg_write(UC_ARM_REG_R0, 0)
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    u.hook_add(UC_HOOK_CODE, hook)
    u.reg_write(UC_ARM_REG_R0, channel)
    u.reg_write(UC_ARM_REG_R0+1, 0xc0000000)
    u.reg_write(UC_ARM_REG_SP, end-0x100)
    u.reg_write(UC_ARM_REG_LR, end)
    if rec:
        u.reg_write(UC_ARM_REG_R0, 0xe2001005)
        u.reg_write(UC_ARM_REG_R0+1, 1280)
        u.reg_write(UC_ARM_REG_R0+2, 720)
        u.emu_start(0xa0113808, end, count=50000)
        expected = [0xa01290a8, 0xa021e218, 0xa045c32c, 0xa046e48c]
        if clear_at is not None or initial == 0:
            expected.append(0xa021e658)
        assert reached == expected, (reached, hex(u.reg_read(UC_ARM_REG_PC)))
        return polls, reached[-1] == 0xa021e658
    u.emu_start(0xa046e48c, end, count=50000)
    return polls, u.reg_read(UC_ARM_REG_PC) == end


assert run(None) == (1000, False)
assert run(3) == (4, True)
print('PASS stop: state 3 still waiting after 1000 polls, zero after poll 3 returns on poll 4')

assert run(None, rec=True) == (1000, False)
assert run(3, rec=True) == (4, True)
print('PASS REC 0x49 reaches deinit only when the simulated worker clears channel state')

assert run(None, rec=True, initial=2) == (1000, False)
assert run(None, rec=True, initial=0) == (1, True)
print('PASS REC state 2 waits, state 0 reaches deinit immediately after first poll')
