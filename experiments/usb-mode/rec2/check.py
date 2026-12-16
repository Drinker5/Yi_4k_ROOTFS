"""REC-02 offline. Real parser and t/app handlers, simulated storage and queue."""
from pathlib import Path
import runpy
import struct
import sys
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_PC, UC_ARM_REG_LR

root = Path(__file__).resolve().parent
script = (root / 'autoexec.ash').read_bytes()
assert b'\r' not in script and script.endswith(b'\n')
Shell = runpy.run_path(str(root.parents[2] / 'tools/usb-debug/reboot/test-rtos.py'))['Shell']
OPEN, CLOSE, DMESG = 0xa032e0c8, 0xa032e0d0, 0xa02a6d64
RMDIR, SLEEP, PRINT = 0xa032e258, 0xa03bc320, 0xa1000200
T, POST = 0xa029e1a4, 0xa01e6598
prefix = 'c:\\yirec2\\'


class Trial(Shell):
    def hook(self, u, pc, size, data):
        a, b, c = [u.reg_read(reg) for reg in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2)]
        rc = 0
        if pc == T:
            return  # run actual command dispatch
        if pc == POST:
            assert (a,b,c) == (0xe2001005,1280,720)
            self.events.append('post')
            rc = -1 if self.fail == 'post' else 0
        elif pc == RMDIR:
            path = self.string(a)
            assert path.startswith(prefix)
            name = path[len(prefix):]
            assert name in ('once','posted','after')
            if name in self.dirs and name != self.fail:
                self.dirs.remove(name)
                self.events.append(name)
            else:
                rc = -1
        elif pc == SLEEP:
            self.events.append(a)
        elif pc == OPEN:
            assert (self.string(a),self.string(b)) == (prefix+'trace.log','w')
            self.events.append('open')
            rc = 0 if self.fail == 'open' else 0xa1011000
        elif pc == CLOSE:
            self.events.append('close')
        elif pc == DMESG:
            assert a == 512
            self.events.append('dump')
            rc = -1 if self.fail == 'dump' else 0
        elif pc != PRINT:
            raise RuntimeError(hex(pc))
        u.reg_write(UC_ARM_REG_R0,rc & 0xffffffff)
        u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))


for fail in (None,'once','post','posted','after','open','dump','missing'):
    s = Trial(Path(sys.argv[1]))
    for addr in (OPEN,CLOSE,DMESG,POST):
        s.u.hook_add(UC_HOOK_CODE,s.hook,begin=addr,end=addr)
    s.u.mem_write(0xa06f3070,struct.pack('<III',0xa05648c8,0xa01a4f34,0))
    s.dirs = {'once','posted','after'} if fail != 'missing' else set()
    s.fail = fail
    for boot in range(2):
        s.events = []
        for line in script.splitlines():
            s.execute(line)
        expected = [15000]
        if not boot and fail not in ('once','missing'):
            expected.extend(['once','post'])
            if fail not in ('post','posted'):
                expected.append('posted')
        expected.append(10000)
        if not boot and fail not in ('after','missing'):
            expected.extend(['after','open','dump'])
            if fail != 'open':
                expected.append('close')
        assert s.events == expected, (fail,boot,s.events,expected)
    print('PASS',fail,'and second boot')
