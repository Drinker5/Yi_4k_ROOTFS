"""Offline schedule: stock power probe + real ARM RPMsg + host selector.

Exclusivity, freshness, card reports, time and readiness are model inputs, not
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
timer = import_module("test-timer-rtos")
prebind = import_module("test-timer-prebind")
writeback = import_module("test-card-writeback")
BOOT = 0x200000007
NONE, FILES, GRANT, READY, LINUX, HELLO = range(6)
REQUEST, FALLBACK, RELEASE = range(3)
BATCH = 0x300000002
LINUX_FENCED, RTOS_FENCED, FLUSH_DONE, FAILED = range(4)
IDLE, FENCING, FLUSH_PENDING, DRAINED, BLOCKED = range(5)
SYNC_CHECKED, WRITES_CHECKED, NO_DIRTY_DATA = 1, 2, 4
ALL_CHECKS = SYNC_CHECKED | WRITES_CHECKED | NO_DIRTY_DATA
CMD13, STATUS22, PERF4, PERF260, WRITE261, BUSY_END_MS, READ261 = range(1, 8)


class Sample(C.Structure):
    _fields_ = [("kind", C.c_uint32), ("value", C.c_uint32)]


class Trace(C.Structure):
    _fields_ = [("boot", C.c_uint64), ("batch", C.c_uint64),
                ("count", C.c_uint32), ("samples", Sample * 16)]


def model_sd(boot, batch, *, flush_bit=0):
    # Independent trace fixture; no command is issued to the physical card.
    events = [(CMD13, 0xe00), (CMD13, 0x900), (STATUS22, 4), (PERF4, 1),
              (PERF260, 1), (WRITE261, 1), (BUSY_END_MS, 12),
              (READ261, flush_bit), (CMD13, 0x900)]
    return C.pointer(Trace(boot, batch, len(events), (Sample * 16)(*events)))


class Flush(C.Structure):
    _fields_ = [("requested", C.c_uint64), ("completed", C.c_uint64),
                ("sync_error", C.c_uint32), ("write_error", C.c_uint32),
                ("checks", C.c_uint32), ("sd", C.POINTER(Trace))]


class Frame(C.Structure):
    _fields_ = [("data", C.c_ubyte * 16)]


class Cold(unittest.TestCase):
    boot = BOOT  # Supplied independently for each modeled full launch.

    @classmethod
    def setUpClass(cls):
        power.PowerPhase.setUpClass()
        writeback.Writeback.setUpClass()

    def setUp(self):
        self.p = power.PowerPhase()
        self.p.setUp()
        self.bus = pair.Pair()
        self.bus.boot = self.boot
        self.bus.parts = Path(sys.argv[1])
        self.bus.setUp()
        self.lib = C.CDLL(str(Path(sys.argv[2]).resolve()))
        fp = C.POINTER(Frame)
        for name, args in (
            ("cold_local", [C.c_uint64, C.c_int, fp]),
            ("cold_begin", [C.c_uint64, C.c_uint64]),
            ("cold_report", [C.c_uint64, C.c_uint64, C.c_uint64, C.c_int,
                             C.POINTER(Flush), fp]),
            ("cold_rtick", [C.c_uint64, fp]),
            ("cold_ltick", [C.c_uint64, fp]),
            ("cold_rrx", [C.c_uint64, fp, fp]),
            ("cold_lrx", [C.c_uint64, fp]),
        ):
            getattr(self.lib, name).argtypes = args
            getattr(self.lib, name).restype = C.c_int
        self.lib.cold_rboot.restype = C.c_uint64
        self.lib.cold_init.argtypes = [C.c_uint64]
        self.lib.cold_init.restype = None
        self.lib.cold_init(self.boot)
        self.live = self.boot
        self.open = False
        self.stopped = False
        self.actions = []
        # Model time only: deadline begins when arbitration opens, before bind.
        self.now = 0
        self.deadline = None
        self.expired = False

    def phase(self, good=True, deadline_ticks=10, timer_armed=None):
        self.p.status_at_tick = 1 if good else 0
        self.p.run_power_phase(exclusive=True)
        if timer_armed is not None:
            self.bus.r = timer.Bench(self.bus.parts / "_part_lrtos.a9s",
                                     armed=timer_armed)
            self.advance(self.bus.r.read(timer.CLOCK))
        self.open = self.p.open_arbitration(fresh=bool(self.live) and self.live == self.boot)
        if self.open and self.deadline is None:
            self.deadline = self.now + deadline_ticks
        return self.open

    def advance(self, now):
        self.assertGreaterEqual(now, self.now)
        self.now = now

    def permitted(self):
        # A shutdown during an already opened arbitration must also fence
        # timeout and RELEASED, not just Linux's positive decision.
        if self.live != self.boot or self.p.shutdown_pending():
            self.stopped = True
        return self.open and not self.stopped

    def step(self, kind, event=None, incoming=None, out=None):
        """One scheduled event; a timeout decision preempts the submitted event.

        Preemption is only a harness scheduling boundary: the caller must
        reschedule the unprocessed event. It does not stop Linux hardware.
        """
        if self.live != self.boot:
            # Invalidate both sides even when the policy gate is closed.
            self.lib.cold_local(self.live, FALLBACK, C.byref(Frame()))
            self.lib.cold_ltick(self.live, C.byref(Frame()))
        if not self.permitted():
            return NONE
        out = out if out is not None else Frame()
        timeout_action = NONE
        if not self.expired and self.now >= self.deadline:
            self.expired = True
            timeout_action = self.lib.cold_local(self.live, FALLBACK, C.byref(Frame()))
            if timeout_action in (FILES, GRANT, LINUX):
                self.actions.append(timeout_action)
            if timeout_action != NONE:
                return timeout_action
        if kind == "deadline":
            return NONE
        if kind == "local":
            action = self.lib.cold_local(self.live, event, C.byref(out))
        elif kind == "report":
            action = self.lib.cold_report(self.live, *event, C.byref(out))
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
        # Shorthand for a successful sequence in the original schedules.
        # Tests with delayed reports below schedule each event separately.
        if event == RELEASE:
            if self.permitted() and self.lib.cold_phase() == IDLE:
                self.assertTrue(self.lib.cold_begin(self.live, BATCH))
                self.assertEqual(self.report(LINUX_FENCED), NONE)
                self.assertEqual(self.report(RTOS_FENCED), NONE)
            return self.report(FLUSH_DONE, out=out)
        return self.step("local", event=event, out=out)

    def report(self, report, origin=None, batch=BATCH, out=None):
        # Original schedules model a confirmed, empty batch.
        if origin is None:
            origin = self.boot
        proof = (Flush(checks=ALL_CHECKS, sd=model_sd(origin, batch))
                 if report == FLUSH_DONE else None)
        return self.step("report", event=(origin, batch, report, proof), out=out)

    def test_writeback_before_usb_decision(self):
        # Single modeled write. Use the actual inner return and dirty flags
        # even though the outer ARM slot walk reports zero throughout.
        for response, count, media in ((0, 0, True), (1, 1, True),
                                       (0, 1, False), (0, 1, True)):
            with self.subTest(response=response, count=count, media=media):
                self.setUp()
                self.assertTrue(self.phase())
                ready = self.ready_frame()
                self.assertEqual(self.local(REQUEST), NONE)
                self.assertEqual(self.step("rrx", incoming=ready), NONE)
                self.assertTrue(self.lib.cold_begin(BOOT, BATCH))
                self.assertEqual(self.report(LINUX_FENCED), NONE)
                self.assertEqual(self.report(RTOS_FENCED), NONE)
                self.assertEqual(self.lib.cold_phase(), FLUSH_PENDING)

                w = writeback.Writeback()
                w.setUp()
                w.stubs[0xA029BC84] = 0
                w.response, w.completed = response, count
                self.assertEqual(w.call(0xA0222E20), 0)
                (status,) = [row[1] for row in w.trace if row[0] == "sync-return"]
                (call,) = w.calls
                checks = SYNC_CHECKED | WRITES_CHECKED
                if not (w.read(writeback.CACHE) & 2 or w.read(writeback.ENTRY) & 4):
                    checks |= NO_DIRTY_DATA
                proof = Flush(call[3], w.completed, status, w.response, checks,
                              model_sd(BOOT, BATCH) if media else None)
                grant = Frame()
                result = self.step("report", event=(BOOT, BATCH, FLUSH_DONE, proof), out=grant)
                if (response, count, media) == (0, 1, True):
                    self.assertEqual(result, GRANT)
                    rx = self.transport(pair.TO_LINUX, grant)
                    self.assertEqual(self.step("lrx", incoming=rx), LINUX)
                    self.assertEqual(self.actions, [GRANT, LINUX])
                else:
                    self.assertEqual(result, NONE)
                    self.assertEqual(self.lib.cold_phase(), BLOCKED)
                    self.advance(self.deadline)
                    self.assertEqual(self.step("deadline"), NONE)
                    self.assertEqual(self.report(FLUSH_DONE), NONE)
                    self.assertEqual(self.lib.cold_owner(), 0)
                    self.assertEqual(self.actions, [])
                self.p.assert_quiet()

    def test_card_reports_after_ready(self):
        for last in ("linux", "rtos"):
            with self.subTest(last=last):
                self.setUp()
                self.assertTrue(self.phase())
                self.assertFalse(self.lib.cold_begin(BOOT, BATCH))
                ready = self.ready_frame()
                self.assertEqual(self.local(REQUEST), NONE)
                self.assertEqual(self.step("rrx", incoming=ready), NONE)
                self.assertFalse(self.lib.cold_begin(BOOT, 0))
                self.assertTrue(self.lib.cold_begin(BOOT, BATCH))
                self.assertEqual(self.step("local", event=RELEASE), NONE)
                first, second = (RTOS_FENCED, LINUX_FENCED) if last == "linux" else (
                    LINUX_FENCED, RTOS_FENCED)
                for _ in range(2):
                    self.assertEqual(self.report(first), NONE)
                self.assertEqual(self.report(second, batch=2), NONE)
                self.assertEqual(self.report(second, origin=7), NONE)
                self.assertEqual(self.report(FLUSH_DONE), NONE)
                self.assertEqual(self.lib.cold_phase(), FENCING)
                self.assertEqual(self.report(second), NONE)
                self.assertEqual(self.lib.cold_phase(), FLUSH_PENDING)
                self.assertFalse(self.lib.cold_begin(BOOT, BATCH + 1))
                self.assertEqual(self.report(FLUSH_DONE, batch=BATCH - 1), NONE)
                self.assertEqual(self.report(FLUSH_DONE, origin=7), NONE)
                self.assertEqual(self.lib.cold_owner(), 0)
                grant = Frame()
                self.assertEqual(self.report(FLUSH_DONE, out=grant), GRANT)
                self.assertEqual(self.lib.cold_phase(), DRAINED)
                self.assertEqual(self.report(FLUSH_DONE), NONE)
                rx = self.transport(pair.TO_LINUX, grant)
                self.assertEqual(self.step("lrx", incoming=rx), LINUX)
                self.assertEqual(self.actions, [GRANT, LINUX])
                self.p.assert_quiet()

    def test_missing_linux_fence_during_bind(self):
        # If bind is the only channel for the fence, a deadline cannot stand
        # in for it. Late binding alone cannot complete the barrier either.
        self.assertTrue(self.phase())
        self.wait_bind()
        self.assertEqual(self.local(REQUEST), NONE)
        self.assertTrue(self.lib.cold_begin(BOOT, BATCH))
        self.assertEqual(self.report(RTOS_FENCED), NONE)
        self.advance(self.deadline)
        self.assertEqual(self.step("deadline"), NONE)
        self.assertEqual(self.report(FLUSH_DONE), NONE)
        self.assertEqual(self.bus.r.events, [])
        self.finish_bind()
        self.assertEqual(self.step("rtick"), NONE)
        self.assertEqual(self.lib.cold_phase(), FENCING)
        self.assertEqual(self.lib.cold_owner(), 0)
        self.assertEqual(self.actions, [])
        self.p.assert_quiet()

    def test_card_timeout_during_bind(self):
        # Here a separate, simulated source can certify the Linux fence.
        for fault in ("none", "fence", "flush", "shutdown", "lost"):
            with self.subTest(fault=fault):
                self.setUp()
                self.assertTrue(self.phase())
                self.wait_bind()
                self.assertEqual(self.local(REQUEST), NONE)
                self.assertTrue(self.lib.cold_begin(BOOT, BATCH))
                self.assertEqual(self.report(RTOS_FENCED), NONE)
                if fault == "fence":
                    self.assertEqual(self.report(FAILED), NONE)
                self.advance(self.deadline)
                self.assertEqual(self.step("deadline"), NONE)
                self.assertEqual(self.report(FLUSH_DONE), NONE)
                self.assertEqual(self.lib.cold_owner(), 0)
                self.assertEqual(self.report(LINUX_FENCED), NONE)
                if fault == "flush":
                    self.assertEqual(self.report(FAILED), NONE)
                elif fault == "shutdown":
                    self.shutdown()
                elif fault == "lost":
                    self.live = 0
                if fault in ("fence", "flush"):
                    self.assertEqual(self.lib.cold_phase(), BLOCKED)
                    self.assertFalse(self.lib.cold_begin(BOOT, BATCH + 1))
                self.assertEqual(self.report(FLUSH_DONE), FILES if fault == "none" else NONE)
                self.assertEqual(self.report(FLUSH_DONE), NONE)
                self.assertEqual(self.actions, [FILES] if fault == "none" else [])
                self.assertEqual(self.lib.cold_owner(), 1 if fault == "none" else 0)
                self.assertEqual(self.bus.r.events, [])
                self.p.assert_quiet()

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

    def ready_frame(self):
        self.wait_bind()
        self.finish_bind()
        tx = Frame()
        self.assertEqual(self.step("rtick", out=tx), HELLO)
        hello = self.transport(pair.TO_LINUX, tx)
        self.assertEqual(self.step("lrx", incoming=hello), NONE)
        self.assertEqual(self.step("ltick", out=tx), READY)
        return self.transport(pair.TO_RTOS, tx)

    def test_deadline_ready_boundary_delayed_callback(self):
        for at, expected in ((9, GRANT), (10, FILES), (11, FILES)):
            with self.subTest(at=at):
                if at != 9:
                    self.setUp()
                self.assertTrue(self.phase())
                ready = self.ready_frame()
                self.assertEqual(self.local(REQUEST), NONE)
                self.assertEqual(self.local(RELEASE), NONE)
                self.advance(at)
                self.assertEqual(self.step("rrx", incoming=ready), expected)
                self.assertEqual(self.lib.cold_owner(), 2 if at == 9 else 1)
                self.assertEqual(self.actions, [expected])
                self.p.assert_quiet()

    def test_deadline_release_boundary(self):
        for at, expected in ((9, GRANT), (10, FILES), (11, FILES)):
            with self.subTest(at=at):
                if at != 9:
                    self.setUp()
                self.assertTrue(self.phase())
                ready = self.ready_frame()
                self.assertEqual(self.step("rrx", incoming=ready), NONE)
                self.assertEqual(self.local(REQUEST), NONE)
                self.advance(at)
                self.assertEqual(self.local(RELEASE), expected)
                self.assertEqual(self.actions, [expected])
                self.p.assert_quiet()

    def test_deadline_bind_wait_and_shutdown_priority(self):
        for stop in ("no", "shutdown", "continuity"):
            with self.subTest(stop=stop):
                if stop != "no":
                    self.setUp()
                self.assertTrue(self.phase())
                self.wait_bind()
                self.assertEqual(self.local(REQUEST), NONE)
                self.advance(10)
                if stop == "shutdown":
                    self.shutdown()
                elif stop == "continuity":
                    self.live = 0
                self.assertEqual(self.step("deadline"), NONE)
                self.assertEqual(self.lib.cold_owner(), 0)
                self.assertEqual(self.bus.r.events, [])
                self.assertEqual(self.local(RELEASE), FILES if stop == "no" else NONE)
                self.assertEqual(self.bus.r.events, [])
                self.assertEqual(self.actions, [FILES] if stop == "no" else [])
                self.p.assert_quiet()

    def test_deadline_preempts_linux_tick_without_stopping_linux(self):
        self.assertTrue(self.phase())
        self.wait_bind()
        self.finish_bind()
        tx = Frame()
        self.assertEqual(self.step("rtick", out=tx), HELLO)
        hello = self.transport(pair.TO_LINUX, tx)
        self.assertEqual(self.step("lrx", incoming=hello), NONE)
        self.assertEqual(self.local(REQUEST), NONE)
        self.assertEqual(self.local(RELEASE), NONE)
        self.advance(self.deadline)
        untouched = bytes(tx.data)
        self.assertEqual(self.step("ltick", out=tx), FILES)
        self.assertEqual(bytes(tx.data), untouched)
        self.assertEqual(self.actions, [FILES])
        self.assertEqual(self.lib.cold_owner(), 1)
        # The preempted event may be rescheduled: this is not a Linux stop.
        self.assertEqual(self.step("ltick", out=tx), READY)
        ready = self.transport(pair.TO_RTOS, tx)
        self.assertEqual(self.step("rrx", incoming=ready), NONE)
        self.assertEqual(self.actions, [FILES])
        self.p.assert_quiet()

    def test_deadline_event_while_bind_waits_after_release(self):
        for shutdown in (False, True):
            with self.subTest(shutdown=shutdown):
                if shutdown:
                    self.setUp()
                self.assertTrue(self.phase())
                self.wait_bind()
                self.assertEqual(self.local(REQUEST), NONE)
                self.assertEqual(self.local(RELEASE), NONE)
                self.assertEqual(self.step("deadline"), NONE)  # early callback
                self.advance(self.deadline)
                if shutdown:
                    self.shutdown()
                self.assertEqual(self.step("deadline"), NONE if shutdown else FILES)
                self.assertEqual(self.bus.r.events, [])
                self.assertEqual(self.lib.cold_owner(), 0 if shutdown else 1)
                self.assertEqual(self.actions, [] if shutdown else [FILES])
                self.assertEqual(self.step("deadline"), NONE)
                self.p.assert_quiet()

    def test_deadline_ready_but_card_busy(self):
        self.assertTrue(self.phase())
        ready = self.ready_frame()
        self.assertEqual(self.local(REQUEST), NONE)
        self.assertEqual(self.step("rrx", incoming=ready), NONE)
        self.advance(self.deadline)
        self.assertEqual(self.step("deadline"), NONE)
        self.assertEqual(self.lib.cold_owner(), 0)
        self.assertEqual(self.actions, [])
        self.assertEqual(self.local(RELEASE), FILES)
        self.assertEqual(self.lib.cold_owner(), 1)
        self.assertEqual(self.actions, [FILES])
        self.p.assert_quiet()

    def test_deadline_stop_precedes_ready_and_release(self):
        for last in ("ready", "release"):
            for stop in ("shutdown", "continuity"):
                with self.subTest(last=last, stop=stop):
                    self.setUp()
                    self.assertTrue(self.phase())
                    ready = self.ready_frame()
                    self.assertEqual(self.local(REQUEST), NONE)
                    if last == "ready":
                        self.assertEqual(self.local(RELEASE), NONE)
                    else:
                        self.assertEqual(self.step("rrx", incoming=ready), NONE)
                    self.advance(self.deadline)
                    if stop == "shutdown":
                        self.shutdown()
                    else:
                        self.live = 0
                    result = (self.step("rrx", incoming=ready) if last == "ready"
                              else self.local(RELEASE))
                    self.assertEqual(result, NONE)
                    self.assertEqual(self.lib.cold_owner(), 0)
                    self.assertEqual(self.actions, [])
                    self.assertEqual(self.step("deadline"), NONE)
                    self.p.assert_quiet()

    def test_arm_timer_callback_while_bind_waits(self):
        # ARM owns both the suspended bind and timer; only the IRQ input is
        # injected. Transfer to the host selector happens after WFI, not in ARM.
        for scenario in ("released", "busy", "inactive", "shutdown", "lost"):
            with self.subTest(scenario=scenario):
                self.setUp()
                self.assertTrue(self.phase(deadline_ticks=2,
                                           timer_armed=scenario != "inactive"))
                b = self.bus.r
                self.assertEqual(b.read(timer.CLOCK), 0)
                self.assertEqual(b.suspend_bind(),
                                 (timer.rp.DEVICE, 1, 3, 0xFFFFFFFF))
                self.assertEqual(self.local(REQUEST), NONE)
                if scenario != "busy":
                    self.assertEqual(self.local(RELEASE), NONE)
                b.inject_irq_at_idle()
                self.assertEqual(b.read(timer.CLOCK), 1)
                self.assertEqual(b.callbacks, [])
                if scenario == "shutdown":
                    self.shutdown()
                elif scenario == "lost":
                    self.live = 0
                b.inject_irq_at_idle()
                self.assertEqual(b.read(timer.CLOCK), 2)
                timer.Tests().assert_bind_blocked(b)
                self.assertEqual(self.actions, [])
                self.assertEqual(self.lib.cold_owner(), 0)
                self.advance(b.read(timer.CLOCK))
                if scenario == "inactive":
                    # Clock reaching the deadline is not a callback or event.
                    self.assertEqual(b.callbacks, [])
                    self.assertEqual(self.actions, [])
                    self.assertEqual(self.lib.cold_owner(), 0)
                else:
                    self.assertEqual(b.callbacks, [(timer.TOKEN, timer.TIMER_THREAD,
                                                    timer.CALLBACK_RETURN, 0)])
                    result = self.step("deadline")
                    self.assertEqual(result, FILES if scenario == "released" else NONE)
                    self.assertEqual(self.lib.cold_owner(), 1 if scenario == "released" else 0)
                    self.assertEqual(self.actions, [FILES] if scenario == "released" else [])
                    if scenario == "busy":
                        self.assertEqual(self.local(RELEASE), FILES)
                        self.assertEqual(self.lib.cold_owner(), 1)
                        self.assertEqual(self.actions, [FILES])
                    b.inject_irq_at_idle()
                    self.assertEqual(len(b.callbacks), 1)
                    timer.Tests().assert_bind_blocked(b)
                self.p.assert_quiet()

    def test_ready_or_flush_during_arm_callback_delay(self):
        # A separate ARM scheduler supplies the clock. Hold the timer thread
        # ready but unscheduled while the harness delivers the last condition.
        for last in ("ready", "flush", "shutdown"):
            with self.subTest(last=last):
                self.setUp()
                self.assertTrue(self.phase(deadline_ticks=2))
                scheduler = prebind.Tests()
                scheduler.image = self.bus.parts / "_part_lrtos.a9s"
                b = scheduler.work_bench(0, 0, 0)
                self.assertEqual(b.read(timer.CLOCK), self.now)
                ready = self.ready_frame()
                self.assertEqual(self.local(REQUEST), NONE)
                self.assertTrue(self.lib.cold_begin(BOOT, BATCH))
                self.assertEqual(self.report(LINUX_FENCED), NONE)
                self.assertEqual(self.report(RTOS_FENCED), NONE)
                if last == "flush":
                    self.assertEqual(self.step("rrx", incoming=ready), NONE)
                else:
                    self.assertEqual(self.report(FLUSH_DONE), NONE)
                scheduler.run_busy_ticks(b, 3)
                self.advance(b.read(timer.CLOCK))
                self.assertGreater(self.now, self.deadline)
                self.assertEqual(b.callbacks, [])
                if last == "shutdown":
                    self.shutdown()
                expected = NONE if last == "shutdown" else FILES
                result = (self.report(FLUSH_DONE) if last == "flush" else
                          self.step("rrx", incoming=ready))
                self.assertEqual(result, expected)
                b.word(prebind.WORK_FLAG, 1)
                b.run(prebind.ROOT_ENTRY)
                scheduler.assert_callback(b, self.now)
                self.assertEqual(self.step("deadline"), NONE)
                self.assertEqual(self.step("rrx", incoming=ready), NONE)
                self.assertEqual(self.actions, [] if last == "shutdown" else [FILES])
                self.assertEqual(self.lib.cold_owner(), 0 if last == "shutdown" else 1)
                self.p.assert_quiet()

    def test_deadline_after_grant(self):
        self.assertTrue(self.phase())
        ready = self.ready_frame()
        self.assertEqual(self.local(REQUEST), NONE)
        self.assertEqual(self.local(RELEASE), NONE)
        grant = Frame()
        self.assertEqual(self.step("rrx", incoming=ready, out=grant), GRANT)
        self.advance(11)
        self.assertEqual(self.local(FALLBACK), NONE)
        self.assertEqual(self.local(RELEASE), NONE)
        self.assertEqual(self.lib.cold_owner(), 2)
        retry = Frame()
        self.assertEqual(self.step("rrx", incoming=ready, out=retry), GRANT)
        self.assertEqual(bytes(retry.data), bytes(grant.data))
        received = self.transport(pair.TO_LINUX, grant)
        self.assertEqual(self.step("lrx", incoming=received), LINUX)
        self.assertEqual(self.actions, [GRANT, GRANT, LINUX])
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
             patch.object(self.lib, "cold_report", side_effect=AssertionError("gate bypass")), \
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
