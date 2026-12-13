import struct,os
from pathlib import Path
from elftools.elf.elffile import ELFFile
from unicorn import UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from unicorn.arm_const import (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,
    UC_ARM_REG_R3,UC_ARM_REG_R4,UC_ARM_REG_R5,UC_ARM_REG_R6,UC_ARM_REG_R7,
    UC_ARM_REG_R8,UC_ARM_REG_R9,UC_ARM_REG_R10,UC_ARM_REG_R11,
    UC_ARM_REG_SP,UC_ARM_REG_LR,UC_ARM_REG_PC)

class ArmPolicy:
    def __init__(self,u):
        self.u=u; self.ack=[]; self.starts=[]; self.trace=[]; self.state=0x300000;self.running=False
        regions=list(u.mem_regions())
        for start,size in ((0x100000,0x10000),(0x300000,0x10000),
                           (0x400000,0x1000),(0x500000,0x10000)):
            assert all(start+size-1<lo or start>hi for lo,hi,_ in regions)
        u.mem_map(0x100000,0x10000);u.mem_map(0x300000,0x10000)
        u.mem_map(0x400000,0x1000);u.mem_map(0x500000,0x10000)
        with Path(os.environ["YI_ARM_ELF"]).open("rb") as f:
            elf=ELFFile(f)
            assert elf.elfclass==32 and elf.little_endian
            assert elf["e_machine"]=="EM_ARM" and elf["e_type"]=="ET_EXEC"
            assert (elf["e_flags"] & 0xFF000000)==0x05000000
            segments=[s for s in elf.iter_segments() if s["p_type"]=="PT_LOAD"]
            assert len(segments)==1
            seg=segments[0]
            assert seg["p_vaddr"]==0x100000 and seg["p_memsz"]<=0x10000
            assert seg["p_flags"]==5
            u.mem_write(seg["p_vaddr"],seg.data())
            self.symbols={s.name:s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
        u.mem_write(0x400000,struct.pack("<I",0xe12fff1e)*2)
        self.hk=u.hook_add(UC_HOOK_CODE,self.observe)
        self.wh=u.hook_add(UC_HOOK_MEM_WRITE,self.write)
    def write(self,u,access,addr,size,value,data):
        if self.running:
            assert (self.state<=addr and addr+size<=self.state+0x100) or (0x500000<=addr and addr+size<=0x510000),hex(addr)
    def observe(self,u,pc,size,data):
        if 0x100000<=pc<0x110000 or pc in (0x400000,0x400004):
            self.trace.append((pc,u.reg_read(UC_ARM_REG_R0),u.reg_read(UC_ARM_REG_R1)))
        if pc in (0x400000,0x400004):
            assert u.reg_read(UC_ARM_REG_SP)%8==0 and u.reg_read(UC_ARM_REG_R1)==0x1234
            v=u.reg_read(UC_ARM_REG_R0)
            (self.ack if pc==0x400000 else self.starts).append(v)
    def call(self,name,*values):
        u=self.u; old=u.context_save()
        args=(UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3)
        saved=(UC_ARM_REG_R4,UC_ARM_REG_R5,UC_ARM_REG_R6,UC_ARM_REG_R7,
               UC_ARM_REG_R8,UC_ARM_REG_R9,UC_ARM_REG_R10,UC_ARM_REG_R11)
        try:
            for r in args:u.reg_write(r,0)
            for r,v in zip(args,values):u.reg_write(r,v)
            for i,r in enumerate(saved):u.reg_write(r,0x12340000+i)
            u.reg_write(UC_ARM_REG_SP,0x510000);u.reg_write(UC_ARM_REG_LR,0x400100)
            assert 0x100000<=self.symbols[name]<0x110000
            self.running=True
            u.emu_start(self.symbols[name],0x400100,count=10000)
            assert u.reg_read(UC_ARM_REG_PC)==0x400100 and u.reg_read(UC_ARM_REG_SP)==0x510000
            assert [u.reg_read(r) for r in saved]==[0x12340000+i for i in range(len(saved))]
            result=u.reg_read(UC_ARM_REG_R0)
            print("ARM policy",name,hex(self.symbols[name]),"r0",result)
            return result
        finally:
            self.running=False
            u.context_restore(old)
