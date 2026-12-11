"""Batch client for the stock YI API (cmdYi/src/Yi4kAPI), Python 3."""
import argparse
import codecs
import json
import socket
import sys
import time


FIELDS = ("system_mode", "video_resolution", "video_quality", "rec_mode",
          "fov", "iq_eis_enable", "warp_enable", "mic_level",
          "iq_video_wb", "iq_video_iso", "iq_video_ev", "video_sharpness")


class Camera:
    def __init__(self, sock):
        self.sock = sock
        self.token = self.tick = 0
        self.text = ""
        self.events = []
        self.utf8 = codecs.getincrementaldecoder("utf-8")()

    def request(self, number, **params):
        packet = dict(msg_id=number, token=self.token, heartbeat=self.tick, **params)
        self.tick += 1
        self.sock.settimeout(4)
        self.sock.sendall(json.dumps(packet).encode("ascii"))
        # TCP can split JSON, or coalesce notifications and a reply.
        deadline = time.monotonic() + 4
        decoder = json.JSONDecoder()
        while time.monotonic() < deadline:
            self.text = self.text.lstrip()
            try:
                reply, end = decoder.raw_decode(self.text)
            except json.JSONDecodeError:
                if len(self.text) > 65536:
                    raise ValueError("oversized response")
                self.sock.settimeout(max(.01, deadline - time.monotonic()))
                data = self.sock.recv(4096)
                if not data:
                    raise ConnectionError("camera closed connection")
                self.text += self.utf8.decode(data)
                continue
            self.text = self.text[end:]
            if not isinstance(reply, dict):
                raise ValueError("invalid response")
            if reply.get("msg_id") == 7:
                self.events.append(reply.get("type"))
            if reply.get("msg_id") != number:
                continue
            if type(reply.get("rval")) is not int:
                raise ValueError("missing result code")
            if "type" in params and reply.get("type", params["type"]) != params["type"]:
                raise ValueError("unexpected setting")
            return reply
        raise TimeoutError("camera reply timeout")

    def login(self):
        start = self.request(257)
        token = start.get("param")
        if start["rval"] or type(token) is not int or token <= 0:
            raise RuntimeError(f"session rejected: {start['rval']}")
        self.token = token

    def run(self, change=None):
        self.login()
        results = {}
        try:
            if change:
                before = self.request(1, type="system_mode")
                if before["rval"] or before.get("param") not in ("capture", "record"):
                    raise RuntimeError("mode unavailable")
                if before["param"] != change:
                    result = self.request(2, type="system_mode", param=change)
                    if result["rval"]:
                        raise RuntimeError(f"mode rejected: {result['rval']}")
            for field in FIELDS:
                reply = self.request(1, type=field)
                results[field] = ({"error": reply["rval"]} if reply["rval"]
                                  else reply.get("param"))
                if field == "system_mode" and change and results[field] != change:
                    raise RuntimeError("mode change not confirmed")
        finally:
            if self.request(258)["rval"]:
                raise RuntimeError("session release not confirmed")
        return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--address", choices=("192.168.0.20", "192.168.100.1"),
                        required=True)
    parser.add_argument("--mode", choices=("capture", "record"),
                        help="explicitly switch photo/video mode before reading settings")
    args = parser.parse_args()
    with socket.create_connection((args.address, 7878), timeout=3) as sock:
        results = Camera(sock).run(args.mode)
        print(json.dumps({"local": sock.getsockname()[0], "camera": args.address,
                          "settings": results, "released": True}))
        return int(any(isinstance(v, dict) or v is None for v in results.values()))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, RuntimeError) as error:
        sys.exit(f"YI API: {error}")
