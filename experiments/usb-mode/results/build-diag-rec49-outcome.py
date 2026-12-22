"""Build an isolated first-recorded REC outcome module/map (not a firmware image)."""
import argparse
import hashlib
import json
from pathlib import Path

from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB
from keystone import Ks, KS_ARCH_ARM, KS_MODE_ARM, KS_MODE_THUMB

BASE = 0xA0100000
START, END = 0xA064E4F8, 0xA064E700
STATE, LOSS = 0xA064E6C0, 0xA064E6FC
HELPER, LOGGER = 0xA064E588, 0xA064E5D8
PARENT = "7cf1b064ca1c9fbd5e69d36b60b635bc2fe3d2b453fe7bcc132de71819c16acb"


def build(raw):
    if hashlib.sha256(raw).hexdigest() != PARENT or len(raw) != 7491432:
        raise ValueError("expected exact installed 2753r RTOS payload")

    def read(address, size):
        return raw[address - BASE:address - BASE + size]

    module = bytearray(read(START, END - START))
    a32, thumb = (Ks(KS_ARCH_ARM, mode) for mode in (KS_MODE_ARM, KS_MODE_THUMB))
    da, dt = (Cs(CS_ARCH_ARM, mode) for mode in (CS_MODE_ARM, CS_MODE_THUMB))
    listing, writes, hooks, labels = [], [], {}, {}

    def instructions(asm, dis, address, text):
        binary = bytes(asm.asm(text, address)[0])
        parsed = list(dis.disasm(binary, address))
        if sum(i.size for i in parsed) != len(binary):
            raise ValueError(f"incomplete decode at {address:#x}")
        listing.extend(f"{i.address:08x}\t{i.bytes.hex()}\t{i.mnemonic}\t{i.op_str}"
                       for i in parsed)
        return binary, parsed

    def place(address, code, limit):
        end = address + len(code)
        if not START <= address < end <= limit <= END or any(
                address < hi and lo < end for lo, hi in writes):
            raise ValueError(f"module overlap/overflow: {address:#x}..{end:#x}, limit {limit:#x}")
        module[address - START:end - START] = code
        writes.append((address, end))
        return end

    def a_block(address, text, limit):
        data, parsed = instructions(a32, da, address, text)
        for ins, statement in zip(parsed, text.split(";"), strict=True):
            op, _, arg = statement.strip().partition(" ")
            if op in ("b", "blx"):
                if ins.mnemonic != op or int(ins.op_str.removeprefix("#"), 0) != int(arg, 0):
                    raise ValueError(f"wrong branch at {ins.address:#x}")
        return place(address, data, limit)

    def wrapper(address, slot, target, payload="", replay=""):
        return a_block(address, f"push {{r0,r1,r2,lr}}; {payload}mov r1,#{slot}; "
                       f"blx {HELPER:#x}; pop {{r0,r1,r2,lr}}; {replay}b {target:#x}",
                       0xA064E57C)

    # Redirect the sticky BNE to a separate replay after the generic reject hook,
    # so a missed sticky observation cannot be misreported as a snapshot rejection.
    cursor = START
    labels["sticky"] = cursor
    common_reject = cursor + 28
    cursor = a_block(cursor, f"push {{r0,r1,r2,lr}}; mov r0,r3; mov r1,#0; b {common_reject:#x}",
                     0xA064E57C)
    labels["snapshot_reject"] = cursor
    cursor = a_block(cursor, f"push {{r0,r1,r2,lr}}; mov r0,#0; mov r1,#1; "
                     f"blx {HELPER:#x}; pop {{r0,r1,r2,lr}}; mvn r4,#0; b 0xa03d4e80",
                     0xA064E57C)
    labels["retry"] = cursor
    cursor = wrapper(cursor, 2, 0xA012A530, "mov r0,r7; ")
    labels["prelock_return"] = cursor
    cursor = wrapper(cursor, 3, 0xA0128560)
    labels["acquired_return"] = cursor
    cursor = wrapper(cursor, 5, 0xA01290FC)
    labels["strex_failed"] = cursor
    labels["busy_common"] = cursor + 4
    cursor = a_block(cursor, "mov r0,#2", 0xA064E57C)
    cursor = wrapper(cursor, 4, 0xA064E4DC)
    labels["lock_nonzero"] = 0xA064E6F4
    a_block(labels["lock_nonzero"], f"mov r0,#1; b {labels['busy_common']:#x}", LOSS)
    # This word was zero padding in the exact source and is now the loss latch.
    if read(LOSS, 4) != bytes(4):
        raise ValueError("loss word is not zero in parent")

    # Same command descriptor address as MOVW/MOVT, with a shorter A32
    # equivalent (A32 PC at the first instruction is 0xa064e584).
    if read(0xA064E57C, 16).hex() != "e4c60ee364c04ae308c080e5eb3df1ea":
        raise ValueError("logger veneer mismatch")
    a_block(0xA064E57C, "add ip,pc,#0x160; str ip,[r0,#8]; b 0xa029dd3c", HELPER)
    helper, _ = instructions(thumb, dt, HELPER, """
        push.w {r3,ip,lr}
        mrs lr, apsr
        addw r3, pc, #0x12c
        ldrex r2,[r3]
        cmp r2,#1
        bne dropped
        mov.w ip,#3
        strex r2,ip,[r3]
        cbnz r2,dropped
        dmb ish
        ldr r2,[r3,#4]
        lsls r2,r2,#26
        bne release
        add.w r2,r3,r1,lsl #2
        str r0,[r2,#8]
        movs r2,#1
        lsls r2,r1
        str r2,[r3,#4]
    release:
        dmb ish
        movs r2,#1
        str r2,[r3]
        b cleanup
    dropped:
        movs r2,#64
        str r2,[r3,#0x3c]
    cleanup:
        clrex
        msr apsr_nzcvq,lr
        pop.w {r3,ip,pc}
    """)
    helper_end = place(HELPER, helper, LOGGER)
    # Copy the independent monotonic loss latch into the row snapshot while the
    # original logger owns state. The original loop still copies eight words.
    merge, _ = instructions(thumb, dt, 0xA064E600,
                            "ldr r0,[r4,#4]; ldr r1,[r4,#0x3c]; orrs r0,r1; str r0,[r4,#4]")
    if len(merge) != 8:
        raise ValueError("logger snapshot merge must occupy exactly eight bytes")
    place(0xA064E600, merge, 0xA064E608)
    if read(0xA064E6B4, 5) != b"c:\\U\0":
        raise ValueError("parent log path mismatch")
    place(0xA064E6B7, b"V", 0xA064E6B8)

    def hook(address, old, target=None, cond="b", replay=None):
        if read(address, 4).hex() != old:
            raise ValueError(f"parent word mismatch at {address:#x}")
        if target is not None:
            encoded, parsed = instructions(a32, da, address, f"{cond} {target:#x}")
            if (len(encoded) != 4 or parsed[0].mnemonic != cond
                    or int(parsed[0].op_str.removeprefix("#"), 0) != target):
                raise ValueError(f"wrong hook at {address:#x}")
        else:
            encoded = bytes.fromhex(replay)
        hooks[hex(address)] = {"old": old, "new": encoded.hex(),
                               "target": hex(target) if target is not None else None}

    for site, old, replay in (
        (0xA021D6CC, "89c310ea", "00b050e2"),
        (0xA04703B4, "557807ea", "73ffffea"),
        (0xA046D660, "af8307ea", "0000a0e3"),
        (0xA02333B0, "616c10ea", "0000a0e3"),
        (0xA0115D84, "f2e114ea", "4c3303e3"),
        (0xA01290A8, "2e9514ea", "45af0aea"),
    ):
        hook(site, old, replay=replay)

    for site, old, label, cond in (
        (0xA03D4DD4, "2800001a", "sticky", "bne"),
        (0xA03D4E7C, "0040e0e3", "snapshot_reject", "b"),
        (0xA01290B8, "1c05001a", "retry", "bne"),
        (0xA03D4ED8, "a04df51a", "prelock_return", "bne"),
        (0xA064E49C, "0e00001a", "lock_nonzero", "bne"),
        (0xA064E4AC, "0a00001a", "strex_failed", "bne"),
        (0xA03D4EE0, "8550f5ea", "acquired_return", "b"),
    ):
        hook(site, old, target=labels[label], cond=cond)

    report = {
        "status": "MODULE_ONLY_NOT_PACKAGED_NOT_ADMITTED",
        "parent_sha256": PARENT, "mapping": "VA=0xa0100000+file offset",
        "origin": hex(START), "size": len(module), "reservation": END - START,
        "module_sha256": hashlib.sha256(module).hexdigest(),
        "last_veneer_end": hex(cursor), "helper_end": hex(helper_end),
        "labels": {name: hex(a) for name, a in labels.items()},
        "state": hex(STATE), "loss_latch": hex(LOSS), "hooks": hooks,
        "log_path": "c:\\V",
        "logger_entry": {"site": "0xa029dd38", "word": read(0xA029DD38, 4).hex()},
    }
    return module, report, "\n".join(listing) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    module, report, listing = build(args.raw.read_bytes())
    args.output.mkdir()
    (args.output / "module.bin").write_bytes(module)
    (args.output / "map.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    (args.output / "disassembly.tsv").write_text(listing, encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
