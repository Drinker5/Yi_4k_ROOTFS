"""Exercise the firmware parser with simulated AmbaFS. No card access."""
from pathlib import Path
import runpy
import struct
import sys
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_PC, UC_ARM_REG_LR

root = Path(__file__).resolve().parent
Shell = runpy.run_path(str(root.parents[2] / 'tools/usb-debug/reboot/test-rtos.py'))['Shell']
OPEN, CLOSE, DMESG = 0xa032e0c8, 0xa032e0d0, 0xa02a6d64
RMDIR, SLEEP, PRINT = 0xa032e258, 0xa03bc320, 0xa1000200
handle = 0xa1011000


class Trace(Shell):
    def hook(self, u, pc, size, data):
        a, b = u.reg_read(UC_ARM_REG_R0), u.reg_read(UC_ARM_REG_R1)
        rc = 0
        if pc == RMDIR:
            self.events.append(self.string(a))
            rc = 0 if self.armed else 0xffffffff
            self.armed = False
        elif pc == SLEEP:
            self.events.append(a)
        elif pc == OPEN:
            self.events.append((self.string(a), self.string(b)))
            rc = 0 if self.fail else handle
        elif pc == CLOSE:
            self.events.append(('close', a))
        elif pc == DMESG:
            self.events.append(('rtos', a))
            rc = self.dump_rc
        elif pc != PRINT:
            raise RuntimeError(hex(pc))
        u.reg_write(UC_ARM_REG_R0, rc)
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))


for armed, fail, dump_rc in [(True, False, 0), (False, False, 0),
                             (True, True, 0), (True, False, 0xffffffff)]:
    s = Trace(Path(sys.argv[1]))
    s.dump_rc = dump_rc
    for addr in (OPEN, CLOSE, DMESG):
        s.u.hook_add(UC_HOOK_CODE, s.hook, begin=addr, end=addr)
    s.armed, s.fail, s.events = armed, fail, []
    for line in (root / 'autoexec.ash').read_bytes().splitlines():
        s.execute(line)
    print(armed, fail, hex(dump_rc), s.events)
    expected = [5000, r'c:\yiframe\once']
    if armed:
        for index, name in enumerate(('before', 'trace')):
            if index:
                expected.append(85000)
            expected.extend([(f'c:\\yiframe\\{name}.log', 'w'), ('rtos', 512)])
            if not fail:
                expected.append(('close', handle))
            if dump_rc:
                break
    if s.events != expected:
        raise ValueError((s.events, expected))
print('PASS: RTOS parser and dmesg dispatch; ring output, sleep and filesystem simulated.')
