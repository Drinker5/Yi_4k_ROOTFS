import unittest

from video_diag_tick_dump import annotate_early_2753, decode


def row(tick, mask=0, first=0):
    return (" ".join(f"{word:08x}" for word in (tick, mask, first, 0, 0, 0, 0, 0)) + "\n").encode()


class TickDumpTests(unittest.TestCase):
    def test_explicit_early_layout_distinguishes_observed_zero_and_unknown(self):
        data = b"00000001 00000038 00000000 00000000 00000000 00000000 deadbeef 12345678\n"
        result = decode(data)
        self.assertNotIn("layout", result)
        obs = annotate_early_2753(result)["rows"][0]["observations"]
        self.assertEqual(obs["queue_sender_return"], {"observed": True, "raw_r0": 0})
        self.assertEqual(obs["app_event_received"], {"observed": True})
        self.assertEqual(obs["rec_0x49_entered"], {"observed": True})
        self.assertEqual(obs["create"], {"observed": "UNKNOWN"})

    def test_mask_and_delta(self):
        result = decode(row(5) + row(20, 1, 123), single_boot=True, max_gap=20)
        self.assertEqual(result["delta_ticks"], [15])
        self.assertEqual(result["rows"][1]["raw_r0"][0], 123)

    def test_wrap_and_required_assumption(self):
        data = row(0xfffffffe) + row(3)
        self.assertEqual(decode(data, max_gap=10)["timing"], "UNKNOWN")
        self.assertEqual(decode(data, single_boot=True, max_gap=10)["delta_ticks"], [5])

    def test_series_offsets_start_at_first_row_not_power_on(self):
        data = row(0xfffffffe) + row(3) + row(11)
        result = decode(data, single_boot=True, max_gap=10, expected_rows=3)
        self.assertEqual(result["series"], "count_matches")
        self.assertEqual(result["ticks_since_first_row"], [0, 5, 13])

    def test_missing_or_extra_complete_rows_leave_series_unknown(self):
        data = row(3) + row(7)
        for expected in (1, 3):
            with self.subTest(expected=expected):
                result = decode(data, single_boot=True, max_gap=10, expected_rows=expected)
                self.assertEqual(result["series"], "UNKNOWN")
                self.assertEqual(result["reason"], "unexpected_row_count")
                self.assertNotIn("ticks_since_first_row", result)

    def test_implausible_gap_does_not_get_a_delta(self):
        result = decode(row(1000) + row(1), single_boot=True, max_gap=20)
        self.assertEqual(result["timing"], "UNKNOWN")
        self.assertNotIn("delta_ticks", result)

    def test_rejects_partial_legacy_and_invalid_mask(self):
        for data in (row(9)[:-1], row(9)[9:], row(9, 64), row(9, 0, 1)):
            with self.subTest(data=data):
                self.assertEqual(decode(data)["format"], "UNKNOWN")
