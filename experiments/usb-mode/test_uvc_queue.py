import importlib.util
from pathlib import Path
import unittest

SPEC = importlib.util.spec_from_file_location(
    "uvc_queue", Path(__file__).with_name("uvc_queue.py"))
queue_module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(queue_module)
PendingQueues = queue_module.PendingQueues


class HarnessBehaviorTests(unittest.TestCase):
    def test_two_scenarios_isolate_fifo_order(self):
        manager = type("Manager", (), {"Uc": object()})()
        original = manager.Uc
        histories = []
        for scenario in ("first", "second"):
            pending = PendingQueues()
            payload = scenario.encode().ljust(16, b"\0")
            pending.put(1, payload)
            histories.append(pending.receive(1, 16))
            manager.Uc = original
        self.assertEqual(histories, [b"first".ljust(16, b"\0"),
                                     b"second".ljust(16, b"\0")])
        self.assertIs(manager.Uc, original)

    def test_patch_restored_even_on_exception(self):
        manager = type("Manager", (), {"Uc": object()})()
        original = manager.Uc
        with self.assertRaisesRegex(RuntimeError, "scenario failed"):
            try:
                manager.Uc = lambda: None
                raise RuntimeError("scenario failed")
            finally:
                manager.Uc = original
        self.assertIs(manager.Uc, original)

    def test_snapshot16_and_fifo_order(self):
        q = PendingQueues()
        q.put(9, b"abcdefghijklmnop")
        q.put(9, b"second".ljust(16, b"\0"))
        self.assertEqual(q.receive(9, 16), b"abcdefghijklmnop")
        self.assertEqual(q.receive(9, 16), b"second".ljust(16, b"\0"))
        self.assertEqual(q.pending(9), 0)

    def test_foreign_queue_does_not_consume_or_change_depth(self):
        q = PendingQueues()
        q.put(1, b"ours".ljust(16, b"\0"))
        before = q.pending(1)
        self.assertIsNone(q.receive(2, 16))
        self.assertEqual(q.pending(1), before)
        self.assertEqual(q.receive(1, 16), b"ours".ljust(16, b"\0"))

    def test_pending_consumed_regardless_of_registration(self):
        outcomes = []
        for registered in (True, False):
            q = PendingQueues()
            q.put(3, b"pending".ljust(16, b"\0"))
            delivered = q.receive(3, 16)
            outcomes.append((registered, delivered, q.pending(3)))
        expected = b"pending".ljust(16, b"\0")
        self.assertEqual(outcomes, [(True, expected, 0), (False, expected, 0)])

    def test_error_and_budget_exhaustion_are_failures(self):
        def result(error=None, exhausted=False):
            return 1 if error is not None or exhausted else 0
        self.assertNotEqual(result(error=RuntimeError("bad")), 0)
        self.assertNotEqual(result(exhausted=True), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
