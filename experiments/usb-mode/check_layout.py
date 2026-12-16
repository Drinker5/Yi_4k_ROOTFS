"""Measure the emulator overlay only. No bytes are written to disk."""
import sys
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
from pipe_unlock import bound_channel_stop
from stop_ack import CODE, SLOT, install
from pool_transaction import install as install_pool, ENTRY

BASE = 0xa0100000


class Trace:
    def __init__(self, base_image):
        self.u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        self.u.mem_map(BASE, (len(base_image)+4095) & ~4095)
        self.u.mem_write(BASE, base_image)
        self.writes = {}

    def __getattr__(self, key):
        return getattr(self.u, key)

    def mem_write(self, at, data):
        assert at%4==0 and len(data)%4==0
        assert all(at+len(data)<=start or at>=start+len(code)
                   for start,code in self.writes.items())
        self.writes[at]=bytes(data)
        self.u.mem_write(at,data)


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('assertions required')
    raw=Path(sys.argv[1]).read_bytes()
    base=bound_channel_stop(raw)
    trace=Trace(base)
    install(trace,recovery=True,teardown=True,automatic=True,pool_guard=True)
    install_pool(trace,0xa1750000)
    blocks={a:b for a,b in trace.writes.items() if a>=CODE and not SLOT<=a<SLOT+4096}
    sites={a:b for a,b in trace.writes.items() if a<CODE}
    decoder=Cs(CS_ARCH_ARM,CS_MODE_ARM)
    targets=set()
    for addr,data in sites.items():
        assert BASE<=addr<=BASE+len(raw)-4 and len(data)==4
        ins=next(decoder.disasm(data,addr))
        assert ins.mnemonic.startswith('b') and ins.op_str.startswith('#')
        targets.add(int(ins.op_str[1:],0))
    assert targets==set(blocks)-{ENTRY}
    for addr,data in blocks.items():
        assert sum(i.size for i in decoder.disasm(data,addr))==len(data)
    final=trace.mem_read(BASE,len(raw))
    changes={i//4 for i,(a,b) in enumerate(zip(raw,final)) if a!=b}
    print('ARM blocks',len(blocks),'bytes',sum(map(len,blocks.values())))
    print('test bridge bytes',len(blocks[ENTRY+0x800]))
    print('redirects',len(sites),'total changed original ARM words',len(changes))
    print('emulator pages',hex(CODE),hex(ENTRY+4096),'exclusive end')
