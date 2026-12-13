import runpy,struct,hashlib,ctypes as C,os
from pathlib import Path
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,
                               UC_ARM_REG_R3,UC_ARM_REG_R6,UC_ARM_REG_PC,
                               UC_ARM_REG_SP,UC_ARM_REG_LR,UC_ARM_REG_R9)

g=runpy.run_path(str(Path(__file__).with_name("fourth_geometry.py")))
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

events=[]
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
    # Proposed input/queue/ACK bridge: no claimed GUI, RTOS integration or hardware.
    h=g["g"]["c"].h
    integration=g["g"]["c"].i
    lib=C.CDLL(os.environ["YI_DLL"])
    CB=C.CFUNCTYPE(None,C.c_int,C.c_void_p)
    class Manual(C.Structure):
        _fields_=[("choice",integration.Choice),("menu",CB),("start",CB),("ctx",C.c_void_p)]
    P=C.POINTER(Manual)
    lib.manual_mode_init.argtypes=[P,CB,CB,C.c_void_p]
    lib.manual_mode_ready.argtypes=[P,C.c_int,C.c_int,C.c_int]
    lib.manual_mode_select.argtypes=[P,C.c_int]
    lib.manual_mode_connect.argtypes=[P,C.c_uint64]
    for name in ("manual_mode_ready","manual_mode_select","manual_mode_connect"):
        getattr(lib,name).restype=C.c_int
    ack=[];starts=[];queue=[]
    @CB
    def accepted(backend,unused): ack.append((1,backend))
    @CB
    def started(action,unused): starts.append(action)
    manual=Manual()
    lib.manual_mode_init(C.byref(manual),accepted,started,None)
    assert lib.manual_mode_ready(C.byref(manual),1,1,1)==1
    def bridge(kind):
        if kind=="post":
            queue.append(("intent",1))
        else:
            return lib.manual_mode_connect(C.byref(manual),1)
    x.sandbox_bridge=bridge
    raw=0xA0FBC19E
    scratch_idx=g["scratch"]+0x800
    assert rd(0xA0FBC260)==0x2c
    assert bytes(u.mem_read(raw,1))==b"\x01"
    u.mem_write(scratch_idx,b"\x01")
    w(g["copyrec"]+0x50,scratch_idx)  # scoped pending index, never mutate stock
    pref=bytes(u.mem_read(h.PREF,512));sector=x.sector
    # Restore the original integration's USB/peripheral boundaries, which the
    # compositor fixture removed for its allocator exercise.
    x.stubs.update({0xA022EE88:0,0xA04B2CAC:0})
    x.phase=False
    assert x.poll_vbus(False)==100 and not x.messages
    x.menu()
    assert any(v[0]=="dispatch_table_binding" for v in events)
    assert any(v[0]=="0xa0134d9c" and v[1]==3 for v in x.menu_trace)
    assert queue==[("intent",1)] and bytes(u.mem_read(scratch_idx,1))==b"\x03"
    assert bytes(u.mem_read(raw,1))==b"\x01"
    assert lib.manual_mode_select(C.byref(manual),queue.pop(0)[1])==1
    assert ack==[(1,1)]
    u.mem_write(raw,b"\x03")  # proposed UI ACK, not evidence of renderer
    print("PASS click 0x237 -> queued intent -> actual C manual accepted -> model ACK")
    assert x.poll_vbus(True)==100 and x.messages==[(h.CONNECT,0,0)]
    x.adapt=x.bound=True
    x.dispatch(x.messages.pop(0))
    assert u.reg_read(UC_ARM_REG_PC)==0xA04B6050
    assert starts==[2]
    assert any(v[0]=="0xa04b6050" for v in x.visits)
    assert not any(v[0]=="0xa04b4d68" for v in x.visits)
    assert bytes(u.mem_read(h.PREF,512))==pref and x.sector==sector
    assert lib.manual_mode_select(C.byref(manual),1)==0 # late choice rejected
    print("PASS CONNECT stock UVC entry 0xa04b6050 MSC=0; late choice rejected; SetupPref unchanged")
    print("menu trace",x.menu_trace,"C start actions",starts,"ACK",ack,"backend visits",x.visits)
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
