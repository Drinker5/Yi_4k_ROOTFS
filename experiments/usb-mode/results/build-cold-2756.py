"""Stage an offline REC49 candidate from the exact unpacked 2755r v2 RTOS."""
import hashlib
import json
import struct
import sys
from pathlib import Path

from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM
from keystone import Ks, KS_ARCH_ARM, KS_MODE_ARM

BASE = 0xA0100000
PARENT = "18a02a1e2dcda2e3f1449d10a7f6e691a4d757d7abfee4bdd97851ce53fb2ee5"
TRACE = 0xA064E6D0

# No new RAM or extension of the loaded image. Both islands replace unrolled
# local initialisation. All offsets are from the SP after the original prologue.
CREATE = """
    mov sb, #1
    movw sl, #0x478c
    movt sl, #0xa06d
    add ip, sp, #0x10
    add r3, sp, #0x74
clear_create:
    str r4, [ip], #4
    cmp ip, r3
    bne clear_create
    b 0xa021d37c
validate:
    ldr ip, [sp, #0x274]
    @load r3 create_lr
    cmp ip, r3
    bne valid
    ldr r1, [r5, #4]
    sub r1, r1, #1
    cmp r1, #4
    bhi bad
    add r2, r5, #8
element:
    ldr r0, [r2, r1, lsl #2]
    cmp r0, #0
    beq bad
    subs r1, r1, #1
    bpl element
valid:
    movw r3, #0xcc7c
    bx lr
bad:
    mvn fp, #0
    b 0xa021d5c8
create_lr:
    @word created
"""

SETUP = """
    add r5, sp, #0x1cc
    add r0, sp, #0x54
    mov r1, r4
    mov r2, #0x304
    blx 0xa04f8dec
    add r0, sp, #0x10
    mov r1, r4
    mov r2, #0x20
    blx 0xa04f8dec
    b 0xa021da7c
error:
    ldr ip, [sp, #0x274]
    @load r3 create_lr
    cmp ip, r3
    beq bad
    ldr r3, [sp, #4]
    bx lr
dispatch_create:
    ldr ip, [sp, #0x37c]
    @load r3 cold_lr
    cmp ip, r3
    bne 0xa021d274
    bl stamp
create_in:
    bl 0xa021d274
created:
    bl stamp
create_out:
    cmp r0, #0
    mvnne r4, #0
    bne 0xa021e030
    b 0xa021e130
dispatch_vin:
    ldr ip, [sp, #0x37c]
    eor ip, ip, #0xa0000000
    eor ip, ip, #0x120000
    cmp ip, #0x9100
    bne 0xa04705d8
    bl stamp
vin_in:
    bl 0xa04705d8
configured:
    bl stamp
vin_out:
    b 0xa021dff4
read_state:
    ldrb r3, [r9, #0x149]
    cmp r3, #2
    bxne lr
    ldr ip, [sp, #0x13c]
    @load r3 vin_lr
    cmp ip, r3
    mov r3, #2
    beq 0xa0470b5c
    bx lr
stamp:
    @load ip trace
    strh lr, [ip]
    bx lr
trace:
    @word 0xa064e6d0
vin_lr:
    @word configured
cold_lr:
    @word 0xa0129100
"""

# The shared wrapper keeps the return value, NZ flags and callee-saved frame.
# Its internal printf sites are replaced, not the SD writer. Only the cold
# composite callsite is eligible for the bounded acquisition.
START = """
    b normal
rec_start:
    @load r3 cold_join
    cmp lr, r3
    @load lr start_join
    bne normal
    @load ip trace
    strh lr, [ip]
    push {r4, lr}
    @load r3 holder
    mov r1, #0x80000000
    ldr r0, [r3]
    bl 0xa045c200
start_return:
    b finish
normal:
    push {r4, lr}
    @load r3 holder
    mov r1, #0x80000000
    ldr r0, [r3]
    bl 0xa045c200
finish:
    movs r0, r0
    pop {r4, pc}
lock:
    @load r3 caller
    ldr ip, [sp, #0x1c]
    cmp ip, r3
    bne 0xa03bc46c
    mov r1, #10
    bl 0xa03bc46c
    cmp r0, #0
    bne 0xa045c320
    b 0xa045c21c
caller:
    @word start_return
"""


def build(raw):
    if hashlib.sha256(raw).hexdigest() != PARENT:
        raise ValueError("expected exact verified 2755r v2")
    asm = Ks(KS_ARCH_ARM, KS_MODE_ARM)
    dis = Cs(CS_ARCH_ARM, CS_MODE_ARM)
    image = bytearray(raw)
    labels, lines, listing = {}, {}, []

    def block(pc, end, text):
        for line in map(str.strip, text.splitlines()):
            if not line:
                continue
            if line.endswith(":"):
                labels[line[:-1]] = pc
                continue
            if pc in lines:
                raise ValueError(hex(pc))
            lines[pc] = line
            pc += 4
        if pc > end:
            raise ValueError(f"{end:x}: overflow by {pc-end} bytes")

    block(0xa021d30c, 0xa021d37c, CREATE)
    block(0xa021d9a4, 0xa021da7c, SETUP)
    block(0xa021da70, 0xa021da7c, """
        cold_join:
        @word 0xa0129104
        start_join:
        @word 0xa03d2cec
        holder:
        @word 0xa13c8224
    """)
    block(0xa021e1a0, 0xa021e218, START)
    # Only the checked cold Thumb return uses 90fc directly. The delete and
    # state-6 joins retain the original result check, not just its callee.
    for pc, op in {
        0xa03d2f60: "b 0xa03d4d38", 0xa03d4ee0: "b 0xa03d4d38",
        0xa01290fc: "bl 0xa021d998", 0xa021e12c: "bl dispatch_create",
        0xa021d83c: "bl validate", 0xa021dff0: "bl dispatch_vin",
        0xa0470628: "bl read_state", 0xa0470688: "bl read_state",
        0xa0129100: "bl 0xa03d2cd0", 0xa03d4d54: "bl 0xa03d2cd0",
        0xa03d2ce8: "b rec_start", 0xa045c218: "bl lock",
    }.items():
        block(pc, pc+4, op)
    for pc in (0xa021d6d4, 0xa021d944, 0xa021d92c, 0xa021d878,
               0xa021d8a0, 0xa021d8c8):
        if struct.unpack_from("<I", raw, pc-BASE)[0] != 0xe59d3004:
            raise ValueError(hex(pc))
        block(pc, pc+4, "bl error")

    def value(name):
        return labels[name] if name in labels else int(name, 0)

    for pc, op in sorted(lines.items()):
        args = op.split()
        if args[0] == "@word":
            data = struct.pack("<I", value(args[1]))
            decoded = op
        else:
            if args[0] == "@load":
                op = f"ldr {args[1]}, [pc, #{value(args[2])-pc-8}]"
            elif args[-1] in labels:
                op = f"{args[0]} {value(args[-1]):#x}"
            data = bytes(asm.asm(op, pc)[0])
            ins, = dis.disasm(data, pc)
            decoded = ins.mnemonic + " " + ins.op_str
            if ins.mnemonic.startswith("b") and ins.op_str.startswith("#"):
                if int(ins.op_str[1:], 0) != int(op.split()[1], 0):
                    raise ValueError(op)
        if len(data) != 4:
            raise ValueError(op)
        i = pc-BASE
        listing.append(f"{pc:08x}\t{raw[i:i+4].hex()}\t{data.hex()}\t{decoded}")
        image[i:i+4] = data
    image[0x441adf] = ord("6")
    image[0x54e6b7] = ord("X")
    struct.pack_into("<I", image, TRACE-BASE, 0x27560000)
    if image[0x441adc:0x441ae2] != b"2756r\0":
        raise ValueError("shared read mode")
    return image, labels, listing


if __name__ == "__main__":
    source, out = map(Path, sys.argv[1:])
    raw = source.read_bytes()
    image, labels, listing = build(raw)
    manifest = dict(parent=PARENT, sha256=hashlib.sha256(image).hexdigest(),
                    changed=sum(a != b for a,b in zip(raw,image,strict=True)),
                    labels={k:hex(v) for k,v in labels.items()})
    out.mkdir(exist_ok=False)
    (out/"staged.a9s").write_bytes(image)
    (out/"listing.tsv").write_text("\n".join(listing)+"\n", encoding="utf-8")
    (out/"manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(manifest)
