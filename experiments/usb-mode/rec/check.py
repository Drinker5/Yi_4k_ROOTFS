"""Offline test of one-shot REC script with real firmware shell and mocked AmbaFS."""
import hashlib
from pathlib import Path
import runpy
import struct
import sys
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_PC, UC_ARM_REG_LR

root = Path(__file__).resolve().parent
script = (root / 'autoexec.ash').read_bytes()
assert hashlib.sha256(script).hexdigest() == 'ad73298e48a8d973fdecdc1730ef42833cb0f1cfe17cad2bef6f7ca3fef855d9'
assert (root / 'mark.txt').read_bytes() == b'YI-REC-01\n'
Shell = runpy.run_path(str(root.parents[2] / 'tools/usb-debug/reboot/test-rtos.py'))['Shell']
OPEN, CLOSE, DMESG = 0xa032e0c8, 0xa032e0d0, 0xa02a6d64
RMDIR, SLEEP, PRINT = 0xa032e258, 0xa03bc320, 0xa1000200
T, CP = 0xa029e1a4, 0xa02a05a4
handle = 0xa1011000
prefix = 'c:\\yirec\\'


class Trial(Shell):
    def hook(self, u, pc, size, data):
        a, b = u.reg_read(UC_ARM_REG_R0), u.reg_read(UC_ARM_REG_R1)
        rc = 0
        if pc == RMDIR:
            assert self.string(a) == prefix + 'once'
            rc = 0 if self.armed else -1
            self.armed = False
        elif pc == SLEEP:
            self.events.append(a)
        elif pc in (T, CP):
            args = [self.string(i) for i in struct.unpack(f'<{a}I', u.mem_read(b, a*4))]
            if pc == CP:
                assert args[:2] == ['cp', prefix+'mark.txt'] and len(args) == 3
                self.events.append(args[2])
            else:
                assert args == ['t','app','msg','0xE2001005','1280','720'], args
                self.events.append('post')
            if self.fail == self.events[-1]:
                rc = -1
        elif pc == OPEN:
            assert (self.string(a), self.string(b)) == (prefix+'trace.log', 'w')
            self.events.append('open')
            rc = 0 if self.fail == 'open' else handle
        elif pc == CLOSE:
            assert a == handle
            self.events.append('close')
        elif pc == DMESG:
            assert a == 512
            self.events.append('dump')
            rc = -1 if self.fail == 'dump' else 0
        elif pc != PRINT:
            raise RuntimeError(hex(pc))
        u.reg_write(UC_ARM_REG_R0, rc & 0xffffffff)
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))


full = [15000,prefix+'before.log','post',prefix+'posted.log',10000,
        prefix+'after.log','open','dump','close']
for fail in (None, full[1], 'post', full[3], full[5], 'open', 'dump'):
    s = Trial(Path(sys.argv[1]))
    for addr in (OPEN,CLOSE,DMESG,CP):
        s.u.hook_add(UC_HOOK_CODE, s.hook, begin=addr, end=addr)
    s.armed, s.fail = True, fail
    for boot in range(2):
        s.events = []
        for line in script.splitlines():
            s.execute(line)
        expected = full
        if fail == 'open':
            expected = full[:-1]
        elif fail not in (None,'dump'):
            expected = full[:full.index(fail)+1]
        if boot:
            expected = [15000]
        assert s.events == expected, (fail,boot,s.events,expected)
    print('PASS',fail,'and disarmed reboot')


# Execute cp from the close calls after a modeled successful data copy.
# Stub only close and the two terminal directory enumeration calls.
from unicorn.arm_const import UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_SP

class CopyTail(Trial):
    def hook(self, u, pc, size, data):
        if pc == CP:
            self.events.append(full[1])
            sp = u.reg_read(UC_ARM_REG_SP) - 0x1140
            saved = [u.reg_read(UC_ARM_REG_R4+i) for i in range(8)]
            saved.append(u.reg_read(UC_ARM_REG_LR))
            u.mem_write(sp+0x111c, struct.pack('<9I', *saved))
            u.reg_write(UC_ARM_REG_SP, sp)
            u.reg_write(UC_ARM_REG_R4, handle)
            u.reg_write(UC_ARM_REG_R5, handle+4)
            u.reg_write(UC_ARM_REG_PC, 0xa02a0488)
        elif pc in (CLOSE, 0xa032e24c):
            self.tail.append(pc)
            u.reg_write(UC_ARM_REG_R0, 0 if pc == CLOSE else 0xffffffff)
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
        else:
            super().hook(u, pc, size, data)

s = CopyTail(Path(sys.argv[1]))
s.armed, s.fail, s.events, s.tail = True, None, [], []
for addr in (CP, CLOSE, 0xa032e24c):
    s.u.hook_add(UC_HOOK_CODE, s.hook, begin=addr, end=addr)
for line in script.splitlines():
    s.execute(line)
assert s.tail == [CLOSE, CLOSE, 0xa032e24c, 0xa032e24c], s.tail
assert s.events == full[:2], s.events
print('PASS REC-01: cp terminal enumeration -1 skips post despite successful closes')
