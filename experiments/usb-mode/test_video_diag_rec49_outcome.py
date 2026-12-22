import unittest

from video_diag_tick_dump import annotate_rec49_outcome, decode


def row(tick, mask, slot=None, value=0):
    fields = [tick, mask, 0, 0, 0, 0, 0, 0]
    if slot is not None:
        fields[2 + slot] = value
    return (" ".join(f"{word:08x}" for word in fields) + "\n").encode()


def outcome(data):
    return annotate_rec49_outcome(decode(data, rec49_outcome=True))


class FirstRecorded(unittest.TestCase):
    def test_loss_then_zero_return(self):
        data = row(9, 0) + row(19, 64) + row(29, 96, 5, 0)
        first, loss, last = outcome(data)["rows"]
        self.assertEqual(first["first_recorded"], {"observed": "UNKNOWN"})
        self.assertEqual(loss["observer_drop_latch"], "set")
        self.assertEqual(last["first_recorded"], {
            "observed": True, "outcome": "acquired_return", "raw_value": 0})
        self.assertEqual(decode(data)["reason"], "inconsistent_mask")

    def test_busy_reasons_and_sticky_value(self):
        for value, cause in ((1, "lock_nonzero"), (2, "strex_failed")):
            with self.subTest(value=value):
                result = outcome(row(12, 16, 4, value))["rows"][0]["first_recorded"]
                self.assertEqual(result["cause"], cause)
        result = outcome(row(12, 1, 0, 0xDEAD0020))["rows"][0]["first_recorded"]
        self.assertEqual(result["raw_value"], 0xDEAD0020)

    def test_reject_inconsistent_first_outcomes(self):
        impossible = (
            row(1, 3),
            row(1, 1),
            row(1, 8),
            row(1, 4, 2, 256),
            row(1, 16, 4, 0),
            row(1, 32, 5, 1) + row(2, 32, 5, 2),
            row(1, 32) + row(2, 0),
            row(1, 64) + row(2, 0),
        )
        for sample in impossible:
            with self.subTest(sample=sample):
                self.assertEqual(outcome(sample)["format"], "UNKNOWN")


if __name__ == "__main__":
    unittest.main()
