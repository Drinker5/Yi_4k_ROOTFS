"""Run stock REC pipeline list construction, varying optional inputs."""
from itertools import product
from pathlib import Path
import struct
import sys
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0 as R0, UC_ARM_REG_R1 as R1,
    UC_ARM_REG_R4 as R4, UC_ARM_REG_R5 as R5, UC_ARM_REG_R6 as R6,
    UC_ARM_REG_R7 as R7, UC_ARM_REG_LR as LR, UC_ARM_REG_PC as PC,
    UC_ARM_REG_SP as SP)
from rtos_link import BASE, STATE, link


def check(raw):
    s=link(raw,recovery=True,teardown=True,automatic=True,pool_guard=True)
    u=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    u.mem_map(BASE,0x2000000)
    u.mem_write(BASE,bytes(s.data))
    def put(addr,value):
        u.mem_write(addr,struct.pack('<I',value))
    sp=0xa1800000
    args=sp+0xb0
    main,peer=0xa19c9ec0,0xa19ca010
    sources=(0xa13c7ed8,0xa13c7d20,0xa13c7d0c,0xa13c82d8,0xa13c8210)
    objects=(0xa1701000,0xa1702000,0xa1703000,main,peer)
    for addr,value in zip(sources,objects):
        put(addr,value)
    def service(cpu,pc,size,user):
        cpu.reg_write(R0,{0xa0211934:first,0xa0210894:0,0xa020feec:extra}[pc])
        cpu.reg_write(PC,cpu.reg_read(LR))
    for pc in (0xa0211934,0xa0210894,0xa020feec):
        u.hook_add(UC_HOOK_CODE,service,begin=pc,end=pc)
    pipe=0xa1705000
    handle=pipe+0x200
    put(0xa13c8224,handle)
    put(handle,pipe)
    def read(at):
        return struct.unpack('<I',u.mem_read(at,4))[0]
    for obj in objects[:3]:
        put(obj+4,0xa078a7bc)
    def action(cpu,pc,size,user):
        if pc==0xa021e1a0:
            assert read(STATE+40)==1
            put(STATE+40,4)  # isolate the rejection handler
            result=0xffffffff
        else:
            assert pc==0xa021e658 or cpu.reg_read(R1)==0xc0000000
            calls.append(cpu.reg_read(R0) if pc!=0xa021e658 else 'release')
            result=int(len(calls)==fault)
        cpu.reg_write(R0,result)
        cpu.reg_write(PC,cpu.reg_read(LR))
    for pc in (0xa021e1a0,0xa045f7fc,0xa046e48c,0xa021e658):
        u.hook_add(UC_HOOK_CODE,action,begin=pc,end=pc)
    for first,extra,dual in product(range(2),repeat=3):
        for reg,val in ((R4,sources[3]),(R5,args),(R6,0xa13c82b4),(R7,sources[4]),(SP,sp)):
            u.reg_write(reg,val)
        u.mem_write(0xa13c82bb,bytes([dual]))
        u.mem_write(args,bytes(0x4c))
        u.emu_start(0xa021d7b0,0xa021d85c,count=250)
        assert u.reg_read(PC)==0xa021d85c and u.reg_read(R0)==args
        assert u.reg_read(R1)==0xa13c8224
        count=struct.unpack('<I',u.mem_read(args+4,4))[0]
        expected=objects[:first]+objects[1:2]+objects[2:2+extra*dual]+objects[3:4+dual]
        assert count==len(expected)
        actual=struct.unpack('<%dI'%count,u.mem_read(args+8,4*count))
        assert actual==expected and actual!=(main,peer)
        if dual:
            put(pipe+0x40,count)
            u.mem_write(pipe+0x44,struct.pack('<%dI'%count,*actual))
            for fault in range(-1,count+1):
                calls=[]
                put(STATE+36,0)
                put(STATE+40,0)
                put(0xa13c7d20,0 if fault==-1 else objects[1])
                u.reg_write(R0,0)
                u.emu_start(0xa0129100,0xa0128560,count=400)
                assert u.reg_read(PC)==0xa0128560 and u.reg_read(SP)==sp
                sequence=list(actual[:-1])+['release']
                assert calls==(sequence if fault==0 else sequence[:max(fault,0)])
                assert bool(read(STATE+36))==(fault!=0)
                assert read(STATE+40)==(5 if fault==0 else 4)
            put(0xa13c7d20,objects[1])
        print('PASS',first,extra,dual,[hex(a) for a in actual])


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('assertions required')
    check(Path(sys.argv[1]).read_bytes())
