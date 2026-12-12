"""Host-side confirmation and no-replay checks without SSH or camera access."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, call, patch

import live_cycle
import usb_live


class StrictLiveTest(unittest.TestCase):
    def test_api_loss_stops_trial_without_reconnect(self):
        replies = [b'{"msg_id":257,"rval":0,"param":1}',
                   b'{"msg_id":1,"rval":0,"param":"idle"}',
                   b'{"msg_id":1,"rval":0,"param":"off"}',
                   b'{"msg_id":258,"rval":0}']
        for field in (1, 2):
            for error in (TimeoutError, ConnectionResetError, ValueError):
                with self.subTest(field=field, error=error), \
                        patch("usb_batch.socket.create_connection") as connect, \
                        patch("live_cycle.diagnostic"), \
                        patch("usb_live.connected", return_value=False), \
                        patch("usb_live.send") as send:
                    sock = connect.return_value
                    sock.getsockname.return_value = (usb_live.LOCAL, 50000)
                    sock.recv.side_effect = replies[:field] + [error()] + replies
                    with self.assertRaises(error):
                        live_cycle.cycle(Path("."), Mock(pid=1234))
                    connect.assert_called_once()
                    self.assertEqual(sock.sendall.call_count, field + 1)
                    sock.close.assert_called_once()
                    send.assert_not_called()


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

    def trial(self, keys, failure=None):
        server = Mock(pid=1234)
        server.poll.return_value = None
        server.__enter__ = Mock(return_value=server)
        server.__exit__ = Mock(return_value=False)
        self.addCleanup(patch.stopall)
        patch("live_cycle.subprocess.Popen", return_value=server).start()
        patch("live_cycle.subprocess.run").start()
        patch("live_cycle.route").start()
        patch("live_cycle.publisher", return_value="56012:1234").start()
        patch("live_cycle.os.environ", {}).start()
        diag = patch("live_cycle.diagnostic").start()
        closed = patch("live_cycle.check_closed").start()
        self.connected.side_effect = [False, False, True, True, True, False]
        self.send.side_effect = failure
        for name in ("operator-ed25519", "known_hosts"):
            (keys / name).touch()
        return server, diag, closed

    def test_one_click_cycle(self):
        with tempfile.TemporaryDirectory() as tmp:
            keys = Path(tmp)
            server, diag, closed = self.trial(keys)
            live_cycle.run(keys, "mediamtx")
            self.assertEqual(diag.call_args_list, [call(keys, "ping"), call(keys, "status"), call(keys, "stop")])
            self.assertEqual(self.send.call_args_list, [call("start", keys), call("stop", keys)])
            self.assertEqual(self.connected.call_args_list, [call(server.pid)] * 6)
            closed.assert_called_once()
            server.terminate.assert_called_once()

    def test_ambiguous_cycle_cannot_be_replayed(self):
        with tempfile.TemporaryDirectory() as tmp:
            keys = Path(tmp)
            server, diag, closed = self.trial(keys, subprocess.TimeoutExpired("ssh", 8))
            with self.assertRaises(subprocess.TimeoutExpired):
                live_cycle.run(keys, "mediamtx")
            with self.assertRaisesRegex(RuntimeError, "already attempted"):
                live_cycle.run(keys, "mediamtx")
            self.send.assert_called_once_with("start", keys)
            self.assertEqual(diag.call_args_list, [call(keys, "ping"), call(keys, "status")])
            closed.assert_not_called()
            server.terminate.assert_called_once()

    def test_dhcp_failure_consumes_trial(self):
        with tempfile.TemporaryDirectory() as tmp:
            keys = Path(tmp)
            self.trial(keys)
            with patch("live_cycle.route", side_effect=subprocess.TimeoutExpired("DHCP", 60)) as route:
                with self.assertRaises(subprocess.TimeoutExpired):
                    live_cycle.run(keys, "mediamtx")
                with self.assertRaisesRegex(RuntimeError, "already attempted"):
                    live_cycle.run(keys, "mediamtx")
                route.assert_called_once()
                self.send.assert_not_called()

    def test_viewer_failure_still_stops_confirmed_publisher(self):
        with tempfile.TemporaryDirectory() as tmp:
            keys = Path(tmp)
            server, diag, closed = self.trial(keys)
            def viewer(args, **kwargs):
                if args[-2:] == ["--seconds", "2"]:
                    raise subprocess.TimeoutExpired("viewer", 15)
            with patch("live_cycle.subprocess.run", side_effect=viewer):
                with self.assertRaisesRegex(RuntimeError, "second viewer failed"):
                    live_cycle.run(keys, "mediamtx")
            self.assertEqual(self.send.call_args_list, [call("start", keys), call("stop", keys)])
            closed.assert_called_once()

    def test_foreign_publisher_not_stopped(self):
        with tempfile.TemporaryDirectory() as tmp:
            keys = Path(tmp)
            self.trial(keys)
            with patch("live_cycle.publisher", side_effect=["1:234", "2:345"]):
                with self.assertRaisesRegex(RuntimeError, "publisher changed"):
                    live_cycle.run(keys, "mediamtx")
            self.send.assert_called_once_with("start", keys)

    def test_ssh_timeout_is_not_closure(self):
        with patch("live_cycle.socket.create_connection", side_effect=TimeoutError):
            with self.assertRaises(TimeoutError):
                live_cycle.check_closed()


if __name__ == "__main__":
    unittest.main()
