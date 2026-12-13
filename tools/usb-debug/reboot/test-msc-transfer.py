"""YI 4K v1.10.52: order of MSC data, status and eject in emulated RAM."""
from importlib import import_module
import struct
import sys
import unittest

from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3

usb = import_module("test-usb-handoff")

# Synthetic USBX objects, endpoint buffers and card callbacks. No host I/O.
DEVICE, CLASS, STORE, INTERFACE, ACTIVATE = range(0xA1B10000, 0xA1B15000, 0x1000)
EP_IN, EP_OUT, TX, RX = range(0xA1B15000, 0xA1B19000, 0x1000)
STAGING, READ_BUFFER = 0xA1B20000, 0xA1B30000
READY, CARD_READ, CARD_WRITE = 0xA1B1B000, 0xA1B1B004, 0xA1B1B008
WRITE_EVENT, READ_EVENT = STORE + 0x210, STORE + 0x32C
NEXT_CBW, WAIT_READ = 0xA04BF270, 0xA04BE42C
READ, WRITE, START_STOP, TEST_READY, SYNC_CACHE = 0x28, 0x2A, 0x1B, 0, 0x35
BLOCK = bytes(range(256)) * 2


class TransferBench(usb.PreferenceBench):
    registered = True

    def setUp(self):
        super().setUp()
        self.poll(True)
        self.assertEqual(self.read(usb.USB_FLAGS) & 4, 4)
        self.trace = []
        self.flags = {WRITE_EVENT: 1, READ_EVENT: 1}
        self.card = bytes(512)
        self.write_error = False
        self.locked = False
        self.tag = 0
        self.stubs.update({
            0xA04B2264: 0,  # activate thread; schedule explicitly below
            0xA04BC8FC: 0, 0xA04BDAB8: 0,  # unrelated command templates
            0xA04B0B1C: 0,  # endpoint stall
        })
        for addr, value in (
            (0xA1A454CC, DEVICE), (DEVICE + 0x430, 3), (0xA1A4B878, STORE),
            (ACTIVATE + 8, INTERFACE), (ACTIVATE + 0x20, CLASS), (CLASS + 0x28, STORE),
            (INTERFACE + 0x34, EP_IN), (EP_IN + 0x14, 0x81), (EP_IN + 0x38, EP_OUT),
            (EP_IN + 0x50, TX), (EP_OUT + 0x50, RX),
            (STORE + 4, 1), (STORE + 0xC, 63), (STORE + 0x10, 512),
            (STORE + 0x28, 0xA04B4280), (STORE + 0x2C, 0xA04B484C), (STORE + 0x30, READY),
            (STORE + 0x204, STAGING), (STORE + 0x208, STAGING + 0x8000),
            (STORE + 0x20C, 0x8000), (STORE + 0x368, READ_BUFFER), (STORE + 0x378, 1),
            (0xA1A498A4, 1), (0xA1A4971C, CARD_READ), (0xA1A49720, CARD_WRITE),
        ):
            self.word(addr, value)
        self.activate(2)

    def activate(self, mode):
        self.word(DEVICE + 0x7A8, mode)
        self.call(0xA04BC578, ACTIVATE)
        self.assertEqual(self.read(0xA078D404), int(mode != 3))
        self.call(0xA04BF158, CLASS, stop=NEXT_CBW)

    def tearDown(self):
        self.assertEqual(self.io, ["read", "register"])
        self.assertEqual(self.messages, [])
        self.assertEqual(bool(self.read(usb.USB_FLAGS) & 4), self.registered)
        self.assertEqual(self.starts, 1)
        self.assertFalse(self.locked)

    def hook(self, cpu, pc, size, data):
        reg = cpu.reg_read
        if pc == 0xA04B13AC:
            ep, length = reg(UC_ARM_REG_R0) - 0x44, reg(UC_ARM_REG_R1)
            self.assertIn(ep, (EP_IN, EP_OUT))
            buf = self.read(ep + 0x50)
            if ep == EP_OUT:
                packet = self.cbw if length == 64 else BLOCK
                self.assertIn(length, (64, 512))
                cpu.mem_write(buf, packet)
                self.word(ep + 0x5C, len(packet))
            elif length == 13:
                self.trace.append("status")
                self.csw = bytes(cpu.mem_read(buf, length))
            else:
                self.assertEqual(length, 512)
                self.trace.append("data")
                self.received = bytes(cpu.mem_read(buf, length))
            self.stubs[pc] = 0
        elif pc in (0xA04B1960, 0xA04B198C):
            event, bit = reg(UC_ARM_REG_R0), reg(UC_ARM_REG_R1)
            self.assertIn(bit, (1, 0x10))
            if pc == 0xA04B1960:  # wait and consume; schedule only runnable tasks
                self.assertEqual(reg(UC_ARM_REG_R2), 3)
                self.assertEqual(self.flags[event] & bit, bit, "worker not ready")
                self.word(reg(UC_ARM_REG_R3), self.flags[event])
                self.flags[event] &= ~bit
            else:
                self.assertEqual(reg(UC_ARM_REG_R2), 0)
                self.flags[event] |= bit
                if bit == 0x10:
                    self.trace.append("queued")
            self.stubs[pc] = 0
        elif pc in (0xA03C3B80, 0xA03C3C5C) and reg(UC_ARM_REG_R0) == STORE + 0x378:
            taking = pc == 0xA03C3B80
            self.assertNotEqual(self.locked, taking, "unexpected wait or unlock")
            self.locked = taking
            self.stubs[pc] = 0
        elif pc == 0xA029C680:  # copy the received block to a worker buffer
            self.assertEqual(reg(UC_ARM_REG_R2), 512)
            cpu.mem_write(reg(UC_ARM_REG_R0), bytes(cpu.mem_read(reg(UC_ARM_REG_R1), 512)))
            self.stubs[pc] = 0
        elif pc == READY:
            self.word(reg(UC_ARM_REG_R3), 0)
            self.stubs[pc] = 0
        elif pc in (CARD_READ, CARD_WRITE):
            # The stock MSC adapter passes drive, data, sector and count.
            self.assertTrue(self.locked)
            self.assertEqual((reg(UC_ARM_REG_R0), reg(UC_ARM_REG_R2), reg(UC_ARM_REG_R3)),
                             (0, 7, 1))
            buf = reg(UC_ARM_REG_R1)
            if pc == CARD_READ:
                self.trace.append("read")
                cpu.mem_write(buf, self.card)
                self.stubs[pc] = 0
            else:
                self.trace.append("write")
                self.assertEqual(cpu.mem_read(buf, 512), BLOCK)
                if not self.write_error:
                    self.card = BLOCK
                self.stubs[pc] = int(self.write_error)
        super().hook(cpu, pc, size, data)

    def command(self, opcode, action=0, *, status=0, pause=None):
        self.tag += 1
        if opcode in (WRITE, READ):
            cdb = struct.pack(">BBIBHB", opcode, 0, 7, 0, 1, 0)
            length = 512
        elif opcode == SYNC_CACHE:
            cdb = bytes([opcode]) + bytes(9)
            length = 0
        else:
            cdb = bytes((opcode, 0, 0, 0, action, 0))
            length = 0
        self.cbw = struct.pack("<4sIIBBB16s", b"USBC", self.tag, length,
                               0x80 if opcode == READ else 0, 0, len(cdb), cdb)
        self.csw = None
        self.run_to(NEXT_CBW, NEXT_CBW + 12)
        self.run_to(NEXT_CBW + 12, pause or NEXT_CBW)
        if pause:
            self.assertIsNone(self.csw)
        else:
            self.check_status(status)

    def check_status(self, status):
        self.assertEqual(self.csw, struct.pack("<4sIIB", b"USBS", self.tag, 0, status))

    def worker(self, *, write):
        context = self.cpu.context_save()
        start, stop = (0xA04BF9D4, 0xA04BFA68) if write else (0xA04BFAE8, 0xA04BFB7C)
        self.call(start, CLASS, stop=stop, stack=usb.STACK - 0x20000)
        self.cpu.context_restore(context)


class Transfer(TransferBench):
    def test_write_then_eject_while_worker_pending(self):
        self.command(WRITE)
        self.assertEqual(self.trace, ["queued", "status"])
        self.command(START_STOP, 2)
        self.command(TEST_READY, status=1)
        self.assertEqual(self.cpu.mem_read(STORE + 0x24, 3), b"\x02\x3a\0")
        self.assertEqual(self.flags[WRITE_EVENT], 0x10)
        self.assertEqual(self.card, bytes(512))
        self.worker(write=True)
        self.assertEqual(self.trace, ["queued", "status", "status", "status", "write"])
        self.assertEqual(self.card, BLOCK)
        self.command(START_STOP, 3)
        self.command(TEST_READY)

    def test_worker_failure_after_write_status(self):
        self.command(WRITE)
        self.write_error = True
        self.worker(write=True)
        self.assertEqual(self.read(STORE + 0x124), 0xFF)
        self.assertEqual(self.card, bytes(512))
        self.command(START_STOP, 2)
        self.assertEqual(self.trace, ["queued", "status", "write", "status"])

    def test_write_completed_before_eject(self):
        self.command(WRITE)
        self.worker(write=True)
        self.assertEqual(self.flags[WRITE_EVENT], 1)
        self.command(START_STOP, 2)
        self.assertEqual(self.trace, ["queued", "status", "write", "status"])
        self.assertEqual(self.card, BLOCK)

    def test_eject_while_write_adapter_holds_mutex(self):
        self.command(WRITE)
        main = self.cpu.context_save()
        # Stop just before the backing store call, inside the MSC mutex.
        self.call(0xA04BF9D4, CLASS, stop=0xA04B48E0, stack=usb.STACK - 0x20000)
        worker = self.cpu.context_save()
        self.assertEqual(self.flags[WRITE_EVENT], 0)
        self.cpu.context_restore(main)
        self.assertTrue(self.locked)
        self.command(START_STOP, 2)
        self.assertTrue(self.locked)
        self.assertEqual(self.card, bytes(512))
        self.cpu.context_restore(worker)
        self.run_to(0xA04B48E0, 0xA04BFA68)
        self.assertEqual(self.card, BLOCK)
        self.assertEqual(self.flags[WRITE_EVENT], 1)
        self.assertEqual(self.trace, ["queued", "status", "status", "write"])

    def test_synchronize_cache_is_not_a_write_barrier(self):
        self.command(WRITE)
        self.command(SYNC_CACHE, status=1)
        self.assertIn(0xA063D3BC, self.logs)  # unsupported command
        self.assertEqual(self.cpu.mem_read(STORE + 0x24, 3), b"\x05\x20\0")
        self.assertEqual(self.flags[WRITE_EVENT], 0x10)
        self.worker(write=True)
        self.assertEqual(self.card, BLOCK)

    def test_reactivation_resets_ejected_state(self):
        self.command(START_STOP, 2)
        self.command(TEST_READY, status=1)
        self.activate(2)
        self.command(TEST_READY)

    def test_direct_write_waits_for_callback(self):
        self.activate(3)
        self.command(WRITE)
        self.assertEqual(self.trace, ["write", "status"])
        self.assertEqual(self.card, BLOCK)

    def test_direct_write_reports_callback_failure(self):
        self.activate(3)
        self.write_error = True
        self.command(WRITE, status=1)
        self.assertEqual(self.trace, ["write", "status"])
        self.assertEqual(self.card, bytes(512))

    def test_read_waits_for_data_before_status(self):
        self.card = BLOCK
        self.command(READ, pause=WAIT_READ)
        self.assertEqual(self.trace, ["read", "queued"])
        self.assertEqual(self.flags[READ_EVENT], 0x10)
        self.worker(write=False)
        self.assertEqual(self.received, BLOCK)
        self.run_to(WAIT_READ, NEXT_CBW)
        self.check_status(0)
        self.command(START_STOP, 2)
        self.assertEqual(self.trace, ["read", "queued", "data", "status", "status"])

    def test_read_status_alone_does_not_confirm_prior_queued_write(self):
        self.command(WRITE)
        self.command(READ, pause=WAIT_READ)
        self.worker(write=False)
        self.run_to(WAIT_READ, NEXT_CBW)
        self.check_status(0)
        self.assertEqual(self.received, bytes(512))
        self.assertEqual(self.flags[WRITE_EVENT], 0x10)
        self.worker(write=True)
        self.assertEqual(self.card, BLOCK)


class ClassStop(TransferBench):
    """Run ClassUnHook with a populated USBX class table, below the app layer."""
    registered = False
    main, writer, reader = CLASS + 0x30, STORE + 0x128, STORE + 0x250
    services = {
        0xA03C4694: "terminate", 0xA03C448C: "delete", 0xA03C3870: "drop-event",
        0xA03C3B20: "drop-mutex", 0xA04B1E40: "free", 0xA04B1F28: "free-read",
    }

    def setUp(self):
        super().setUp()
        del self.stubs[0xA04AFD68]  # run class clear, command 7 and storage reset
        self.calls = []
        self.refuse_delete = None
        for addr, value in (
            (DEVICE + 0x75C, 1), (DEVICE + 0x764, CLASS),
            (CLASS + 0x20, 1), (CLASS + 0x24, 0xA04BC824),
            (WRITE_EVENT, 1), (READ_EVENT, 1), (0xA1A4972C, 1),
            (CLASS + 0x108, 0xA1B40000), (STORE + 0x200, 0xA1B42000),
            (STORE + 0x328, 0xA1B44000), (STORE + 0x370, READ_BUFFER),
            (STORE + 0x374, READ_BUFFER + 0x8000),
        ):
            self.word(addr, value)

    def hook(self, cpu, pc, size, data):
        if pc in self.services:
            arg = cpu.reg_read(UC_ARM_REG_R0)
            self.calls.append((self.services[pc], arg))
            self.stubs[pc] = int(pc == 0xA03C448C and arg == self.refuse_delete)
        super().hook(cpu, pc, size, data)

    def stop_class(self):
        self.command(WRITE)
        self.command(START_STOP, 2)
        self.assertEqual(self.flags[WRITE_EVENT], 0x10)
        self.word(usb.BUFFER, 1)  # MSC class selector
        self.assertEqual(self.call(0xA04B3830, usb.BUFFER, stack=usb.STACK - 0x10000), 0)
        self.assertEqual(self.trace, ["queued", "status", "status"])
        self.assertEqual(self.card, bytes(512))
        self.assertEqual(self.calls[:2], [("terminate", self.main), ("delete", self.main)])
        if self.refuse_delete != self.main:
            self.assertEqual(self.calls[2:4], [("terminate", self.writer), ("delete", self.writer)])

    def test_stop_with_queued_write(self):
        self.stop_class()
        self.assertEqual(self.calls[4], ("drop-event", WRITE_EVENT))
        self.assertIn(("free", STAGING), self.calls)
        self.assertIn(("delete", self.reader), self.calls)
        self.assertEqual(self.read(0xA1A4B878), 0)
        self.assertEqual(self.read(CLASS + 0x20), 0)
        self.assertNotIn(0xA063D254, self.logs)

    def test_writer_delete_error_does_not_prevent_buffer_release_request(self):
        self.refuse_delete = self.writer
        self.stop_class()
        self.assertIn(0xA063D254, self.logs)
        self.assertIn(("free", STAGING), self.calls)
        self.assertIn(("free", STORE), self.calls)
        self.assertEqual(self.read(CLASS + 0x20), 0)
        self.assertNotIn(0xA0639ACC, self.logs)

    def test_main_delete_error_leaves_usb_x_slot_active(self):
        self.refuse_delete = self.main
        self.stop_class()
        self.assertIn(0xA0639ACC, self.logs)
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.read(0xA1A4B878), STORE)
        self.assertEqual(self.read(CLASS + 0x20), 1)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: test-msc-transfer.py base-parts [-v]")
    unittest.main(argv=[sys.argv[0], *sys.argv[2:]])
