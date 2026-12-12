"""Offline schedule: stock power probe + real ARM RPMsg + host selector.

Exclusivity, freshness, RELEASED, time and readiness are model inputs, not
hardware observations. USB actions are recorded, never executed.
"""
import ctypes as C
from importlib import import_module
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

power = import_module("test-power-phase")
pair = import_module("test-rpmsg-pair")
BOOT = 0x200000007
NONE, FILES, GRANT, READY, LINUX, HELLO = range(6)
REQUEST, FALLBACK, RELEASE = range(3)


class Frame(C.Structure):
    _fields_ = [("data", C.c_ubyte * 16)]


class Cold(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        power.PowerPhase.setUpClass()

    def setUp(self):
        self.p = power.PowerPhase()
        self.p.setUp()
        self.bus = pair.Pair()
        self.bus.parts = Path(sys.argv[1])
        self.bus.setUp()
        self.lib = C.CDLL(str(Path(sys.argv[2]).resolve()))
        fp = C.POINTER(Frame)
        for name, args in (
            ("cold_local", [C.c_uint64, C.c_int, fp]),
            ("cold_rtick", [C.c_uint64, fp]),
            ("cold_ltick", [C.c_uint64, fp]),
            ("cold_rrx", [C.c_uint64, fp, fp]),
            ("cold_lrx", [C.c_uint64, fp]),
        ):
            getattr(self.lib, name).argtypes = args
            getattr(self.lib, name).restype = C.c_int
        self.lib.cold_rboot.restype = C.c_uint64
        self.lib.cold_init()
        self.live = BOOT
        self.open = False
        self.stopped = False
        self.actions = []

    def phase(self, good=True):
        self.p.status_at_tick = 1 if good else 0
        self.p.run_power_phase(exclusive=True)
        self.open = self.p.open_arbitration(fresh=self.live == BOOT)
        return self.open

    def permitted(self):
        # A shutdown during an already opened arbitration must also fence
        # timeout and RELEASED, not just Linux's positive decision.
        if self.live != BOOT or self.p.shutdown_pending():
            self.stopped = True
        return self.open and not self.stopped

    def step(self, kind, event=None, incoming=None, out=None):
        """Only entry for scheduled model events, including RX and ticks."""
        if self.live != BOOT:
            # Invalidate both sides even when the policy gate is closed.
            self.lib.cold_local(self.live, FALLBACK, C.byref(Frame()))
            self.lib.cold_ltick(self.live, C.byref(Frame()))
        if not self.permitted():
            return NONE
        out = out if out is not None else Frame()
        if kind == "local":
            action = self.lib.cold_local(self.live, event, C.byref(out))
        elif kind == "rtick":
            action = self.lib.cold_rtick(self.live, C.byref(out))
        elif kind == "ltick":
            action = self.lib.cold_ltick(self.live, C.byref(out))
        elif kind == "rrx":
            action = self.lib.cold_rrx(self.live, C.byref(incoming), C.byref(out))
        elif kind == "lrx":
            action = self.lib.cold_lrx(self.live, C.byref(incoming))
        else:
            raise ValueError(kind)
        if action in (FILES, GRANT, LINUX):
            self.actions.append(action)
        return action

    def local(self, event, out=None):
        return self.step("local", event=event, out=out)

    def lose_start(self):
        self.live = 0
        self.assertEqual(self.local(FALLBACK), NONE)

    def wait_bind(self):
        self.bus.bind_until_wait()

    def finish_bind(self):
        self.bus.finish_bind()

    def transport(self, direction, tx):
        rx = Frame()
        self.assertEqual(self.bus.transfer(direction, pair.DELIVER,
                                           C.byref(tx), C.byref(rx)), pair.DELIVER)
        if self.bus.error is not None:
            raise self.bus.error
        return rx

    def exchange(self, first_ready):
        tx = Frame()
        self.assertEqual(self.step("rtick", out=tx), HELLO)
        rx = self.transport(pair.TO_LINUX, tx)
        self.assertEqual(self.step("lrx", incoming=rx), NONE)
        if not first_ready:
            self.assertEqual(self.local(REQUEST), NONE)
            self.assertEqual(self.local(RELEASE), NONE)
        self.assertEqual(self.step("ltick", out=tx), READY)
        rx = self.transport(pair.TO_RTOS, tx)
        result = self.step("rrx", incoming=rx, out=tx)
        if first_ready:
            self.assertEqual(result, NONE)
            self.assertEqual(self.local(REQUEST), NONE)
            result = self.local(RELEASE, out=tx)
        self.assertEqual(result, GRANT)
        rx = self.transport(pair.TO_LINUX, tx)
        self.assertEqual(self.step("lrx", incoming=rx), LINUX)
        self.assertEqual(self.step("lrx", incoming=rx), NONE)
        self.assertEqual(self.local(FALLBACK), NONE)
        self.assertEqual(self.lib.cold_owner(), 2)

    def test_normal_both_orders(self):
        for ready in (True, False):
            with self.subTest(ready=ready):
                if not ready:
                    self.setUp()
                self.assertTrue(self.phase())
                self.wait_bind()
                self.finish_bind()
                self.exchange(ready)
                self.p.assert_quiet()

    def test_late_bind_after_timeout(self):
        self.assertTrue(self.phase())
        self.wait_bind()
        self.assertEqual(self.local(REQUEST), NONE)
        # Independent timer executes while bind worker is still waiting.
        self.assertEqual(self.bus.r.events, [])
        self.assertEqual(self.local(FALLBACK), NONE)
        self.assertEqual(self.bus.r.events, [])
        self.assertEqual(self.lib.cold_owner(), 0)
        self.finish_bind()
        self.assertEqual(self.step("rtick"), NONE)
        self.assertEqual(self.lib.cold_owner(), 0)
        self.assertEqual(self.local(RELEASE), FILES)
        self.assertEqual(self.step("rtick"), NONE)
        self.assertEqual(self.actions, [FILES])
        self.p.assert_quiet()

    def shutdown(self):
        self.p.other_task(self.p.call, 0xA019CF5C, 0, 0)
        self.assertTrue(self.p.shutdown_pending())

    def test_shutdown_before_decision_and_while_waiting(self):
        for waiting in (False, True):
            with self.subTest(waiting=waiting):
                if waiting:
                    self.setUp()
                self.assertTrue(self.phase())
                if waiting:
                    self.wait_bind()
                    self.assertEqual(self.local(FALLBACK), NONE)
                self.shutdown()
                self.assertEqual(self.local(FALLBACK), NONE)
                self.assertEqual(self.local(RELEASE), NONE)
                self.assertEqual(self.actions, [])
                self.p.assert_quiet()

    def test_shutdown_after_ready_before_release(self):
        self.assertTrue(self.phase())
        self.wait_bind()
        self.finish_bind()
        tx = Frame()
        self.assertEqual(self.step("rtick", out=tx), HELLO)
        rx = self.transport(pair.TO_LINUX, tx)
        self.assertEqual(self.step("lrx", incoming=rx), NONE)
        self.assertEqual(self.step("ltick", out=tx), READY)
        rx = self.transport(pair.TO_RTOS, tx)
        self.assertEqual(self.step("rrx", incoming=rx, out=tx), NONE)
        self.assertEqual(self.local(REQUEST), NONE)
        self.shutdown()
        self.assertEqual(self.local(RELEASE), NONE)
        self.assertEqual(self.local(FALLBACK), NONE)
        self.assertEqual(self.lib.cold_owner(), 0)
        self.assertEqual(self.actions, [])
        self.p.assert_quiet()

    def test_shutdown_after_ready_transport_before_deciding_rx(self):
        self.assertTrue(self.phase())
        self.wait_bind()
        self.finish_bind()
        tx = Frame()
        self.assertEqual(self.step("rtick", out=tx), HELLO)
        hello = self.transport(pair.TO_LINUX, tx)
        self.assertEqual(self.step("lrx", incoming=hello), NONE)
        self.assertEqual(self.local(REQUEST), NONE)
        self.assertEqual(self.local(RELEASE), NONE)
        self.assertEqual(self.step("ltick", out=tx), READY)
        ready = self.transport(pair.TO_RTOS, tx)
        self.assertEqual(self.lib.cold_owner(), 0)
        self.shutdown()
        self.assertEqual(self.step("rrx", incoming=ready, out=tx), NONE)
        self.assertEqual(self.lib.cold_owner(), 0)
        self.assertEqual(self.step("rtick", out=tx), NONE)
        self.assertEqual(self.step("ltick", out=tx), NONE)
        self.assertEqual(self.step("lrx", incoming=hello), NONE)
        self.assertEqual(self.local(FALLBACK), NONE)
        self.assertEqual(self.local(RELEASE), NONE)
        self.assertEqual(self.actions, [])
        self.p.assert_quiet()

    def test_lost_start_terminal_c_participants_and_scheduler(self):
        self.assertTrue(self.phase())
        self.wait_bind()
        self.finish_bind()
        tx = Frame()
        self.assertEqual(self.step("rtick", out=tx), HELLO)
        hello = self.transport(pair.TO_LINUX, tx)
        self.assertEqual(self.step("lrx", incoming=hello), NONE)
        self.assertEqual(self.local(REQUEST), NONE)
        self.assertEqual(self.local(RELEASE), NONE)
        self.assertEqual(self.step("ltick", out=tx), READY)
        ready = self.transport(pair.TO_RTOS, tx)
        self.assertEqual(self.step("rrx", incoming=ready, out=tx), GRANT)
        grant = self.transport(pair.TO_LINUX, tx)  # delivered, not yet processed
        self.lose_start()
        self.assertTrue(self.stopped)
        self.assertEqual(self.lib.cold_rboot(), 0)
        self.assertEqual(self.lib.cold_lstate(), 3)  # STOPPED
        self.live = BOOT
        # Verify the scheduler latch independently of the C implementation.
        with patch.object(self.lib, "cold_local", side_effect=AssertionError("gate bypass")), \
             patch.object(self.lib, "cold_rtick", side_effect=AssertionError("gate bypass")), \
             patch.object(self.lib, "cold_ltick", side_effect=AssertionError("gate bypass")), \
             patch.object(self.lib, "cold_rrx", side_effect=AssertionError("gate bypass")), \
             patch.object(self.lib, "cold_lrx", side_effect=AssertionError("gate bypass")):
            self.assertEqual(self.local(FALLBACK), NONE)
            self.assertEqual(self.local(RELEASE), NONE)
            self.assertEqual(self.step("rtick"), NONE)
            self.assertEqual(self.step("ltick"), NONE)
            self.assertEqual(self.step("rrx", incoming=ready), NONE)
            self.assertEqual(self.step("lrx", incoming=grant), NONE)
        self.assertEqual(self.actions, [GRANT])
        # Deliberately bypass the scheduler only for this C terminal-state
        # probe: neither participant can be revived with the old BOOT.
        self.assertEqual(self.lib.cold_local(BOOT, FALLBACK, C.byref(tx)), NONE)
        self.assertEqual(self.lib.cold_local(BOOT, RELEASE, C.byref(tx)), NONE)
        self.assertEqual(self.lib.cold_lrx(BOOT, C.byref(grant)), NONE)
        self.assertEqual(self.lib.cold_rboot(), 0)
        self.assertEqual(self.lib.cold_lstate(), 3)
        self.assertEqual(self.lib.cold_owner(), 2)  # prior irreversible grant
        self.p.assert_quiet()

    def test_lost_start_and_bad_power(self):
        self.assertFalse(self.phase(good=False))
        self.assertEqual(self.local(FALLBACK), NONE)
        self.assertEqual(self.local(RELEASE), NONE)
        self.assertEqual(self.actions, [])
        self.setUp()
        self.assertTrue(self.phase())
        self.wait_bind()
        self.lose_start()
        self.assertEqual(self.local(FALLBACK), NONE)
        self.assertEqual(self.local(RELEASE), NONE)
        self.live = BOOT
        self.assertEqual(self.local(FALLBACK), NONE)
        self.assertEqual(self.local(RELEASE), NONE)
        self.assertTrue(self.stopped)
        self.assertEqual(self.lib.cold_owner(), 0)
        self.assertEqual(self.lib.cold_rboot(), 0)
        self.assertEqual(self.lib.cold_lstate(), 3)  # STOPPED
        # Direct C checks distinguish its terminal state from the scheduler latch.
        tx = Frame()
        self.assertEqual(self.lib.cold_local(BOOT, FALLBACK, C.byref(tx)), NONE)
        self.assertEqual(self.lib.cold_local(BOOT, RELEASE, C.byref(tx)), NONE)
        self.assertEqual(self.lib.cold_owner(), 0)
        self.assertEqual(self.lib.cold_rboot(), 0)
        self.assertEqual(self.lib.cold_lstate(), 3)
        self.assertEqual(self.actions, [])
        self.p.assert_quiet()


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit("usage: test-cold-start.py base-parts pair.so")
    unittest.main(argv=[sys.argv[0], "-v"])
