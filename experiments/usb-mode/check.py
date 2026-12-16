"""Run the actual v1.10.52 USB mode handler offline. No device I/O."""
import hashlib
from pathlib import Path
import struct
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                               UC_ARM_REG_LR, UC_ARM_REG_SP, UC_ARM_REG_PC)

ROOT = Path(__file__).resolve().parent
RAW = Path(sys.argv[1]).read_bytes()
if hashlib.sha256(RAW).hexdigest() != 'c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141':
    raise ValueError('Wrong RTOS image')
BASE, HANDLER, SAVE = 0xA0100000, 0xA01A8E88, 0xA018C6D8
CFG, ARGV, PRINT, END = 0x200000, 0x201000, 0x202000, 0x203000


def run(arg, initial, save_rc):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(BASE, (len(RAW) + 4095) & ~4095)
    cpu.mem_write(BASE, RAW)
    cpu.mem_map(0xA1055000, 4096)
    cpu.mem_map(CFG, 0x10000)
    cpu.mem_write(0xA1055CD4, struct.pack('<I', CFG))
    cpu.mem_write(CFG + 0x77, bytes([initial]))
    cpu.mem_write(ARGV, struct.pack('<I', ARGV + 16))
    cpu.mem_write(ARGV + 16, arg + b'\0')
    calls = []

    def stub(uc, pc, size, data):
        if pc == SAVE:
            calls.append(uc.mem_read(CFG + 0x77, 1)[0])
            uc.reg_write(UC_ARM_REG_R0, save_rc)
        uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

    for pc in (SAVE, PRINT):
        cpu.hook_add(UC_HOOK_CODE, stub, begin=pc, end=pc)
    for reg, val in ((UC_ARM_REG_R0, int(bool(arg))), (UC_ARM_REG_R1, ARGV),
                     (UC_ARM_REG_R2, PRINT), (UC_ARM_REG_LR, END),
                     (UC_ARM_REG_SP, CFG + 0xF000)):
        cpu.reg_write(reg, val)
    cpu.emu_start(HANDLER, END, count=5000)
    if cpu.reg_read(UC_ARM_REG_PC) != END:
        raise RuntimeError('Handler did not return')
    return cpu.mem_read(CFG + 0x77, 1)[0], calls, cpu.reg_read(UC_ARM_REG_R0)


for mode, start, target in [('uvc', 0, 3), ('msc', 3, 0)]:
    path = ROOT / mode
    script = (path / 'autoexec.ash').read_bytes()
    prefix = 'c:\\yi' + mode
    expected = ('sleep 5000\n' + f'rmdir {prefix}\\once\n'
                f'if $?; then t ants usb_mode {mode}; else false; fi\n'
                f'if $?; then cp {prefix}\\mark.txt {prefix}\\result.log; fi\n')
    if script != expected.encode('ascii') or not (path / ('yi' + mode) / 'mark.txt').is_file():
        raise ValueError(path)
    arg = script.split(b'usb_mode ')[1].split(b';')[0]
    for initial in (start, target):
        for rc in (0, 0xFFFFFFFF):
            actual = run(arg, initial, rc)
            if actual != (target, [target], 0):
                raise ValueError(actual)
            print(mode, initial, hex(rc), actual)
for arg, rc in [(b'', 0xFFFFFFFF), (b'invalid', 0xFFFFFFFE)]:
    if run(arg, 3, 0) != (3, [], rc):
        raise ValueError(arg)
print('PASS: script bytes and handler only. Save and print stubbed. Shell and hardware not run.')

# Reuse the project's firmware parser with isolated AmbaFS and command boundaries.
import runpy
Shell = runpy.run_path(str(ROOT.parents[1] / 'tools/usb-debug/reboot/test-rtos.py'))['Shell']


class ModeShell(Shell):
    def __init__(self):
        super().__init__(Path(sys.argv[1]))
        self.u.hook_add(UC_HOOK_CODE, self.hook, begin=0xA02A05A4, end=0xA02A05A4)

    def hook(self, u, pc, size, data):
        n = u.reg_read(UC_ARM_REG_R0)
        rc = 0
        if pc == 0xA032E258:
            self.trace.append(self.string(n))
            rc = 0 if self.armed else 0xFFFFFFFF
            self.armed = False
        elif pc in (0xA029E1A4, 0xA02A05A4):
            argv = u.reg_read(UC_ARM_REG_R1)
            self.trace.append([self.string(i) for i in struct.unpack(f'<{n}I', u.mem_read(argv, n*4))])
            if pc == 0xA029E1A4:
                rc = self.command_rc
        elif pc == 0xA03BC320:
            self.trace.append(n)
        elif pc == 0xA0222ED4:
            raise RuntimeError('Unexpected reboot')
        u.reg_write(UC_ARM_REG_R0, rc)
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))


for mode in ('uvc', 'msc'):
    script = (ROOT / mode / 'autoexec.ash').read_bytes()
    prefix = 'c:\\yi' + mode
    shell = ModeShell()
    for armed, rc in [(False, 0), (True, 0), (False, 0), (True, 0xFFFFFFFF)]:
        shell.armed, shell.command_rc, shell.trace = armed, rc, []
        for line in script.splitlines():
            shell.execute(line)
        expected = [5000, prefix + '\\once']
        if armed:
            expected.append(['t', 'ants', 'usb_mode', mode])
            if not rc:
                expected.append(['cp', prefix + '\\mark.txt', prefix + '\\result.log'])
        if shell.trace != expected or shell.armed:
            raise ValueError((expected, shell.trace))
print('PASS: RTOS parser, simulated rmdir, t, cp and delay. No device I/O.')

# Two boots, no second delivery via Files. Model nonempty directory semantics.
from tempfile import TemporaryDirectory


class ReturnShell(ModeShell):
    def hook(self, u, pc, size, data):
        if pc == 0xA032E258:
            name = self.string(u.reg_read(UC_ARM_REG_R0))
            allowed = {r'c:\yiusb\restore': self.parent,
                       r'c:\yiusb\restore\uvc': self.parent / 'uvc'}
            try:
                allowed[name].rmdir()
                rc = 0
            except OSError:
                rc = 0xFFFFFFFF
            u.reg_write(UC_ARM_REG_R0, rc)
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
            return
        super().hook(u, pc, size, data)


script = (ROOT / 'roundtrip/autoexec.ash').read_bytes()
if hashlib.sha256(script).hexdigest() != '42c2da529642a93a0197655ea91880f02057cf5a12503512d249c5a43cc952e2':
    raise ValueError('roundtrip script changed')
for cut in range(8):
    with TemporaryDirectory() as tmp:
        parent = Path(tmp) / 'restore'
        (parent / 'uvc').mkdir(parents=True)
        for boot, limit in enumerate([cut, 7, 7, 7]):
            shell = ReturnShell()
            shell.parent, shell.command_rc, shell.trace = parent, 0, []
            for line in script.splitlines()[:limit]:
                shell.execute(line)
            changes = [a[-1] for a in shell.trace if isinstance(a, list) and a[0] == 't']
            expected = (['uvc'] if limit >= 6 else []) if boot == 0 else (
                ['uvc'] if cut < 5 and boot == 1 else
                ['msc'] if boot == (2 if cut < 5 else 1) else [])
            if changes != expected:
                raise ValueError((cut, boot, shell.trace, expected))
        if parent.exists():
            raise ValueError('restore marker left behind')
print('PASS: 32 modeled boots with Windows directory operations, no real AmbaFS.')
