"""Exercise the actual RTOS field writes up to the scheduler boundary."""
from pathlib import Path
import hashlib
import sys
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn import arm_const as reg

raw = Path(sys.argv[1]).read_bytes()
assert hashlib.sha256(raw).hexdigest() == 'c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141'
u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
u.mem_map(0xa0100000,0x2000000)
u.mem_write(0xa0100000,raw)
t, q, m = 0xa19c9da8, 0xa19c9e80, 0xa19c6f48


def word(addr):
    return int.from_bytes(u.mem_read(addr,4),'little')


def current(cpu, pc, size, data):
    cpu.reg_write(reg.UC_ARM_REG_R0,t if pc==0xa03c0d4c else 0)
    cpu.reg_write(reg.UC_ARM_REG_PC,cpu.reg_read(reg.UC_ARM_REG_LR))


for pc in (0xa03c0d4c,0xa03c13b0):
    u.hook_add(UC_HOOK_CODE,current,begin=pc,end=pc)


def run(start,end,**regs):
    for k,v in regs.items():
        u.reg_write(getattr(reg,'UC_ARM_REG_'+k),v)
    u.reg_write(reg.UC_ARM_REG_SP,0xa2000000)
    u.emu_start(start,end,count=200)
    assert u.reg_read(reg.UC_ARM_REG_PC)==end


assert word(0xa045c328)==m and word(0xa046eb6c)==q and word(0xa046f4a0)==q
u.mem_write(t,bytes(0xd8))
u.mem_write(q,bytes(0x40))
u.mem_write(m,bytes(0x28))
run(0xa03bf0b8,0xa03bf3b0,R0=q,R1=0xa1ff0000,R2=3000)
assert (word(0xa19c9dd8),word(0xa19c9e18))==(5,q)
run(0xa03be424,0xa03be464,R0=m,R1=0xffffffff)
assert word(0xa19c6f54)==t
u.mem_write(m+12,(t+0x1000).to_bytes(4,'little'))
run(0xa03be424,0xa03be540,R0=m,R1=0xffffffff)
assert (word(0xa19c9dd8),word(0xa19c9e18))==(13,m)
run(0xa03bf4d0,0xa03bf4ec,R4=q,R8=1)
assert word(0xa19c9e90)==1
print('PASS queue wait, mutex owner, mutex wait, buffered enqueue count')
