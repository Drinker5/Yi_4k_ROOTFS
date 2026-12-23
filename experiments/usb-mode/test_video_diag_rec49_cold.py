import unittest

from video_diag_tick_dump import decode


def row(check=0, stop=0, start=0, stamp=0x27550002):
    words = (0x1234, check, stop, start, stamp, 0, 0, 0)
    return (" ".join(f"{word:08X}" for word in words) + "\n").encode()


class ColdRows(unittest.TestCase):
    def test_progress(self):
        result = decode(row() + row(33, 0, 256), rec49_cold=True, expected_rows=2)
        self.assertEqual(result["series"], "count_matches")
        before, after = result["rows"]
        self.assertEqual(before["empty_check"], "UNKNOWN")
        self.assertEqual(after["empty_check"], "accepted")
        self.assertEqual(after["last_liveview_start"], "returned_zero")

    def test_independent_values(self):
        for tag, name in ((1, "missing_handle_or_object"), (3, "invalid_mode"),
                          (0x300, "inactive_pipe"), (0x400, "cleanup"),
                          (0xC0000000, "not_added"), (0xA19C7250, "auxiliary_input"),
                          (0xA19C78E0, "auxiliary_input"), (0xA19C9EC0, "primary_video"),
                          (0xA19CA010, "secondary_video"), (0xABCD0000, "unclassified")):
            with self.subTest(tag=hex(tag)):
                item = decode(row(28, tag, 0xffffffff), rec49_cold=True)["rows"][0]
                self.assertEqual(item["last_stop_error"], name)
                self.assertEqual(item["empty_check"], "rejected")
                self.assertEqual(item["last_liveview_start"], "returned_minus_one")

    def test_rejection_addresses(self):
        for check, expected in ((1, "a13c8224"), (14, "a13c7c24"), (25, "a13c7d1c"),
                                (26, "a13c8224"), (27, "a06d4788"), (28, "transition_guard")):
            self.assertEqual(decode(row(check), rec49_cold=True)["rows"][0]["rejected_at"], expected)

    def test_wrong_profile_or_invalid(self):
        for data in (row(stamp=0), row(stamp=0x35353732), row(29), row(32), row(34),
                     row(start=1), row()[:-1]):
            self.assertEqual(decode(data, rec49_cold=True)["format"], "UNKNOWN")
        self.assertEqual(decode(row(), rec49_outcome=True)["format"], "UNKNOWN")
        with self.assertRaises(ValueError):
            decode(row(), rec49_cold=True, rec49_outcome=True)
