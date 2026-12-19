"""Offline RTOS section linker. No package output or device access."""
import hashlib
import re
from pathlib import Path
from keystone import Ks, KS_ARCH_ARM, KS_MODE_ARM
from pipe_unlock import bound_channel_stop
from stop_ack import install

BASE = 0xa0100000
# Leave the entire vector save/restore page and both dispatch arrays untouched.
REGIONS = ((0xa03d2800,0xa03d3000),(0xa03d4900,0xa03d4970),
           (0xa03d4990,0xa03d4b10),(0xa03d4b30,0xa03d4d70),
           (0xa03d4da0,0xa03d4f80),(0xa064e400,0xa064e700))
STATE = 0xa03d4fc0
# Fixed ownership boundaries: the local-busy adaptor is installed by the
# separate 2749r builder; neither this linker's generic allocator nor arbitrary
# writes may consume it or the proposed diagnostic reservations.
BUSY_ADAPTOR = (0xa064e48c, 0xa064e4f8)
DIAG_CODE = (0xa064e4f8, 0xa064e600)
DIAG_STATE = (0xa064e600, 0xa064e700)
RESERVED = (BUSY_ADAPTOR, DIAG_CODE, DIAG_STATE)


class Section:
    slot = STATE

    def __init__(self, base):
        self.data = bytearray(base)
        self.writes = {}
        self.blocks = {}
        self.ks = Ks(KS_ARCH_ARM, KS_MODE_ARM)
        self.cursor = [lo for lo,hi in REGIONS]
        for lo,hi in (*REGIONS,(STATE,STATE+56)):
            if self.data[lo-BASE:hi-BASE] != bytes(hi-lo):
                raise ValueError('occupied region')
        for i, (lo, hi) in enumerate(RESERVED):
            if lo % 4 or hi % 4 or lo >= hi:
                raise ValueError('invalid reservation')
            if not any(start <= lo and hi <= end for start, end in REGIONS):
                raise ValueError('reservation outside region')
            if any(lo < other_hi and other_lo < hi
                   for other_lo, other_hi in RESERVED[:i]):
                raise ValueError('overlapping reservations')

    def mem_write(self, at, data):
        if at%4 or not data or len(data)%4 or not BASE <= at <= BASE+len(self.data)-len(data):
            raise ValueError('bad write range')
        if any(at < hi and lo < at+len(data) for lo,hi in RESERVED):
            raise ValueError('write overlaps reservation')
        if any(at < a+n and a < at+len(data) for a,n in self.writes.items()):
            raise ValueError('overlap')
        self.writes[at] = len(data)
        self.data[at-BASE:at-BASE+len(data)] = data

    def redirect(self, index, at, source, op='b'):
        from queue_guard import wrap
        source = wrap(at, source, getattr(self, 'drop_ref', None))
        if index in self.blocks:
            raise ValueError('duplicate index')
        source = re.sub(r'movw ip,\s*#0x1000\s+movt ip,\s*#0xa210',
                        f'movw ip,#{STATE&65535}\nmovt ip,#{STATE>>16}',source)
        if '0xa210' in source:
            raise ValueError('unresolved emulator address')
        for i,(_,end) in enumerate(REGIONS):
            dest = self.cursor[i]
            body = bytes(self.ks.asm(source,dest)[0])
            if dest+len(body)>end:
                continue
            if any(dest < hi and lo < dest+len(body) for lo,hi in RESERVED):
                continue
            branch = bytes(self.ks.asm(f'{op} 0x{dest:x}',at)[0])
            word = int.from_bytes(branch,'little')
            if len(branch)!=4 or at+8+(((word&0xffffff)^0x800000)-0x800000)*4!=dest:
                raise ValueError('invalid branch')
            self.mem_write(dest,body)
            self.mem_write(at,branch)
            self.cursor[i] += len(body)
            self.blocks[index]=(dest,len(body))
            return
        raise ValueError('no room')


def integrated(raw):
    """Return a raw RTOS section only, with every integration hook enabled."""
    s=link(raw,recovery=True,teardown=True,automatic=True,pool_guard=True)
    if set(s.blocks)!=set(range(52)) or len(s.data)!=len(raw):
        raise ValueError('incomplete link')
    if s.data[0x2d3000:0x2d4040]!=raw[0x2d3000:0x2d4040]:
        raise ValueError('vector or dispatch table changed')
    return bytes(s.data)


def link(raw, **options):
    section=Section(bound_channel_stop(raw))
    if options.get("automatic") and options.get("pool_guard"):
        from native_retry import install_native
        install_native(section)
    from queue_guard import install_queue
    install_queue(section)
    install(section,layout=section,**options)
    from reconfigure_guard import install_reconfigure
    install_reconfigure(section)
    from release_callers import install_callers
    install_callers(section)
    return section


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('base',type=Path)
    parser.add_argument('--section',type=Path,help='write a new experimental raw section')
    args=parser.parse_args()
    result=integrated(args.base.read_bytes())
    if args.section:
        with args.section.open('xb') as f:
            f.write(result)
        if args.section.read_bytes()!=result:
            raise OSError('section readback mismatch')
    print(len(result),hashlib.sha256(result).hexdigest())
