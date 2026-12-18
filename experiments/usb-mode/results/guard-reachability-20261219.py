"""Paired exact firmware A32 REC init and two E2001005 deliveries; no device."""
from pathlib import Path
import hashlib,struct
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from unicorn.arm_const import *
P=Path(r'F:\TEMP\opencode\yi-rtos-523634af.experimental.a9s')
S=Path(r'F:\TEMP\opencode\yi-stock-fw-extract-e76327547efd4a2db71210b8a6bc2ed5\out\parts\_part_lrtos.a9s')
images=[('stock',S,'c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141'),('experimental',P,'523634af1198d5929cd7e5542fde6e5e95c16016d26789c72fd21ff56acae4c7')]
BASE=0xa0100000; END=0xa2000100; GUARD=0xa03d4fe4; BUDGET=10000
for name,path,sha in images:
 raw=path.read_bytes();assert hashlib.sha256(raw).hexdigest()==sha and len(raw)==7491432
 for fail in (False,True):
  u=Uc(UC_ARCH_ARM,UC_MODE_ARM);u.mem_map(BASE,0x2000000);u.mem_write(BASE,raw)
  def put(addr,value):u.mem_write(addr,struct.pack('<I',value))
  def get(addr):return struct.unpack('<I',u.mem_read(addr,4))[0]
  # Synthetic platform data; guard never initialized via Python.
  put(0xa1055cd4,0xa1800000);put(0xa0fb334c,0);put(0xa069b3c4,0)
  seq=[]; stage=['init']; stubs=[]; writers=[]
  def mem(uc,access,addr,size,val,data):
   if addr<GUARD+4 and addr+size>GUARD:
    row=(stage[0],hex(uc.reg_read(UC_ARM_REG_PC)),size,hex(val),hex(uc.reg_read(UC_ARM_REG_R0)))
    writers.append(row);seq.append(('ARM_WRITE',)+row)
  u.hook_add(UC_HOOK_MEM_WRITE,mem,begin=GUARD,end=GUARD+3)
  def hook(uc,pc,size,data):
   off=pc-BASE
   if pc==END:uc.emu_stop();return
   if stage[0]=='init' and off==0x135ec:uc.emu_stop();return
   if off in (0x1a70ec,0x2bc320,0xe6598,0x11f798,0x11f7c0,0x11e218,0x11e658,0x11d998,0x11e1a0):
    status=0xffffffff if off==0x11e658 and fail and stage[0]=='first' else 0
    stubs.append((stage[0],hex(off),hex(status)));seq.append(('STUB',stage[0],hex(off),hex(status)))
    uc.reg_write(UC_ARM_REG_R0,status);uc.reg_write(UC_ARM_REG_PC,uc.reg_read(UC_ARM_REG_LR));return
   if off in (0x13808,0x15d84,0x282e0,0x290a8,0x290f4,0x290f8,0x290fc,0x29100,0x2d4d48,0x2d2e94,0x2d4e7c,0x28560):
    seq.append(('ARM',stage[0],hex(off),'r0='+hex(uc.reg_read(UC_ARM_REG_R0)),'guard='+hex(get(GUARD))))
  u.hook_add(UC_HOOK_CODE,hook)
  def run(addr):
   u.reg_write(UC_ARM_REG_SP,0xa200f000);u.reg_write(UC_ARM_REG_LR,END)
   u.emu_start(BASE+addr,END,count=BUDGET)
   pc=u.reg_read(UC_ARM_REG_PC)
   if pc not in (END,BASE+0x135ec):raise RuntimeError('first unsupported pc='+hex(pc))
  print('\nCASE',name,'failure=',fail,'sha=',sha,'guard image=',hex(get(GUARD)))
  try:
   run(0x13594)
   assert get(0xa0fb3364)==0xa01282e0
   seq.append(('INIT_ARM_STOP',hex(u.reg_read(UC_ARM_REG_PC)), 'handler='+hex(get(0xa0fb3364))))
   for stage[0] in ('first','retry'):
    u.reg_write(UC_ARM_REG_R0,0xe2001005);u.reg_write(UC_ARM_REG_R1,1280);u.reg_write(UC_ARM_REG_R2,720)
    run(0x13808)
    seq.append(('RETURN',stage[0],hex(u.reg_read(UC_ARM_REG_R0)),'guard='+hex(get(GUARD))))
  except Exception as e:seq.append(('STOP_UNSUPPORTED',type(e).__name__,str(e),'pc='+hex(u.reg_read(UC_ARM_REG_PC))))
  for item in seq:print(*item)
  print('WRITES',len(writers),'FINAL',hex(get(GUARD)))
  returns=[x for x in seq if x[0]=='RETURN']
  assert len(returns)==2 and not any(x[0]=='STOP_UNSUPPORTED' for x in seq)
  if name=='experimental' and fail:
   assert len(writers)==1 and writers[0][1]=='0xa03d4d44' and get(GUARD)==0xffffffff
   assert returns[0][2]==returns[1][2]=='0xffffffff'
  else: assert len(writers)==0 and get(GUARD)==0 and all(x[2]=='0x0' for x in returns)
