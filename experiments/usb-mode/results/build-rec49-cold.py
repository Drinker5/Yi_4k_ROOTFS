"""Stage an offline REC49 cold-start candidate from the exact 2754r RTOS."""
import argparse
import hashlib
import json
import struct
from pathlib import Path

from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB
from keystone import Ks, KS_ARCH_ARM, KS_MODE_ARM, KS_MODE_THUMB

BASE = 0xA0100000
ENTRY, CHECK, TRACE = 0xA064E4F8, 0xA064E53C, 0xA064E6C4
PARENT = "b2bf50fcf7e0a903c1ffa248b955f0d6447de564d02dbe8637c1e55d526cf9c6"
# Video pipe, both channels, still pipe/codec, four LiveView buffers,
# both auxiliary inputs, both holders released by a02105b4, and the six
# (allocation ID, buffer address) pairs cleared after auxiliary deletion.
HOLDERS = (0x8224, 0x82D8, 0x8210, 0x8228, 0x82A0, 0x826C, 0x828C,
           0x8250, 0x8278, 0x7D20, 0x7D0C, 0x7D28, 0x7C40,
           0x7C24, 0x7C80, 0x7D14, 0x7C8C, 0x7C3C, 0x7C44,
           0x7D18, 0x7C30, 0x7D10, 0x7C34, 0x7C2C, 0x7D1C)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def build(raw):
    if len(raw) != 7491432 or digest(raw) != PARENT:
        raise ValueError("expected exact 2754r RTOS")
    out = bytearray(raw)
    edits, listing = [], []
    asm = {CS_MODE_ARM: Ks(KS_ARCH_ARM, KS_MODE_ARM),
           CS_MODE_THUMB: Ks(KS_ARCH_ARM, KS_MODE_THUMB)}

    def put(at, data, name):
        off = at - BASE
        if not (data and 0 <= off < off + len(data) <= len(raw)):
            raise ValueError(name)
        if any(at < e["end"] and e["start"] < at + len(data) for e in edits):
            raise ValueError("overlap: " + name)
        edits.append(dict(name=name, start=at, end=at+len(data),
                          before=raw[off:off+len(data)].hex(), after=data.hex()))
        out[off:off+len(data)] = data

    def code(at, end, text, name, thumb=False, literals=()):
        mode = CS_MODE_THUMB if thumb else CS_MODE_ARM
        limit = end - at - 4 * len(literals)
        if literals:
            text += "\n.align 2\n"
            for idx, value in enumerate(literals):
                text += f"lit{idx}: .word {value:#x}\n"
        data = bytes(asm[mode].asm(text, at)[0])
        if literals:
            if len(data) != end-at or not data.endswith(struct.pack(f"<{len(literals)}I", *literals)):
                raise ValueError(f"{name}: {len(data)} bytes; need exactly {end-at}")
            data = data[:limit]
        if len(data) != limit:
            raise ValueError(f"{name}: {len(data)} bytes for {limit}")
        parsed = list(Cs(CS_ARCH_ARM, mode).disasm(data, at))
        if sum(i.size for i in parsed) != limit:
            raise ValueError("incomplete decode: " + name)
        for i in parsed:
            listing.append(f"{i.address:08x}\t{i.bytes.hex()}\t{i.mnemonic}\t{i.op_str}")
        for value in literals:
            listing.append(f"{at+len(data):08x}\t.word\t{value:08x}")
            data += struct.pack("<I", value)
        put(at, data, name)

    def branch(at, op, dest):
        text = f"{op} {dest:#x}"
        code(at, at+4, text, text)
        ins = next(Cs(CS_ARCH_ARM, CS_MODE_ARM).disasm(bytes(out[at-BASE:at-BASE+4]), at))
        if ins.mnemonic != op or int(ins.op_str.lstrip("#"), 0) != dest:
            raise ValueError(text)

    # Retire the 2754r first-outcome hooks before reusing their private space.
    branch(0xA03D4DD4, "bne", 0xA03D4E7C)
    code(0xA03D4E7C, 0xA03D4E80, "mvn r4,#0", "reject")
    branch(0xA01290B8, "bne", 0xA012A530)
    for site in (0xA064E49C, 0xA064E4AC):
        branch(site, "bne", 0xA064E4DC)

    # r8=&SetupPref, r1=G.state. Normal path tail-calls the exact old BL
    # target with the original ARM return address. No outstanding push on busy.
    branch(0xA03D2F64, "blx", ENTRY)
    code(ENTRY, CHECK, """
        ldr r2, lit0
        ldr r3, [r2]
        cbnz r3, normal
        ldr.w r3, [r8]
        cbz r3, normal
        ldrb.w r3, [r3,#0x77]
        cmp r3,#3
        bne normal
        ldr r3, lit1
        ldr r3,[r3]
        cmp r3,#16
        bne normal
        movs r0,#1
        blx 0xa064e48c
        cbnz r0, denied
        ldr.w pc,lit3
    denied:
        ldr.w pc,lit4
    normal:
        ldr r3,lit2
        bx r3
    """, "REC49 empty candidate", True,
         (0xA13C8224, 0xA142FA28, 0xA021E218, 0xA01290FC, 0xA03D4E7C))

    # Only the new call supplies 1; the existing BL at a03d4edc requires
    # r0==0. Both paths use the original acquisition and synthetic release LR.
    code(0xA064E4C0, 0xA064E4D0, f"""
        cmp r0,#1
        bne 0xa03d4c40
        add r3,pc,#{CHECK+1-0xA064E4D0}
        bx r3
    """, "locked dispatch")
    # ip=&G.lock. Validate under the lock, including the initial NULL read.
    # Keep the caller's r4 on the existing localbusy frame. Check the pipe
    # at both ends of the table (a snapshot, not a lock on every writer).
    # Byte indices 0..127 select words at 7c00, 128..255 at 8200.
    # The result is a one-based table index, 27=init, 28=G, 33=clear.
    table = bytes((h - (0x8000 if h >= 0x8200 else 0x7C00)) // 4
                  for h in (*HOLDERS, 0x8224)) + bytes(2)
    code(CHECK, 0xA064E5AC, """
        sub.w r3,ip,#0x34
        ldr r0,[r3,#8]
        ldr r1,[r3,#0x14]
        orrs r0,r1
        adds r3,#0x24
        ldm r3,{r1,r2,r3,r4}
        orrs r0,r1
        orrs r0,r2
        orrs r0,r3
        orrs r0,r4
        movs r2,#27
        cbnz r0,report
        ldr r3,lit0
        ldr r0,[r3]
        adds r0,#1
        subs r2,#1
        cbnz r0,report
        ldr r3,lit8
        adr r1,lit1
    again:
        subs r2,#1
        ldrb r4,[r1,r2]
        cmp r4,#128
        it hs
        addhs.w r4,r4,#0x100
        ldr.w r0,[r3,r4,lsl #2]
        cbnz r0,report
        cmp r2,#0
        bne again
        movs r2,#32
    report:
        adds r2,#1
        addw r1,pc,#0x144
        str r2,[r1]
        bx lr
    """, "locked empty validation", True, (0xA06D4788, *struct.unpack("<7I", table), 0xA13C7C00))
    branch(0xA029DD38, "b", 0xA064E6F4)
    code(0xA064E6F4, 0xA064E700, "sub ip,pc,#0x18; str ip,[r0,#8]; b 0xa029dd3c",
         "Shell descriptor")
    code(0xA064E600, 0xA064E608, "nop; nop; nop; nop", "retire loss merge", True)

    # Additional result in caller-saved r1; keep r0 and the normal unlock.
    # On a mode-0 failure r7 is the current array slot. r5 is dead on this
    # exit and preserved by the nested unlock until the original POP.
    branch(0xA03D4D5C, "bne", 0xA064E4D0)
    code(0xA064E4D0, 0xA064E4DC, """
        ldr r5,[r7]
        b 0xa045c470
        nop
    """, "failed method element")
    code(0xA045C478, 0xA045C484, "mov r1,r5; mvn r0,#0; b 0xa045c3f0",
         "method or invalid mode, shared epilogue")
    code(0xA03D4E84, 0xA03D4EB8, """
        cmp r0,#0
        ldrne r3,[r0]
        cmpne r3,#0
        moveq r1,#1
        beq 0xa064e5ac
        ldrb r3,[r3,#6]
        cmp r3,#0
        moveq r1,#0x300
        beq 0xa064e5ac
        bl 0xa045c32c
        cmp r0,#0
        beq 0xa021e294
        b 0xa064e5ac
    """, "preserve stop checks and classify failures")
    code(0xA064E5AC, 0xA064E5B4, "mvn r5,#0; b 0xa021e3cc", "early stop error")
    branch(0xA021E3C8, "b", 0xA064E5B4)
    code(0xA064E5B4, 0xA064E5C0, "bl 0xa02a70ec; mov r1,#0x400; b 0xa021e3cc",
         "cleanup status source")
    branch(0xA03D4ED8, "bne", 0xA064E5C0)
    stop_disp = TRACE + 4 - (0xA064E5C0 + 8)
    code(0xA064E5C0, 0xA064E5C8, f"str r1,[pc,#{stop_disp}]; b 0xa0128560", "REC stop error")
    branch(0xA03D4EE0, "b", 0xA01290FC)
    branch(0xA03D2CEC, "b", 0xA064E5C8)
    code(0xA064E5C8, 0xA064E5D8, """
        orr r1,r0,#0x100
        str r1,[pc,#0xf8]
        cmp r0,#0
        b 0xa03d2cf0
    """, "REC start result")
    # A constant in an otherwise unused column prevents treating old V/U
    # rows as observations of this layout. No tracing code reads it.
    put(TRACE+12, struct.pack("<I", 0x27550002), "W layout identifier")
    put(0xA0541ADF, b"5", "Build 2755r")
    put(0xA064E6B7, b"W", "separate SD log")
    if out[0x441ADC:0x441AE2] != b"2755r\0":
        raise ValueError("Build or shared read mode")
    return bytes(out), edits, "\n".join(listing) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    data, edits, listing = build(args.raw.read_bytes())
    args.out.mkdir()
    (args.out / "staged.a9s").write_bytes(data)
    (args.out / "listing.tsv").write_text(listing, encoding="utf-8")
    manifest = dict(parent=PARENT, sha256=digest(data), edits=edits)
    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(manifest["sha256"])
