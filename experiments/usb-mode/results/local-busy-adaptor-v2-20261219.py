"""Local REC-callsite adaptor, A32 Unicorn only; no firmware patch output."""
from pathlib import Path
import hashlib,struct
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from unicorn.arm_const import *
b=Path(r'F:\TEMP\opencode\yi-rtos-523634af.experimental.a9s').read_bytes()
assert hashlib.sha256(b).hexdigest()=='523634af1198d5929cd7e5542fde6e5e95c16016d26789c72fd21ff56acae4c7' and len(b)==7491432
BASE=0xa0100000; END=0xa2000100; CAVE=0xa2002000; LOCK=0xa03d4ff4; GUARD=0xa03d4fe4

def w(x):return struct.pack('<I',x)
def branch(pc,dest,cond=14,link=False):
 d=dest-pc-8;assert d%4==0 and -(1<<25)<=d<(1<<25)
 return w(cond<<28|0x0a000000|(0x01000000 if link else 0)|((d//4)&0xffffff))
def trial(case,enabled=True):
 u=Uc(UC_ARCH_ARM,UC_MODE_ARM);u.mem_map(BASE,0x2000000);u.mem_write(BASE,b)
 def rd(a):return struct.unpack('<I',u.mem_read(a,4))[0]
 def wr(a,v):u.mem_write(a,w(v))
 # Local callsite only. LR stays identical to original BL a021e658.
 site=0xa03d4edc;assert bytes(u.mem_read(site,4)).hex()=='dd25f9eb'
 if enabled:u.mem_write(site,branch(site,CAVE,link=True))
 # Exact wrapper LDREX, lock branch, STREX, protected call and unlock sequence;
 # busy has no pushed frame. Save r0/r1/r2/r3/ip/flags consistent with original
 # caller's fatal epilogue; protected path returns to original continuation.
 a=CAVE; code=[]
 def emit(x):code.append(w(x))
 def jump(dest,cond=14,link=False):code.append(branch(a+len(code)*4,dest,cond,link))
 emit(0xe304cff4);emit(0xe34ac03d) # movw/movt ip, 0xa03d4ff4
 emit(0xe19c2f9f);emit(0xe3520000); jump(CAVE+0x50,1)
 emit(0xe3e02000);emit(0xe18c3f92);emit(0xe3530000);jump(CAVE+0x50,1)
 emit(0xf57ff05b);emit(0xe92d4010);emit(0xe304ec1c);emit(0xe34ae03d);jump(0xa03d4c40)
 while len(code)<20:emit(0xe1a00000)
 # Original busy: CLREX; MVN r0,0; BX LR; then 4edc continuation
 # and 4d40 CMP; conditional MVN r4,0; exit. Direct same logical path
 # without the poison store; CMP sets same flags as original caller.
 emit(0xf57ff01f);emit(0xe3e00000);emit(0xe304cfc0);emit(0xe34ac03d);emit(0xe3500000);emit(0x13e04000);jump(0xa0128560)
 u.mem_write(CAVE,b''.join(code))
 assert bytes(u.mem_read(0xa021e658,4))==b[0x11e658:0x11e65c]
 assert bytes(u.mem_read(0xa03d4bec,0x54))==b[0x2d4bec:0x2d4c40]
 wr(0xa1055cd4,0xa1800000);wr(0xa0fb334c,0);wr(0xa069b3c4,0)
 stage=['init'];writes=[];create=[];events=[]; snapshots=[]
 def mh(uc,access,addr,size,val,data):
  if addr<GUARD+4 and addr+size>GUARD:writes.append((stage[0],hex(uc.reg_read(UC_ARM_REG_PC)),hex(val)))
 def hook(uc,pc,size,data):
  off=pc-BASE
  if stage[0]=='init' and off==0x135ec:uc.emu_stop();return
  if off in (0x28560,0x2d4ee0):
   snapshots.append((stage[0],hex(off),tuple(uc.reg_read(x) for x in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3,UC_ARM_REG_R4,UC_ARM_REG_R5,UC_ARM_REG_R6,UC_ARM_REG_R7,UC_ARM_REG_R8,UC_ARM_REG_R9,UC_ARM_REG_R10,UC_ARM_REG_R11,UC_ARM_REG_R12,UC_ARM_REG_SP,UC_ARM_REG_LR,UC_ARM_REG_CPSR))))
  if pc==CAVE+24 and case=='strex' and stage[0]=='first':
   events.append(('external-lock-write-before-real-strex',hex(pc)));wr(LOCK,0x76543210)
  if off in (0x1a70ec,0x2bc320,0xe6598,0x11f798,0x11f7c0,0x11e218,0x11d998,0x11e1a0):
   if off==0x11d998:create.append(stage[0])
   uc.reg_write(UC_ARM_REG_R0,0);uc.reg_write(UC_ARM_REG_PC,uc.reg_read(UC_ARM_REG_LR));return
  if off==0x35c19c:
   events.append(('stub-delete-failure',stage[0]));uc.reg_write(UC_ARM_REG_R0,0xffffffff);uc.reg_write(UC_ARM_REG_PC,uc.reg_read(UC_ARM_REG_LR));return
  if pc==CAVE+28:events.append(('strex_result',stage[0],hex(uc.reg_read(UC_ARM_REG_R3)),'lock',hex(rd(LOCK))))
  if pc in (CAVE,CAVE+0x18,CAVE+0x50,0xa03d4c40,0xa03d4d44):events.append((stage[0],hex(pc)))
 u.hook_add(UC_HOOK_CODE,hook);u.hook_add(UC_HOOK_MEM_WRITE,mh,begin=GUARD,end=GUARD+3)
 def go(entry):
  u.reg_write(UC_ARM_REG_SP,0xa200f000);u.reg_write(UC_ARM_REG_LR,END);u.emu_start(entry,END,count=10000)
  assert u.reg_read(UC_ARM_REG_PC) in (END,BASE+0x135ec),hex(u.reg_read(UC_ARM_REG_PC))
 def event():
  for reg,val in [(UC_ARM_REG_R0,0xe2001005),(UC_ARM_REG_R1,1280),(UC_ARM_REG_R2,720)]:u.reg_write(reg,val)
  go(BASE+0x13808);return u.reg_read(UC_ARM_REG_R0)
 go(BASE+0x13594);assert rd(0xa0fb3364)==0xa01282e0 and rd(GUARD)==0
 if case=='busy':wr(LOCK,1)
 if case in ('late','early'):wr(0xa13c8224,0xa1801000);wr(0xa1801000,0 if case=='early' else 0xa1802000)
 stage[0]='first'; first=event();g1=rd(GUARD)
 if case in ('busy','strex'):
  if case=='strex':
   assert rd(LOCK)==0x76543210,hex(rd(LOCK))
   assert ('strex_result','first','0x1','lock','0x76543210') in events,events
  wr(LOCK,0) # external lock owner completion fixture
 stage[0]='retry';second=event();g2=rd(GUARD)
 print(case,'returns',hex(first),hex(second),'guard',hex(g1),hex(g2),'writes',writes,'create',create,'events',events)
 if enabled and case in ('busy','strex'):assert first==0xffffffff and second==0 and g1==g2==0 and create==['retry']
 if enabled and case in ('late','early'):assert first==second==0xffffffff and g1==g2==0xffffffff and len(writes)==1 and not create
 if enabled and case=='success':assert first==second==g1==g2==0 and create==['first','retry']
 return snapshots
for case in ('success','busy','strex','late','early'):trial(case)
old=trial('busy',False);new=trial('busy',True)
assert next(x for x in old if x[1]=='0x28560')==next(x for x in new if x[1]=='0x28560'),(old,new)
print('PASS busy original vs local at epilogue: r0-r12 SP LR CPSR identical; guard intentionally differs')
for case in ('success','late','early'):
 old=trial(case,False);new=trial(case,True)
 assert old==new,(case,old,new)
 print('PASS original vs local continuation and epilogue registers/CPSR',case)
print('PASS local Unicorn prototype only; no deployed raw')
