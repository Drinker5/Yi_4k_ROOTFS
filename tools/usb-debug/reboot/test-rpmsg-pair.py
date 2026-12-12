"""Pass the C boot selector's payloads through both Z16V13L ARM transports."""
import ctypes as C
from importlib import import_module
from pathlib import Path
import sys
import unittest

rtos = import_module("test-rpmsg-rtos")
linux = import_module("test-rpmsg-linux")
TO_LINUX, TO_RTOS = range(2)
DELIVER, NO_BUFFER, DROP = range(3)
Transfer = C.CFUNCTYPE(C.c_int, C.c_int, C.c_int, C.c_void_p, C.c_void_p)


class Pair(unittest.TestCase):
    boot = 0x200000007

    def setUp(self):
        self.r = rtos.RtosRpmsg(self.parts / "_part_lrtos.a9s")
        self.assertEqual(self.r.channel(False), -1)
        self.error = None
        self.transfers = 0
        self.hello_delivered = False
        self.first_grant = None

    def bind(self):
        self.bind_until_wait()
        self.finish_bind()

    def bind_until_wait(self):
        self.assertEqual(self.r.cold_bind_until_wait(), (rtos.DEVICE, 1, 3, 0xffffffff))

    def finish_bind(self):
        self.l = linux.LinuxRpmsg(self.parts.parent)
        self.assertEqual(len(self.r.submitted), 1)
        local = self.l.open_channel(peer=rtos.RTOS_EP, local=rtos.LINUX_EP,
                                    announcement=self.r.submitted[0])
        self.assertEqual(local, rtos.LINUX_EP)
        self.assertEqual(self.l.reply_to_announcement(), 0)
        reply = self.l.take_tx()
        self.assertEqual(reply, rtos.frame(local, rtos.RTOS_EP, self.r.submitted[0][16:]))
        self.assertEqual(self.r.receive(reply), ([], 1))
        self.assertEqual(self.r.events, [(rtos.DEVICE, 1)])
        self.r.finish_bind()

    def to_linux(self, data, fault):
        self.r.buffer_available = fault != NO_BUFFER
        status, frames, kicks = self.r.send(data)
        if fault == NO_BUFFER:
            self.assertEqual((status, frames, kicks), (-1, [], 0))
            return None
        self.assertEqual((status, kicks), (0, 1))
        self.assertEqual(frames, [rtos.frame(rtos.RTOS_EP, rtos.LINUX_EP, data)])
        if fault == DROP:
            return None
        records = self.l.inject_frame(frames[0])
        self.assertEqual(len(records), 1)
        source, payload = records[0]
        self.assertEqual(source, rtos.RTOS_EP)
        return payload

    def to_rtos(self, data, fault):
        status = self.l.send(data, buffer_available=fault != NO_BUFFER)
        packet = self.l.take_tx()
        if fault == NO_BUFFER:
            self.assertEqual(status, -12)
            self.assertIsNone(packet)
            return None
        self.assertEqual(status, 0)
        self.assertEqual(packet, rtos.frame(rtos.LINUX_EP, rtos.RTOS_EP, data))
        if fault == DROP:
            return None
        records, recycled = self.r.receive(packet)
        self.assertEqual((len(records), recycled), (1, 1))
        device, payload, priv, source = records[0]
        self.assertEqual((device, priv, source), (rtos.DEVICE, 0x1234, rtos.LINUX_EP))
        return payload

    def transfer(self, direction, fault, tx, rx):
        # ctypes callbacks cannot propagate exceptions across the C stack.
        try:
            self.transfers += 1
            data = C.string_at(tx, 16)
            self.assertIn(fault, (DELIVER, NO_BUFFER, DROP))
            # Independent wire oracle, including failed TX and a delayed
            # GRANT that the receiver rejects before looking at its bytes.
            boot = self.boot.to_bytes(8, "little")
            if direction == TO_LINUX:
                if self.hello_delivered:
                    self.assertEqual(data, b"YIB1GRNT" + boot)
                    if self.first_grant is None:
                        self.first_grant = data
                    else:
                        self.assertEqual(data, self.first_grant)
                else:
                    self.assertEqual(data, b"YIB1HELO" + boot)
                received = self.to_linux(data, fault)
                if fault == DELIVER:
                    self.hello_delivered = True
            else:
                self.assertEqual(direction, TO_RTOS)
                self.assertTrue(self.hello_delivered)
                self.assertEqual(data, b"YIB1RDY!" + boot)
                received = self.to_rtos(data, fault)
            if fault == DELIVER:
                self.assertEqual(received, data)
                C.memmove(rx, received, 16)
            else:
                self.assertIsNone(received)
            return fault
        except BaseException as exc:
            self.error = exc
            return -1

    def run_scenario(self, number):
        self.bind()
        self.check_driver(number)
        self.assertGreater(self.transfers, 0)

    def check_driver(self, number):
        result = self.driver.run_pair(number, Transfer(self.transfer))
        if self.error is not None:
            raise self.error
        self.assertEqual(result, 0, f"test-rpmsg-pair.c:{result}")

    def test_namespace_wait_with_independent_timer(self):
        self.r.buffer_available = False
        self.assertEqual(self.r.cold_bind_until_wait(), (rtos.DEVICE, 1, 3, 0xffffffff))
        self.check_driver(6)
        self.assertEqual(self.transfers, 0)
        self.assertEqual((self.r.submitted, self.r.events), ([], []))

    def test_namespace_reply_missing_and_boot_lost(self):
        self.assertEqual(self.r.cold_bind_until_wait(), (rtos.DEVICE, 1, 3, 0xffffffff))
        self.check_driver(7)
        self.assertEqual(self.transfers, 0)
        self.assertEqual((len(self.r.submitted), self.r.events), (1, []))

    def test_ready_first(self):
        self.run_scenario(0)

    def test_release_first(self):
        self.run_scenario(1)

    def test_tx_exhaustion_and_retry(self):
        self.run_scenario(2)

    def test_lost_grant_and_duplicate(self):
        self.run_scenario(3)

    def test_timeout_busy_card_late_ready(self):
        self.run_scenario(4)

    def test_continuity_lost_before_grant_processing(self):
        self.run_scenario(5)


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit("usage: test-rpmsg-pair.py base-parts pair.so [-v]")
    Pair.parts = Path(sys.argv[1])
    Pair.driver = C.CDLL(str(Path(sys.argv[2]).resolve()))
    Pair.driver.run_pair.argtypes = [C.c_int, Transfer]
    Pair.driver.run_pair.restype = C.c_int
    unittest.main(argv=[sys.argv[0], *sys.argv[3:]])
