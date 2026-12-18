"""Offline-only Unicorn prototype, never writes a firmware image."""
from pathlib import Path
import hashlib,struct
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from unicorn.arm_const import *
def probe_monitor_write():
 q=Uc(UC_ARCH_ARM,UC_MODE_ARM);q.mem_map(0x1000,0x2000)
 q.mem_write(0x1000,bytes.fromhex('9f2f9ce1000052e30020e0e3923f8ce1000053e31eff2fe1'))
 q.mem_write(0x2000,word(0));q.reg_write(UC_ARM_REG_R12,0x2000);q.reg_write(UC_ARM_REG_LR,0x1018)
 obs=[]
 def interference(uc,pc,size,data):
  if pc==0x100c:
   obs.append(('before_strex',uc.reg_read(UC_ARM_REG_R3),hex(struct.unpack('<I',uc.mem_read(0x2000,4))[0])))
   uc.mem_write(0x2000,word(0)) # same-engine write, not a second CPU/IRQ
 q.hook_add(UC_HOOK_CODE,interference)
 q.emu_start(0x1000,0x1018,count=16)
 result=q.reg_read(UC_ARM_REG_R3)
 print('MONITOR_PROBE',obs,'STREX_RESULT',hex(result),'MEM',hex(struct.unpack('<I',q.mem_read(0x2000,4))[0]))
 assert result==0 and obs
b=Path(r'F:\TEMP\opencode\yi-rtos-523634af.experimental.a9s').read_bytes()
assert hashlib.sha256(b).hexdigest()=='523634af1198d5929cd7e5542fde6e5e95c16016d26789c72fd21ff56acae4c7'
BASE=0xa0100000; END=0xa2000100; CAVE=0xa2002000; LOCK=0xa03d4ff4; GUARD=0xa03d4fe4

def word(x):return struct.pack('<I',x)
probe_monitor_write()
def branch(pc,dest,cond=14):
 delta=dest-pc-8
 assert delta%4==0 and -(1<<25)<=delta<(1<<25)
 return word(cond<<28|0x0a000000|((delta//4)&0xffffff))
def run(case):
 u=Uc(UC_ARCH_ARM,UC_MODE_ARM);u.mem_map(BASE,0x2000000);u.mem_write(BASE,b)
 def rd(a):return struct.unpack('<I',u.mem_read(a,4))[0]
 def wr(a,v):u.mem_write(a,word(v))
 def patch(a,old,new):
  assert bytes(u.mem_read(a,4))==bytes.fromhex(old),(hex(a),bytes(u.mem_read(a,4)).hex())
  u.mem_write(a,new)
 # This cave exists only in emulated RAM. No code bytes written to disk.
 busy=CAVE; done=CAVE+0x20; call=CAVE+0x40
 u.mem_write(busy,word(0xe3a01001)+word(0xe3e00000)+word(0xe12fff1e))
 u.mem_write(done,word(0xe3a01000)+word(0xe8bd8010))
 # Preserve Z semantics for original fatal store, never create after nonzero.
 code=word(0xe3500000)+branch(call+4,0xa03d4d50,0)+word(0xe3510001)+branch(call+12,call+24,0)+word(0xe3500000)+branch(call+20,0xa03d4d44)+word(0xe3e04000)+branch(call+28,0xa0128560)
 u.mem_write(call,code)
 patch(0xa03d4c38,'0000e0e3',branch(0xa03d4c38,busy))
 patch(0xa03d4c30,'1080bde8',branch(0xa03d4c30,done))
 patch(0xa03d4d40,'000050e3',branch(0xa03d4d40,call))
 wr(0xa1055cd4,0xa1800000);wr(0xa0fb334c,0);wr(0xa069b3c4,0)
 stage=['init'];events=[];writes=[];create=[];strex=[]
 def mh(uc,access,addr,size,value,data):
  if addr<GUARD+4 and addr+size>GUARD:writes.append((stage[0],hex(uc.reg_read(UC_ARM_REG_PC)),hex(value)))
 def hook(uc,pc,size,data):
  off=pc-BASE
  if stage[0]=='init' and off==0x135ec:uc.emu_stop();return
  if off == 0x2d4c08 and case=='strex_fail' and stage[0]=='first':
   actual=uc.reg_read(UC_ARM_REG_R3)
   mem_after=rd(LOCK)
   strex.append(('post_STREX_pre_CMP',hex(pc),hex(actual),hex(mem_after),'inject=1; restore failed-store semantics (LOCK=0)'))
   uc.reg_write(UC_ARM_REG_R3,1)
   wr(LOCK,0)
  if off in (0x1a70ec,0x2bc320,0xe6598,0x11f798,0x11f7c0,0x11e218,0x11d998,0x11e1a0):
   if off==0x11d998:create.append(stage[0])
   uc.reg_write(UC_ARM_REG_R0,0);uc.reg_write(UC_ARM_REG_PC,uc.reg_read(UC_ARM_REG_LR));return
  if off==0x35c19c and case=='late' and stage[0]=='first':
   # Inject a failure at first real destructive helper after lock acquisition.
   events.append((stage[0],'delete-helper-injected-error',hex(pc)))
   uc.reg_write(UC_ARM_REG_R0,0xffffffff);uc.reg_write(UC_ARM_REG_PC,uc.reg_read(UC_ARM_REG_LR));return
  if off in (0x2d4bf4,0x2d4c04,0x2d4c34,0x2d4c18,0x2d4d44,0x2d4e7c):events.append((stage[0],hex(pc),hex(uc.reg_read(UC_ARM_REG_R0))))
 u.hook_add(UC_HOOK_CODE,hook);u.hook_add(UC_HOOK_MEM_WRITE,mh,begin=GUARD,end=GUARD+3)
 def go(entry):
  u.reg_write(UC_ARM_REG_SP,0xa200f000);u.reg_write(UC_ARM_REG_LR,END);u.emu_start(entry,END,count=10000)
  assert u.reg_read(UC_ARM_REG_PC) in (END,BASE+0x135ec),hex(u.reg_read(UC_ARM_REG_PC))
 def event():
  u.reg_write(UC_ARM_REG_R0,0xe2001005);u.reg_write(UC_ARM_REG_R1,1280);u.reg_write(UC_ARM_REG_R2,720);go(BASE+0x13808);return u.reg_read(UC_ARM_REG_R0)
 go(BASE+0x13594);assert rd(0xa0fb3364)==0xa01282e0 and rd(GUARD)==0
 if case=='busy':wr(LOCK,1)
 if case=='pre_guard':wr(GUARD,0xffffffff)
 if case=='late':wr(0xa13c8224,0xa1801000);wr(0xa1801000,0xa1802000)
 stage[0]='first'; first=event();g1=rd(GUARD)
 if case=='busy':wr(LOCK,0) # external owner completion only; guard untouched
 stage[0]='retry'; second=event();g2=rd(GUARD)
 print(case,'returns',hex(first),hex(second),'guards',hex(g1),hex(g2),'writes',writes,'create',create,'events',events,'strex',strex)
 if case=='busy':assert first==0xffffffff and g1==g2==0 and second==0 and create==['retry']
 if case=='strex_fail':
  assert strex==[('post_STREX_pre_CMP','0xa03d4c08','0x0','0xffffffff','inject=1; restore failed-store semantics (LOCK=0)')]
  assert first==0xffffffff and g1==g2==0 and second==0 and create==['retry']
 if case=='pre_guard':assert first==second==0xffffffff and g1==g2==0xffffffff and not writes and not create
 if case=='late':assert first==second==0xffffffff and g1==g2==0xffffffff and len(writes)==1 and not create
 if case=='success':assert first==second==g1==g2==0 and create==['first','retry']
for c in ('busy','pre_guard','strex_fail','late','success'):run(c)
print('PASS: real ARM after injected post-STREX result; emulator-only')
