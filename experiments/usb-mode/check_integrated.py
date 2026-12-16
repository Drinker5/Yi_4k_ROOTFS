"""Independent checks for the integrated raw section. No emulator import."""
import hashlib
from pathlib import Path
import struct
import sys
from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_GRP_JUMP, CS_GRP_CALL
from capstone.arm import ARM_OP_IMM
from rtos_link import BASE, STATE, REGIONS, integrated, link


def check_placement(raw):
    # Conservative aligned literal, ARM B/BL and nearby MOVW/MOVT scan.
    spans=(*REGIONS,(STATE,STATE+56))
    def check(at,dst):
        assert not any(a<=dst<b for a,b in spans),(hex(at),hex(dst))
    low={}
    for offset,(word,) in enumerate(struct.iter_unpack('<I',raw)):
        at=BASE+4*offset
        check(at,word)
        if word>>25&7==5 and word>>28!=15:
            check(at,at+8+(((word&0xffffff)^0x800000)-0x800000)*4)
        reg=word>>12&15
        imm=(word>>4)&0xf000 | word&4095
        if word>>20&255==0x30:
            low[reg]=(at,imm)
        if word>>20&255==0x34 and reg in low:
            start,lo=low[reg]
            if at-start<=64:
                check(at,(imm<<16)|lo)


def audit(raw):
    check_placement(raw)
    assert 'unicorn' not in sys.modules
    result=integrated(raw)
    section=link(raw,recovery=True,teardown=True,automatic=True,pool_guard=True)
    assert result==section.data and len(result)==len(raw)
    assert result[STATE-BASE:STATE-BASE+56]==struct.pack('<14I',0,0,0,0xa19c9ec0,*([0]*10))
    assert 'unicorn' not in sys.modules
    cs=Cs(CS_ARCH_ARM,CS_MODE_ARM)
    cs.detail=True
    entries=set()
    branches=[]
    for addr,n in section.blocks.values():
        assert any(lo<=addr and addr+n<=hi for lo,hi in REGIONS)
        ins=list(cs.disasm(result[addr-BASE:addr-BASE+n],addr))
        assert len(ins)*4==n
        for i in ins:
            assert '#0xa210' not in i.op_str
            if (i.group(CS_GRP_JUMP) or i.group(CS_GRP_CALL)) and i.operands[-1].type==ARM_OP_IMM:
                dst=i.operands[-1].imm & 0xffffffff
                assert BASE<=dst<BASE+len(raw) and dst%4==0,(hex(i.address),hex(dst))
                if any(lo<=dst<hi for lo,hi in REGIONS):
                    assert any(a<=dst<a+size for a,size in section.blocks.values())
                branches.append(dst)
    for addr,n in section.writes.items():
        if addr==STATE+12 or any(lo<=addr<hi for lo,hi in REGIONS):
            continue
        ins=next(cs.disasm(result[addr-BASE:addr-BASE+n],addr))
        assert n==4 and ins.mnemonic in ('b','bl','beq','bne')
        entries.add(ins.operands[0].imm&0xffffffff)
    assert entries=={a for a,n in section.blocks.values()}
    for invalid in (raw[:-4],result,bytes([raw[0]^1])+raw[1:]):
        try:
            integrated(invalid)
        except ValueError:
            continue
        raise AssertionError('unexpected base accepted')
    print('PASS',len(entries),'hooks',len(branches),'direct transfers',
          sum(n for a,n in section.blocks.values()),'code bytes',hashlib.sha256(result).hexdigest())


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('assertions required')
    audit(Path(sys.argv[1]).read_bytes())
