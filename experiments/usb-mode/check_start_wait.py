"""Run A046EAA4 with real ARM instructions and nonblocking RTOS stubs."""
import hashlib
from pathlib import Path
import sys
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_SP

raw = Path(sys.argv[1]).read_bytes()
assert hashlib.sha256(raw).hexdigest() == 'c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141'
base, channel, handle = 0xa0100000, 0xa19c9ec0, 0xa13c82d8
for mode, state, polls, result in [(1,0,0,0),(0x80000000,2,1,0),(0x80000000,0,500,0xffffffff)]:
    u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    u.mem_map(base, 0x2000000)
    u.mem_write(base, raw)
    u.mem_write(handle, channel.to_bytes(4,'little'))
    u.mem_write(channel+9, bytes([state]))
    u.reg_write(UC_ARM_REG_R0,handle)
    u.reg_write(UC_ARM_REG_R1,mode)
    u.reg_write(UC_ARM_REG_SP,0xa2000000)
    u.reg_write(UC_ARM_REG_LR,base)
    calls = []

    def stub(cpu, pc, size, data):
        calls.append((pc, cpu.reg_read(UC_ARM_REG_R0)))
        cpu.reg_write(UC_ARM_REG_R0,0)
        cpu.reg_write(UC_ARM_REG_PC,cpu.reg_read(UC_ARM_REG_LR))

    for pc in (0xa03bc598,0xa03bc46c,0xa03bc498,0xa03bc320,0xa02a70ec):
        u.hook_add(UC_HOOK_CODE,stub,begin=pc,end=pc)
    u.emu_start(0xa046eaa4,base,count=30000)
    assert u.reg_read(UC_ARM_REG_PC)==base and u.reg_read(UC_ARM_REG_R0)==result
    assert calls[0]==(0xa03bc598,0xa19c9e80)
    assert calls.count((0xa03bc320,10))==polls
    assert calls.count((0xa03bc46c,channel+16))==polls
    print('PASS mode',hex(mode),'state',state,'polls',polls,'return',hex(result))
