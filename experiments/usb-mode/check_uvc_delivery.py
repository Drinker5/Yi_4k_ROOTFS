"""Offline ARM checks for the 429728b6 UVC callback and video sender."""
import hashlib
import subprocess
import struct
import sys
from pathlib import Path

from unicorn import Uc, UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_ARM
from unicorn.arm_const import (UC_ARM_REG_R0 as R0, UC_ARM_REG_R1 as R1,
                               UC_ARM_REG_R2 as R2, UC_ARM_REG_PC as PC,
                               UC_ARM_REG_LR as LR, UC_ARM_REG_SP as SP)

BASE = 0xA0100000
END = 0xA0800000
BUFFER = 0xA1000000
RING = 0xA1200000
DESC = RING + 0x110000
HANDLE = 0xA1300000
ENABLE = 0xA142FB50


def check(raw, subtype, enable, frame_type=1, jpeg_ready=False, payload=b'TEST',
          repeat=False):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(BASE, 0x2000000)
    cpu.mem_write(BASE, raw)
    events, queue, sent = [], [], []

    def word(addr, value):
        cpu.mem_write(addr, struct.pack('<I', value))

    def invoke(addr, arg=0, event=0):
        cpu.reg_write(SP, 0xA2000000)
        cpu.reg_write(LR, END)
        cpu.reg_write(R0, arg)
        cpu.reg_write(R1, event)
        cpu.emu_start(addr, END, count=2000)
        assert cpu.reg_read(PC) == END, hex(cpu.reg_read(PC))

    def hook(uc, addr, size, data):
        a, b, c = (uc.reg_read(reg) for reg in (R0, R1, R2))
        if addr == 0xA01E6598:
            events.append(a)  # REC delivery outside this test
        elif addr == 0xA0451960:
            word(b, DESC)
        elif addr == 0xA03BC598:
            assert a == 0xA142FA30
            queue.append(bytes(uc.mem_read(b, 20)))
        elif addr == 0xA03BC56C:
            assert a == 0xA142FA30
            if not queue:
                uc.reg_write(PC, END)
                return
            uc.mem_write(b, queue.pop())
        elif addr == 0xA029C680:
            uc.mem_write(a, bytes(uc.mem_read(b, c)))
        elif addr == 0xA04C9488:
            sent.append(bytes(uc.mem_read(a, b)))
            if not repeat or len(sent) == 2:
                uc.reg_write(PC, END)
                return
        elif addr == 0xA03BC320:  # first idle sleep
            uc.reg_write(PC, END)
            return
        elif addr not in (0xA02A70EC, 0xA04B6174, 0xA0451C94):
            return  # execute firmware; stub logging, format query and FIFO release
        uc.reg_write(R0, 0)
        uc.reg_write(PC, uc.reg_read(LR))

    cpu.hook_add(UC_HOOK_CODE, hook)
    for addr, value in ((0xA142FA28, subtype), (0xA142FB74, BUFFER),
                        (0xA142FB68, BUFFER + 0x100000), (0xA1A4965C, 1),
                        (0xA142FB60, HANDLE), (0xA142FA14, RING),
                        (0xA142FB48, RING + 0x100000), (DESC + 16, frame_type),
                        (DESC + 20, RING), (DESC + 24, len(payload))):
        word(addr, value)
    assert 0 < len(payload) <= 0x100000 - 2
    cpu.mem_write(RING, payload)
    # Model the zeroed state after initialization.
    word(ENABLE, 0)
    word(0xA142FA2C, 0)
    invoke(0xA0233340)
    assert events == ([] if subtype == 6 else [0xE2001005])
    if enable:
        invoke(0xA02335F8, 1)  # model completed REC transition
    if subtype == 16:
        invoke(0xA0233434, HANDLE, 0x04000002)
    if jpeg_ready:
        word(0xA142FA2C, 1)
        word(0xA142FB4C, len(payload) + 2)
        cpu.mem_write(BUFFER, b'\x02\x83' + payload)
    queued = len(queue)
    invoke(0xA0232E90)
    print(f'subtype={subtype} enable={enable} type={frame_type} jpeg={jpeg_ready}'
          f' events={list(map(hex, events))} queued={queued} tx={[(len(p), p[:6].hex()) for p in sent]}')
    return sent


def codec_check(ff, raw, subtype, codec, size, encoder):
    base = [ff, '-v', 'error', '-nostdin']
    encoded = subprocess.check_output(base + [
        '-f', 'lavfi', '-i', f'testsrc2=s={size}:r=30', '-frames:v', '1',
        '-c:v', encoder, '-threads', '1', '-f', codec, 'pipe:1'], timeout=10)
    packet, = check(raw, subtype, True, jpeg_ready=subtype == 6, payload=encoded)
    assert packet[0] == 2 and packet[1] & 0x82 == 0x82
    assert packet[2:] == encoded
    decoded = subprocess.check_output(base + [
        '-f', codec, '-i', 'pipe:0', '-frames:v', '1', '-pix_fmt', 'gray',
        '-f', 'rawvideo', 'pipe:1'], input=packet[2:], timeout=10)
    width, height = map(int, size.split('x'))
    assert len(decoded) == width * height and min(decoded) < max(decoded)
    print(f'PASS {codec} {size} encoded={len(encoded)} gray={len(decoded)}')


if __name__ == '__main__':
    raw = Path(sys.argv[1]).read_bytes()
    if hashlib.sha256(raw).hexdigest() != '523634af1198d5929cd7e5542fde6e5e95c16016d26789c72fd21ff56acae4c7':
        raise ValueError('Unexpected RTOS')
    if not __debug__:
        raise RuntimeError('Assertions required')
    assert not check(raw, 6, False)
    header, = check(raw, 6, True)
    assert len(header) == 2 and header[0] == 2
    assert check(raw, 6, True, jpeg_ready=True) == [b'\x02\x83TEST']
    first, second = check(raw, 6, True, jpeg_ready=True, repeat=True)
    assert first == second == b'\x02\x83TEST'
    assert not check(raw, 16, False)
    assert not check(raw, 16, True, frame_type=4)
    packet, = check(raw, 16, True)
    assert packet[0] == 2 and packet[2:] == b'TEST'
    if len(sys.argv) == 3:
        codec_check(sys.argv[2], raw, 6, 'mjpeg', '848x480', 'mjpeg')
        codec_check(sys.argv[2], raw, 16, 'h264', '1280x720', 'libx264')
