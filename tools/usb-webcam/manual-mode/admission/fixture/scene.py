import runpy,struct,hashlib,os,sys
from pathlib import Path
from elftools.elf.elffile import ELFFile
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,
                               UC_ARM_REG_R3,UC_ARM_REG_R6,UC_ARM_REG_PC,
                               UC_ARM_REG_SP,UC_ARM_REG_LR,UC_ARM_REG_R9)

repo=Path(os.environ["YI_REPO"])
common=repo/"tools"/"usb-webcam"/"manual-mode"/"integration-fixture"
sys.path.insert(0,str(repo/"tools"/"usb-debug"/"reboot"))
sys.path.insert(0,str(common))
import component as component_fixture
class AdmissionComponent(component_fixture.Component):
    def hook(self,cpu,pc,size,data):
        if pc==0xa01e5da4:
            return  # disable inherited host-list hook; execute actual queue post
        if pc==0xa0169a60 and cpu.reg_read(UC_ARM_REG_R0)==3 and getattr(self,"admission_click",False):
            self.admission_click_lr=cpu.reg_read(UC_ARM_REG_LR)
            cpu.emu_stop()  # proposed synchronous menu-action seam
            return
        if pc==0xa0192554 and self.adapt:
            assert self.effective_action==2
            from unicorn.arm_const import UC_ARM_REG_R4
            cpu.reg_write(UC_ARM_REG_R4,3)  # scoped mode input, not SetupPref
            return
        super().hook(cpu,pc,size,data)
component_fixture.Component=AdmissionComponent
g=runpy.run_path(str(common/"fourth_geometry.py"))
x,u,ctx=g["x"],g["u"],g["ctx"]
rd,w=x.read,x.word
stock_owner=rd(ctx+0xe0)
stock_count=rd(stock_owner+0x44)
stock_records=rd(stock_owner+0x48)
assert stock_count==0x607
stock_owner_bytes=bytes(u.mem_read(stock_owner,0x100))
stock_records_bytes=bytes(u.mem_read(stock_records,stock_count*16))
stock_usb=bytes(u.mem_read(g["usb"],100))
stock_auto=bytes(u.mem_read(g["auto"],100))
stock_table=bytes(u.mem_read(0xA06A2B68,45*100))
pref_start=bytes(u.mem_read(g["g"]["c"].h.PREF,512))
sector_start=x.sector

# Explicit model binding: copy owner and all existing entries; append one local entry.
u.mem_map(0xA3300000,0x20000)
owner=0xA3300000
records=owner+0x1000
u.mem_write(owner,stock_owner_bytes)
u.mem_write(records,stock_records_bytes)
entry=records+stock_count*16
assert entry+16<=owner+0x20000
testhdr=g["testhdr"]
rle=g["rle"]
u.mem_write(entry,struct.pack("<4I",0,16+len(rle),0x10001,testhdr))
w(owner+0x44,stock_count+1)
w(owner+0x48,records)
assert rd(owner+0x44)==0x608 and rd(entry+12)==testhdr
assert bytes(u.mem_read(testhdr+16,len(rle)))==rle
# Replace sentinel only inside the private fourth option.
w(g["opts"]+3*12,stock_count)
assert rd(g["copyrec"]+0x54)==4 and rd(g["copyrec"]+0x5c)==g["opts"]

events=[];queue_sends=[];modes=[]
def watch(cpu,pc,size,data):
    if pc==0xA012E500:
        # Scoped data-table binding, only this USB builder invocation.
        assert cpu.reg_read(UC_ARM_REG_R6)==0xA06A2B68
        cpu.reg_write(UC_ARM_REG_R6,g["table"])
        events.append(("table_binding",hex(g["table"])))
    if pc==0xA01385F4:
        assert cpu.reg_read(UC_ARM_REG_R9)==0xA06A2B68
        cpu.reg_write(UC_ARM_REG_R9,g["table"])
        events.append(("dispatch_table_binding",hex(g["table"])))
    if pc in (0xA0201DC8,0xA0201DEC,0xA0200DFC,0xA0200E44,0xA012E58C):
        events.append((hex(pc),hex(cpu.reg_read(UC_ARM_REG_R0)),
                       hex(cpu.reg_read(UC_ARM_REG_R1)),hex(cpu.reg_read(UC_ARM_REG_R2))))
    if pc==0xA03BF3D4 and cpu.reg_read(UC_ARM_REG_R0)==0xA13A2200:
        src=cpu.reg_read(UC_ARM_REG_R1)
        msg=bytes(cpu.mem_read(src,16))
        queue_sends.append((rd(0xA13A2200+0x24),msg))
    if pc==0xA0192558:
        from unicorn.arm_const import UC_ARM_REG_R4
        modes.append(cpu.reg_read(UC_ARM_REG_R4))

hook=u.hook_add(UC_HOOK_CODE,watch)
try:
    w(ctx+0xe0,owner)  # temporary scoped owner binding; restored even on error
    print("scoped owner",hex(owner),"count",hex(rd(owner+0x44)),
          "fourth bitmap",hex(rd(entry+12)),"ctx active",u.mem_read(ctx,1).hex())
    assert bytes(u.mem_read(ctx,1))==b"\0"
    x.call(0xA0201DC8,2,0x25f,stock_count)
    assert not any(v[0]=="0xa0200dfc" for v in events)
    print("inactive control: resolver not reached")
    events.clear()
    u.mem_write(ctx,b"\x01")  # model input: postboot active; not stock activation
    print("positive precondition: synthetic postboot active")
    u.reg_write(UC_ARM_REG_SP,0xA1B00000)
    u.reg_write(UC_ARM_REG_LR,0xA1B01000)
    for r,v in ((UC_ARM_REG_R0,0x2c),(UC_ARM_REG_R1,0x66),(UC_ARM_REG_R2,0),(UC_ARM_REG_R3,0)):
        u.reg_write(r,v)
    try:
        u.emu_start(0xA012E3FC,0xA1B01000,count=3000000)
    except Exception as e:
        print("execution exception",type(e).__name__,str(e))
        raise
    print("stop",hex(u.reg_read(UC_ARM_REG_PC)),"events",events[-20:])
    print("binding observed",any(v[0]=="table_binding" for v in events),
          "resolver calls",sum(v[0]=="0xa0200dfc" for v in events))
    assert u.reg_read(UC_ARM_REG_PC)==0xA1B01000
    seq=[i for i,v in enumerate(events) if v[0]=="0xa0200dfc" and v[3]=="0x607"]
    assert len(seq)==1
    write_event=next(v for v in events[seq[0]+1:] if v[0]=="0xa0200e44")
    obj=int(write_event[2],16)
    assert rd(obj+0xc)==0x607 and rd(obj+0x14)==entry
    print("PASS builder real resolver binding",hex(obj),hex(rd(obj+0x14)))
    surf=g["g"]["surf"];buf=rd(surf);stride=rd(surf+12);mask=g["mask"]
    rect=g["scratch"]+0x500
    u.mem_write(rect,struct.pack("<4I",0,0,520,120))
    u.mem_write(buf,bytes([0xa5])*(stride*120))
    before=bytes(u.mem_read(buf-16,16));after=bytes(u.mem_read(buf+stride*120,16))
    w(g["g"]["c"].h.STACK,rect);u.reg_write(UC_ARM_REG_R3,0)
    assert x.call(0xa01f92c4,surf,rd(entry+12),0)==0
    out=bytes(u.mem_read(buf,stride*120))
    expected=bytearray([0xa5])*(stride*120)
    for y in range(120):
        for col in range(520):
            if mask[y*520+col]: expected[y*stride+col]=mask[y*520+col]
    assert out==expected and bytes(u.mem_read(buf-16,16))==before
    assert bytes(u.mem_read(buf+stride*120,16))==after
    print("PASS ARM draw scratch surface sha256",hashlib.sha256(out).hexdigest())
    # One component scene. These are fixture bindings, not firmware hooks.
    h=g["g"]["c"].h
    elfpath=Path(os.environ["YI_ARM_ELF"])
    assert hashlib.sha256(elfpath.read_bytes()).hexdigest()=="f1eda30bce7708eb5ce485d12ed8716fed3dfeb85ee01ac1a44a935736e7e97a"
    u.mem_map(0xff000,0x20000)
    with elfpath.open("rb") as f:
        e=ELFFile(f)
        seg=[s for s in e.iter_segments() if s["p_type"]=="PT_LOAD"]
        assert len(seg)==1 and seg[0]["p_vaddr"]==0xff000
        u.mem_write(seg[0]["p_vaddr"],seg[0].data())
        syms={s.name:s["st_value"] for s in e.get_section_by_name(".symtab").iter_symbols()}
    state=0xa2103000;dest=0xa2101000;q=0xa13a2200
    regs=(UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3)
    def invoke(pc,*values):
        context=u.context_save()
        try:
            for r in regs:u.reg_write(r,0)
            for r,v in zip(regs,values):u.reg_write(r,v)
            u.reg_write(UC_ARM_REG_SP,h.STACK-0x20000);u.reg_write(UC_ARM_REG_LR,h.RETURN)
            u.emu_start(pc,h.RETURN,count=2000000)
            assert u.reg_read(UC_ARM_REG_PC)==h.RETURN
            return u.reg_read(UC_ARM_REG_R0)
        finally:u.context_restore(context)
    def admission(name,*values):
        result=invoke(syms[name],state,*values)
        print("ARM",name,"result",result)
        return result
    x.phase=True;x.stubs[0xa03bc6a0]=0x1234
    assert x.call(0xa01e6258)==0
    x.call(0xa01e627c,stop=0xa01e6344)
    assert rd(q)==0x51554555 and rd(q+8)==4 and rd(q+0xc)==128 and rd(q+0x10)==0
    x.stubs.update({0xa022ee88:0,0xa04b2cac:0});x.phase=False
    assert rd(h.USB_FLAGS)&4==0
    assert admission("admission_init",1)==1 # model postboot/idle input
    raw=0xa0fbc19e;scratch_idx=g["scratch"]+0x800
    assert rd(0xa0fbc260)==0x2c and bytes(u.mem_read(raw,1))==b"\x01"
    u.mem_write(scratch_idx,b"\x01");w(g["copyrec"]+0x50,scratch_idx)
    # Stop at proposed stock callback seam, invoke actual ARM arm outside the
    # Unicorn hook (no recursive emulator), then synchronously return acceptance.
    x.admission_click=True
    u.reg_write(UC_ARM_REG_SP,h.STACK-0x20000);u.reg_write(UC_ARM_REG_LR,h.RETURN)
    for r,v in zip(regs,(0x20,0x237,0,0)):u.reg_write(r,v)
    u.emu_start(0xa0138f84,h.RETURN,count=200000)
    assert u.reg_read(UC_ARM_REG_PC)==0xa0169a60
    assert any(v[0]=="dispatch_table_binding" for v in events)
    assert any(v[0]=="0xa0134d9c" and v[1]==3 for v in x.menu_trace)
    assert bytes(u.mem_read(scratch_idx,1))==b"\x03" and bytes(u.mem_read(raw,1))==b"\x01"
    assert rd(q+0x10)==0 and not x.messages and not queue_sends
    assert admission("admission_arm_uvc",1)==1
    # Model UI-thread synchronous confirmation after ARM acceptance; no ACK event.
    u.mem_write(raw,b"\x03")
    resume=x.admission_click_lr;x.admission_click=False
    u.reg_write(UC_ARM_REG_R0,0)
    u.emu_start(resume,h.RETURN,count=200000)
    assert u.reg_read(UC_ARM_REG_PC)==h.RETURN
    assert rd(q+0x10)==0 and not x.messages and not queue_sends
    print("PASS stock click 0x237 -> synchronous ARM arm; no request/ACK queued")
    assert admission("admission_connect_begin",1)==2
    assert invoke(0xa022efec)==0
    assert len(queue_sends)==1 and rd(q+0x10)==1
    slot,payload=queue_sends[0]
    assert payload==struct.pack("<4I",h.CONNECT,0,0,0x1234)
    assert bytes(u.mem_read(slot,16))==payload
    # Producer wrapper is paused after stock enqueue, before finish.
    assert invoke(0xa01e5f08,dest,0)==0
    event=struct.unpack("<4I",u.mem_read(dest,16))
    assert struct.pack("<4I",*event)==payload and rd(q+0x10)==0
    assert admission("admission_claim",1)==2
    x.effective_action=2
    x.adapt=x.bound=True;before_visits=len(x.visits)
    x.dispatch(event[:3])
    assert u.reg_read(UC_ARM_REG_PC)==0xa04b6050
    assert modes==[3]
    assert sum(v[0]=="0xa04b6050" for v in x.visits[before_visits:])==1
    assert not any(v[0]=="0xa04b4d68" for v in x.visits[before_visits:])
    assert admission("admission_connect_finish",1)==1
    assert admission("admission_claim",1)==0
    print("post-handler queued messages",[(hex(a),struct.unpack("<4I",b)) for a,b in queue_sends])
    assert not x.messages
    assert [struct.unpack_from("<I",b)[0] for _,b in queue_sends]==[h.CONNECT,0xe8010201]
    print("PASS same stock CONNECT slot",hex(slot),"-> early claim -> mode 3 -> UVC entry; MSC 0; finish")
finally:
    w(ctx+0xe0,stock_owner)
    u.mem_write(ctx,b"\0")
    u.hook_del(hook)
assert rd(ctx+0xe0)==stock_owner
assert bytes(u.mem_read(stock_owner,0x100))==stock_owner_bytes
assert bytes(u.mem_read(stock_records,stock_count*16))==stock_records_bytes
assert bytes(u.mem_read(g["usb"],100))==stock_usb
assert bytes(u.mem_read(g["auto"],100))==stock_auto
assert bytes(u.mem_read(0xA06A2B68,45*100))==stock_table
assert bytes(u.mem_read(g["g"]["c"].h.PREF,512))==pref_start and x.sector==sector_start
print("owner binding restored; stock owner/records/menu bytes unchanged")
