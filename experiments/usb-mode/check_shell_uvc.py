"""Offline AmbaShell/REC branch checks for the exact RTOS image.
Synthetic RAM and synchronous dispatch. No DSP, network, device or card access.
Only the command handler, REC branches and flag setters run as ARM code.
"""
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_FPEXC, UC_ARM_REG_PC, UC_ARM_REG_LR, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_SP
import struct,sys,hashlib
from pathlib import Path
raw=Path(sys.argv[1]).read_bytes()
assert hashlib.sha256(raw).hexdigest()=='c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141'
u=Uc(UC_ARCH_ARM,UC_MODE_ARM)
u.mem_map(0xa0100000,0x2000000)
u.mem_write(0xa0100000,raw)
u.reg_write(UC_ARM_REG_FPEXC,1<<30)
def word(a,v):
    u.mem_write(a,struct.pack('<I',v))
def string(p):
    return bytes(u.mem_read(p,80)).split(b'\0')[0]
def hook(u,a,size,data):
    if phase=='delivery':
        if a==0xa01e659c:
            posted.append((u.reg_read(UC_ARM_REG_R0),bytes(u.mem_read(0xa069b3c8,4))))
        if a not in (0xa021e218,0xa021e658,0xa021d998,0xa03bc46c,0xa03bc498,
                     0xa02a70ec,0xa01e659c,0xa030f5ac):
            return
        u.reg_write(UC_ARM_REG_R0,0)
        u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
        return
    if phase=='compare' and a not in (0xa02a70ec,0xa01e6598):
        return
    if 0xa01a18f8<=a<0xa01a4000:return
    if phase=='after' and (0xa0113808<=a<0xa0118100 or 0xa01282e0<=a<0xa012c000 or 0xa021f798<=a<=0xa021f7d0):return
    if phase=='rec' and (0xa0113808<=a<0xa0118200 or 0xa021f780<=a<0xa021f7d4 or 0xa021f854<=a<0xa021f8b8 or 0xa021fb38<=a<0xa021fb48 or 0xa0124470<=a<0xa0124f00 or 0xa011bf5c<=a<0xa011c550 or 0xa01282e0<=a<0xa012c000):
        if a==0xa01282e0:
            selectors.append(u.reg_read(UC_ARM_REG_R0))
        return
    x,y,z=[u.reg_read(UC_ARM_REG_R0+i) for i in range(3)]
    result=0
    if a==0xa04f9744:result=int(string(x)!=string(y))
    elif a==0xa04f7ea0:result=int(string(x))
    elif a==0xa02a70ec:pass
    elif phase=='after' and a in (0xa02207e8,0xa01228a4):pass
    elif phase=='rec' and a in (0xa0296834,0xa0124348,0xa01e6acc,0xa0126fa8,0xa021e7e8,0xa01228a4,0xa011d5e0):
        pass
    elif phase=='rec' and 0xa021f798<=a<=0xa021f7a8:
        return
    else:
        observed.append((a,x,y,z))
        u.emu_stop()
        return
    u.reg_write(UC_ARM_REG_R0,result)
    u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
u.hook_add(UC_HOOK_CODE,hook)
cases={'vf on':0xf0ff0138,'vf sw':0xf0ff013a,'rec v':None,'dual_stream 1':0xf0010305}
for args,event in cases.items():
    phase='shell'
    observed=[]
    selectors=[]
    items=('app test '+args).split()
    for i,item in enumerate(items):
        word(0xa1100000+4*i,0xa1200000+i*128)
        u.mem_write(0xa1200000+i*128,item.encode()+b'\0')
    u.reg_write(UC_ARM_REG_SP,0xa2000000)
    u.reg_write(UC_ARM_REG_LR,0xa2000100)
    u.reg_write(UC_ARM_REG_R0,len(items))
    u.reg_write(UC_ARM_REG_R1,0xa1100000)
    u.reg_write(UC_ARM_REG_R2,0xa1800000)
    u.emu_start(0xa01a18f8,0xa2000100,count=4000)

    if event is None:
        assert observed[0][:2]==(0xa021f7c0,1)
        print('PASS rec v reaches video-only setter')
        continue
    assert observed==[(0xa01e6598,event,int(args=='dual_stream 1'),0)],observed
    phase='rec'
    _,msg,p1,p2=observed.pop()
    word(0xa069b3c4,4)
    word(0xa0fb334c,0)
    word(0xa0fb3364,0xa01282e0)
    word(0xa1055cd4,0xa1600000)
    u.reg_write(UC_ARM_REG_SP,0xa2000000)
    u.reg_write(UC_ARM_REG_LR,0xa2000100)
    for i,value in enumerate((msg,p1,p2)):
        u.reg_write(UC_ARM_REG_R0+i,value)
    u.emu_start(0xa0113808,0xa2000100,count=4000)
    if args=='vf on':
        assert selectors==[0x56] and observed[0][0]==0xa02207e8
    elif args=='vf sw':
        assert selectors==[0x59] and not observed and u.reg_read(UC_ARM_REG_PC)==0xa2000100
    else:
        assert selectors==[0x2e] and observed[0][0]==0xa021d998
        assert u.mem_read(0xa13c82bb,1)==b'\x01'
    print('PASS',args,selectors,[hex(v[0]) for v in observed])

    if args in ('vf on','dual_stream 1'):
        phase='after'
        if args=='vf on':
            observed.clear()
            u.emu_start(0xa02207e8,0xa2000100,count=500)
            assert not observed and u.reg_read(UC_ARM_REG_PC)==0xa2000100
            assert u.mem_read(0xa0fb334c,1)==b'\x06'
        observed.clear()
        u.reg_write(UC_ARM_REG_R0,0xe2001005)
        u.reg_write(UC_ARM_REG_R1,1280)
        u.reg_write(UC_ARM_REG_R2,720)
        u.reg_write(UC_ARM_REG_SP,0xa2000000)
        u.reg_write(UC_ARM_REG_LR,0xa2000100)
        u.emu_start(0xa0113808,0xa2000100,count=500)
        if args=='vf on':
            assert observed[0][:2]==(0xa03bc320,50)
            print('PASS VF transition defers UVC request')
        else:
            assert observed[0][0]==0xa021e218
            assert u.mem_read(0xa13c82bb,1)==b'\x00'
            assert u.mem_read(0xa13c82b9,1)==b'\x01'
            print('PASS UVC clears dual-stream flag before pipeline stop')

# Compare the real callback and AmbaShell parser at the queue boundary only.
# The static descriptor is a fixture, not evidence of live negotiation.
phase='compare'
observed.clear()
frame=0x5e5bb7
assert raw[frame-78:frame-69]==bytes.fromhex('1c2410020348323634')
assert raw[frame:frame+4]==bytes.fromhex('32241102')
width,height=struct.unpack_from('<HH',raw,frame+5)
assert (width,height)==(1280,720)
word(0xa1a4d160,width)
word(0xa1a4d164,height)
word(0xa1a4d170,16)
def run_to_post(entry):
    u.reg_write(UC_ARM_REG_SP,0xa2000000)
    u.reg_write(UC_ARM_REG_LR,0xa2000100)
    u.emu_start(entry,0xa2000100,count=20000)
    assert u.reg_read(UC_ARM_REG_PC)==0xa01e6598
    return observed.pop()
native=run_to_post(0xa0233340)
assert native==(0xa01e6598,0xe2001005,width,height)
items=['app','msg',hex(native[1]),str(width),str(height)]
for i,item in enumerate(items):
    word(0xa1100000+4*i,0xa1200000+i*128)
    u.mem_write(0xa1200000+i*128,item.encode()+b'\0')
u.reg_write(UC_ARM_REG_R0,len(items))
u.reg_write(UC_ARM_REG_R1,0xa1100000)
u.reg_write(UC_ARM_REG_R2,0xa1800000)
assert run_to_post(0xa01a4f34)==native
print('PASS AmbaShell matches native H264 event and dimensions at queue boundary')

# Simulate delivery of the actual shell message to the REC dispatcher.
# Preview teardown/setup and RTOS calls are stubs. The active pipe is synthetic.
phase='delivery'
posted=[]
word(0xa06d47a8,0)  # skip secondary callback work requiring a sensor configuration
pipe=0xa1700000
word(0xa13c8224,pipe)
word(pipe,pipe)
word(pipe+4,0x100)
word(pipe+0x84,0xa021cc7c)
word(0xa069b3c8,0)
word(0xa0fb334c,0)
for i,value in enumerate(native[1:]):
    u.reg_write(UC_ARM_REG_R0+i,value)
u.reg_write(UC_ARM_REG_SP,0xa2000000)
u.reg_write(UC_ARM_REG_LR,0xa2000100)
u.emu_start(0xa0113808,0xa2000100,count=3000)
assert u.reg_read(UC_ARM_REG_PC)==0xa2000100,hex(u.reg_read(UC_ARM_REG_PC))
assert posted==[(0x10010001,bytes(4))],posted
assert int.from_bytes(u.mem_read(0xa069b3c8,4),'little')==0x100000
print('PASS REC receives equivalent event, preview posts before flag is set')
phase='rec'
word(0xa1600074,0x03000000)
usb_bit=int(sys.argv[2],0) if len(sys.argv)>2 else 0
assert usb_bit in (0,32)
word(0xa1055cdc,usb_bit<<24)
observed.clear()
selectors.clear()
u.reg_write(UC_ARM_REG_R0,0x10010001)
u.reg_write(UC_ARM_REG_R1,0)
u.reg_write(UC_ARM_REG_R2,0)
u.emu_start(0xa0113808,0xa2000100,count=4000)
assert selectors==[5,6,0x12]
assert observed[0][0]==(0xa02207e8 if usb_bit else 0xa0220fe4)
print('PASS REC 5/6/0x12 with USB bit',usb_bit,'reached',hex(observed[0][0]))
