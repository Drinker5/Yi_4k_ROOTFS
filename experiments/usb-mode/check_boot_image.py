"""Offline reset, initial tables and FIFO checks on historical or newly linked images."""
import argparse
from hashlib import sha256
from pathlib import Path
import sys
import zlib
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_WRITE, UC_HOOK_CODE
from unicorn.arm_const import UC_CPU_ARM_CORTEX_A9, UC_ARM_REG_PC, UC_ARM_REG_LR, UC_ARM_REG_SP, UC_ARM_REG_R0, UC_ARM_REG_R7

if not __debug__:
    raise RuntimeError("Run without -O")
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('image', type=Path)
parser.add_argument('--stock-rtos', type=Path)
parser.add_argument('--sha256', help='expected full image hash, required for new builds')
args = parser.parse_args()
image = args.image.read_bytes()
image_sha = sha256(image).hexdigest()
b = image[423424:423424+7491432]
if args.stock_rtos:
    from rtos_link import integrated
    assert args.sha256 and image_sha == args.sha256
    assert len(image) == 59188220
    assert b == integrated(args.stock_rtos.read_bytes())
    fixed = True
else:
    fixed = image_sha == "8d6cb0f02977cbdeb758548e62c0d72635381d68c58a46e3c925a72e345a3541"
    assert fixed or image_sha == "d04282bfad4741d4b1e8a56d2046bc2f827b86a549b32260ddf3ecbc4b539861"
    assert sha256(b).hexdigest() == ("352f54da68dc1fdb851139d6c172069794e49e8a1e36c77d3f15ca81e98fe7ed" if fixed else "946cb3c3da6e955c83a2952e2f866544d2c8d382244b020f4e79da62875e33ad")
assert zlib.crc32(b) == int.from_bytes(image[423168:423172], "little")
assert zlib.crc32(image[:-20]) == int.from_bytes(image[-4:], "little")
print('PASS image and RTOS identity, CRC32', image_sha, sha256(b).hexdigest())
u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
u.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A9)
u.mem_map(0xa0000000, 0x3000000)
u.mem_write(0xa0100000, b)
u.mem_map(0xf0002000, 4096)  # zeroed peripheral fixture


def word(a):
    return int.from_bytes(u.mem_read(a, 4), "little")


def run(a, e):
    # A cached translation block can span a previous call's new stop address.
    # An instruction hook makes repeated interleavings stop at the exact PC.
    stop = u.hook_add(UC_HOOK_CODE, lambda cpu, *args: cpu.emu_stop(), begin=e, end=e)
    try:
        u.emu_start(a, e, count=10000000)
    finally:
        u.hook_del(stop)
    assert u.reg_read(UC_ARM_REG_PC) == e, hex(u.reg_read(UC_ARM_REG_PC))


writes = []
u.hook_add(UC_HOOK_MEM_WRITE, lambda uc, t, a, n, v, d: writes.append((a, n)),
           begin=0xa0100000, end=0xa0100000+len(b)-1)
run(0xa0100000, 0xa04a42ac)
print("Image writes during reset", writes[:8], len(writes))
assert writes == [(0xa078c0f9, 1)]
assert u.mem_read(0xa03d2800, 0x800) == b[0x2d2800:0x2d3000]
assert u.mem_read(0xa03d4900, 0x700) == b[0x2d4900:0x2d5000]
assert word(0xa04a43f8) == 0xa0b9c000
assert word(0xa078c0f8) == 0x7805
for va in (0xa03d2000, 0xa03d4000):
    l1 = word(0xa0b9c000 + (va >> 20)*4)
    assert l1 == 0xe20c01
    l2 = word(0xa0000000 + (l1 & ~1023) + ((va >> 12) & 255)*4)
    assert l2 == (va - 0xa0000000) | 0x43e
    print("Initial mapping", hex(va), hex(l1), hex(l2))
# Isolate exception dispatch initialization, stop before unrelated memset.
run(0xa03cfe98, 0xa03cff20)
assert list(u.mem_read(0xa03d4000, 32)) == list(u.mem_read(0xa03d4020, 32))
assert u.mem_read(0xa03d4900, 0x700) == b[0x2d4900:0x2d5000]
# Exercise the stock vector restore with a distinguishable source.
u.reg_write(UC_ARM_REG_R7, 0xa2002000)
pattern = bytes(range(256))*16
u.mem_write(0xa2002000, pattern)
run(0xa03d07fc, 0xa03d0810)
assert u.mem_read(0xa03d3000, 4096) == pattern
assert u.mem_read(0xa03d2800, 2048) == b[0x2d2800:0x2d3000]
assert u.mem_read(0xa03d4900, 0x700) == b[0x2d4900:0x2d5000]
print("PASS reset through table creation, isolated dispatch and vector restore")
if fixed:
    from check_queue import exercise
    exercise(u, word, run)
    sys.exit(0)

# Model one encoder handle. Only skip the logger at A021E67C.
slot = 0xa19c9ec0
handle = 0xa2001000
u.mem_write(0xa13c82d8, handle.to_bytes(4, "little"))
u.mem_write(handle, slot.to_bytes(4, "little"))
u.reg_write(UC_ARM_REG_LR, 0xa2000000)
u.reg_write(UC_ARM_REG_SP, 0xa2100000)
u.mem_write(handle+9, bytes([1]))
run(0xa021e658, 0xa2000000)
assert u.reg_read(UC_ARM_REG_R0) == 0xffffffff
u.mem_write(handle+9, bytes([0]))
run(0xa021e658, 0xa021e67c)
u.mem_write(handle+9, bytes([1]))  # competing update after snapshot
run(0xa021e680, 0xa0470550)
assert word(0xa13c82d8) == handle and u.mem_read(handle+9, 1)[0] == 1
print("RACE: busy before guard rejected, busy after guard reaches encoder cleanup")

# Secondary slot self-pointer as initialized at A046FFEC.
from unicorn.arm_const import UC_ARM_REG_R1
secondary = slot + 0x150
u.mem_write(0xa13c82d8, bytes(4))
u.mem_write(0xa13c8210, secondary.to_bytes(4, "little"))
u.mem_write(secondary, secondary.to_bytes(4, "little"))
u.mem_write(secondary+8, bytes([1, 0]))
u.mem_write(secondary+0x44, bytes([1]))
u.reg_write(UC_ARM_REG_SP, 0xa2100000)
u.reg_write(UC_ARM_REG_LR, 0xa2000000)
caller = u.context_save()
u.reg_write(UC_ARM_REG_SP, 0xa2110000)
u.reg_write(UC_ARM_REG_R0, secondary)
u.reg_write(UC_ARM_REG_R1, 0xc0000000)
run(0xa046eaa4, 0xa03bc598)
msg = bytes(u.mem_read(u.reg_read(UC_ARM_REG_R1), 16))
assert int.from_bytes(msg, 'little') == (secondary << 32) | (0xc0000000 << 64)
# Simulate queue delivery. Start at the successful receive return.
def deliver():
    saved = u.context_save()
    u.reg_write(UC_ARM_REG_SP, 0xa2120000)
    u.mem_write(0xa2120018, msg)
    u.reg_write(UC_ARM_REG_R0, 0)
    run(0xa046ec54, 0xa046ec44)
    assert u.mem_read(secondary+9, 1)[0] == 2
    u.context_restore(saved)


u.context_restore(caller)
deliver()
run(0xa021e658, 0xa2000000)
assert u.reg_read(UC_ARM_REG_R0) == 0xffffffff
print("PASS worker before teardown rejected")
u.mem_write(secondary+9, bytes(1))
u.context_restore(caller)
run(0xa021e658, 0xa021e67c)
deliver()
run(0xa021e680, 0xa04705b4)  # skip logger
assert u.reg_read(UC_ARM_REG_R0) == secondary+0x10
run(0xa04705b8, 0xa04705c8)  # model return from mutex put
assert u.mem_read(secondary+8, 2) == bytes([0, 2])
print("RACE worker after guard: allocation cleared with channel state 2")
# A second snapshot alone cannot reject an as-yet undelivered command.
u.mem_write(secondary+8, bytes([1, 0]))
u.context_restore(caller)
run(0xa021e658, 0xa021e67c)
run(0xa021e680, 0xa04705b4)
run(0xa04705b8, 0xa04705c8)
assert u.mem_read(secondary+8, 2) == bytes([0, 0])
deliver()
assert u.mem_read(secondary+8, 2) == bytes([0, 2])
print("RACE late delivery sets state 2 on released slot")
