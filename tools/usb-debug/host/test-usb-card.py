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
