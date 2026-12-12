"""19zh: RTOS aipc_vfs worker ordering. Only modeled queues and RAM buffers."""
from importlib import import_module
import struct
import sys
import unittest

usb = import_module("test-usb-handoff")
POOL, OPS, SG = 0xA1797D74, 0xA1797D38, 0xA1797CFC
ENTRY, WORKER, LOOP = 0xA03CB2E4, 0xA03CB354, 0xA03CB368
GET, PUT = 0xA03BC56C, 0xA03BC598
REQUEST, PAYLOAD, PAGE = 0xA1B20000, 0xA1B21000, 0xA1B22000
TELL, WRITE = 0xA1B23000, 0xA1B23004
MOUNT, WRITE_SG, WRITE_OP = 13, 7, 16
DATA = bytes(range(256)) * 16


class VfsDrain(usb.UsbBench):
    def setUp(self):
        super().setUp()
        self.cpu.reg_write(usb.UC_ARM_REG_C1_C0_2, 0xF00000)
        self.cpu.reg_write(usb.UC_ARM_REG_FPEXC, 0x40000000)
        self.buffers = [0xA1797DC0 + i * 0x800 for i in range(4)]
        self.queue = {POOL: self.buffers.copy(), OPS: [], SG: []}
        self.trace = []
        self.replies = []
        self.fail_write = False
        self.flags = 3
        self.word(0xA179FCA0 + 0x14, TELL)
        self.word(0xA179FCA0 + 0x0C, WRITE)
        self.cpu.mem_write(PAGE, DATA)
        self.stubs.update({GET: 0, PUT: 0, 0xA03BC4AC: 0, 0xA03BC4F0: 0,
                           0xA03BC4E8: 0, 0xA049878C: 0, 0xA03C9C98: 0, TELL: 0})

    def hook(self, cpu, pc, size, data):
        reg = cpu.reg_read
        r0, r1 = reg(usb.UC_ARM_REG_R0), reg(usb.UC_ARM_REG_R1)
        if pc == GET:
            self.word(r1, self.queue[r0].pop(0))
        elif pc == PUT:
            self.queue[r0].append(self.read(r1))
        elif pc in (0xA03BC4AC, 0xA03BC4F0, 0xA03BC4E8):
            self.assertEqual(r0, 0xA1797B8C)
            if pc == 0xA03BC4AC:
                self.assertTrue(self.flags & r1)
                self.word(reg(usb.UC_ARM_REG_R3), self.flags & r1)
            elif pc == 0xA03BC4F0:
                self.flags &= ~r1
            else:
                self.flags |= r1
        elif pc == TELL:
            self.assertEqual(r0, 1)
            cpu.reg_write(usb.UC_ARM_REG_R1, 0)
        elif pc == WRITE:
            count = reg(usb.UC_ARM_REG_R2)
            self.assertEqual((r1, count, reg(usb.UC_ARM_REG_R3)), (1, len(DATA), 1))
            self.assertEqual(cpu.mem_read(r0, count), DATA)
            self.trace.append("write-failed" if self.fail_write else "write")
            self.stubs[pc] = 0 if self.fail_write else count
        elif pc == 0xA03C9C98:
            reply = bytes(cpu.mem_read(r1, reg(usb.UC_ARM_REG_R2)))
            self.replies.append(reply)
            self.trace.append((reply[0], reply[1], len(reply)))
        super().hook(cpu, pc, size, data)

    def submit(self, op):
        # 8-byte common header; a single contiguous page for the file handle 1.
        body = struct.pack("<IIQII", 1, 1, 0, PAGE, len(DATA)) if op == WRITE_SG else b"c:/*\0"
        msg = struct.pack("<BBHI", op, 0, 0, 0) + body
        self.cpu.mem_write(PAYLOAD, msg)
        self.cpu.mem_write(REQUEST, struct.pack("<II", len(msg), PAYLOAD))
        self.assertEqual(self.call(ENTRY, 0, REQUEST), 0)

    def process(self, queue, stop=0xA03CB3AC):
        self.assertTrue(self.queue[queue])
        self.call(WORKER, queue, stop=stop)
        if stop == 0xA03CB3AC:
            self.run_to(stop, LOOP)

    def test_mount_reply_can_precede_pending_scatter_gather_write(self):
        self.submit(WRITE_SG)
        self.submit(MOUNT)
        self.process(OPS)
        self.assertEqual(self.trace, [(MOUNT, 1, 8)])
        self.assertEqual(len(self.queue[SG]), 1)
        self.process(SG)
        self.assertEqual(self.flags, 2)
        self.assertEqual(self.trace, [(MOUNT, 1, 8)])
        self.process(OPS)
        self.assertEqual(self.trace, [(MOUNT, 1, 8), "write", (WRITE_OP, 0, 32)])
        self.assertEqual(self.flags, 3)
        self.assertCountEqual(self.queue[POOL], self.buffers)

    def test_empty_queues_during_write_do_not_imply_idle(self):
        self.submit(WRITE_SG)
        self.process(SG, stop=0xA03CBBD8)
        self.assertEqual((self.queue[OPS], self.queue[SG]), ([], []))
        self.assertEqual(self.flags, 2)
        self.run_to(0xA03CBBD8, LOOP)
        self.process(OPS, stop=0xA03CB6FC)
        self.assertEqual((self.queue[OPS], self.queue[SG]), ([], []))
        self.assertEqual(self.trace, [])
        self.run_to(0xA03CB6FC, LOOP)
        self.assertEqual(self.trace, ["write", (WRITE_OP, 0, 32)])
        self.assertCountEqual(self.queue[POOL], self.buffers)

    def test_replies_for_full_and_zero_byte_writes(self):
        for fail in (False, True):
            self.fail_write = fail
            self.submit(WRITE_SG)
            self.process(SG)
            self.submit(MOUNT)
            self.process(OPS)
            self.process(OPS)
            self.assertEqual(0xA060E578 in self.logs, fail)
            self.assertEqual(self.trace[-3:], ["write-failed" if fail else "write",
                                              (WRITE_OP, 0, 32), (MOUNT, 1, 8)])
            self.assertCountEqual(self.queue[POOL], self.buffers)
        self.assertEqual(self.replies[:2], self.replies[2:])


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: test-vfs-drain.py base-parts [-v]")
    unittest.main(argv=[sys.argv[0], *sys.argv[2:]])
