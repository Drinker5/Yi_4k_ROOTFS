"""Execute exact RTOS memory callback; explicit PA translation fixture, no MMU proof."""
import hashlib, json, struct
from pathlib import Path
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC

root = Path(__file__).parent
raw = Path('F:/TEMP/opencode/yi-handoff-19b-libs/_part_lrtos.a9s').read_bytes()
assert hashlib.sha256(raw).hexdigest() == 'c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141'
saved = json.loads((root/'memory-callback-bytes.json').read_text())['structuredContent']
assert bytes.fromhex(saved['hex']) == raw[0x379224:0x379224+saved['length']]
rows=[]
cases=[(0,0,0),(0,0xA3100000,0x100000),(0,0xA3100000,0x1E000000),(1,0,0)]
# All combinations of the found whole-word writer values, including interleavings.
cases += [(0,base,size) for base in (0,0xA3100000,0xA44CE000)
          for size in (0,0x1E000000,0x1CC32000) if (0,base,size) not in cases]
for kind, reserve_base, reserve_size in cases:
    u=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    u.mem_map(0xA0100000,0x800000); u.mem_write(0xA0100000,raw)
    u.mem_map(0xA19CA000,0x1000)
    u.mem_write(0xA19CA710,struct.pack('<II',reserve_base,reserve_size))
    u.mem_map(0x10000000,0x10000)
    u.reg_write(UC_ARM_REG_R0,kind); u.reg_write(UC_ARM_REG_R1,0x10000000)
    u.reg_write(UC_ARM_REG_SP,0x10008000); u.reg_write(UC_ARM_REG_LR,0x1000F000)
    def hook(uc,pc,size,user):
        if pc==0xA04A3B24:
            uc.reg_write(UC_ARM_REG_R0,(uc.reg_read(UC_ARM_REG_R0)-0xA0000000)&0xFFFFFFFF)
            uc.reg_write(UC_ARM_REG_PC,uc.reg_read(UC_ARM_REG_LR))
        elif pc==0xA02A70EC:
            uc.reg_write(UC_ARM_REG_PC,uc.reg_read(UC_ARM_REG_LR))
    u.hook_add(UC_HOOK_CODE,hook)
    u.emu_start(0xA0479224,0x1000F000,count=1000)
    assert u.reg_read(UC_ARM_REG_PC)==0x1000F000
    va,pa,length=struct.unpack('<III',u.mem_read(0x10000000,12))
    overlap=[hex(p) for p in (0x003D2000,0x003D4000,0x0064E000) if length and pa<p+0x1000 and p<pa+length]
    assert not overlap
    rows.append(dict(kind=kind,reserve_base=hex(reserve_base),reserve_size=hex(reserve_size),va=hex(va),pa=hex(pa),length=hex(length),end=hex(pa+length),overlap=overlap))
result=dict(sha256=hashlib.sha256(raw).hexdigest(),fixtures=['VA-to-PA subtract A0000000','print returns without side effects','reachable writer values from late-setters.md; arbitrary corrupt memory excluded'],rows=rows)
(root/'callback-execution.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result,indent=2))
