import hashlib,struct,sys,os
from pathlib import Path
from elftools.elf.elffile import ELFFile
from unicorn import UC_HOOK_MEM_INVALID,UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,
                               UC_ARM_REG_R3,UC_ARM_REG_SP,UC_ARM_REG_LR,UC_ARM_REG_PC)

repo=Path(os.environ["YI_REPO"])
sys.path.insert(0,str(repo/"tools"/"usb-debug"/"reboot"))
sys.path.insert(0,str(repo/"tools"/"usb-webcam"/"manual-mode"/"integration-fixture"))
import component as c
def image(name,sha):
    data=Path(os.environ["YI_"+name.upper()]).read_bytes()
    if hashlib.sha256(data).hexdigest()!=sha:
        raise ValueError(f"{name} SHA-256 mismatch")
    return data
c.h.image=image
c.Component.setUpClass()
h=c.h
elfpath=Path(os.environ["YI_ARM_ELF"])
assert hashlib.sha256(elfpath.read_bytes()).hexdigest()=="3aea3c2413e471d4093c1552f5d4c2c181814928b5a9e1739bbbe626181f3c29"
REQ,ACK=0xfe010001,0xfe010002 # local fixture only
DEST,TRANSPORT,GUI,OWNER=0xa2101000,0xa2102000,0xa2102100,0xa2102200

class QueueComponent(c.Component):
    def hook(self,cpu,pc,size,data):
        if pc==0xa01e5da4:
            return  # remove inherited host-list hook; execute actual ARM code
        if pc==0xa0192554 and self.adapt:
            assert self.effective_action in (1,2)
            if self.effective_action==2:
                from unicorn.arm_const import UC_ARM_REG_R4
                cpu.reg_write(UC_ARM_REG_R4,3)
            return
        super().hook(cpu,pc,size,data)

# Fixture-authored ARM callback, not extracted firmware bytes. Equivalent to
# queue_callback.S: copy 3 words to a 16-byte stack buffer, invoke stock
# a01e5da4(wait=0), and convert ThreadX zero-success to C true.
CALLBACK_WORDS=(0xe92d4010,0xe24dd010,0xe891100c,0xe88d100c,0xe1a0000d,
    0xe3a01000,0xe59f4014,0xe12fff34,0xe3500000,0x03a00001,
    0x13a00000,0xe28dd010,0xe8bd8010,0xa01e5da4)

def scenario(connect_first):
    x=QueueComponent("test_pool_writer_allocator_and_usbx"); x.setUp()
    u=x.cpu
    visits_hw=[]
    def observe(cpu,pc,size,data):
        if pc in (0xa01e5da4,0xa03bf3d4,0xa03bf0b8,0xa0192554):
            visits_hw.append(pc)
    u.hook_add(UC_HOOK_CODE,observe)
    def invalid(cpu,access,address,size,value,data):
        print("UNMAPPED",access,hex(address),"size",size,"pc",hex(cpu.reg_read(UC_ARM_REG_PC)))
        return False
    u.hook_add(UC_HOOK_MEM_INVALID,invalid)
    # Existing postboot component fixture; queue initialization stops before
    # thread creation. Standard allocator/task/peripheral stubs remain.
    x.phase=True
    x.stubs[0xa03bc6a0]=0x1234
    assert x.call(0xa01e6258)==0
    x.call(0xa01e627c,stop=0xa01e6344)
    assert x.read(0xa13a2200)==0x51554555
    assert x.read(0xa13a2200+8)==4 and x.read(0xa13a2200+0xc)==128
    x.stubs.update({0xa022ee88:0,0xa04b2cac:0}) # original peripheral boundaries
    x.phase=False
    u.mem_map(0x000ff000,0x20000);u.mem_map(0x00200000,0x1000)
    u.mem_write(0x00200000,struct.pack("<14I",*CALLBACK_WORDS))
    with elfpath.open("rb") as f:
        e=ELFFile(f);assert e.elfclass==32 and e.little_endian and e["e_machine"]=="EM_ARM"
        assert e["e_type"]=="ET_EXEC" and e["e_flags"] & 0xff000000==0x05000000
        seg=[s for s in e.iter_segments() if s["p_type"]=="PT_LOAD"]
        assert len(seg)==1 and seg[0]["p_vaddr"]==0xff000
        u.mem_write(seg[0]["p_vaddr"],seg[0].data())
        syms={s.name:s["st_value"] for s in e.get_section_by_name(".symtab").iter_symbols()}
    u.mem_write(TRANSPORT,struct.pack("<5I",0x200000,0x200000,0,REQ,ACK))
    regs=(UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3)
    def invoke(pc,*args):
        state=u.context_save()
        try:
            for r in regs:u.reg_write(r,0)
            for r,v in zip(regs,args):u.reg_write(r,v)
            u.reg_write(UC_ARM_REG_SP,h.STACK-0x20000)
            u.reg_write(UC_ARM_REG_LR,h.RETURN)
            u.emu_start(pc,h.RETURN,count=2000000)
            assert u.reg_read(UC_ARM_REG_PC)==h.RETURN,hex(u.reg_read(UC_ARM_REG_PC))
            return u.reg_read(UC_ARM_REG_R0)
        finally:u.context_restore(state)
    def binding(name,*args):
        result=invoke(syms[name],*args)
        print("ARM",name,"rc",result)
        return result
    def enqueue(code,a=0,b=0):
        assert invoke(0xa01e659c,code,a,b)==0
    def dequeue():
        assert invoke(0xa01e5f08,DEST,0)==0
        result=struct.unpack("<4I",u.mem_read(DEST,16))
        print("stock dequeue",*(hex(v) for v in result))
        return result
    prefs=bytes(u.mem_read(h.PREF,512));sector=x.sector
    stockui=bytes(u.mem_read(0xa06a2b68,45*100))
    assert binding("binding_gui_init",GUI,TRANSPORT)==1
    assert binding("binding_owner_init",OWNER,TRANSPORT)==1
    assert binding("binding_owner_ready",OWNER,1,1,1)==1
    if connect_first:enqueue(h.CONNECT)
    # Synthetic menu-action boundary invokes actual ARM binding, whose callback
    # copies 12 bytes and calls stock a01e5da4 with wait=0.
    assert binding("binding_gui_request",GUI,1)==1
    if not connect_first:
        assert dequeue()[:3]==(REQ,1,1)
        assert binding("binding_owner_request",OWNER,DEST)==1
        assert dequeue()[:3]==(ACK,1,1)
        assert binding("binding_gui_ack",GUI,DEST)==1
        enqueue(h.CONNECT)
    stock_event=dequeue()
    assert stock_event[:3]==(h.CONNECT,0,0)
    action=binding("binding_owner_connect",OWNER,0,1,0) # uint64 AAPCS r2:r3
    assert action==(1 if connect_first else 2)
    # Existing normal event fixture entry after its queue/screen filters:
    # stock AppHandler instructions execute until actual backend entry.
    x.effective_action=action
    x.adapt=x.bound=True
    before=len(x.visits)
    x.dispatch(stock_event[:3])
    entry=u.reg_read(UC_ARM_REG_PC)
    expected=0xa04b4d68 if connect_first else 0xa04b6050
    assert entry==expected
    visits=x.visits[before:]
    assert not any(v[0]==("0xa04b6050" if connect_first else "0xa04b4d68") for v in visits)
    if connect_first:
        assert dequeue()[:3]==(REQ,1,1)
        assert binding("binding_owner_request",OWNER,DEST)==0
        assert x.read(GUI+24)==1 # unacknowledged pending token
    assert bytes(u.mem_read(h.PREF,512))==prefs and x.sector==sector
    assert bytes(u.mem_read(0xa06a2b68,45*100))==stockui
    assert not x.messages
    assert all(pc in visits_hw for pc in (0xa01e5da4,0xa03bf3d4,0xa03bf0b8,0xa0192554))
    print("PASS",("CONNECT-first FILES, late reject" if connect_first else
                   "request ACK CONNECT UVC only"),"backend",hex(entry),
          "prefs+sector+stock USB menu unchanged")

scenario(False)
scenario(True)
