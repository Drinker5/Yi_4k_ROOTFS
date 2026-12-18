"""Offline tests: synthetic text and saved reports only."""
import unittest
from pathlib import Path
from parse_dshow_result import parse


class ParseTests(unittest.TestCase):
    def test_saved_failure(self):
        path = Path(__file__).parent / "results/live-2749r-h264-output-20261219.txt"
        result = parse(path.read_bytes())
        self.assertEqual(result["classification"], "input_open_failure")
        self.assertTrue(result["graph_run_error_present"])
        self.assertEqual(result["ffmpeg_exit"], 4294967291)
        self.assertIsNone(result["underlying_hresult"])
        self.assertIsNone(result["usb_payload_observed"])

    def test_timeout_not_misclassified(self):
        result = parse(b"exit=timeout packets=0 decoded=0 unique=0\n")
        self.assertEqual(result["classification"], "timeout_unknown_input_state")

    def test_ambiguous_evidence(self):
        self.assertEqual(parse(b"exit=timeout packets=0 decoded=0 unique=0\n"
                               b"Could not run graph\n")["classification"], "ambiguous")
        self.assertEqual(parse(b"no summary")["classification"], "ambiguous")

    def test_decoded_frames_are_not_usb(self):
        result = parse(b"exit=0 packets=30 decoded=30 unique=30\n")
        self.assertEqual(result["decoded_framehash_lines"], 30)
        self.assertIsNone(result["usb_payload_observed"])


if __name__ == "__main__":
    unittest.main()
