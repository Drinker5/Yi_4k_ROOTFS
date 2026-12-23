"""Exercise only new 2756 instructions in isolation. No firmware or OS boot."""
import hashlib
import json
import struct
import sys
from pathlib import Path

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
from unicorn.arm_const import (UC_ARM_REG_R0 as R0, UC_ARM_REG_R1 as R1,
    UC_ARM_REG_R2 as R2, UC_ARM_REG_R3 as R3, UC_ARM_REG_R4 as R4,
    UC_ARM_REG_R5 as R5, UC_ARM_REG_R9 as R9, UC_ARM_REG_R10 as R10,
    UC_ARM_REG_R11 as FP, UC_ARM_REG_LR as LR, UC_ARM_REG_SP as SP,
    UC_ARM_REG_PC as PC)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from video_diag_tick_dump import decode, PHASE_2756

if not __debug__:
    raise SystemExit("requires assertions")
parent, stage = map(Path, sys.argv[1:])
raw = parent.read_bytes()
img = (stage/"staged.a9s").read_bytes()
manifest = json.loads((stage/"manifest.json").read_text())
assert hashlib.sha256(raw).hexdigest() == manifest["parent"]
assert hashlib.sha256(img).hexdigest() == manifest["sha256"]
assert len(raw) == len(img) == 7491432
base, stack, trace = 0xa0100000, 0xb0000000, 0xa064e6d0
words = {int(line.split()[0],16) for line in (stage/"listing.tsv").read_text().splitlines()}
code = words - {0xa021d378,0xa021e214,*range(0xa021da64,0xa021da7c,4)}
assert img[0x441adc:0x441ae2] == b"2756r\0"
assert img[0x54e6b4:0x54e6b9] == b"c:\\X\0"
assert img[0x54e6d0:0x54e6d4] == b"\0\0\x56\x27"
assert img[0x54e51c:0x54e520] == bytes.fromhex("dff814f0")
assert img[0x54e534:0x54e538] == bytes.fromhex("fc9012a0")
# Reject unexpected aligned A32 branch/literal entries into reused interiors.
# This bounded check says nothing about computed branches or Thumb callers.
for i,(w,) in enumerate(struct.iter_unpack("<I",raw)):
    va = base+4*i
    target = w
    if w & 0x0e000000 == 0x0a000000:
        target = va+8+4*((w & 0xffffff)-((w & 0x800000)<<1))
    if target in (0xa01290fc,0xa0129100,0xa03d2cd0):
        assert va in {0xa03d2f60,0xa03d4ee0,0xa064e534,0xa03d4d54,0xa0129100}
    if (0xa021d30c <= target < 0xa021d37c or 0xa021d9a4 <= target < 0xa021da7c
            or 0xa021e1a0 < target < 0xa021e218):
        assert (va,target)==(0xa021e1d8,0xa021e1f4)
for i,(a,b) in enumerate(zip(raw,img)):
    if a != b:
        assert base+(i & ~3) in words or i in (0x441adf,0x54e6b7,0x54e6d0,0x54e6d2)

u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
exits = {0xa04f8dec,0xa03d4d38,0xa021d998,0xa04705d8,0xa03bc46c,
         0xa13c8224,stack-8,0xa03d2cd0,0xa045c200}
for page in {x & ~4095 for x in words | exits | {trace,stack}}:
    u.mem_map(page,4096)
for addr in words:
    u.mem_write(addr,img[addr-base:addr-base+4])
read, write = u.reg_read, u.reg_write
seen = set()


def put(addr, val):
    u.mem_write(addr,struct.pack("<I",val))


def stamp():
    return struct.unpack("<I",u.mem_read(trace,4))[0]


def run(pc, dest):
    write(PC,pc)
    for _ in range(160):
        x = read(PC)
        if x == dest:
            return
        if x == 0xa04f8dec:
            # Only model the zero-fill contract. No target library code.
            assert read(R1) == 0 and read(R2) in (0x304,0x20)
            u.mem_write(read(R0),bytes(read(R2)))
            write(PC,read(LR))
            continue
        assert x in code, (hex(pc),hex(x),hex(dest))
        seen.add(x)
        u.emu_start(x,0,count=1)
    raise AssertionError(hex(pc))


write(SP,stack)
for start,stop,ranges in [(0xa021d30c,0xa021d37c,[(16,0x74)]),
                          (0xa021d9a4,0xa021da7c,[(16,0x30),(0x54,0x358)])]:
    expected = bytearray(b"\xcc"*0x400)
    u.mem_write(stack,bytes(expected))
    for lo,hi in ranges:
        expected[lo:hi] = bytes(hi-lo)
    write(R4,0)
    run(start,stop)
    assert u.mem_read(stack,len(expected)) == expected
    if start == 0xa021d30c:
        assert read(R9)==1 and read(R10)==0xa06d478c
    else:
        assert read(R5)==stack+0x1cc
print("PASS local frame ranges and canaries")

for join in (0xa03d2f60,0xa03d4ee0):
    for result in (0,11,0xffffffff):
        write(R0,result)
        run(join,0xa03d4d38)
        assert read(R0)==result
run(0xa01290fc,0xa021d998)
assert read(LR)==0xa0129100
for cold in (False,True):
    put(trace,0x27560000)
    put(stack+0x37c,0xa0129100 if cold else 0xa03d4d54)
    run(0xa021e12c,0xa021d274)
    assert read(LR)==(0xa021d9fc if cold else 0xa021e130)
    assert stamp()==(0x2756d9f8 if cold else 0x27560000)
    put(stack+0x274,read(LR))
    put(stack+4,0x12345678)
    for site in (0xa021d6d4,0xa021d944,0xa021d92c,0xa021d878,0xa021d8a0,0xa021d8c8):
        write(FP,0)
        run(site,0xa021d5c8 if cold else site+4)
        assert read(FP)==0xffffffff if cold else read(R3)==0x12345678
    write(R5,stack+0xb0)
    for n in range(7):
        for missing in range(-1,n):
            put(stack+0xb4,n)
            for i in range(n):
                put(stack+0xb8+4*i,0 if i==missing else 0x100+i)
            reject=cold and (missing>=0 or n not in range(1,6))
            run(0xa021d83c,0xa021d5c8 if reject else 0xa021d840)
            assert read(FP)==0xffffffff if reject else read(R3)==0xcc7c
    if cold:
        for result in (0,11,0xffffffff):
            write(R0,result)
            run(0xa021d9fc,0xa021e030 if result else 0xa021e130)
            assert stamp()==0x2756da00 and (not result or read(R4)==0xffffffff)
    for reg,val in zip((R0,R1,R2,R3),(1,2,3,4)):
        write(reg,val)
    run(0xa021dff0,0xa04705d8)
    assert [read(r) for r in (R0,R1,R2,R3)]==[1,2,3,4]
    assert read(LR)==(0xa021da2c if cold else 0xa021dff4)
    assert stamp()==(0x2756da28 if cold else 0x27560000)
    put(stack+0x13c,read(LR))
    write(R9,stack+0x400)
    for state in (0,1,2,5,6):
        u.mem_write(stack+0x549,bytes([state]))
        for site in (0xa0470628,0xa0470688):
            run(site,0xa0470b5c if cold and state==2 else site+4)
            assert read(R3)==state
    if cold:
        for result in (0,0xffffffff):
            write(R0,result)
            run(0xa021da2c,0xa021dff4)
            assert read(R0)==result and stamp()==0x2756da30
put(0xa13c8224,0xb2000000)
for join in (0xa0129100,0xa03d4d54,None):
    cold = join == 0xa0129100
    for result in (0,0xffffffff):
        put(trace,0x27560000)
        write(R4,0x11223344)
        if join:
            run(join,0xa03d2cd0)
            assert read(LR)==join+4
            # Unmodified accepted setup path does not change LR until 2ce8.
            run(0xa03d2ce8,0xa045c200)
        else:
            write(LR,0xa0129104)
            run(0xa021e1a0,0xa045c200)
        assert read(R0)==0xb2000000 and read(R1)==0x80000000
        assert stamp()==(0x27562cec if cold else 0x27560000)
        saved = read(LR)
        assert read(SP)==stack-8
        write(SP,stack-40)
        put(stack-12,saved)
        write(R1,0xffffffff)
        run(0xa045c218,0xa03bc46c)
        assert read(R1)==(10 if cold else 0xffffffff)
        write(R0,result)
        if cold:
            run(read(LR),0xa045c320 if result else 0xa045c21c)
        else:
            assert read(LR)==0xa045c21c
        # Model the composite return, not the original lock or DSP methods.
        write(SP,stack-8)
        write(R0,result)
        run(saved,0xa03d2cec if join else 0xa0129104)
        assert read(R0)==result and read(R4)==0x11223344 and read(SP)==stack
assert code==seen, [hex(x) for x in code-seen]
print("PASS cold/ordinary joins, error exits, null slots, VIN, start;",len(seen),"new A32 sites")

for phase in PHASE_2756:
    for result in (0,256,0xffffffff):
        row=f"00000010 00000021 00000000 {result:08x} {phase:08x} 00000000 00000000 00000000\n".encode()
        assert decode(row,rec49_phase=True)["rows"][0]["last_phase"]==PHASE_2756[phase]
        assert decode(row,rec49_cold=True)["format"]=="UNKNOWN"
assert decode((parent.parent.parent/"webcam-2755r-v2-W.bin").read_bytes(),rec49_phase=True)["format"]=="UNKNOWN"
print("PASS X phases/results, rejected legacy W; no camera or firmware execution")

# A timeout is not a cancellation. Compare the *whole* producer, consumer,
# timeout, release and delete paths rather than simulating a successful DSP.
for lo,hi in [(0xa03d2be4,0xa03d2cd0),(0xa03d2ea8,0xa03d2f20),
              (0xa03d4a68,0xa03d4d38),(0xa046eaa4,0xa046eb70),
              (0xa046ec00,0xa046f4b0),(0xa04704fc,0xa04705d8),
              (0xa03d2cec,0xa03d2ea8),(0xa064e5c8,0xa064e5d8)]:
    assert img[lo-base:hi-base] == raw[lo-base:hi-base]
print("PASS unchanged send, timeout, late worker, release, delete and result ranges (static only)")
