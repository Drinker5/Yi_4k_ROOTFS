"""Offline only: OS generations, status, boot inputs and flush reports are fixtures."""
from importlib import import_module
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

host = import_module("test-usb-cycle")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "reboot"))
cold = import_module("test-cold-start")

BOOTS = tuple((n << 32) | 7 for n in range(1, 8))
EVENTS = ["status", "reboot", "fresh", "status", "Files", "files_start", "RNDIS", "status"]


class ColdBench(host.Bench):
    def __init__(self, root):
        super().__init__(root)
        self.starts = []
        self.fail_at = None
        self.previous_grant = None
        self.advance()

    def launch(self, owner):
        self.events.append(owner)
        self.advance(owner)

    def advance(self, owner="RNDIS"):
        self.boot = None
        c = cold.Cold()
        c.boot = BOOTS[len(self.starts)]
        c.setUp()
        c.assertTrue(c.phase())
        common = c.lib.cold_rboot()
        c.assertEqual(common, c.boot)
        self.starts.append(common)
        if owner == "RNDIS":
            ready = c.ready_frame()
            if self.previous_grant is not None:
                # Already delivered by the previous transport; the new Linux
                # receiver must still reject it after announcing readiness.
                c.assertEqual(c.step("lrx", incoming=self.previous_grant), cold.NONE)
            c.assertEqual(c.local(cold.REQUEST), cold.NONE)
            c.assertEqual(c.step("rrx", incoming=ready), cold.NONE)
        else:
            c.assertEqual(owner, "Files")
            c.assertEqual(c.local(cold.FALLBACK), cold.NONE)

        c.assertTrue(c.lib.cold_begin(common, cold.BATCH))
        c.assertEqual(c.report(cold.LINUX_FENCED), cold.NONE)
        c.assertEqual(c.report(cold.RTOS_FENCED), cold.NONE)
        c.assertEqual(c.lib.cold_phase(), cold.FLUSH_PENDING)
        if len(self.starts) > 1:
            # Reuse the batch number and all low 32 bits of the boot number.
            c.assertEqual(c.report(cold.FLUSH_DONE, origin=self.starts[-2]), cold.NONE)
            c.assertEqual(c.lib.cold_phase(), cold.FLUSH_PENDING)
        # A completed busy interval alone does not establish a cache flush.
        sd = cold.model_sd(common, cold.BATCH, flush_bit=int(common == self.fail_at))
        proof = cold.Flush(requested=1, completed=1, checks=cold.ALL_CHECKS, sd=sd)
        grant = cold.Frame()
        action = c.step("report", event=(common, cold.BATCH, cold.FLUSH_DONE, proof), out=grant)
        c.p.assert_quiet()
        if action == cold.NONE:
            c.assertEqual(c.lib.cold_phase(), cold.BLOCKED)
            c.assertEqual(c.lib.cold_owner(), 0)
            c.assertEqual(c.actions, [])
            raise RuntimeError("USB blocked")
        c.assertEqual(c.lib.cold_phase(), cold.DRAINED)
        if owner == "RNDIS":
            c.assertEqual(action, cold.GRANT)
            rx = c.transport(cold.pair.TO_LINUX, grant)
            c.assertEqual(c.step("lrx", incoming=rx), cold.LINUX)
            c.assertEqual(c.actions, [cold.GRANT, cold.LINUX])
            self.previous_grant = rx
        else:
            c.assertEqual(action, cold.FILES)
            c.assertEqual(c.actions, [cold.FILES])
        n = len(self.starts)
        self.boot = common, 100 + n, 200 + n


class ColdCycles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cold.Cold.setUpClass()

    def setUp(self):
        self.pc = host.CycleTests()
        self.addCleanup(self.pc.doCleanups)
        self.pc.setUp()
        self.pc.bench = self.bench = ColdBench(self.pc.actual)

    def test_two_cycles(self):
        self.assertEqual(self.pc.run_cycle(), (BOOTS[-1], 107, 207))
        self.assertEqual(self.bench.starts, list(BOOTS))
        self.assertEqual(self.bench.events, EVENTS * 2)

    def test_second_files_with_flush_bit_still_set(self):
        self.bench.fail_at = BOOTS[5]
        fs = host.files_snapshot
        with patch.object(fs, "scan", wraps=fs.scan) as scan:
            with self.assertRaisesRegex(RuntimeError, "USB blocked"):
                self.pc.run_cycle()
        self.assertEqual(self.bench.starts, list(BOOTS[:6]))
        self.assertIsNone(self.bench.boot)
        self.assertEqual(self.bench.events, EVENTS + EVENTS[:5])
        self.assertEqual([call.args[0] for call in scan.call_args_list],
                         [self.pc.backup, self.pc.actual.resolve(), self.pc.backup])


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0], *sys.argv[3:]])
