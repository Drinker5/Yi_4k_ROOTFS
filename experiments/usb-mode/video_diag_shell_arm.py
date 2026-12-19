"""Standalone A32 shell callback; not published or connected to firmware.

Entry: r0=argc, r1=argv, r2=print. Accept exactly argv=["diag", "on"|"off"|
"dump"], ASCII NUL terminated. This contract requires caller-provided valid,
readable argv and strings; only NULL/alignment are checked.

Assemble embeds two injected, nonzero AAPCS function pointers:
control(r0=1 on or 0 off) -> 0 success, other error;
capture(r0=buffer,r1=156,r2=20-byte written bitmap) -> byte length
(28..156) or negative on OFF/error. Bit i in bitmap[i/8] must be set by
capture only after writing buffer[i]. The shell verifies every returned byte's
bit; this is an attestation by trusted capture, not hardware write tracking.
Capture MUST obtain a bounded snapshot under its shared trylock, release the
lock before returning, not retain buffer, and attest incomplete correctly.
No actual control, lock, recorder, transport, or publication is implemented.
Callbacks must preserve AAPCS callee-saved registers and stack alignment.

The callback validates YVD1 header/count/length, identity, incompleteness, event
codes and strictly increasing sequence before calling print("%02x", byte), then
print("\\n"). It prints nothing on invalid input, OFF or capture/control error.
At most 157 blocking print calls, task context only. No argv/print retained.
Return 0 on success, -1 otherwise; print failure is not detected. Requires
216 writable stack bytes plus injected functions' stack use. Serialized gate,
capture and other callers are the injected implementation's responsibility.
Snapshot field values including IDs and sequences must be non-sensitive
metadata, not encoded pointers, secrets or payload.
Adapters are required: compact protocol takes (state,operation,seq,event),
not control(op); snapshot takes a sink callback and returns status, not a byte
length, and does not check compact lock/incomplete/inhibit. The adapter must
implement the lock/trylock and sticky-incomplete contract, translate the
snapshot sink to a copying bitmap-marking capture and return the exact length.
"""
from keystone import Ks, KS_ARCH_ARM, KS_MODE_ARM

MAX_BYTES = 156
STACK_BYTES = 216
SOURCE = """
    push {r4-r11,lr}
    sub sp,sp,#180
    mov r6,r2
    cmp r0,#2
    bne fail
    cmp r1,#0
    beq fail
    tst r1,#3
    bne fail
    cmp r6,#0
    beq fail
    ldr r4,[r1]
    ldr r5,[r1,#4]
    cmp r4,#0
    beq fail
    cmp r5,#0
    beq fail
    ldrb r0,[r4,#0]
    cmp r0,#100
    bne fail
    ldrb r0,[r4,#1]
    cmp r0,#105
    bne fail
    ldrb r0,[r4,#2]
    cmp r0,#97
    bne fail
    ldrb r0,[r4,#3]
    cmp r0,#103
    bne fail
    ldrb r0,[r4,#4]
    cmp r0,#0
    bne fail
    ldrb r0,[r5]
    cmp r0,#111
    beq parse_o
    cmp r0,#100
    bne fail
    ldrb r0,[r5,#1]
    cmp r0,#117
    bne fail
    ldrb r0,[r5,#2]
    cmp r0,#109
    bne fail
    ldrb r0,[r5,#3]
    cmp r0,#112
    bne fail
    ldrb r0,[r5,#4]
    cmp r0,#0
    bne fail
    b dump
parse_o:
    ldrb r0,[r5,#1]
    cmp r0,#110
    beq on
    cmp r0,#102
    bne fail
    ldrb r0,[r5,#2]
    cmp r0,#102
    bne fail
    ldrb r0,[r5,#3]
    cmp r0,#0
    bne fail
    mov r0,#0
    b control
on:
    ldrb r0,[r5,#2]
    cmp r0,#0
    bne fail
    mov r0,#1
control:
    movw r12,#{control_lo}
    movt r12,#{control_hi}
    blx r12
    cmp r0,#0
    bne fail
    b success
dump:
    mov r0,#0
    mov r1,sp
    mov r2,#44
zero_loop:
    str r0,[r1],#4
    subs r2,r2,#1
    bne zero_loop
    mov r0,sp
    mov r1,#156
    add r2,sp,#156
    movw r12,#{capture_lo}
    movt r12,#{capture_hi}
    blx r12
    cmp r0,#28
    blt fail
    cmp r0,#156
    bgt fail
    mov r10,r0
    mov r9,#0
    add r8,sp,#156
bitmap_loop:
    cmp r9,r10
    beq bitmap_ok
    lsr r0,r9,#3
    ldrb r1,[r8,r0]
    and r0,r9,#7
    mov r2,#1
    lsl r2,r2,r0
    tst r1,r2
    beq fail
    add r9,r9,#1
    b bitmap_loop
bitmap_ok:
    ldr r0,[sp]
    movw r1,#0x5659
    movt r1,#0x3144
    cmp r0,r1
    bne fail
    ldr r0,[sp,#4]
    cmp r0,#1
    bne fail
    ldr r0,[sp,#8]
    cmp r0,#0
    beq fail
    ldr r0,[sp,#12]
    cmp r0,#0
    beq fail
    ldr r7,[sp,#16]
    cmp r7,#16
    bhi fail
    add r0,r7,r7
    lsl r0,r0,#2
    add r0,r0,#28
    cmp r0,r10
    bne fail
    ldr r0,[sp,#24]
    cmp r0,#1
    bhi fail
    ldr r1,[sp,#20]
    cmp r1,#0
    cmpne r0,#1
    bne fail
    add r8,sp,#28
    mov r9,#0
    mov r11,#0
validate_loop:
    cmp r9,r7
    beq print_loop_start
    ldr r0,[r8],#4
    ldr r1,[r8],#4
    cmp r0,#2
    cmpne r0,#4
    bne fail
    cmp r9,#0
    beq first
    cmp r1,r11
    bls fail
first:
    mov r11,r1
    add r9,r9,#1
    b validate_loop
print_loop_start:
    mov r8,sp
    mov r9,#0
print_loop:
    cmp r9,r10
    beq newline
    adr r0,hex_format
    ldrb r1,[r8,r9]
    blx r6
    add r9,r9,#1
    b print_loop
newline:
    adr r0,newline_format
    blx r6
success:
    mov r0,#0
    b done
fail:
    mvn r0,#0
done:
    add sp,sp,#180
    pop {r4-r11,pc}
hex_format:
    .byte 37,48,50,120,0,0,0,0
newline_format:
    .byte 10,0,0,0
"""


def assemble(address, control, capture):
    """Relocate code and explicitly bind only the two injected function VAs."""
    for name, value in (("address", address), ("control", control), ("capture", capture)):
        if not isinstance(value, int) or value < 0 or value > 0xffffffff:
            raise ValueError(f"invalid {name}")
    if address & 3 or not control or not capture:
        raise ValueError("invalid alignment or function")
    source = SOURCE
    for key, value in (("control_lo", control & 65535), ("control_hi", control >> 16),
                       ("capture_lo", capture & 65535), ("capture_hi", capture >> 16)):
        source = source.replace("{" + key + "}", str(value))
    blob = bytes(Ks(KS_ARCH_ARM, KS_MODE_ARM).asm(source, address)[0])
    if len(blob) > 0x100000000 - address:
        raise ValueError("code crosses address space")
    return blob
