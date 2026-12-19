"""Relocatable A32 recorder source for offline use; not linked to firmware.

ABI: r0 points to caller-owned, 4-aligned, writable 144-byte state; r1 is
event 2 (session start) or 4 (subscription), r2 is caller sequence. NULL or
unaligned pointers are rejected, but accessibility, aliasing and ownership
cannot be checked. Caller supplies a valid writable stack, serializes calls,
gate changes and reads, and initializes all 144 state bytes to zero.

State little-endian u32: gate, count, lost, last_sequence, then 16 entries
(event, sequence). Only gate==1 enables. Count >16 and non-increasing sequence
are rejected without writing; seq 0 is valid for the first entry. On overflow
last_sequence advances and loss saturates at UINT32_MAX. Metadata only; no
timestamps or result claims. This is not the portable C core's record ABI.
Preserves r0-r12, SP, LR and CPSR flags; uses 28 bytes of stack, no calls.
OFF writes no state, but still uses the caller stack. No allocation, I/O or
clock. This is not interrupt-safe or concurrent, and cannot prove state is
live, safely mapped, or a valid firmware location.
"""
from keystone import Ks, KS_ARCH_ARM, KS_MODE_ARM

STATE_SIZE = 144
EVENT_CAPACITY = 16
SOURCE = """
    push {r0-r3,r12,lr}
    mrs r12,cpsr
    push {r12}
    cmp r0,#0
    beq done
    tst r0,#3
    bne done
    ldr r3,[r0]
    cmp r3,#1
    bne done
    cmp r1,#2
    cmpne r1,#4
    bne done
    ldr r3,[r0,#4]
    cmp r3,#16
    bhi done
    cmp r3,#0
    beq sequence_ok
    ldr r12,[r0,#12]
    cmp r2,r12
    bls done
sequence_ok:
    cmp r3,#16
    beq full
    add r12,r0,#16
    add r12,r12,r3,lsl #3
    str r1,[r12]
    str r2,[r12,#4]
    str r2,[r0,#12]
    add r3,r3,#1
    str r3,[r0,#4]
    b done
full:
    str r2,[r0,#12]
    ldr r3,[r0,#8]
    cmn r3,#1
    addne r3,r3,#1
    strne r3,[r0,#8]
done:
    pop {r12}
    msr cpsr_f,r12
    pop {r0-r3,r12,lr}
    bx lr
"""


def assemble(address):
    """Assemble position-independent block at a caller-selected aligned VA."""
    if not isinstance(address, int) or address < 0 or address > 0xffffffff or address & 3:
        raise ValueError("invalid code address")
    blob = bytes(Ks(KS_ARCH_ARM, KS_MODE_ARM).asm(SOURCE, address)[0])
    if len(blob) > 0x100000000 - address:
        raise ValueError("code crosses address space")
    return blob
