"""Check only newly assembled snippets. No target firmware is loaded in Unicorn."""
import hashlib
import json
import struct
import sys
from pathlib import Path

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn import arm_const as ac

if not __debug__:
    raise SystemExit("assertions required")

G, H, LOG = 0xA03D4FC0, 0xA13C8224, 0xA064E6C4
MODE, FMT, INIT = 0xA1055CD4, 0xA142FA28, 0xA06D4788
PREF, PIPE, SLOT, SP = 0xB0100000, 0xA19C7004, 0xB0200000, 0xB0300800
LOCK, RELEASE, EXIT = 0xA064E48C, 0xA03D4C1C, 0xA0128560
REG = [getattr(ac, f"UC_ARM_REG_R{i}") for i in range(13)]
LR, PC = ac.UC_ARM_REG_LR, ac.UC_ARM_REG_PC
FAIL = 0xFFFFFFFF


def verify(folder):
    manifest = json.loads((folder / "manifest.json").read_text())
    edits = manifest["edits"]
    # Compare staged bytes statically. Only assembler output from the new
    # snippets goes to the isolated test pages below.
    raw = (folder / "staged.a9s").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == manifest["sha256"]
    parent = bytearray(raw)
    for edit in edits:
        start, end = edit["start"]-0xA0100000, edit["end"]-0xA0100000
        assert raw[start:end].hex() == edit["after"]
        parent[start:end] = bytes.fromhex(edit["before"])
    assert hashlib.sha256(parent).hexdigest() == "b2bf50fcf7e0a903c1ffa248b955f0d6447de564d02dbe8637c1e55d526cf9c6"
    assert raw[0x54e6b4:0x54e6b9] == b"c:\\W\0"
    assert raw[0x54e6c4:0x54e6e0] == bytes(12) + struct.pack("<I", 0x27550002) + bytes(12)
    assert raw[0x441adc:0x441ae2] == b"2755r\0"
    # Check the assumptions on the unchanged lock and ABI joins statically.
    # In particular the lock may clobber r2/r3, but must keep r0 and set ip.
    assert raw[0x54e48c:0x54e4c0].hex() == (
        "f4cf04e33dc04ae39f2f9ce1000052e30e00001a0020e0e3923f8ce1"
        "000053e30a00001a5bf07ff510402de91cec04e33de04ae3")
    assert raw[0x2d4c1c:0x2d4c34].hex() == (
        "f4cf04e33dc04ae30020a0e35bf07ff500208ce51080bde8")
    assert raw[0x2d4ec0:0x2d4ed8].hex() == (
        "08309ce5000053e30500001a14308ce5000050e30040e013")
    assert raw[0x11e3cc:0x11e3d8].hex() == "0500a0e138d08de27080bde8"
    assert raw[0x35c3f0:0x35c3f8].hex() == "0cd08de2f080bde8"
    print("PASS staged bytes, reverse patch, read mode and W profile")
    uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    pages = set()

    def page(addr):
        base = addr & ~4095
        if base not in pages:
            uc.mem_map(base, 4096)
            pages.add(base)

    def write(addr, value):
        page(addr)
        uc.mem_write(addr, struct.pack("<I", value))

    def read(addr):
        return int.from_bytes(uc.mem_read(addr, 4), "little")

    for edit in edits:
        if edit["name"] in ("Build 2755r", "separate SD log", "W layout identifier"):
            continue
        page(edit["start"])
        uc.mem_write(edit["start"], bytes.fromhex(edit["after"]))
    writes = []
    uc.hook_add(UC_HOOK_MEM_WRITE, lambda u, t, a, n, v, _: writes.append((a, n)))
    uc.reg_write(ac.UC_ARM_REG_SP, SP)
    uc.reg_write(REG[8], MODE)

    def run(start, end):
        page(end)
        uc.emu_start(start, end, count=384)
        assert uc.reg_read(PC) == end, (hex(start), hex(uc.reg_read(PC)), hex(end))
        assert uc.reg_read(ac.UC_ARM_REG_SP) == SP
        assert uc.reg_read(REG[8]) == MODE
        assert bool(uc.reg_read(ac.UC_ARM_REG_CPSR) & 32) == (end == 0xA064E51A)

    write(H, 0)
    write(MODE, PREF)
    write(PREF+0x74, 3 << 24)
    write(FMT, 16)
    write(INIT, FAIL)
    write(0xA13C7C40, 0)
    for addr, value in ((H, PIPE), (MODE, 0), (PREF+0x74, 0), (PREF+0x74, 2 << 24),
                        (FMT, 6), (FMT, 0)):
        old = read(addr)
        write(addr, value)
        run(0xA03D2F64, 0xA021E218)
        assert uc.reg_read(LR) == 0xA03D2F68
        write(addr, old)
    assert not writes
    print("PASS 6 normal tail calls (nonempty, no preference, other modes/formats)")
    for site in (0xA064E49C, 0xA064E4AC):
        uc.reg_write(ac.UC_ARM_REG_CPSR, 0x13)
        run(site, 0xA064E4DC)
    uc.reg_write(REG[0], 0)
    run(0xA064E4C0, 0xA03D4C40)
    print("PASS original busy destinations and normal delete dispatch")

    # Lock acquisition/release are boundaries. Supply only their ABI in Python.
    cases = [(None, 0, 33), (INIT, 0, 27), (INIT, 1, 27), (INIT, 0xFFFFFFFE, 27)]
    cases.extend((G+off, 1, 28) for off in (8, 20, 36, 40, 44, 48))
    fields = (
         0x8224, 0x82D8, 0x8210, 0x8228, 0x82A0, 0x826C, 0x828C, 0x8250,
         0x8278, 0x7D20, 0x7D0C, 0x7D28, 0x7C40, 0x7C24, 0x7C80, 0x7D14,
         0x7C8C, 0x7C3C, 0x7C44, 0x7D18, 0x7C30, 0x7D10, 0x7C34, 0x7C2C, 0x7D1C)
    cases.extend((0xA13C0000+off, PIPE, 26 if off == 0x8224 else i)
                 for i, off in enumerate(fields, 1))
    cases.append((H, 0, 1))  # Publish while reading the penultimate field.
    for addr, value, tag in cases:
        writes.clear()
        run(0xA03D2F64, LOCK)
        resume = uc.reg_read(LR)
        assert resume == 0xA064E51B and uc.reg_read(REG[0]) == 1
        if addr:
            old = read(addr)
            write(addr, value)
        if tag == 1:
            hook = uc.hook_add(UC_HOOK_MEM_READ, lambda *_: write(H, PIPE),
                               begin=0xA13C82D8, end=0xA13C82DB)
        uc.reg_write(REG[12], G+52)
        uc.reg_write(LR, RELEASE)
        run(0xA064E4C0, RELEASE)
        assert (uc.reg_read(REG[0]) == 0) == (addr is None)
        if tag == 1:
            uc.hook_del(hook)
        assert writes == [(LOG, 4)] and read(LOG) == tag, (tag, writes, read(LOG))
        uc.reg_write(REG[4], 0)
        run(resume, 0xA03D4E80 if addr else 0xA01290FC)
        assert uc.reg_read(REG[4]) == (FAIL if addr else 0)
        if addr:
            write(addr, old)
    print(f"PASS clean setup and {len(cases)-1} rejections, including publication during scan")

    def record(expected):
        # Model r0=r5 at the shared return, G.token==0 and CMP r0,0.
        assert uc.reg_read(REG[1]) == expected
        uc.reg_write(ac.UC_ARM_REG_CPSR, 0x13)
        run(0xA03D4ED8, EXIT)
        assert read(LOG+4) == expected

    page(PIPE)
    for holder, obj, flag, expected in ((0, 0, 0, 1), (PIPE, 0, 0, 1),
                                        (PIPE, PIPE, 0, 0x300), (PIPE, PIPE, 1, None)):
        write(PIPE, obj)
        write(PIPE+4, flag << 16)
        uc.reg_write(REG[0], holder)
        uc.reg_write(REG[1], 0xC0000000)
        if expected:
            run(0xA03D4E84, 0xA021E3CC)
            assert uc.reg_read(REG[5]) == FAIL
            record(expected)
        else:
            run(0xA03D4E84, 0xA045C32C)
            assert uc.reg_read(REG[0]) == PIPE and uc.reg_read(REG[1]) == 0xC0000000
            assert uc.reg_read(LR) == 0xA03D4EAC
    uc.reg_write(REG[0], 0)
    run(0xA03D4EAC, 0xA021E294)
    for tag in (0xA19C7250, 0xA19C9EC0, 0xA19CA010, 0xA19CA160, 2, 255, 0xC0000000):
        if tag < 0xC0000000:
            if tag > 255:
                write(SLOT, tag)
                uc.reg_write(REG[7], SLOT)
                uc.reg_write(ac.UC_ARM_REG_CPSR, 0x13)
                run(0xA03D4D5C, 0xA045C470)
            else:
                uc.reg_write(REG[5], tag)
            # Model the unlock preserving r5, then the original POP.
            run(0xA045C478, 0xA045C3F0)
            assert uc.reg_read(REG[0]) == FAIL
        else:
            uc.reg_write(REG[1], tag)
            uc.reg_write(REG[0], FAIL)
        run(0xA03D4EAC, 0xA021E3CC)
        assert uc.reg_read(REG[5]) == FAIL
        record(tag)
    run(0xA021E3C8, 0xA02A70EC)
    run(uc.reg_read(LR), 0xA021E3CC)
    record(0x400)
    print("PASS stop guards, active success, auxiliary/video failures, invalid mode/add and cleanup")
    for result in (0, FAIL):
        uc.reg_write(REG[0], result)
        run(0xA03D2CEC, 0xA03D2CF0)
        assert read(LOG+8) == result | 0x100
        assert bool(uc.reg_read(ac.UC_ARM_REG_CPSR) & (1 << 30)) == (result == 0)
    uc.reg_write(REG[0], SLOT)
    run(0xA029DD38, 0xA029DD3C)
    assert read(SLOT+8) == 0xA064E6E4
    assert set(writes) <= {(LOG, 4), (LOG+4, 4), (LOG+8, 4), (SLOT+8, 4)}
    print("PASS start result/flags, Shell descriptor and write bounds")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
