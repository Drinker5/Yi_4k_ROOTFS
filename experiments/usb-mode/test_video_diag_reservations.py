"""Offline linker reservation regression; no emitted firmware."""
import hashlib
import sys
import unittest
from pathlib import Path
import rtos_link as link


class Reservations(unittest.TestCase):
    def test_reserved_ranges_and_baseline(self):
        raw = Path(sys.argv[1]).read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),
                         "c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141")
        s = link.link(raw, recovery=True, teardown=True, automatic=True, pool_guard=True)
        self.assertEqual(hashlib.sha256(s.data).hexdigest(),
                         "523634af1198d5929cd7e5542fde6e5e95c16016d26789c72fd21ff56acae4c7")
        self.assertEqual(len(s.blocks), 52)
        for lo, hi in link.RESERVED:
            self.assertFalse(any(at < hi and lo < at + n for at, n in s.writes.items()))
            for at in (lo, hi - 4, lo - 4):
                data = bytes(8 if at == lo - 4 else 4)
                with self.assertRaisesRegex(ValueError, "overlaps reservation"):
                    s.mem_write(at, data)
        self.assertEqual(link.DIAG_STATE[1] - link.DIAG_STATE[0], 256)
        self.assertFalse(any(s.data[link.DIAG_STATE[0]-link.BASE:link.DIAG_STATE[1]-link.BASE]))


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]], verbosity=2)
