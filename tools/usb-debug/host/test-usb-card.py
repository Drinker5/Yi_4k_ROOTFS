"""File-transfer failure checks; no device access."""
import unittest
from unittest.mock import Mock, patch

import usb_card


class CardTest(unittest.TestCase):
    def test_windows_path_guards(self):
        for name in ("..", ".", "NUL.jpg", "file:stream", "a\\b", "/tmp", "a.", "A/B"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                usb_card.component(name)

    def test_missing_directory_listing(self):
        cam = Mock()
        cam.request.return_value = {"rval": 0, "total": 2, "listing": [{"a": "3 bytes"}]}
        with self.assertRaisesRegex(RuntimeError, "incomplete"):
            usb_card.inventory(cam)

    @patch("usb_card.http_names", return_value=set())
    def test_singular_size_and_omitted_trial_folder(self, http):
        cam = Mock()
        cam.sock.getsockname.return_value = ("192.168.100.7", 1234)

        def listing(*rows):
            return {"rval": 0, "total": len(rows), "listing": list(rows)}
        cam.request.side_effect = [
            listing({"rtmp_live_0.log": "0 byte|2014-01-03 17:39:52"}),
            listing({"before.txt": "18 bytes|2014-01-03 18:46:44"}),
            listing(),
        ]
        self.assertEqual(usb_card.inventory(cam, required_dirs=("yi18",)),
                         {"DCIM/": None, "rtmp_live_0.log": 0,
                          "yi18/": None, "yi18/before.txt": 18})
        for invalid in ("0 bytejunk", "1.5 bytes", None):
            cam.request.side_effect = [listing({"bad": invalid})]
            with self.assertRaisesRegex(ValueError, "missing file size"):
                usb_card.inventory(cam)

    def test_short_file(self):
        cam, data = Mock(events=[]), Mock()
        cam.request.return_value = {"rval": 0, "size": 6, "rem_size": 6}
        data.recv.side_effect = [b"abc", b""]
        with self.assertRaises(ConnectionError):
            usb_card.transfer(cam, data, "test.jpg", 6)

    @patch("usb_card.time.sleep")
    def test_data_does_not_override_failure(self, sleep):
        cam, data = Mock(events=["get_file_complete"]), Mock()
        data.recv.return_value = b"abc"

        def respond(number, **params):
            if number == 1285:
                return {"rval": 0, "size": 3, "rem_size": 3}
            cam.events.append("get_file_fail")
            return {"rval": 0, "param": "idle"}

        cam.request.side_effect = respond
        with self.assertRaisesRegex(RuntimeError, "unconfirmed"):
            usb_card.transfer(cam, data, "test.jpg", 3)


if __name__ == "__main__":
    unittest.main()
