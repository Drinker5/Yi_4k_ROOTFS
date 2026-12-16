"""REC-05 offline. Run RTOS shell, read commands, app parser and redirect.
Model AmbaFS, printf formatting, sleeps, event post and eleven RAM fields.
"""
from pathlib import Path
import runpy
import struct
import sys
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                              UC_ARM_REG_R3, UC_ARM_REG_PC, UC_ARM_REG_LR, UC_ARM_REG_FPEXC)

root = Path(__file__).resolve().parent
script = (root / 'autoexec.ash').read_bytes()
assert b'\r' not in script and script.endswith(b'\n')
Shell = runpy.run_path(str(root.parents[2] / 'tools/usb-debug/reboot/test-rtos.py'))['Shell']
OPEN, CLOSE, WRITE = 0xa032e0c8, 0xa032e0d0, 0xa032e0d8
RMDIR, SLEEP, PRINT = 0xa032e258, 0xa03bc320, 0xa1000200
T, POST, FORMAT = 0xa029e1a4, 0xa01e6598, 0xa04ffa84
prefix = 'c:\\yirec5\\'
fields = {
    'manager': (0xA13A211C, 4),
    'object': (0xA13A215C, 4),
    'inner': (0xA19C9EDC, 4),
    'count': (0xA19C6F50, 4),
    'owner': (0xA19C6F54, 4),
    'handle': (0xA13C8224, 4),
    'key': (0xA13C82D8, 4),
    'state': (0xA19C9EC9, 1),
    'flags': (0xA069B3C8, 4),
    'worker': (0xA19C9DD8, 4),
    'depth': (0xA19C9E90, 4),
}
def sample(i):
    return ([6,13,5][i], [0,0xa19c9ed0,0xa13a2200][i], 0xa19c9da8,
            i, 0xa13a20ec, 0xa1010000+i, 0xa19c9ec0, [2,0,3][i],
            i << 20, [3,0,5][i], i)


markers = {'once','posted','early','late'}


class Trial(Shell):
    def __init__(self, fail):
        super().__init__(Path(sys.argv[1]))
        self.u.mem_map(0xa1900000,0x100000)
        self.u.reg_write(UC_ARM_REG_FPEXC,1<<30)
        self.u.mem_write(0xa06f3070,struct.pack('<III',0xa05648c8,0xa01a4f34,0))
        for addr in (OPEN,CLOSE,WRITE,FORMAT,POST):
            self.u.hook_add(UC_HOOK_CODE,self.hook,begin=addr,end=addr)
        for addr,size in fields.values():
            self.u.hook_add(UC_HOOK_MEM_READ,self.read,begin=addr,end=addr+size-1)
            self.u.hook_add(UC_HOOK_MEM_WRITE,self.reject,begin=addr,end=addr+size-1)
        self.dirs = markers.copy() if fail != 'missing' else set()
        self.fail, self.files, self.current = fail, {}, None
        self.reads, self.posts, self.sleeps = [], [], []

    def read(self,u,access,addr,size,value,data):
        self.reads.append((addr,size))

    def reject(self,u,access,addr,size,value,data):
        raise AssertionError(('write',hex(addr)))

    def hook(self,u,pc,size,data):
        a,b,c,d = [u.reg_read(r) for r in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3)]
        rc = 0
        if pc == T:
            return
        if pc == POST:
            assert (a,b,c) == (0xe2001005,1280,720)
            self.posts.append(len(self.reads))
            rc = -1 if self.fail=='post' else 0
        elif pc == RMDIR:
            path = self.string(a)
            name = path[len(prefix):]
            assert path.startswith(prefix) and name in markers
            if name in self.dirs and name != self.fail:
                self.dirs.remove(name)
            else:
                rc = -1
        elif pc == SLEEP:
            self.sleeps.append(a)
            index = [15000,1000,9000].index(a)
            for (addr,n),v in zip(fields.values(),sample(index), strict=True):
                u.mem_write(addr,v.to_bytes(n,'little'))
        elif pc == OPEN:
            path = self.string(a)
            assert path.startswith(prefix) and self.string(b)=='w' and self.current is None
            if self.fail!='open':
                self.current = path[len(prefix):]
                self.files[self.current] = b''
                rc = 0xa1011000
        elif pc == CLOSE:
            assert self.current and a==0xa1011000
            self.current = None
        elif pc == FORMAT:
            fmt = self.string(b)
            if fmt.strip():
                assert fmt in ('0x%08x: 0x%.2x ', '0x%08x: 0x%.8x '), fmt
                fmt %= struct.unpack('<II',u.mem_read(c,8))
            u.mem_write(a,fmt.encode('ascii')+b'\0')
            rc = len(fmt)
        elif pc == WRITE:
            assert self.current and b==1 and d==0xa1011000
            if self.fail!='write':
                self.files[self.current] += bytes(u.mem_read(a,c))
                rc = c
        elif pc not in (PRINT,0xa02a7368):
            raise RuntimeError(hex(pc))
        u.reg_write(UC_ARM_REG_R0,rc & 0xffffffff)
        u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))


for fail in (None,'once','post','posted','early','late','missing','open','write'):
    s = Trial(fail)
    s.u.hook_add(UC_HOOK_CODE,s.hook,begin=0xa02a7368,end=0xa02a7368)
    for boot in range(2):
        for line in script.splitlines():
            s.execute(line)
        assert s.current is None
        assert s.posts == ([] if fail in ('once','missing') else [len(fields)]), (fail,s.posts)
        expected = {}
        reads = []
        for i,gate in enumerate(('once','early','late')):
            if fail in (gate,'missing'):
                continue
            for (name,(addr,n)),v in zip(fields.items(),sample(i), strict=True):
                reads.append((addr,n))
                if fail!='open':
                    expected[f'{name}{i}.log'] = b'' if fail=='write' else f'0x{addr:08x}: 0x{v:0{n*2}x}'.encode()
        assert reads == s.reads, (fail,s.reads)
        assert {k:v.strip() for k,v in s.files.items()} == expected,(fail,boot,s.files)
        assert ('posted' in s.dirs) == (fail in ('once','posted','post'))
    print('PASS',fail,'and second boot')

# AmbaFS is modeled as durable at line boundaries. A real power cut can lose writes.
lines = script.splitlines()
for cut in range(len(lines)+1):
    s = Trial(None)
    s.u.hook_add(UC_HOOK_CODE,s.hook,begin=0xa02a7368,end=0xa02a7368)
    for line in lines[:cut]:
        s.execute(line)
    old = s.files.copy()
    for line in lines:
        s.execute(line)
    assert all(s.files[k] == v for k,v in old.items())
    assert len(s.posts) <= 1
print('PASS',len(lines)+1,'interruptions, persistent directory state')
