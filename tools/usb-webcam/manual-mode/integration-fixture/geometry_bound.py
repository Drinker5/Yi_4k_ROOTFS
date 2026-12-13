import sys,struct,hashlib,os
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import *
import component as c
def image(name, sha):
 data=Path(os.environ["YI_"+name.upper()]).read_bytes()
 if hashlib.sha256(data).hexdigest()!=sha: raise ValueError(f"{name} SHA-256 mismatch")
 return data
from pathlib import Path
c.h.image=image
C=c.Component; C.setUpClass(); x=C('test_pool_writer_allocator_and_usbx');x.setUp();x.phase=True
u=x.cpu; w=x.word; rd=x.read
print('fixture ready')
x.call(0xA018756C,stop=0xA0187670)
assert (rd(c.PRIMARY),rd(c.SECONDARY))==(0x42595445,0x42595445)
assert x.call(0xA01E66F4,c.PRIMARY,c.SECONDARY)==0
print('pool create/wire PASS',hex(rd(0xa13a23e4)))
scratch=0xa21f0000; config=scratch; out=scratch+0x100; args=scratch+0x180
assert x.call(0xa044dc7c,config)==0
print('config',*[hex(rd(config+i)) for i in (0,4,8)])
size=rd(config+4);u.reg_write(UC_ARM_REG_R3,size); w(c.h.STACK,0x20)
rc=x.call(0xa029a7d8,rd(0xa13a23e4),config,scratch+0x1c0)
print('stock pool alloc',hex(rc),'poolptr',hex(rd(config)))
assert rc==0 and rd(config)!=0
assert x.call(0xa044dcd4,config)==0
print('dcd4 PASS')
assert x.call(0xa044dd90,args)==0
assert x.call(0xa044dda8,args,out)==0
obj=rd(out);print('fresh constructor',hex(obj),'attachment',hex(rd(obj+0x28)));assert rd(obj+0x28)==0
# Original config step: pixel format 0, width 536, height 120, pitch 536, buffer initially null.
u.mem_write(args,struct.pack('<5I',0,536,120,536,0))
stop=[]
def trace(uc,pc,size,data):
 if pc==0xa02d68b4: stop.append(hex(pc)); uc.emu_stop()
 if pc==0xa044deec: print('de90 attachment r0',hex(uc.reg_read(UC_ARM_REG_R0)))
hk=u.hook_add(UC_HOOK_CODE,trace)
rc=x.call(0xa044de90,out,args)
print('de90 return',hex(rc),'hw_calls',stop,'attachment',hex(rd(obj+0x28)))
assert rc==0 and not stop and rd(obj+0x28)==0
print('RAM-only output constructor PASS')
# Display-independent stock scratch-context dimensions; pixel format 0 uses 1 byte.
# Verified stock layout init, stop before board call; table binding is explicit fixture input.
assert rd(0xa06c5470+0x25d*4)==0xa06b8888
ctx=0xa06d42e4
w(ctx+0x28,536);w(ctx+0x2c,120)
rc=x.call(0xa01ffd5c,0,ctx)
print('stock surface pool allocation rc',hex(rc),'buffer',hex(rd(ctx+0x30)),'allocation token',hex(rd(ctx+0x34)))
assert rc==0 and rd(ctx+0x30)!=0
rc=x.call(0xa0200fbc,ctx,stop=0xa0201014)
surf=ctx+0x38
print('surface stock init pc',hex(u.reg_read(UC_ARM_REG_PC)),'r0',hex(rc),'fields',*[hex(rd(surf+j)) for j in (0,0xc,0x14,0x1c,0x2c)])
assert rc==0 and rd(surf)==rd(ctx+0x30) and rd(surf+0xc)==536
print('PASS stock surface prefix, no compositor or output activation')

# Component-only compositor configuration: stock defaults and known 0x2ff layout count.
cf=scratch+0x2000; need=scratch+0x2100
assert x.call(0xa01fb59c,cf)==0
w(cf+0x18,0x2ff)
assert x.call(0xa01fb614,cf,need)==0
print('stock compositor config',*[hex(rd(cf+off)) for off in (8,12,0x18)],'allocation size',hex(rd(need)))
assert x.call(0xa0200a90,cf+0x2c,cf+0x30,rd(need))==0
print('compositor backing allocation',hex(rd(cf+0x2c)),'token',hex(rd(cf+0x30)))
rc=x.call(0xa01fb6d4,ctx+0x74,cf,surf)
print('stock compositor ctor rc',hex(rc),'pc',hex(u.reg_read(UC_ARM_REG_PC)))
assert rc==0
print('compositor fields',*[hex(rd(ctx+off)) for off in (0x8c,0x90,0xa0,0xa8,0xb4,0xbc)])
print('compositor constructor passed without physical OSD')
# Explicit component-only file I/O model, as authorized; parser and allocator stay stock.
import zlib
from pathlib import Path
rom=Path(os.environ["YI_ROMFS"])
with rom.open('rb') as f:
 f.seek(0xa000); packed=f.read(0x10192f)
assert len(packed)==0x10192f and zlib.crc32(packed)==0x1b4b7a8d
raw=zlib.decompress(packed[8:]); rawlen,rawcrc=struct.unpack_from('<II',packed)
assert len(raw)==rawlen and zlib.crc32(raw)==rawcrc==0x10cdef9a
virtual=b'\0'*0x48+raw # parser sees wrapper layout, not a claim about actual filesystem
ownerptr=ctx+0xe0;token=scratch+0x304; w(c.h.STACK,0x20);u.reg_write(UC_ARM_REG_R3,len(raw)+0x100)
rc=x.call(0xa029a7d8,rd(0xa13a23e4),ownerptr,token)
assert rc==0;owner=rd(ownerptr);print('stock owner allocated',hex(owner))
pathname=scratch+0x400;u.mem_write(pathname,b'fixture:bitmaps_us\0')
io=[]
def io_hook(uc,pc,size,data):
 if pc not in (0xa04866d4,0xa0486874,0xa048697c):return
 if pc==0xa04866d4: value=0;io.append(('open',))
 elif pc==0xa0486874:value=len(virtual);io.append(('size',value))
 else:
  off=uc.reg_read(UC_ARM_REG_R0);n=uc.reg_read(UC_ARM_REG_R1);p=uc.reg_read(UC_ARM_REG_R2);dst=uc.reg_read(UC_ARM_REG_R3)
  assert off+n<=len(virtual);uc.mem_write(dst,virtual[off:off+n]);uc.mem_write(p,struct.pack('<I',n));io.append(('read',off,n));value=0
 uc.reg_write(UC_ARM_REG_R0,value);uc.reg_write(UC_ARM_REG_PC,uc.reg_read(UC_ARM_REG_LR))
ioh=u.hook_add(UC_HOOK_CODE,io_hook)
rc=x.call(0xa01c7844,pathname,0,owner)
u.hook_del(ioh)
print('stock parser rc',hex(rc),'io',[(a,*[hex(t) for t in rest]) for a,*rest in io]);assert rc==0
count=rd(owner+0x44); table=rd(owner+0x48);rec=table+0x319*16;hdr=rd(rec+12);print('owner count',count,'record',[hex(rd(rec+i)) for i in (0,4,8,12)],'bitmap',bytes(u.mem_read(hdr,16)).hex())
assert count==0x607 and rd(rec)==0x337b10 and rd(rec+4)==0x73e
bitmap=raw[0x337b10:0x337b10+0x73e];assert bytes(u.mem_read(hdr,12))==bitmap[:12] and rd(hdr+12)==hdr+16
assert bytes(u.mem_read(hdr+16,len(bitmap)-16))==bitmap[16:]

# Component configuration uses verified 0x2ff stock descriptor count.
w(ctx+0xc,0x2ff)
rc=x.call(0xa0200d48,ctx)
print('stock runtime-array init rc',hex(rc),'array',hex(rd(ctx+0xd8)),'count',hex(rd(ctx+0xc)))
assert rc==0 and rd(ctx+0xd8)!=0

# Explicit component input: bind the table returned by unchanged stock init, not a record or geometry.
w(ctx+8,0xa06c5470)
print('layout fixture binding',hex(rd(ctx+8)),'owner',hex(rd(ctx+0xe0)))
seen=[]
def obs(uc,pc,size,data):
 if pc in (0xa0200350,0xa01ffb20,0xa01f9fb8,0xa01fad7c,0xa01fafac,0xa01f969c,0xa0202524):seen.append((hex(pc),hex(uc.reg_read(UC_ARM_REG_R0)),hex(uc.reg_read(UC_ARM_REG_R1)),hex(uc.reg_read(UC_ARM_REG_R2))))
h=u.hook_add(UC_HOOK_CODE,obs)
rc=x.call(0xa0200350,1,0x25d,ctx)
print('stock add rc',hex(rc),'trace',seen)
assert rc==0 and any(v[0]=='0xa01f969c' for v in seen)
outrect=scratch+0x700;u.reg_write(UC_ARM_REG_R3,0)
rc=x.call(0xa0202524,2,0x25d,outrect)
print('stock geometry rc',hex(rc),'xywh',struct.unpack('<4I',bytes(u.mem_read(outrect,16))))
assert rc==0

