"""Offline tests: injected observations and temporary PC data only."""
from pathlib import Path
import json
import tempfile
import unittest

import files_snapshot
import usb_cycle


class Bench:
    def __init__(self, root):
        self.root = root
        self.boot = (1, 101, 201)
        self.sent = []
        self.events = []
        self.mutate = None
        self.drop = False

    def reply(self, request_id):
        common, rtos, linux = self.boot
        value = {"request_id": request_id, "rtos": {"common": common, "generation": rtos},
                 "linux": {"common": common, "generation": linux},
                 "owner": "RNDIS", "app_status": "idle", "streaming_status": "off", "transfer": False,
                 "direct_usb_dhcp": True}
        if self.mutate:
            self.mutate(value)
        return value

    def status(self, request_id):
        self.events.append("status")
        return self.reply(request_id)

    def fresh(self, request_id):
        self.events.append("fresh")
        response = self.reply(request_id)
        response["intent_id"] = self.sent[-1]
        return response

    def reboot(self, intent):
        self.events.append("reboot")
        self.sent.append(intent)
        if self.drop:
            raise ConnectionError("response lost")
        self.advance()

    def advance(self):
        self.boot = tuple(x + 1 for x in self.boot)

    def launch(self, owner):
        self.events.append(owner)
        self.advance()

    def files_start(self, request_id):
        self.events.append("files_start")
        response = self.reply(request_id)
        response["owner"] = "Files"
        return response

    def files_root(self):
        return self.root


class CycleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.receipts = base / "receipts"
        self.receipts.mkdir()
        self.backup = base / "backup"
        self.actual = base / "actual"
        for root in (self.backup, self.actual):
            root.mkdir()
            (root / "DCIM").mkdir()
            (root / "DCIM" / "photo.jpg").write_bytes(b"copy")
            (root / "wifi.conf").write_bytes(b"fixture")
        self.manifest = files_snapshot.scan(self.backup)
        self.bench = Bench(self.actual)

    def run_cycle(self):
        return usb_cycle.run(self.bench, self.receipts, ("cycle1", "cycle2"),
                             self.manifest, self.backup)

    def test_two_cycles_and_receipts(self):
        self.assertEqual(self.run_cycle(), (7, 107, 207))
        self.assertEqual(self.bench.events, ["status", "reboot", "fresh", "status",
                          "Files", "files_start", "RNDIS", "status"] * 2)
        self.assertEqual(len(list(self.receipts.iterdir())), 2)

    def test_lost_reply_and_new_client_never_resend(self):
        self.bench.drop = True
        original = self.bench.reboot
        def verify_receipt(intent):
            receipt = json.loads((self.receipts / "intent-cycle1.json").read_text())
            self.assertEqual(receipt, {"intent": intent, "before": [1, 101, 201]})
            original(intent)
        self.bench.reboot = verify_receipt
        with self.assertRaises(ConnectionError):
            self.run_cycle()
        self.bench = Bench(self.actual)
        with self.assertRaises(FileExistsError):
            self.run_cycle()
        self.assertEqual(self.bench.sent, [])

    def test_unsafe_preconditions(self):
        for field, value in (("owner", "Files"), ("app_status", "record"), ("streaming_status", "live"),
                             ("transfer", True), ("direct_usb_dhcp", False)):
            with self.subTest(field=field):
                self.bench.mutate = lambda r, f=field, v=value: r.update({f: v})
                with self.assertRaises(ValueError):
                    self.run_cycle()
                self.assertFalse(self.bench.sent)

    def test_stale_and_invalid_evidence(self):
        for mutate in (lambda r: r.update(request_id="old"),
                       lambda r: r["linux"].update(common=99),
                       lambda r: r["rtos"].update(generation=0),
                       lambda r: r["linux"].update(generation=2**64),
                       lambda r: r["linux"].update(generation=True)):
            self.bench.mutate = mutate
            with self.assertRaises(ValueError):
                self.run_cycle()
            self.assertFalse(self.bench.sent)

    def test_repeated_or_one_sided_generations(self):
        for boot in ((1, 102, 202), (2, 101, 202), (2, 102, 201)):
            with self.subTest(boot=boot), tempfile.TemporaryDirectory() as directory:
                self.receipts = Path(directory)
                self.bench = Bench(self.actual)
                self.bench.advance = lambda: setattr(self.bench, "boot", boot)
                with self.assertRaises(ValueError):
                    self.run_cycle()

    def test_aba_after_first_cycle(self):
        original = self.bench.reboot
        def reboot(intent):
            original(intent)
            if intent == "cycle2":
                self.bench.boot = (1, 101, 201)
        self.bench.reboot = reboot
        with self.assertRaisesRegex(ValueError, "repeated"):
            self.run_cycle()

    def test_actual_complete_tree_and_backup_are_compared(self):
        for root, name, content in ((self.actual, "DCIM/photo.jpg", b"changed"),
                                    (self.actual, "extra", b"added"),
                                    (self.backup, "wifi.conf", b"changed")):
            with self.subTest(root=root, name=name), tempfile.TemporaryDirectory() as directory:
                self.receipts = Path(directory)
                p = root / name
                old = p.read_bytes() if p.exists() else None
                p.write_bytes(content)
                with self.assertRaises(ValueError):
                    self.run_cycle()
                if old is None:
                    p.unlink()
                else:
                    p.write_bytes(old)
                self.bench = Bench(self.actual)

    def test_post_status_and_mode_failures_stop(self):
        original = self.bench.launch
        def launch(owner):
            original(owner)
            if owner == "RNDIS":
                self.bench.mutate = lambda r: r.update(direct_usb_dhcp=False)
        self.bench.launch = launch
        with self.assertRaises(ValueError):
            self.run_cycle()
        self.assertEqual(self.bench.sent, ["cycle1"])

    def test_invalid_intents_checked_before_reboot(self):
        for intents in ("ab", ("valid", "bad/name"), ("a", "A"), ("a", ""), ("a", None)):
            with self.subTest(intents=intents), self.assertRaises(ValueError):
                usb_cycle.run(self.bench, self.receipts, intents, self.manifest, self.backup)
            self.assertEqual(self.bench.sent, [])
        self.assertEqual(list(self.receipts.iterdir()), [])

    def test_reserved_windows_name_has_prefix(self):
        self.bench.drop = True
        with self.assertRaises(ConnectionError):
            usb_cycle.run(self.bench, self.receipts, ("CON", "NUL"), self.manifest, self.backup)
        self.assertTrue((self.receipts / "intent-con.json").is_file())

    def test_fresh_must_match_intent(self):
        original = self.bench.fresh
        def fresh(request_id):
            result = original(request_id)
            result["intent_id"] = "different"
            return result
        self.bench.fresh = fresh
        with self.assertRaisesRegex(ValueError, "associated with intent"):
            self.run_cycle()
        self.assertEqual(self.bench.sent, ["cycle1"])

    def test_files_launch_evidence(self):
        for scenario in ("missing_start", "wrong_owner", "stale_request", "rndis_reuses_files"):
            with self.subTest(scenario=scenario), tempfile.TemporaryDirectory() as directory:
                self.receipts = Path(directory)
                self.bench = Bench(self.actual)
                launch = self.bench.launch
                observe = self.bench.files_start
                if scenario in ("missing_start", "rndis_reuses_files"):
                    def altered(owner):
                        if ((scenario == "missing_start" and owner == "Files") or
                                (scenario == "rndis_reuses_files" and owner == "RNDIS")):
                            self.bench.events.append(owner)
                        else:
                            launch(owner)
                    self.bench.launch = altered
                else:
                    def altered_observation(request_id):
                        result = observe(request_id)
                        result["owner" if scenario == "wrong_owner" else "request_id"] = "wrong"
                        return result
                    self.bench.files_start = altered_observation
                with self.assertRaises(ValueError):
                    self.run_cycle()
                self.assertEqual(self.bench.sent, ["cycle1"])

    def test_backup_cannot_be_files_copy(self):
        self.bench.root = self.backup
        with self.assertRaisesRegex(ValueError, "independent trees"):
            self.run_cycle()
        self.assertEqual(self.bench.sent, ["cycle1"])


if __name__ == "__main__":
    unittest.main()
