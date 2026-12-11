"""Host-side confirmation and no-replay checks without SSH or camera access."""
import subprocess
import unittest
from unittest.mock import patch

import usb_live


class LiveTest(unittest.TestCase):
    def setUp(self):
        for name in ("connected", "verify_idle", "send"):
            mock = patch.object(usb_live, name)
            setattr(self, name, mock.start())
            self.addCleanup(mock.stop)

    def test_existing_stream_is_not_restarted(self):
        self.connected.return_value = True
        with self.assertRaises(RuntimeError):
            usb_live.control("start", None)
        self.send.assert_not_called()
        self.verify_idle.assert_not_called()

    def test_ambiguous_request_is_not_replayed(self):
        self.connected.return_value = False
        self.send.side_effect = subprocess.TimeoutExpired("ssh", 8)
        with self.assertRaises(subprocess.TimeoutExpired):
            usb_live.control("start", None)
        self.send.assert_called_once()

    @patch("usb_live.subprocess.run")
    def test_start_requires_stream_after_decode(self, decode):
        self.connected.side_effect = [False, True, False]
        with self.assertRaisesRegex(RuntimeError, "disconnected"):
            usb_live.control("start", None)
        decode.assert_called_once()
        self.send.assert_called_once()

    def test_lost_rtmp_is_not_enough_for_stop(self):
        self.connected.side_effect = [True, False]
        self.verify_idle.side_effect = RuntimeError("still active")
        with self.assertRaisesRegex(RuntimeError, "still active"):
            usb_live.control("stop", None)
        self.send.assert_called_once()

    @patch("usb_live.subprocess.run")
    def test_confirmed_cycle(self, decode):
        self.connected.side_effect = [False, True, True, True, False]
        usb_live.control("start", None)
        usb_live.control("stop", None)
        decode.assert_called_once()
        self.assertEqual(self.verify_idle.call_count, 2)
        self.assertEqual([c.args[0] for c in self.send.call_args_list], ["start", "stop"])


if __name__ == "__main__":
    unittest.main()
