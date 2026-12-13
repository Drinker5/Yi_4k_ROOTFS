#!/usr/bin/env python3
"""Offline Unicorn experiment, not a firmware patch or a hardware test."""
import argparse
import hashlib
import struct
import unittest
from pathlib import Path

from unicorn import Uc, UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_ARM
from unicorn.arm_const import (
    UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1,
    UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_SP,
)

SHA256 = "c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141"
BASE = 0xA0100000
MENU = 0xA06A3C98
PREF = 0xA2001000
END = 0xA2004000
APP = 0xA2005000
CALLBACK = 0xA2007000
SESSION = 0xA2008000
IMAGE = None


class Bench:
    def __init__(self, extended=False, custom=0, setup=0, early_adapter=False):
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        self.uc.mem_map(BASE, 0x1000000)
        self.uc.mem_write(BASE, IMAGE)
        self.uc.mem_map(0xA2000000, 0x20000)
        self.word(0xA0FBC260, 0x2C)
        self.word(0xA1055CD4, PREF)
        self.word(APP + 0x28, CALLBACK)
        self.byte(PREF + 0x137, custom)
        self.byte(PREF + 0x77, setup)
        self.byte(0xA0FBC19E, custom_to_index(custom))
        if extended:
            # Only Unicorn's private memory is modified, never IMAGE on disk.
            self.word(MENU + 0x54, 4)
        self.extended = extended
        self.early_adapter = early_adapter
        self.trace = []
        self.backend = None
        self.uc.hook_add(UC_HOOK_CODE, self.hook)

    def word(self, address, value):
        self.uc.mem_write(address, struct.pack("<I", value))

    def byte(self, address, value=None):
        if value is not None:
            self.uc.mem_write(address, bytes([value]))
        return self.uc.mem_read(address, 1)[0]

    def text(self, address):
        return bytes(self.uc.mem_read(address, 128)).split(b"\0", 1)[0]

    def ret(self, value=0):
        self.uc.reg_write(UC_ARM_REG_R0, value)
        self.uc.reg_write(UC_ARM_REG_PC, self.uc.reg_read(UC_ARM_REG_LR))

    def hook(self, uc, address, size, _):
        del size
        marks = {
            0xA0138F84: "dispatch", 0xA013B520: "range",
            0xA01385A4: "select", 0xA013872C: "indirect",
            0xA0134D9C: "handler", 0xA0169A60: "choose",
            0xA014A304: "setter", 0xA01988F8: "stop-mock",
            0xA0198A2C: "start-mock", 0xA018C6D8: "save-mock",
        }
        if address in marks:
            self.trace.append(marks[address])
        r0, r1, r2 = (uc.reg_read(r) for r in
                      (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
        if address == 0xA0169A60 and self.extended and r0 == 3:
            # Proposed separate callback, injected after the real menu handler.
            self.trace.append("transient-callback-mock")
            self.byte(SESSION, 1)
            self.ret()
        elif address == 0xA0192554:
            # Proposed effective-mode adapter, after the actual LDRB at 2550.
            self.trace.append("effective-read-adapter")
            if self.byte(SESSION):
                uc.reg_write(UC_ARM_REG_R4, 3)
        elif address in (0xA0191CC4, 0xA0192094):
            # Separate proposed control-plane view; R3 already received LDRB.
            if self.early_adapter and self.byte(SESSION):
                self.trace.append(f"early-adapter-{address:#x}")
                uc.reg_write(UC_ARM_REG_R3, 3)
        elif address in (0xA0233608, 0xA022F3C8, 0xA0231FC8, 0xA0231058):
            self.backend = address
            uc.emu_stop()
        elif address == 0xA01881F4:
            self.word(r0, APP)
            self.ret()
        elif address == 0xA0154954:
            value = self.byte(PREF + 0x137)
            names = (b"storage", b"uart_car", b"led")
            if r0:
                self.byte(r0, value)
            if r1:
                uc.mem_write(r1, names[value] + b"\0")
            self.ret()
        elif address in (0xA04F9744, 0xA04F95D0):
            self.ret(int(self.text(r0) != self.text(r1)))
        elif address == 0xA04F8DEC:
            uc.mem_write(r0, bytes([r1 & 0xFF]) * r2)
            self.ret(r0)
        elif address in (
            0xA02A70EC, 0xA0131504, 0xA01321C0, 0xA03BC320,
            0xA01988F8, 0xA0198A2C, 0xA018C6D8, 0xA01453F8,
            0xA0155800, 0xA04B2BD8, CALLBACK,
        ):
            self.ret()

    def run(self, entry, r0, r1=0):
        self.uc.reg_write(UC_ARM_REG_SP, 0xA201E000)
        self.word(0xA201E000, 0)
        self.uc.reg_write(UC_ARM_REG_LR, END)
        self.uc.reg_write(UC_ARM_REG_R0, r0)
        self.uc.reg_write(UC_ARM_REG_R1, r1)
        self.uc.reg_write(UC_ARM_REG_R2, 0)
        self.uc.reg_write(UC_ARM_REG_R3, 0)
        self.uc.emu_start(entry, END, count=20000)
        pc = self.uc.reg_read(UC_ARM_REG_PC)
        if pc != END and self.backend is None:
            raise AssertionError(f"execution did not return: PC={pc:#x}")

    def event(self, event_id):
        self.trace = []
        self.backend = None
        self.run(0xA0138F84, 0x20, event_id)
        return list(self.trace)

    def effective_start(self):
        self.trace = []
        self.backend = None
        self.run(0xA0192474, 1)
        if self.backend is None:
            raise AssertionError("no instrumented backend entry")
        return self.backend

    def early_check(self, entry, flags=0x20, pending=0, serial=0, status=0,
                    app_flags=0):
        """Stop before the external BLX or at the bypass/deferred branch."""
        assert entry in (0xA0191C34, 0xA0192004)
        app_state = 0xA1055CD8
        self.byte(app_state + 0x16, app_flags)
        self.byte(app_state + 7, flags)
        self.byte(app_state + 0x1A2, pending)
        self.byte(PREF + 0xB9, serial)
        self.word(0xA1056040, status)
        endpoints = {0xA0191CF0: "send", 0xA0191CF4: "bypass",
                     0xA01920C0: "send", 0xA01920C4: "bypass",
                     0xA0191FE4: "pending", 0xA01923A8: "pending"}
        hits = []
        self.trace = []

        def watch(uc, address, size, data):
            del size, data
            if address in endpoints:
                hits.append((endpoints[address], address,
                             uc.reg_read(UC_ARM_REG_R0)))
                uc.emu_stop()

        hook = self.uc.hook_add(UC_HOOK_CODE, watch)
        try:
            self.uc.reg_write(UC_ARM_REG_SP, 0xA201E000)
            self.uc.reg_write(UC_ARM_REG_LR, END)
            self.uc.emu_start(entry, END, count=1000)
        finally:
            self.uc.hook_del(hook)
        if len(hits) != 1:
            raise AssertionError(f"no unique early endpoint: {hits}")
        return hits[0]

    def files_action(self):
        # Proposed session lifecycle, not an asserted stock RTOS behavior.
        self.byte(SESSION, 0)
        return self.event(0x235)

    def reset(self):
        # Model only; no claim that a real reset clears every owner/queue.
        self.byte(SESSION, 0)


def custom_to_index(value):
    return (1, 2, 0)[value]


class Tests(unittest.TestCase):
    def test_single_hook_false_positive_for_early_reads(self):
        for entry in (0xA0191C34, 0xA0192004):
            with self.subTest(entry=hex(entry)):
                stored0 = Bench(True, setup=0)
                stored3 = Bench(True, setup=3)
                single = Bench(True, setup=0)
                single.event(0x237)
                self.assertEqual(stored0.early_check(entry)[0], "send")
                self.assertEqual(stored3.early_check(entry)[0], "bypass")
                outcome = single.early_check(entry)
                self.assertEqual((outcome[0], outcome[2]), ("send", 0xF0010314))
                self.assertEqual(single.byte(PREF + 0x77), 0)
                self.assertEqual(single.effective_start(), 0xA0233608)

    def test_three_known_read_contract(self):
        for entry in (0xA0191C34, 0xA0192004):
            with self.subTest(entry=hex(entry)):
                ref = Bench(True, setup=3)
                view = Bench(True, setup=0, early_adapter=True)
                self.assertEqual(view.early_check(entry)[0], "send")
                view.event(0x237)
                for kwargs in ({}, {"flags": 0x60}, {"flags": 0},
                               {"pending": 1}, {"serial": 1}, {"status": 1}):
                    self.assertEqual(view.early_check(entry, **kwargs)[0],
                                     ref.early_check(entry, **kwargs)[0])
                    early_hooks = [x for x in view.trace if x.startswith("early-adapter-")]
                    self.assertEqual(len(early_hooks), 1 if not kwargs else 0)
                # Restore serial after the negative control before comparing start.
                view.byte(PREF + 0xB9, 0)
                ref.byte(PREF + 0xB9, 0)
                self.assertEqual(view.effective_start(), ref.effective_start())
                self.assertEqual(view.byte(PREF + 0x77), 0)
                self.assertEqual(view.byte(PREF + 0x137), 0)
                # GUI/getter sees stored value; choosing Files clears session.
                view.files_action()
                self.assertEqual(view.byte(PREF + 0x77), 0)
                self.assertEqual(view.early_check(entry)[0], "send")
                self.assertEqual(view.effective_start(), 0xA022F3C8)

    def test_table_and_scoped_event_range(self):
        b = Bench()
        read32 = lambda a: struct.unpack("<I", bytes(b.uc.mem_read(a, 4)))[0]
        self.assertEqual(bytes(b.uc.mem_read(MENU, 24)), b"MENU_SETUP_USB_CONFIGURE")
        self.assertEqual((read32(MENU + 0x54), read32(MENU + 0x60)),
                         (3, 0xA0134D9C))
        # 0x237 is inside this dispatcher's 0x234..0x25b branch.
        self.assertEqual(bytes(b.uc.mem_read(0xA013B520, 4)).hex(), "8d0f4be2")
        self.assertNotIn("handler", b.event(0x237))
        self.assertNotIn("handler", b.event(0x25C))

    def test_original_three_are_unchanged(self):
        for choice in range(3):
            with self.subTest(choice=choice):
                a, b = Bench(False, 2, 0), Bench(True, 2, 0)
                a.byte(0xA0FBC19E, (choice + 1) % 3)
                b.byte(0xA0FBC19E, (choice + 1) % 3)
                ta, tb = a.event(0x234 + choice), b.event(0x234 + choice)
                self.assertEqual(ta, tb)
                self.assertIn("handler", ta)
                for address in (PREF + 0x77, PREF + 0x137, 0xA0FBC19E):
                    self.assertEqual(a.byte(address), b.byte(address))
                self.assertEqual(b.byte(PREF + 0x137), (2, 0, 1)[choice])
                self.assertEqual(b.byte(PREF + 0x77), (0, 0, 2)[choice])
                self.assertEqual(b.byte(SESSION), 0)

    def test_new_event_effective_read_and_manual_files(self):
        b = Bench(True)
        self.assertEqual(b.effective_start(), 0xA022F3C8)
        # Repeated synthetic CONNECT/VBUS inputs do not set the session.
        self.assertEqual(b.effective_start(), 0xA022F3C8)
        trace = b.event(0x237)
        expected = ["dispatch", "range", "select", "indirect", "handler",
                    "choose", "transient-callback-mock"]
        self.assertEqual([x for x in trace if x in expected], expected)
        self.assertNotIn("setter", trace)
        self.assertNotIn("save-mock", trace)
        self.assertEqual((b.byte(PREF + 0x77), b.byte(PREF + 0x137)), (0, 0))
        self.assertEqual(b.effective_start(), 0xA0233608)
        self.assertIn("effective-read-adapter", b.trace)
        b.files_action()
        self.assertEqual(b.effective_start(), 0xA022F3C8)
        self.assertEqual(b.byte(PREF + 0x77), 0)

    def test_expanded_bound_rejects_fifth_choice(self):
        b = Bench(True)
        self.assertNotIn("handler", b.event(0x238))
        self.assertEqual(b.byte(SESSION), 0)

    def test_reset_and_non_msc_persisted_value(self):
        b = Bench(True, custom=1, setup=2)
        self.assertEqual(b.effective_start(), 0xA0231FC8)
        b.event(0x237)
        self.assertEqual(b.effective_start(), 0xA0233608)
        self.assertEqual(b.byte(PREF + 0x77), 2)
        b.reset()
        self.assertEqual(b.effective_start(), 0xA0231FC8)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("rtos", type=Path, help="read-only unpacked _part_lrtos.a9s")
    args, unittest_args = parser.parse_known_args()
    IMAGE = args.rtos.read_bytes()
    actual = hashlib.sha256(IMAGE).hexdigest()
    if actual != SHA256:
        raise SystemExit(f"RTOS SHA-256 mismatch: {actual}")
    unittest.main(argv=[__file__, *unittest_args])
