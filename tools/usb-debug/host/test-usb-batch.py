"""Exercise lost replies after the simulated camera committed each operation."""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from usb_batch import PHOTO, Session, Unconfirmed, status


class Bench(Session):
    def __init__(self, lost):
        super().__init__()
        self.settings = {"app_status": "idle", "iq_video_iso": "auto",
                         "iq_video_wb": "auto", "iq_video_ev": "0"}
        self.lost = lost
        self.calls = []
        self.connections = 0

    def connect(self):
        self.connections += 1
        self.camera = SimpleNamespace(sock=Mock(), request=self.respond)

    def respond(self, number, **params):
        self.calls.append(number)
        field = params.get("type")
        if number == 9:
            return {"rval": 0, "permission": "settable", "param": params["param"],
                    "options": ["auto", "400", "0", "-0.5", "5500k"]}
        if number == 2:
            self.settings[field] = params["param"]
        elif number == PHOTO:
            self.events.append("photo_taken")
        elif number == 513:
            self.settings["app_status"] = "record"
        elif number == 514:
            self.settings["app_status"] = "idle"
            self.events.append("video_record_complete")
        if self.lost == number:
            self.lost = None
            raise ConnectionResetError()
        return {"rval": 0, "param": self.settings.get(field)}


class BatchTest(unittest.TestCase):
    @patch("builtins.print")
    @patch("usb_batch.socket.create_connection")
    def test_idle_on_one_bound_connection(self, connect, output):
        source = "192.168.100.8"
        for case in ("idle", "record", "live", "missing", "disconnect", "release", "wrong-ip"):
            with self.subTest(case=case):
                connect.reset_mock()
                sock = connect.return_value = Mock()
                sock.getsockname.return_value = ("192.168.100.7" if case == "wrong-ip" else source, 9000)
                requests = []

                def reply(size):
                    request = json.loads(sock.sendall.call_args.args[0])
                    number = request["msg_id"]
                    requests.append(number)
                    result = {"msg_id": number, "rval": 0}
                    if number == 257:
                        result["param"] = 42
                    elif request.get("type") == "app_status":
                        result["param"] = "record" if case == "record" else "idle"
                    elif request.get("type") == "streaming_status":
                        if case == "disconnect":
                            return b""
                        if case != "missing":
                            result["param"] = "on" if case == "live" else "off"
                    elif number == 258 and case == "release":
                        result["rval"] = -1
                    return json.dumps(result).encode("ascii")

                sock.recv.side_effect = reply
                if case == "idle":
                    status(source, True)
                else:
                    with self.assertRaises((RuntimeError, ConnectionError)):
                        status(source, True)
                connect.assert_called_once_with(("192.168.100.1", 7878), timeout=3,
                                                source_address=(source, 0))
                sock.close.assert_called_once()
                self.assertTrue(set(requests) <= {257, 1, 5, 13, 258})
                if case == "wrong-ip":
                    sock.sendall.assert_not_called()
                elif case != "disconnect":
                    self.assertEqual(requests[-1], 258)

    def test_unsupported_last_option_prevents_all_writes(self):
        bench = Bench(None)
        with self.assertRaisesRegex(RuntimeError, "iq_video_wb"):
            bench.exercise(SimpleNamespace(iso="400", ev="-0.5", wb="native"))
        self.assertNotIn(2, bench.calls)

    @patch("usb_batch.time.sleep")
    def test_disconnect(self, sleep):
        args = SimpleNamespace(iso="400", wb="5500k", ev="-0.5", photo=True, record=2)
        for lost in (1, 2, PHOTO, 513, 514):
            with self.subTest(lost=lost):
                bench = Bench(lost)
                original = bench.settings.copy()
                if lost == 1:
                    bench.exercise(args)
                else:
                    with self.assertRaises(Unconfirmed):
                        bench.exercise(args)
                self.assertEqual(bench.connections, 2)
                self.assertEqual(bench.settings, original)
                for number in (PHOTO, 513, 514):
                    self.assertLessEqual(bench.calls.count(number), 1)


if __name__ == "__main__":
    unittest.main()
