import unittest

from video_diag_tick_series import build


class TickSeriesTests(unittest.TestCase):
    def test_exact_short_sequence(self):
        self.assertEqual(build(2, 1000), (
            "rmdir c:\\USERIES\\ONCE\n"
            "if $?; then u; else false; fi\n"
            "if $?; then sleep 1000; else false; fi\n"
            "if $?; then u; else false; fi\n"
            "if $?; then mkdir c:\\USERIES\\END; else false; fi\n"
        ).encode("ascii"))

    def test_bounded_unrolled_series(self):
        for rows in (2, 32, 120):
            with self.subTest(rows=rows):
                lines = build(rows, 1000).splitlines()
                self.assertEqual(len(lines), 2 * rows + 1)
                self.assertEqual(sum(b"then u;" in line for line in lines), rows)
                self.assertEqual(sum(b"then sleep 1000;" in line for line in lines), rows - 1)
                self.assertTrue(all(b"else false; fi" in line for line in lines[1:]))
                self.assertTrue(all(len(line) < 64 for line in lines))

    def test_rejects_unbounded_inputs(self):
        for rows, pause in ((1, 1000), (121, 1000), (10, 0), (10, 10001)):
            with self.subTest(rows=rows, pause=pause), self.assertRaises(ValueError):
                build(rows, pause)
