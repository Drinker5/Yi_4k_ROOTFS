"""A32 compact diagnostic recorder + shared trylock, synthetic RAM only.

The first 144 bytes retain video_diag_recorder_arm's gate/count/lost/last and
16 (event,seq) entries. Words 144/148/152/156 are lock/incomplete/inhibit/
generation. This is the model's existing four-register API, NOT the standalone
video_diag_recorder_arm producer ABI. An integration wrapper must preserve
the registers and CPSR flags required at its hook site.
R0=state, R1=0 disable / 1 enable-reset / 2 producer, R2=seq, R3=event.
Return 0, or -1 on failed acquisition, inhibit, bad operation or invalid seq.
Image must load the complete 256-byte reservation as zeros before any caller.
Callers must use the same state and lock, aligned coherent normal memory,
and must not expose unlocked snapshots as final.
"""
import struct
import unittest
from keystone import Ks, KS_ARCH_ARM, KS_MODE_ARM
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                               UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_LR,
                               UC_ARM_REG_PC, UC_ARM_REG_SP)

CODE, END, STATE = 0x100000, 0x101000, 0x200100
STACK1, STACK2 = 0x301000, 0x302000
SOURCE = """
    push {r4-r10,lr}
    mov r4,r0
    mov r5,r1
    mov r6,r2
    mov r7,r3
    cmp r5,#2
    bne acquire
    ldr r9,[r4,#156]
    dmb ish
    ldr r0,[r4]
    cmp r0,#1
    bne off
    ldr r0,[r4,#152]
    cmp r0,#0
    bne off
acquire:
    add r8,r4,#144
    ldrex r0,[r8]
    cmp r0,#0
    bne busy
    mov r0,#1
    strex r1,r0,[r8]
    cmp r1,#0
    bne busy
    dmb ish
    cmp r5,#0
    beq disable
    cmp r5,#1
    beq enable
    cmp r5,#2
    bne invalid
    ldr r0,[r4]
    cmp r0,#1
    bne off_locked
    ldr r0,[r4,#152]
    cmp r0,#0
    bne off_locked
    ldr r0,[r4,#156]
    cmp r0,r9
    bne invalid
    cmp r7,#2
    cmpne r7,#4
    bne invalid
    ldr r0,[r4,#4]
    cmp r0,#16
    bhi invalid
    cmp r0,#0
    beq seq_ok
    ldr r1,[r4,#12]
    cmp r6,r1
    bls invalid
seq_ok:
    str r6,[r4,#12]
    cmp r0,#16
    beq overflow
    add r1,r4,#16
    add r1,r1,r0,lsl #3
    str r7,[r1]
    str r6,[r1,#4]
    add r0,r0,#1
    str r0,[r4,#4]
    b off_locked
overflow:
    ldr r0,[r4,#8]
    cmn r0,#1
    addne r0,r0,#1
    strne r0,[r4,#8]
    b off_locked
enable:
    ldr r0,[r4,#152]
    cmp r0,#0
    bne invalid
    mov r0,#0
    str r0,[r4]
    ldr r3,[r4,#156]
    cmn r3,#1
    beq exhausted
    add r3,r3,#1
    str r3,[r4,#156]
    add r1,r4,#4
    mov r2,#35
clear_loop:
    str r0,[r1],#4
    subs r2,r2,#1
    bne clear_loop
    mov r0,#1
    str r0,[r4,#148]
    dmb ish
    str r0,[r4]
    b off_locked
exhausted:
    mov r0,#1
    str r0,[r4,#152]
    b invalid
disable:
    mov r0,#0
    str r0,[r4]
    b off_locked
invalid:
    mov r0,#1
    str r0,[r4,#148]
    mvn r0,#0
    b release
off_locked:
    mov r0,#0
release:
    dmb ish
    mov r1,#0
    str r1,[r8]
    pop {r4-r10,pc}
busy:
    clrex
    mov r0,#1
    str r0,[r4,#148]
    cmp r5,#2
    strne r0,[r4,#152]
    dmb ish
    mvn r0,#0
    pop {r4-r10,pc}
off:
    mov r0,#0
    pop {r4-r10,pc}
"""


class Compact(unittest.TestCase):
    def setUp(self):
        self.u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        for base in (CODE, 0x200000, 0x300000):
            self.u.mem_map(base, 0x3000)
        self.code = bytes(Ks(KS_ARCH_ARM, KS_MODE_ARM).asm(SOURCE, CODE)[0])
        self.u.mem_write(CODE, self.code)
        self.u.mem_write(STATE - 4, b"AAAA" + bytes(256) + b"ZZZZ")
        self.trace = []
        self.u.hook_add(UC_HOOK_MEM_WRITE, self.store)

    def store(self, cpu, access, addr, size, value, data):
        if STATE <= addr < STATE + 256:
            self.assertLessEqual(addr + size, STATE + 256)
            self.trace.append((addr - STATE, size, value,
                               int.from_bytes(cpu.mem_read(STATE + 144, 4), "little")))
            if addr < STATE + 144:
                self.assertEqual(self.trace[-1][3], 1, "payload write without lock")
            if addr == STATE + 156:
                self.assertEqual(self.trace[-1][3], 1, "generation write without lock")

    def call(self, operation, seq=0, event=2, stack=STACK1):
        for reg, value in ((UC_ARM_REG_R0, STATE), (UC_ARM_REG_R1, operation),
                           (UC_ARM_REG_R2, seq), (UC_ARM_REG_R3, event),
                           (UC_ARM_REG_SP, stack), (UC_ARM_REG_LR, END)):
            self.u.reg_write(reg, value)
        self.u.emu_start(CODE, END, count=1000)
        self.assertEqual(self.u.reg_read(UC_ARM_REG_PC), END)
        return self.u.reg_read(UC_ARM_REG_R0)

    def word(self, offset):
        return struct.unpack("<I", self.u.mem_read(STATE + offset, 4))[0]

    def test_interleavings(self):
        self.call(2, 1)
        self.assertEqual(self.trace, [])  # OFF producer performs no state write
        self.assertEqual(self.call(1), 0)
        self.assertEqual((self.word(0), self.word(4), self.word(148)), (1, 0, 1))
        self.call(2, 1)
        self.call(2, 2, 4)
        self.assertEqual((self.word(4), self.word(12)), (2, 2))
        self.call(0)
        before = bytes(self.u.mem_read(STATE, 144))
        self.call(2, 3)
        self.assertEqual(bytes(self.u.mem_read(STATE, 144)), before)
        self.call(1)  # repeated enable resets only under lock
        self.assertEqual((self.word(0), self.word(4), self.word(12)), (1, 0, 0))
        self.call(2, 1)
        self.assertEqual(self.call(2, 1), 0xffffffff)  # repeated callback sequence
        self.assertEqual((self.word(4), self.word(12), self.word(148)), (1, 1, 1))
        self.call(1)

        # Stop producer immediately before its LDREX, after its fast gate read.
        # A separate command disables and reenables it. Gate is ON again, so
        # only the captured generation check prevents the stale write.
        ks = Ks(KS_ARCH_ARM, KS_MODE_ARM)
        ldrex = bytes(ks.asm("ldrex r0,[r8]")[0])
        at = CODE + self.code.index(ldrex)
        def preempt(cpu, pc, size, _):
            cpu.emu_stop()
        hook = self.u.hook_add(UC_HOOK_CODE, preempt, begin=at, end=at)
        self.u.ctl_flush_tb()
        for reg, value in ((UC_ARM_REG_R0, STATE), (UC_ARM_REG_R1, 2),
                           (UC_ARM_REG_R2, 5), (UC_ARM_REG_R3, 2),
                           (UC_ARM_REG_SP, STACK1), (UC_ARM_REG_LR, END)):
            self.u.reg_write(reg, value)
        self.u.emu_start(CODE, END, count=1000)
        self.assertEqual(self.u.reg_read(UC_ARM_REG_PC), at)
        self.u.hook_del(hook)
        saved = self.u.context_save()
        old_generation = self.word(156)
        self.call(0, stack=STACK2)
        self.call(1, stack=STACK2)
        self.assertEqual(self.word(156), old_generation + 1)
        self.assertEqual((self.word(0), self.word(4), self.word(148)), (1, 0, 1))
        self.u.context_restore(saved)
        self.u.emu_start(at, END, count=1000)
        self.assertEqual(self.u.reg_read(UC_ARM_REG_R0), 0xffffffff)
        self.assertEqual((self.word(0), self.word(4), self.word(148)), (1, 0, 1))

        # Inject a failed STREX at the instruction boundary, without simulating
        # multi-core exclusives: command must set irreversible inhibit.
        self.call(1)
        strex = bytes(ks.asm("strex r1,r0,[r8]")[0])
        at = CODE + self.code.index(strex)
        def fail_strex(cpu, pc, size, _):
            cpu.reg_write(UC_ARM_REG_R1, 1)
            cpu.reg_write(UC_ARM_REG_PC, pc + 4)
        hook = self.u.hook_add(UC_HOOK_CODE, fail_strex, begin=at, end=at)
        self.u.ctl_flush_tb()
        self.assertEqual(self.call(2, 8), 0xffffffff)
        self.assertEqual((self.word(4), self.word(148), self.word(152)), (0, 1, 0))
        self.assertEqual(self.call(0), 0xffffffff)
        self.u.hook_del(hook)
        self.assertEqual((self.word(148), self.word(152)), (1, 1))
        before = bytes(self.u.mem_read(STATE, 144))
        self.call(2, 9)
        self.assertEqual(bytes(self.u.mem_read(STATE, 144)), before)
        self.assertEqual(self.call(1), 0xffffffff)
        self.assertEqual(bytes(self.u.mem_read(STATE, 144)), before)
        self.assertEqual(bytes(self.u.mem_read(STATE-4, 4)), b"AAAA")
        self.assertEqual(bytes(self.u.mem_read(STATE+256, 4)), b"ZZZZ")
        print("PASS compact: assembled", len(self.code), "bytes; state 160/256")

    def test_generation_exhaustion_fails_closed(self):
        self.assertEqual(self.call(1), 0)
        self.u.mem_write(STATE + 156, struct.pack("<I", 0xffffffff))
        self.assertEqual(self.call(1), 0xffffffff)
        self.assertEqual((self.word(0), self.word(148), self.word(152), self.word(156)),
                         (0, 1, 1, 0xffffffff))
        self.assertEqual(self.call(1), 0xffffffff)


if __name__ == "__main__":
    unittest.main(verbosity=2)
