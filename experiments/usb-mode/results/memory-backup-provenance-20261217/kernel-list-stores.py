import hashlib,json,struct,sys
from pathlib import Path
from capstone import Cs,CS_ARCH_ARM,CS_MODE_ARM
p=Path(__file__).parent
rtos='--rtos' in sys.argv
source=Path('F:/TEMP/opencode/yi-handoff-19b-libs/_part_lrtos.a9s') if rtos else Path(r'\\wsl.localhost\Ubuntu-22.04\home\gleb\yi-build-stage2\webcam-stop.9wtP94\original\_part_lnx.a9s')
b=source.read_bytes();base=0xa0100000 if rtos else 0x40008000
sha=hashlib.sha256(b).hexdigest()
assert sha==('c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141' if rtos else 'd2a56ebe33f42866466b37b4a8ac29cf79a5c60c035ea776c431567ddeec1f7f')
c=Cs(CS_ARCH_ARM,CS_MODE_ARM);rows=[]
for off in range(0,len(b)-3,4):
 w=struct.unpack_from('<I',b,off)[0]
 if w&0x0f500fff!=0x050003fc or w>>28==15:continue
 ins=list(c.disasm(b[off:off+4],base+off))
 if len(ins)!=1 or not ins[0].mnemonic.startswith('str'):continue
 start=max(0,off-64)
 rows.append(dict(at=hex(off+base),window=[f'{i.address:08x} {i.mnemonic} {i.op_str}' for i in c.disasm(b[start:off+20],base+start)]))
(p/('rtos-list-stores.json' if rtos else 'kernel-list-stores.json')).write_text(json.dumps(dict(sha256=sha,rows=rows),indent=2)+'\n')
print(json.dumps(rows,indent=2))
