"""Verify generated snippets in isolated ARMv7 memory; never load firmware."""
import json
import struct
import sys
from pathlib import Path

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
from unicorn import arm_const as ac


START, STATE, LOSS = 0xA064E4F8, 0xA064E6C0, 0xA064E6FC
SP, LR, FLAGS = 0xB0001000, 0xB1234560, 0xB8000000
REGS = [getattr(ac, f"UC_ARM_REG_R{i}") for i in range(13)]


def verify(folder):
    module = (folder / "module.bin").read_bytes()
    hooks = json.loads((folder / "map.json").read_text())["hooks"]
    assert len(module) == 520
    u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    pages = set()

    def page(address):
        p = address & ~0xfff
        if p not in pages:
            pages.add(p)
            u.mem_map(p, 0x1000)

    def write(address, value):
        page(address)
        u.mem_write(address, struct.pack("<I", value))

    def read(address):
        return struct.unpack("<I", u.mem_read(address, 4))[0]

    page(START)
    page(SP - 4)
    u.mem_write(START, module)
    for key, entry in hooks.items():
        address = int(key, 0)
        page(address)
        u.mem_write(address, bytes.fromhex(entry["new"]))

    def run(site, stop, overrides=None, thumb=False, flags=FLAGS):
        registers = [0x81000000 + i for i in range(13)]
        for i, value in (overrides or {}).items():
            registers[i] = value
        for reg, value in zip(REGS, registers, strict=True):
            u.reg_write(reg, value)
        u.reg_write(ac.UC_ARM_REG_SP, SP)
        u.reg_write(ac.UC_ARM_REG_LR, LR)
        u.reg_write(ac.UC_ARM_REG_CPSR, flags | 0x13)
        page(stop)
        u.emu_start(site | int(thumb), stop, count=100)
        assert u.reg_read(ac.UC_ARM_REG_PC) == stop
        assert u.reg_read(ac.UC_ARM_REG_SP) == SP
        assert u.reg_read(ac.UC_ARM_REG_LR) == LR
        assert bool(u.reg_read(ac.UC_ARM_REG_CPSR) & 0x20) == thumb
        return registers

    cases = (
        (0xA03D4DD4, 0xA03D4E80, 0, {3: 0xfeed0081}, 0xfeed0081, {4: 0xffffffff}),
        (0xA03D4E7C, 0xA03D4E80, 1, {}, 0, {4: 0xffffffff}),
        (0xA01290B8, 0xA012A530, 2, {7: 0xff}, 0xff, {}),
        (0xA03D4ED8, 0xA0128560, 3, {0: 0xdead0001}, 0xdead0001, {}),
        (0xA064E49C, 0xA064E4DC, 4, {}, 1, {0: 1}),
        (0xA064E4AC, 0xA064E4DC, 4, {}, 2, {0: 2}),
        (0xA03D4EE0, 0xA01290FC, 5, {0: 0}, 0, {}),
        (0xA03D4EE0, 0xA01290FC, 5, {0: 0xdead0002}, 0xdead0002, {}),
    )

    def reset():
        u.mem_write(STATE, bytes(32))
        write(STATE, 1)
        write(LOSS, 0)

    for site, stop, slot, inputs, value, effects in cases:
        reset()
        registers = run(site, stop, inputs)
        for i, changed in effects.items():
            registers[i] = changed
        assert [u.reg_read(r) for r in REGS] == registers
        assert u.reg_read(ac.UC_ARM_REG_CPSR) & 0xF8000000 == FLAGS
        assert read(STATE) == 1 and read(LOSS) == 0
        assert read(STATE + 4) == 1 << slot
        assert [read(STATE + 8 + 4*i) for i in range(6)] == [
            value if i == slot else 0 for i in range(6)]
        print(f"PASS {site:08x} -> {stop:08x}: slot={slot} value={value:08x}; ABI")

    for site in (0xA03D4DD4, 0xA01290B8, 0xA03D4ED8, 0xA064E49C, 0xA064E4AC):
        reset()
        run(site, site + 4, flags=FLAGS | 0x40000000)
        assert read(STATE + 4) == read(LOSS) == 0
    print("PASS five untaken branches fall through without observation")

    reset()
    run(0xA03D4EE0, 0xA01290FC, {0: 0xdead0002})
    run(0xA03D4DD4, 0xA03D4E80, {3: 0xdead0002})
    assert read(STATE + 4) == 32 and read(STATE + 28) == 0xdead0002
    print("PASS later sticky guard cannot overwrite first published return")

    reset()
    write(STATE, 4)  # original logger owns the snapshot
    run(0xA03D4DD4, 0xA03D4E80, {3: 1})
    assert read(STATE) == 4 and read(LOSS) == 64 and read(STATE + 4) == 0
    run(0xA064E600, 0xA064E608, {4: STATE}, thumb=True)
    assert read(STATE + 4) == 64 and read(STATE) == 4
    write(STATE, 1)
    run(0xA03D4EE0, 0xA01290FC, {0: 42})
    run(0xA064E600, 0xA064E608, {4: STATE}, thumb=True)
    assert read(STATE + 4) == 96 and read(STATE + 28) == 42
    print("PASS contention flagged; loss-only row and later loss+outcome row")

    reset()
    strex = 0xA064E5A0
    word = bytes(u.mem_read(strex, 4))
    assert word.hex() == "43e800c2"
    # Test memory only: MOV.W r2,#1 injects the visible failed STREX result.
    u.mem_write(strex, bytes.fromhex("4ff00102"))
    u.ctl_remove_cache(START, 0xA064E700)
    run(0xA03D4DD4, 0xA03D4E80, {3: 11})
    u.mem_write(strex, word)
    u.ctl_remove_cache(START, 0xA064E700)
    assert read(STATE) == 1 and read(LOSS) == 64 and read(STATE + 4) == 0
    print("PASS injected observer STREX failure visible without a false outcome")

    write(SP - 32, 0)
    run(0xA064E57C, 0xA029DD3C, {0: SP - 40})
    assert read(SP - 32) == 0xA064E6E4
    print("PASS command descriptor/store and logger veneer rejoin")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
