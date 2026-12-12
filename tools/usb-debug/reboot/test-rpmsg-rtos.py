"""Offline ARM RTOS RPMsg TX/RX call boundaries; not a pair or device boot."""
import argparse
import hashlib
import struct
import unittest
from pathlib import Path

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                               UC_ARM_REG_R3, UC_ARM_REG_SP, UC_ARM_REG_LR,
                               UC_ARM_REG_PC)

BASE = 0xA0100000
DEVICE, CHANNEL, QUEUE, BUF, DATA = (0xA1000000, 0xA1001000, 0xA1002000,
                                     0xA1003000, 0xA1004000)
STACK, END, KICK, CALLBACK = 0xA101FFF0, 0xA1020000, 0xA1020100, 0xA1020200
RTOS_EP, LINUX_EP, NS = 0x400, 0x401, 0x35
WAIT_EVENT = 0xA03BC4AC
SERVICE = b"yi-boot-test".ljust(32, b"\0")
REGS = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)
HASH = "c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141"


class RtosRpmsg:
    """send(payload) returns (signed status, submitted bytes, kicks).

    channel(available) models lookup; receive(frame) runs RTOS RX dispatch.
    Set buffer_available before send. Calls share RAM.
    """
    def __init__(self, image):
        blob = Path(image).read_bytes()
        if hashlib.sha256(blob).hexdigest() != HASH:
            raise ValueError("unexpected RTOS SHA-256")
        self.u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        self.u.mem_map(BASE, 0x1800000)
        self.u.mem_write(BASE, blob)
        self.buffer_available = True
        self.tx_size = 32
        self.waiting = None
        self.available = False
        self.submitted = []
        self.kicks = 0
        self.callbacks = []
        self.rx_pending = False
        self.receiving = False
        self.recycled = 0
        self.events = []
        self.word(CHANNEL + 0x224, QUEUE)
        self.word(DEVICE + 0x4c, RTOS_EP)
        self.word(DEVICE + 0x50, NS)
        self.word(DEVICE + 0x58, CALLBACK)
        self.word(DEVICE + 0x5c, 0x1234)
        self.word(0xA17979c0, 1)
        self.word(0xA17979d0, DEVICE)
        self.word(0xA14452e0, 512)
        self.word(0xA17979bc, 1)  # skip stock blocking namespace handshake
        self.word(0xA17979cc, DATA + 0x100)
        self.word(0xA062acb4, DATA + 0x200)
        self.word(QUEUE + 0x60, KICK)
        self.u.hook_add(UC_HOOK_CODE, self.hook)

    def word(self, addr, value):
        self.u.mem_write(addr, struct.pack("<I", value & 0xffffffff))

    def read(self, addr):
        return struct.unpack("<I", self.u.mem_read(addr, 4))[0]

    def hook(self, u, pc, size, data):
        a = [u.reg_read(r) for r in REGS]
        result = 0
        if pc == 0xA03C97C4:
            result = CHANNEL if self.available else 0
        elif pc == 0xA03CCAF8:  # scheduler/lock token
            result = 1
        elif pc == 0xA03CC9A0:  # descriptor acquisition, synthetic queue
            if self.receiving:
                if self.rx_pending:
                    self.word(a[1], BUF)
                    self.word(a[2], self.rx_length)
                    self.rx_pending = False
                    result = 0
                else:
                    result = -1
            elif self.buffer_available:
                self.word(a[1], BUF)
                self.word(a[2], self.tx_size)
                result = 0
            else:
                result = -1
        elif pc == 0xA029C680:
            u.mem_write(a[0], bytes(u.mem_read(a[1], a[2])))
            result = a[0]
        elif pc == 0xA03CCA2C:
            if self.receiving:
                self.recycled += 1
            else:
                if a[2] != self.tx_size:
                    raise AssertionError("unexpected published descriptor size")
                self.submitted.append(bytes(u.mem_read(BUF, a[2])))
        elif pc == KICK:
            self.kicks += 1
        elif pc == CALLBACK:
            self.callbacks.append((a[0], bytes(u.mem_read(a[1], a[2])), a[3],
                                   self.read(u.reg_read(UC_ARM_REG_SP))))
        elif pc == 0xA03BC4E8:
            self.events.append((a[0], a[1]))
        elif pc not in (0xA03CCB38, 0xA03CCB70, 0xA03CCBB0):
            return
        u.reg_write(UC_ARM_REG_R0, result & 0xffffffff)
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))

    def call(self, pc, *args, extra=(), stop=END, stack=STACK):
        self.u.reg_write(UC_ARM_REG_SP, stack)
        self.u.reg_write(UC_ARM_REG_LR, END)
        for i, value in enumerate(extra):
            self.word(stack + 4*i, value)
        for reg, value in zip(REGS, (*args, 0, 0, 0, 0)):
            self.u.reg_write(reg, value)
        self.u.emu_start(pc, stop, count=10000)
        if self.u.reg_read(UC_ARM_REG_PC) != stop:
            raise RuntimeError("instruction limit exceeded")
        result = self.u.reg_read(UC_ARM_REG_R0)
        return result if result < 0x80000000 else result - 0x100000000

    def channel(self, available):
        self.available = available
        return self.call(0xA03C982C, DEVICE, DATA + 0x300)

    def cold_bind_until_wait(self):
        """Stop at the ThreadX wait entry, without fabricating a wakeup."""
        self.available = True
        self.tx_size = 56
        self.word(0xA17979bc, 0)
        self.u.mem_write(DEVICE + 0x2c, SERVICE)
        # A separate stack keeps this suspended call intact during RX.
        self.call(0xA03C982C, DEVICE, DATA + 0x300, stop=WAIT_EVENT, stack=STACK - 0x4000)
        self.waiting = self.u.context_save()
        return (*(self.u.reg_read(r) for r in REGS[:3]), self.read(self.u.reg_read(UC_ARM_REG_SP)))

    def finish_bind(self):
        """Resume at the wait return after a modeled ThreadX event."""
        if not self.waiting or self.events != [(DEVICE, 1)] or self.read(DEVICE + 0x50) == NS:
            raise RuntimeError("no matching peer event")
        self.u.context_restore(self.waiting)
        self.waiting = None
        self.word(self.u.reg_read(UC_ARM_REG_R3), 1)
        self.u.reg_write(UC_ARM_REG_R0, 0)
        self.u.emu_start(self.u.reg_read(UC_ARM_REG_LR), END, count=100)
        if self.u.reg_read(UC_ARM_REG_PC) != END or self.u.reg_read(UC_ARM_REG_R0) != 0:
            raise RuntimeError("RTOS bind failed")
        self.tx_size = 32

    def send(self, payload):
        if len(payload) != 16:
            raise ValueError("payload must be exactly 16 bytes")
        if not self.read(DEVICE + 0x28):
            raise RuntimeError("channel not bound")
        peer = self.read(DEVICE + 0x50)
        if peer == NS:
            raise RuntimeError("peer endpoint not established")
        self.u.mem_write(DATA, bytes(payload))
        before, kicks = len(self.submitted), self.kicks
        status = self.call(0xA03C95C0, DEVICE, RTOS_EP, peer, DATA, extra=(16,))
        return status, self.submitted[before:], self.kicks - kicks

    def receive(self, frame):
        """Inject one 32/56-byte descriptor, return (callback records, recycled)."""
        if len(frame) not in (32, 56):
            raise ValueError("expected 32-byte data or 56-byte namespace frame")
        if struct.unpack_from("<H", frame, 12)[0] != len(frame) - 16:
            raise ValueError("descriptor and header length must agree")
        if not self.read(DEVICE + 0x28):
            raise RuntimeError("channel not bound")
        self.u.mem_write(BUF, bytes(frame))
        self.rx_length, self.rx_pending, self.receiving = len(frame), True, True
        before, recycled = len(self.callbacks), self.recycled
        try:
            self.call(0xA03C92A8, QUEUE)
        finally:
            self.receiving = False
        return self.callbacks[before:], self.recycled - recycled


def frame(src, dst, payload):
    return struct.pack("<IIIHH", src, dst, 0, len(payload), 0) + payload


class Tests(unittest.TestCase):
    def setUp(self):
        self.b = RtosRpmsg(self.image)

    def test_cold_bind_publishes_then_waits(self):
        self.assertEqual(self.b.cold_bind_until_wait(), (DEVICE, 1, 3, 0xffffffff))
        request = SERVICE + struct.pack("<II", RTOS_EP, 0)
        self.assertEqual(self.b.submitted, [frame(RTOS_EP, NS, request)])
        self.assertEqual(self.b.kicks, 1)
        self.assertEqual(self.b.read(DEVICE + 0x50), NS)

    def test_cold_bind_waits_even_when_no_descriptor(self):
        self.b.buffer_available = False
        self.assertEqual(self.b.cold_bind_until_wait(), (DEVICE, 1, 3, 0xffffffff))
        self.assertEqual((self.b.submitted, self.b.kicks, self.b.events), ([], 0, []))
        self.assertEqual(self.b.read(DEVICE + 0x28), CHANNEL)
        self.assertEqual(self.b.read(DEVICE + 0x50), NS)

    def test_late_channel(self):
        self.assertEqual(self.b.channel(False), -1)
        self.assertEqual(self.b.read(DEVICE + 0x28), 0)
        with self.assertRaises(RuntimeError):
            self.b.send(bytes(16))
        self.assertEqual((self.b.submitted, self.b.kicks), ([], 0))
        self.assertEqual(self.b.channel(True), 0)
        self.assertEqual(self.b.read(DEVICE + 0x28), CHANNEL)
        with self.assertRaises(RuntimeError):
            self.b.send(bytes(16))
        self.assertEqual(self.b.receive(frame(LINUX_EP, RTOS_EP, bytes(40))), ([], 1))
        self.assertEqual(self.b.read(DEVICE + 0x50), LINUX_EP)
        self.assertEqual(self.b.send(bytes(range(16)))[0], 0)

    def test_frames_and_retry(self):
        self.assertEqual(self.b.channel(True), 0)
        self.b.receive(frame(LINUX_EP, RTOS_EP, bytes(40)))
        for payload in (b"HELLO".ljust(16, b"\0"), b"READY".ljust(16, b"\0"),
                        b"GRANT".ljust(16, b"\0"), bytes(range(16))):
            self.b.buffer_available = False
            before = len(self.b.submitted), self.b.kicks
            self.assertEqual(self.b.send(payload), (-1, [], 0))
            self.assertEqual((len(self.b.submitted), self.b.kicks), before)
            self.b.buffer_available = True
            status, frames, kicks = self.b.send(payload)
            self.assertEqual((status, kicks, len(frames)), (0, 1, 1))
            self.assertEqual(frames[0], frame(RTOS_EP, LINUX_EP, payload))
            self.assertNotEqual(struct.unpack_from("<I", frames[0], 4)[0], NS)
        with self.assertRaises(ValueError):
            self.b.send(b"short")

    def test_failed_rebind_retains_old_pointer(self):
        self.assertEqual(self.b.channel(True), 0)
        self.assertEqual(self.b.channel(False), -1)
        self.assertEqual(self.b.read(DEVICE + 0x28), CHANNEL)
        self.assertEqual((self.b.submitted, self.b.kicks), ([], 0))

    def test_receive_and_reply(self):
        self.assertEqual(self.b.channel(True), 0)
        self.assertEqual(self.b.receive(frame(LINUX_EP, RTOS_EP, bytes(40))), ([], 1))
        self.assertEqual(self.b.events, [(DEVICE, 1)])
        payload = bytes(range(16))
        records, recycled = self.b.receive(frame(LINUX_EP, RTOS_EP, payload))
        self.assertEqual((records, recycled), ([(DEVICE, payload, 0x1234, LINUX_EP)], 1))
        status, frames, kicks = self.b.send(payload)
        self.assertEqual((status, frames, kicks), (0, [frame(RTOS_EP, LINUX_EP, payload)], 1))
        self.assertEqual(self.b.receive(frame(LINUX_EP + 1, RTOS_EP, payload)), ([], 1))
        self.assertEqual(self.b.receive(frame(LINUX_EP, RTOS_EP + 1, payload)), ([], 1))
        self.assertEqual(self.b.read(DEVICE + 0x50), LINUX_EP)

    def test_namespace_length_and_destination_gate(self):
        self.b.channel(True)
        self.assertEqual(self.b.receive(frame(LINUX_EP, RTOS_EP, bytes(16))), ([], 1))
        self.assertEqual(self.b.receive(frame(LINUX_EP, RTOS_EP + 1, bytes(40))), ([], 1))
        self.assertEqual(self.b.read(DEVICE + 0x50), NS)
        self.assertEqual(self.b.events, [])
        self.assertEqual((self.b.submitted, self.b.kicks), ([], 0))
        with self.assertRaises(RuntimeError):
            self.b.send(bytes(16))
        with self.assertRaises(ValueError):
            self.b.receive(frame(LINUX_EP, RTOS_EP, bytes(16))[:-1] + b"")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("image", type=Path)
    args = parser.parse_args()
    Tests.image = args.image
    unittest.main(argv=[__file__], verbosity=2)
