"""Host-only tests. The probe subprocess is always replaced with a fixture."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from uuid import UUID

import probe_dshow


class HostReportTests(unittest.TestCase):
    def setUp(self):
        area = Path(r"Z:\opencode")
        location = tempfile.TemporaryDirectory(dir=area if os.name == "nt" else None)
        self.addCleanup(location.cleanup)
        self.root = Path(location.name)

    def capture(self, name, outcome):
        folder = self.root / name
        hook = ({"side_effect": outcome} if isinstance(outcome, Exception)
                else {"return_value": outcome})
        with patch.object(probe_dshow.sp, "run", **hook) as launch:
            with contextlib.redirect_stdout(io.StringIO()):
                result = probe_dshow.run(["fixture"], capture_dir=folder)
        launch.assert_called_once()
        return folder, json.loads((folder / "report.json").read_text()), result

    def test_graph_error_preserves_full_binary_stderr_without_inventing_hresult(self):
        stderr = b"before " + b"\x81" * 250 + b"\r\n" + b"line\n" * 6 + b"Could not run graph\n"
        folder, report, result = self.capture(
            "failure", subprocess.CompletedProcess([], 4294967291, b"", stderr))
        self.assertEqual((folder / "stderr.bin").read_bytes(), stderr)
        self.assertEqual(report["streams"]["stderr"], {
            "path": "stderr.bin", "bytes": len(stderr),
            "sha256": hashlib.sha256(stderr).hexdigest(),
        })
        self.assertEqual(result, (4294967291, 0, 0, 0))
        self.assertEqual(report["ffmpeg_exit"], 4294967291)
        for field in ("run_hresult", "get_state_hresult", "graph_state", "device_session_id"):
            self.assertIsNone(report[field])
        self.assertEqual(UUID(report["host_capture_id"]).version, 4)

    def test_timeout_keeps_partial_pipes_and_has_no_exit_code(self):
        folder, report, result = self.capture(
            "timeout", subprocess.TimeoutExpired([], 12, output=b"partial", stderr=b"pending"))
        self.assertEqual(result, ("timeout", 0, 0, 0))
        self.assertTrue(report["timed_out"])
        self.assertIsNone(report["ffmpeg_exit"])
        self.assertEqual((folder / "stdout.bin").read_bytes(), b"partial")
        self.assertEqual((folder / "stderr.bin").read_bytes(), b"pending")

    def test_framehash_counts_and_distinct_run_ids(self):
        frame = b"0, 0, 0, 1, 17, " + b"f" * 64 + b"\n"
        outcome = subprocess.CompletedProcess([], 0, frame, frame * 2)
        _, first, result = self.capture("first", outcome)
        _, second, _ = self.capture("second", outcome)
        self.assertEqual(result, (0, 1, 2, 1))
        self.assertEqual(first["decoded_framehash_lines"], 2)
        self.assertNotEqual(first["host_capture_id"], second["host_capture_id"])

    def test_existing_directory_not_overwritten(self):
        existing = self.root / "exists"
        existing.mkdir()
        (existing / "stderr.bin").write_bytes(b"keep")
        with self.assertRaises(FileExistsError):
            probe_dshow.save_capture(existing, b"new", b"new", 0, (0, 0, 0))
        self.assertEqual((existing / "stderr.bin").read_bytes(), b"keep")


if __name__ == "__main__":
    unittest.main()
