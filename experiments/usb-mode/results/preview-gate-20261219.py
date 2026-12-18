"""Read-only hash-bound paired A32 gate check; synthetic dependencies, no device."""
from pathlib import Path
import hashlib, struct
from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import *
P=Path(r'F:\TEMP\opencode\yi-rtos-523634af.experimental.a9s')
S=Path(r'F:\TEMP\opencode\yi-stock-fw-extract-e76327547efd4a2db71210b8a6bc2ed5\out\parts\_part_lrtos.a9s')
b=P.read_bytes(); stock=S.read_bytes()
assert hashlib.sha256(b).hexdigest()=='523634af1198d5929cd7e5542fde6e5e95c16016d26789c72fd21ff56acae4c7'
assert hashlib.sha256(stock).hexdigest()=='c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141'
assert len(b)==len(stock)==7491432
print('sha experimental',hashlib.sha256(b).hexdigest(),'stock',hashlib.sha256(stock).hexdigest(),'different bytes',sum(x!=y for x,y in zip(b,stock)))
assert b[0x43e2c4:].startswith(b'rec_connected_cam_uvc_start:')
needle=bytes.fromhex('c4e253a0'); print('literal offsets', [hex(i) for i in range(len(b)) if b.startswith(needle,i)])
md=Cs(CS_ARCH_ARM,CS_MODE_ARM); md.skipdata=True
hits=[]
for x in md.disasm(b,0):
    if x.mnemonic=='movw' and '#0xe2c4' in x.op_str:
        reg=x.op_str.split(',')[0]
        if any(y.mnemonic=='movt' and y.op_str==reg+', #0xa053' for y in md.disasm(b[x.address+4:x.address+36],x.address+4)):
            hits.append(hex(x.address))
print('A32 MOVW/MOVT candidates',hits); assert '0x2a530' in hits
print('table selector 0x49',hex(struct.unpack_from('<I',b,0x282fc+0x49*4)[0]))
print('descriptor',b[0x59b3b0:0x59b3dc].hex(' ',4))
for a,z in [(0x282e0,0x28560),(0x290a8,0x2911c),(0x2a530,0x2a560),(0x99a14,0x99e64),(0x59b3b0,0x59b3dc)]:
 print('range',hex(a),hex(z),'diff',sum(b[i]!=stock[i] for i in range(a,z)))
for name,raw in [('stock',stock),('experimental',b)]:
 for pending,cap in [(0,1),(0,0),(1,0)]:
  u=Uc(UC_ARCH_ARM,UC_MODE_ARM); u.mem_map(0xa0100000,0x800000); u.mem_write(0xa0100000,raw)
  for addr,size in [(0xa0fb3000,0x1000),(0xa1055000,0x1000),(0xa2000000,0x10000),(0xa2010000,0x1000)]:u.mem_map(addr,size)
  def w(addr,v):u.mem_write(addr,struct.pack('<I',v))
  w(0xa03d4fe4,pending);u.mem_write(0xa0fb334c,bytes([cap]));w(0xa1055cd4,0xa2008000)
  u.reg_write(UC_ARM_REG_R1,1280);u.reg_write(UC_ARM_REG_R2,720);u.reg_write(UC_ARM_REG_SP,0xa200f000);u.reg_write(UC_ARM_REG_LR,0xa2000000)
  events=[]
  def hook(uc,pc,size,user):
   off=pc-0xa0100000
   if pc==0xa2000000:uc.emu_stop();return
   if off in (0x1a70ec,0x2bc320,0xe6598,0x11f798,0x11f7c0):
    if off==0xe6598:events.append((uc.reg_read(UC_ARM_REG_R0),uc.reg_read(UC_ARM_REG_R1),uc.reg_read(UC_ARM_REG_R2)))
    uc.reg_write(UC_ARM_REG_R0,0);uc.reg_write(UC_ARM_REG_PC,uc.reg_read(UC_ARM_REG_LR));return
   if off==0x290f4: events.append('start-sequence-reached');uc.emu_stop()
  u.hook_add(UC_HOOK_CODE,hook)
  u.emu_start(0xa01282e0,0xa2000000,count=1000) if False else None
  u.reg_write(UC_ARM_REG_R0,0x49);u.emu_start(0xa01282e0,0xa2000000,count=1000)
  ret=u.reg_read(UC_ARM_REG_R0); pc=u.reg_read(UC_ARM_REG_PC)
  print(name,'pending',pending,'cap',cap,'pc',hex(pc),'r0',hex(ret),'observed',events)
  if pending==1 and cap==0 and name=='experimental':assert ret==0xffffffff and not events
  if cap==1 and (pending==0 or name=='stock'):assert events==[(0xe2001005,1280,720)] and ret==0
  if cap==0 and (pending==0 or name=='stock'):assert events==['start-sequence-reached']
print('PASS: mocked dependencies only; no claim about actual camera state')