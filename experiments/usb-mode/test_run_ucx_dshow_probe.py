import subprocess
import tempfile
import unittest
from pathlib import Path

from run_ucx_dshow_probe import trace_probe


class TraceProbeTests(unittest.TestCase):
    def call(self, *, start=0, stop=0, fail_probe=False):
        events = []

        def fake_logman(argv, **kwargs):
            events.append(argv)
            return subprocess.CompletedProcess(argv, start if argv[1] == "start" else stop)

        def fake_probe(argv, directory, timeout):
            events.append(("probe", timeout))
            if fail_probe:
                raise OSError("test child launch failure")
            return {"timed_out": True, "exit_code": None}

        with tempfile.TemporaryDirectory(dir=r"Z:\opencode") as tmp:
            out = Path(tmp) / "trace"
            args = (Path("probe.exe"), out)
            kwargs = {"invoke": fake_logman, "probe": fake_probe}
            if fail_probe:
                with self.assertRaises(OSError):
                    trace_probe(*args, **kwargs)
                rc = None
            else:
                rc = trace_probe(*args, **kwargs)
            report = (out / "trace-report.json").read_text()
        self.assertEqual(events[0][2], events[-1][2])
        self.assertEqual(events[-1][1], "stop")
        self.assertIn("0x8040", events[0])
        self.assertNotIn("0x0100", events[0])
        return rc, events, report

    def test_timeout_keeps_trace_until_probe_exits(self):
        rc, events, report = self.call()
        self.assertEqual(rc, 124)
        self.assertEqual(events[1], ("probe", 12))
        self.assertIn('"timed_out": true', report)

    def test_failed_trace_start_does_not_open_probe(self):
        rc, events, _ = self.call(start=5)
        self.assertEqual(rc, 2)
        self.assertEqual(len(events), 2)

    def test_probe_launch_failure_still_stops_trace(self):
        _, events, _ = self.call(fail_probe=True)
        self.assertEqual(events[1], ("probe", 12))

    def test_stop_failure_is_reported(self):
        rc, _, report = self.call(stop=5)
        self.assertEqual(rc, 2)
        self.assertIn('"stop_not_confirmed"', report)
