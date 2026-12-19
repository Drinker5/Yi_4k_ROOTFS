"""Task-context standalone A32 snapshot; NOT connected to firmware or YID1.

Custom call ABI: r0=state, r1=nonzero build ID, r2=nonzero session ID,
r3=valid sink function pointer, r4=capture_complete (exactly 0 or 1).
State is the 144-byte little-endian video_diag_recorder_arm layout. Caller
must not use compact protocol state without an adapter that takes its lock,
checks gate/inhibit and propagates sticky incomplete.
must serialize recorder, gate and snapshot operations and provide an aligned,
mapped, readable state and at least 200 writable stack bytes. This routine
checks NULL/alignment, not accessibility/ownership. Sink follows AAPCS
sink(r0=buffer,r1=length), returns zero on success or nonzero on failure,
must consume synchronously and never retain the temporary stack buffer.
It may run only in task context, with a bounded sink supplied by the adapter.

The temporary snapshot contains LE 32-bit words:
magic "YVD1", version 1, build, session, count, lost, incomplete,
then count pairs (event, sequence). Only event 2 or 4 is accepted.
Incomplete is 1 if caller does not attest complete capture or lost != 0.
The recorder does not report rejected events, so the caller MUST pass 0 unless
an independent mechanism proves complete capture including no rejected events.
Complete is a caller assertion, not evidence that missing events are known.
Invalid state or malformed records cause no sink call. OFF causes no sink
call. r0 returns 0 success, -1 invalid, -2 OFF, -3 sink failure. r4-r11/SP
are preserved per AAPCS. Flags and caller-saved registers are not preserved.
No clock, payload, pointer values, format strings, or actual I/O in snapshot.
"""
from keystone import Ks, KS_ARCH_ARM, KS_MODE_ARM

HEADER_SIZE = 28
MAX_RECORDS = 16
MAX_BYTES = HEADER_SIZE + MAX_RECORDS * 8
STACK_BYTES = 200
SOURCE = """
    push {r4-r11,lr}
    sub sp,sp,#164
    mov r5,r0
    mov r6,r1
    mov r7,r2
    mov r8,r3
    cmp r5,#0
    beq invalid
    tst r5,#3
    bne invalid
    cmp r6,#0
    beq invalid
    cmp r7,#0
    beq invalid
    cmp r8,#0
    beq invalid
    cmp r4,#1
    bhi invalid
    ldr r0,[r5]
    cmp r0,#1
    bne off
    ldr r9,[r5,#4]
    cmp r9,#16
    bhi invalid
    ldr r10,[r5,#8]
    movw r0,#0x5659
    movt r0,#0x3144
    str r0,[sp]
    mov r0,#1
    str r0,[sp,#4]
    str r6,[sp,#8]
    str r7,[sp,#12]
    str r9,[sp,#16]
    str r10,[sp,#20]
    cmp r4,#0
    moveq r0,#1
    movne r0,#0
    cmp r10,#0
    movne r0,#1
    str r0,[sp,#24]
    add r5,r5,#16
    add r6,sp,#28
    mov r7,#0
    mov r11,#0
loop:
    cmp r7,r9
    beq publish
    ldr r0,[r5],#4
    ldr r1,[r5],#4
    cmp r0,#2
    cmpne r0,#4
    bne invalid
    cmp r7,#0
    beq first
    cmp r1,r11
    bls invalid
first:
    mov r11,r1
    str r0,[r6],#4
    str r1,[r6],#4
    add r7,r7,#1
    b loop
publish:
    cmp r9,#0
    bne have_records
    ldr r0,[r5,#-4]
    orrs r0,r0,r10
    bne invalid
    b call_sink
have_records:
    sub r0,r5,r9,lsl #3
    ldr r0,[r0,#-4]
    cmp r0,r11
    blo invalid
    cmp r10,#0
    bne call_sink
    cmp r0,r11
    bne invalid
call_sink:
    mov r0,sp
    add r1,r9,r9
    lsl r1,r1,#2
    add r1,r1,#28
    blx r8
    cmp r0,#0
    mvnne r0,#2
    b done
invalid:
    mvn r0,#0
    b done
off:
    mvn r0,#1
done:
    add sp,sp,#164
    pop {r4-r11,pc}
"""


def assemble(address):
    if not isinstance(address, int) or address < 0 or address > 0xffffffff or address & 3:
        raise ValueError("invalid code address")
    blob = bytes(Ks(KS_ARCH_ARM, KS_MODE_ARM).asm(SOURCE, address)[0])
    if len(blob) > 0x100000000 - address:
        raise ValueError("code crosses address space")
    return blob
