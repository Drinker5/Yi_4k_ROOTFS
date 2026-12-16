import json,struct
from pathlib import Path
data=Path('F:/TEMP/opencode/yi-handoff-19b-libs/_part_lrtos.a9s').read_bytes()
low={};found=[]
for off in range(0,len(data)-3,4):
 word=struct.unpack_from('<I',data,off)[0]
 if word&0x0f000000==0x0b000000:
  delta=word&0xffffff
  if delta&0x800000:delta-=0x1000000
  if off+8+delta*4==0xe6714:found.append(['call-setter',hex(off)])
 reg=(word>>12)&15
 imm=((word>>4)&0xf000)|(word&0xfff)
 if word&0x0ff00000==0x03000000:low[reg]=(off,imm)
 elif word&0x0ff00000==0x03400000 and reg in low:
  start,value=low[reg];value|=imm<<16
  if off-start<=64 and 0xa13a23c0<=value<=0xa13a23f0:found.append([hex(start),hex(off),hex(value)])
Path(__file__).with_name('mode-global-refs.json').write_text(json.dumps(found,indent=2))
print(json.dumps([x for x in found if x[0]=='call-setter' or x[-1] in ['0xa13a23e0','0xa13a23ec']],indent=2))
