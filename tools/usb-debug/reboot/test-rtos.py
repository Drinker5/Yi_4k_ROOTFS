"""Run the v1.10.52 AmbaShell parser offline. No USB or physical card access."""
import hashlib
from pathlib import Path
import struct
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_PC, UC_ARM_REG_SP, UC_ARM_REG_LR


BASE = 0xa0100000
LINE = 0xa1000000
PRINT = LINE + 512
EXIT = PRINT + 4


class Shell:
    def __init__(self, path):
        image = path.read_bytes()
        if hashlib.sha256(image).hexdigest() != "c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141":
            raise ValueError("expected psolyca v1.10.52 _part_lrtos.a9s")
        u = self.u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        u.mem_map(BASE, 0x1500000)
        u.mem_write(BASE, image)
        u.mem_write(0xa06f3068, struct.pack("<I", PRINT))
        for pc in range(0xa06f2ea0, 0xa06f305c, 12):
            u.mem_write(pc + 8, struct.pack("<I", pc + 12))
        for pc in (PRINT, 0xa0222ed4, 0xa029e1a4, 0xa032e258, 0xa03bc320):
            u.hook_add(UC_HOOK_CODE, self.hook, begin=pc, end=pc)

    def string(self, a):
        return bytes(self.u.mem_read(a, 256)).split(b"\0", 1)[0].decode("ascii")

    def hook(self, u, pc, size, data):
        n = u.reg_read(UC_ARM_REG_R0)
        result = 0
        if pc == 0xa0222ed4:  # RTOS sync/reset entry; never execute the reset.
            self.calls += 1
            u.emu_stop()
            return
        if pc == 0xa029e1a4:  # t: check arguments, simulate Linux RPC separately.
            args = u.reg_read(UC_ARM_REG_R1)
            argv = [self.string(i) for i in struct.unpack(f'<{n}I', u.mem_read(args, n * 4))]
            assert argv[:5] == ["t", "ipc", "rpc", "clnt", "exec2"], argv
            action = "prepare" if not self.invoked else self.mode
            assert len(argv) == 6 and argv[5] == f"sh /tmp/fuse_d/yi18/observe.sh {action} &", argv
            self.invoked += 1
        elif pc == 0xa032e258:  # AmbaFS rmdir, only an existing empty dir succeeds
            name = self.string(n)
            assert name in (r"c:\yi18\once", r"c:\yi18\once\go"), name
            short = name.split("\\")[-1]
            self.attempt += 1
            if (self.attempt != self.fail and short in self.dirs and
                    (short == "go" or "go" not in self.dirs)):
                self.dirs.remove(short)
                self.cuts.append(self.dirs.copy())
            else:
                result = 0xffffffff
        elif pc == 0xa03bc320:
            self.elapsed += n
            if self.elapsed == 5000 and self.prepare:
                assert not self.dirs and self.invoked == 1
                self.dirs.add("once")
                self.cuts.append(self.dirs.copy())
            if self.elapsed == 110000:
                # observe.sh publishes the parent and child in separate operations.
                for name in self.signal:
                    self.dirs.add(name)
                    self.cuts.append(self.dirs.copy())
        elif pc == PRINT:
            assert self.string(n).startswith("rebooting"), self.string(n)
        u.reg_write(UC_ARM_REG_R0, result)
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))

    def execute(self, line):
        u = self.u
        assert 0 < len(line) < 255
        u.mem_write(LINE, line + b"\0")
        u.reg_write(UC_ARM_REG_R0, LINE)
        u.reg_write(UC_ARM_REG_SP, LINE + 0x10000)
        u.reg_write(UC_ARM_REG_LR, EXIT)
        u.emu_start(0xa029ccb8, EXIT, count=200000)
        assert u.reg_read(UC_ARM_REG_PC) in (EXIT, 0xa0222ed4)

    def run(self, script, dirs, signal, expected, fail=0, prepare=False):
        self.dirs = set(dirs)
        self.prepare = prepare
        self.fail = fail
        self.attempt = 0
        self.cuts = [self.dirs.copy()]
        self.mode = "before" if (prepare or self.dirs == {"once"}) and fail != 1 else "after"
        self.signal = signal
        self.calls = self.invoked = self.elapsed = 0
        for line in script.splitlines():
            self.execute(line)
            if self.calls:
                break
        print(f"{dirs=} {signal=} {fail=}: RPC={self.mode} ticks={self.elapsed} sync/reset={self.calls}")
        assert self.invoked == 2 and self.calls == expected
        if expected:
            assert self.elapsed == 112000 and not self.dirs
        elif self.mode == "after":
            assert self.elapsed == 5000
        return self.cuts


if __name__ == "__main__":
    shell = Shell(Path(sys.argv[1]))
    script = Path(sys.argv[2]).read_bytes()
    assert script.endswith(b"\n") and b"\r" not in script
    full = ["once", "go"]
    cuts = shell.run(script, [], full, 1, prepare=True)
    shell.run(script, [], [], 0, prepare=True)
    shell.run(script, [], full, 0)  # Absent or late preparation.
    for snapshot in cuts:
        # Restart at each mutation boundary without another PC request.
        shell.run(script, snapshot, [], 0)
    shell.run(script, ["once"], ["once"], 0)
    for failure in (1, 2, 3):
        state = shell.run(script, ["once"], full, 0, failure)[-1]
        shell.run(script, state, [], 0)
