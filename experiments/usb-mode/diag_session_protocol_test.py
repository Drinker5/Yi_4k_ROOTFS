"""Isolated A32 diagnostic-session interleaving test, no firmware modifications.

The protocol is a model, not the existing recorder ABI or a linked hook.
"""
import struct
import unittest
from keystone import Ks, KS_ARCH_ARM, KS_MODE_ARM
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                               UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5,
                               UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_SP)

CODE, END, S, SP = 0x100000, 0x101000, 0x200100, 0x301000
INIT = CODE + 0x800
# State offsets: lock, sticky-incomplete, generation, gate, count, event.
# Sticky is monotonic until a proven exclusive cold initialization. Busy paths
# use aligned STR 1 (not an LDREX retry), so racing busy writers cannot lose it.
ASM = """
    push {r4,r5,lr}
    mov r4,r0
    ldrex r3,[r4]
    cmp r3,#0
    bne busy
    mov r3,#1
    strex r5,r3,[r4]
    cmp r5,#0
    bne busy
    dmb ish
    cmp r1,#1
    beq start
    cmp r1,#2
    beq event
    cmp r1,#3
    beq stop
    b bad
start:
    ldr r3,[r4,#12]
    cmp r3,#0
    bne bad
    ldr r3,[r4,#8]
    cmn r3,#1
    beq bad
    add r3,r3,#1
    str r3,[r4,#8]
    mov r5,#0
    str r5,[r4,#16]
    str r5,[r4,#20]
    cmp r2,#1
    moveq r5,#1
    str r5,[r4,#12]
    mov r0,r3
    b unlock
event:
    ldr r3,[r4,#8]
    cmp r2,r3
    bne bad
    ldr r3,[r4,#12]
    cmp r3,#1
    bne done
    ldr r3,[r4,#16]
    add r3,r3,#1
    str r3,[r4,#16]
    str r2,[r4,#20]
    b done
stop:
    ldr r3,[r4,#8]
    cmp r2,r3
    bne bad
    mov r3,#0
    str r3,[r4,#12]
done:
    mov r0,#0
    b unlock
bad:
    mov r3,#1
    str r3,[r4,#4]
    mvn r0,#0
unlock:
    dmb ish
    mov r3,#0
    str r3,[r4]
    pop {r4,r5,pc}
busy:
    clrex
    mov r3,#1
    str r3,[r4,#4]
    dmb ish
    mvn r0,#0
    pop {r4,r5,pc}
"""


class Protocol(unittest.TestCase):
    def setUp(self):
        self.u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        for at in (0x100000, 0x200000, 0x300000):
            self.u.mem_map(at, 0x2000)
        self.code = bytes(Ks(KS_ARCH_ARM, KS_MODE_ARM).asm(ASM, CODE)[0])
        self.u.mem_write(CODE, self.code)
        init = """
            mov r1,#0
            mov r2,#64
        loop:
            str r1,[r0],#4
            subs r2,r2,#1
            bne loop
            dmb ish
            bx lr
        """
        self.u.mem_write(INIT, bytes(Ks(KS_ARCH_ARM, KS_MODE_ARM).asm(init, INIT)[0]))
        self.u.mem_write(S-4, b"AAAA" + b"\xa5" * 256 + b"ZZZZ")

    def words(self):
        return struct.unpack("<6I", self.u.mem_read(S, 24))

    def call(self, operation, value=0):
        for reg, val in ((UC_ARM_REG_R0, S), (UC_ARM_REG_R1, operation),
                         (UC_ARM_REG_R2, value), (UC_ARM_REG_SP, SP),
                         (UC_ARM_REG_LR, END)):
            self.u.reg_write(reg, val)
        self.u.emu_start(CODE, END, count=200)
        self.assertEqual(self.u.reg_read(UC_ARM_REG_PC), END)
        return self.u.reg_read(UC_ARM_REG_R0)

    def test_generation_off_restart_and_contention(self):
        # This represents an exclusive cold-init boundary, not a proven hook.
        self.u.reg_write(UC_ARM_REG_R0, S)
        self.u.reg_write(UC_ARM_REG_LR, END)
        self.u.emu_start(INIT, END, count=300)
        self.assertEqual(self.u.reg_read(UC_ARM_REG_PC), END)
        self.assertEqual(bytes(self.u.mem_read(S, 256)), bytes(256))
        self.assertEqual(self.call(1, 0), 1)
        self.call(2, 1)
        self.assertEqual(self.words(), (0, 0, 1, 0, 0, 0))
        self.call(3, 1)
        self.assertEqual(self.call(1, 1), 2)
        self.call(2, 2)
        self.assertEqual(self.words(), (0, 0, 2, 1, 1, 2))
        # Model interruption after lock acquisition: an independent invocation
        # observes lock=1, cannot spin, and publishes sticky failure.
        self.u.mem_write(S, struct.pack("<I", 1))
        self.assertEqual(self.call(2, 2), 0xffffffff)
        self.assertEqual(self.words(), (1, 1, 2, 1, 1, 2))
        self.u.mem_write(S, bytes(4))  # original owner releases
        self.call(3, 2)
        self.assertEqual(self.call(1, 1), 3)
        self.assertEqual(self.words(), (0, 1, 3, 1, 0, 0))
        self.assertEqual(self.call(2, 2), 0xffffffff)  # stale producer
        self.assertEqual(self.words(), (0, 1, 3, 1, 0, 0))
        self.assertEqual(bytes(self.u.mem_read(S-4, 4)), b"AAAA")
        self.assertEqual(bytes(self.u.mem_read(S+256, 4)), b"ZZZZ")
        print("PASS protocol: code bytes", len(self.code),
              "state bytes 24; OFF, generation, stale and sticky busy")


if __name__ == "__main__":
    unittest.main(verbosity=2)
