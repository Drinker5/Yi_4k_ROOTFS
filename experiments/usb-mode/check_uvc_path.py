"""Offline YI RTOS test. Queue, descriptor lookup, RTOS and USB boundary are stubs."""
import hashlib
import struct
import sys
from pathlib import Path
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_LR, UC_ARM_REG_SP, UC_ARM_REG_PC

raw = Path(sys.argv[1]).read_bytes()
if hashlib.sha256(raw).hexdigest() != 'c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141':
    raise ValueError('Unexpected RTOS image')
cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
cpu.mem_map(0xa0100000, 0x2000000)
cpu.mem_write(0xa0100000, raw)
desc, src, dst, end = 0xa1000000, 0xa1100000, 0xa1300000, 0xa2000000
messages, events, sends, transfers = [], [], [], []
ctx, iface, ep, device = 0xa1500000, 0xa1501000, 0xa1502000, 0xa1503000


def word(addr, value):
    cpu.mem_write(addr, struct.pack('<I', value))


def hook(u, addr, size, data):
    a, b, c, d = (u.reg_read(UC_ARM_REG_R0+i) for i in range(4))
    if addr == 0xa150f000:
        dsp.append((int.from_bytes(u.mem_read(b, 4), 'little'), c))
        u.emu_stop()
        return
    if addr == 0xa04f8dec:
        u.mem_write(a, bytes([b])*c)
        u.reg_write(UC_ARM_REG_R0, a)
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
        return
    if addr in (0xa046c454, 0xa02d28d0, 0xa02cb728, 0xa04a3b24):
        u.reg_write(UC_ARM_REG_R0, 0)
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
        return
    if addr == 0xa03bc6a0:
        u.reg_write(UC_ARM_REG_R0, 1000)
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
        return
    if addr in (0xa02207e8, 0xa0233508):
        stages.append(addr)
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
        return
    if addr == 0xa03bc598 and a == 0xa19c9e80:
        commands.append(struct.unpack('<III', u.mem_read(b, 12)))
        u.emu_stop()  # inspect the post, don't simulate the worker or its acknowledgment
        return
    if addr in (0xa02a70ec, 0xa04b6174, 0xa03bc46c, 0xa0461140):
        pass
    elif addr == 0xa01e6598:
        events.append((a, b, c))
    elif addr == 0xa0451960:
        word(b, desc)
    elif addr == 0xa03bc598:
        assert a == 0xa142fa30
        messages.append(bytes(u.mem_read(b, 20)))
    elif addr == 0xa03bc56c:
        assert a == 0xa142fa30
        if not messages:
            u.emu_stop()
            return
        u.mem_write(b, messages.pop(0))
    elif addr == 0xa029c680:
        u.mem_write(a, bytes(u.mem_read(b, c)))
    elif addr == 0xa04b6048:
        sends.append((bytes(u.mem_read(a, b)), c, d))
        return  # execute the real USB wrapper
    elif addr == 0xa04c9260:
        u.reg_write(UC_ARM_REG_R0, ctx)
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
        return
    elif addr == 0xa04b13ac:
        assert a == ep+0x44 and b == c
        ptr = int.from_bytes(u.mem_read(ep+0x50, 4), 'little')
        transfers.append(bytes(u.mem_read(ptr, b)))
        word(ep+0x5c, b)
    elif addr == 0xa0451c94:
        u.emu_stop()
        return
    else:
        return
    u.reg_write(UC_ARM_REG_R0, 0)
    u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))


cpu.hook_add(UC_HOOK_CODE, hook)


def call(addr, a=0, b=0):
    cpu.reg_write(UC_ARM_REG_SP, end-0x100)
    cpu.reg_write(UC_ARM_REG_LR, end)
    cpu.reg_write(UC_ARM_REG_R0, a)
    cpu.reg_write(UC_ARM_REG_R0+1, b)
    cpu.emu_start(addr, end, count=500)
    assert cpu.reg_read(UC_ARM_REG_PC) in (end, 0xa0451c94, 0xa03bc56c, 0xa03bc598)


word(ctx, iface)
word(iface, 1)
word(iface+0x34, ep)
word(ep, 1)
word(ep+0x18, 2)
word(ep+0xb8, 512)
word(0xa1a454cc, device)
word(device+0x430, 3)
word(0xa142fa18, 1280)
word(0xa142fa1c, 720)
word(0xa142fa28, 6)
call(0xa0233340)
assert not events
word(0xa142fa28, 16)
call(0xa0233340)
assert events == [(0xe2001005, 1280, 720)]
word(0xa142fb50, 1)
word(0xa142fb60, 42)
word(0xa142fb74, dst)
word(0xa142fb68, src)
word(0xa1a4965c, 1)
word(0xa142fa14, src)
word(0xa142fb48, src+0x100000)
word(desc+20, src)
word(0xa06e6418, 0)
cpu.mem_write(src, b'ABCD')
for kind, length in [(0, 4), (4, 4), (1, 0xffffff)]:
    word(desc+16, kind)
    word(desc+24, length)
    call(0xa0233434, 42, 0x04000002)
    assert not messages
word(desc+16, 1)
for length in (0x100001, 4, 4):
    word(desc+24, length)
    call(0xa0233434, 42, 0x04000002)
    assert len(messages) == 1
    call(0xa0232e90)
    assert not messages
    if length > 0x100000:
        assert not sends
assert [x[0][0] for x in sends] == [2, 2]
assert {x[0][1] for x in sends} == {2, 3}
assert all((buf[2:], c, d) == (b'ABCD', 100, 1) for buf, c, d in sends)
print('PASS commit, descriptor rejection, oversized drop, two USB calls', sends)
assert transfers == [x[0] for x in sends]
word(device+0x430, 2)
call(0xa0233434, 42, 0x04000002)
call(0xa0232e90)
assert len(sends) == 3 and len(transfers) == 2
assert cpu.reg_read(UC_ARM_REG_R0) == 42
cpu.reg_write(UC_ARM_REG_R0+2, 100)
cpu.reg_write(UC_ARM_REG_R0+3, 1)
call(0xa04c9488, dst, 6)
assert cpu.reg_read(UC_ARM_REG_R0) == 0 and len(transfers) == 2
print('PASS USB state 3 submitted twice, state 2 returned zero without submission')

# Synthetic pipeline with one video encoder, using the firmware's own method table.
commands = []
handle, pipeline, channel = 0xa1510000, 0xa1511000, 0xa1512000
word(handle, pipeline)
word(pipeline+0x40, 1)
word(pipeline+0x44, channel)
word(channel, channel)
word(channel+4, 0xa078a824)
for dispatch, flag, expected in [(0xa045c200, 0x80000000, (0, 1)),
                                  (0xa045c32c, 0xc0000000, (1, 0x19))]:
    for mode, opcode in enumerate(expected):
        word(pipeline+4, 0x10100)
        word(pipeline+0x3c, mode)
        commands.clear()
        call(dispatch, handle, flag)
        assert commands == [(opcode, channel, flag)], commands
        print(f'PASS {dispatch:08x} mode={mode} queue opcode={opcode:#x}')

# Continue the REC branch after the USB mode gates, with setup/subscription stubbed.
stages = []
commands.clear()
word(0xa13c8224, handle)
word(0xa13c82cc, 0)
word(0xa0fb368c, 0)
word(pipeline+4, 0x01010100)
word(pipeline+0x3c, 0)
call(0xa0124c50)
assert stages == [0xa02207e8, 0xa0233508]
assert commands == [(0x19, channel, 0x80000000)], commands
print('PASS REC after UVC gates -> video encoder queue 0x19')

# Feed the captured message to the worker jump table. Synthetic stream 0.
dsp = []
word(channel+0xc, 0x0deadeed)
word(0xa14bdadc, 1)
word(0xa14bdb54, 0xa1540000)
word(0xa06f3380, 0xa1550000)
word(0xa06f30fc, 0xa150f000)
cpu.reg_write(UC_ARM_REG_SP, end-0x1000)
cpu.mem_write(end-0x1000+0x18, struct.pack('<III', *commands[0]))
cpu.emu_start(0xa046ec5c, end, count=2000)
assert dsp == [(0x02000002, 0x60)], (dsp, hex(cpu.reg_read(UC_ARM_REG_PC)))
print('PASS synthetic stream 0 reaches H264ENC_START dispatcher')
