"""Probe stock YI settings and optionally exercise capture over USB Ethernet."""
import argparse
from contextlib import ExitStack
import ipaddress
import json
import socket
import sys
import time

from yi_control import Camera


USB = "192.168.100.1"
PHOTO = 16777220


class Unconfirmed(RuntimeError):
    pass


class Session:
    def __init__(self, *, reconnect=True, source=None):
        self.camera = None
        self.events = []
        self.reconnect = reconnect
        self.source = source

    def connect(self):
        bind = (self.source, 0) if self.source else None
        sock = socket.create_connection((USB, 7878), timeout=3, source_address=bind)
        try:
            local = sock.getsockname()[0]
            if not local.startswith("192.168.100.") or (self.source and local != self.source):
                raise RuntimeError("unexpected source address")
            camera = Camera(sock)
            camera.login()
            camera.events = self.events
            self.camera = camera
        except BaseException:
            sock.close()
            raise

    def request(self, number, **params):
        for attempt in range(2):
            if self.camera is None:
                self.connect()
            try:
                return self.camera.request(number, **params)
            except (OSError, ValueError) as error:
                self.camera.sock.close()
                self.camera = None
                if attempt or not self.reconnect:
                    raise
                if number not in (1, 5, 9, 13):
                    try:
                        self.connect()
                    except (OSError, ValueError, RuntimeError) as reconnect:
                        raise Unconfirmed(f"{number}: outcome unknown; reconnect failed") from reconnect
                    raise Unconfirmed(f"{number}: outcome unknown; not replayed") from error

    def close(self):
        if self.camera:
            try:
                if self.camera.request(258)["rval"]:
                    raise RuntimeError("session release not confirmed")
            finally:
                self.camera.sock.close()

    def checked(self, number, **params):
        reply = self.request(number, **params)
        if reply["rval"]:
            raise RuntimeError(f"{number} {params.get('type', '')}: {reply['rval']}")
        return reply.get("param")

    def expect(self, field, value, event=None):
        deadline = time.monotonic() + 6
        while True:
            current = self.checked(1, type=field)
            if current == value and (not event or event in self.events):
                return
            if time.monotonic() >= deadline:
                raise RuntimeError(f"unconfirmed {field}={value}, event={event}; got {current}")
            time.sleep(.25)

    def set_verified(self, field, value):
        self.checked(2, type=field, param=value)
        self.expect(field, value)
        print(field, value, "confirmed")

    def exercise(self, args):
        with ExitStack() as restore:
            self.expect("app_status", "idle")
            changes = []
            for key in ("iso", "ev", "wb"):
                value = getattr(args, key)
                if value is None:
                    continue
                field = "iq_video_" + key
                original = self.checked(1, type=field)
                if not isinstance(original, str) or not original:
                    raise RuntimeError(f"missing original {field}")
                if original != value:
                    caps = self.request(9, param=field)
                    options = caps.get("options")
                    if (caps["rval"] or caps.get("param") != field or
                            caps.get("permission") != "settable" or not isinstance(options, list)
                            or value not in options or original not in options):
                        raise RuntimeError(f"{field}: cannot verify {original} → {value} → "
                                           f"{original}; options={options}")
                    changes.append((field, original, value))
            for field, original, value in changes:
                print(field, "original", original, flush=True)
                restore.callback(self.set_verified, field, original)
                self.set_verified(field, value)
            if args.photo:
                self.events.clear()
                self.checked(PHOTO, param="precise quality;off")
                self.expect("app_status", "idle", "photo_taken")
                print("photo confirmed")
            if args.record:
                self.events.clear()
                try:
                    self.checked(513)
                except Unconfirmed:
                    # Check for a late start before deciding whether to stop.
                    time.sleep(1)
                    if self.checked(1, type="app_status") == "record":
                        self.checked(514)
                        self.expect("app_status", "idle")
                    raise
                try:
                    self.expect("app_status", "record")
                    time.sleep(args.record)
                finally:
                    self.checked(514)
                self.expect("app_status", "idle", "video_record_complete")
                print("recording confirmed")


def telemetry(session, *, include_app=True):
    probes = {"battery": (13, {}), "free": (5, {"type": "free"}),
              "total": (5, {"type": "total"})}
    for field in ("app_status", "temperature", "battery_status", "sd_card_status"):
        if include_app or field != "app_status":
            probes[field] = (1, {"type": field})
    for name, (number, params) in probes.items():
        reply = session.request(number, **params)
        print(name, json.dumps({k: reply[k] for k in ("rval", "type", "param") if k in reply}))


def status(source, require_idle):
    ip = ipaddress.IPv4Address(source)
    if ip not in ipaddress.IPv4Network("192.168.100.0/24") or ip.packed[-1] in (0, 1, 255):
        raise ValueError("unexpected USB source")
    # Keep both observations in one API session; never combine two arrivals.
    session = Session(reconnect=False, source=source)
    try:
        telemetry(session, include_app=False)
        app = session.checked(1, type="app_status")
        stream = session.checked(1, type="streaming_status")
        if not all(isinstance(v, str) and v for v in (app, stream)):
            raise RuntimeError("incomplete camera status")
    finally:
        session.close()
    print("USB mode: RNDIS;", json.dumps({"app_status": app, "streaming_status": stream}))
    if require_idle and (app, stream) != ("idle", "off"):
        raise RuntimeError("expected idle/off")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iso", choices="auto 100 200 400 800 1600 3200 6400".split())
    parser.add_argument("--ev", choices="-2.0 -1.5 -1.0 -0.5 0 +0.5 +1.0 +1.5 +2.0".split())
    parser.add_argument("--wb", choices="auto native 3000k 5500k 6500k".split())
    parser.add_argument("--photo", action="store_true")
    parser.add_argument("--record", type=int, choices=range(1, 11), metavar="SECONDS")
    parser.add_argument("--status-source", help="read-only status from the verified USB DHCP address")
    parser.add_argument("--require-idle", action="store_true")
    args = parser.parse_args()
    if args.status_source is not None:
        if args.iso or args.ev or args.wb or args.photo or args.record:
            parser.error("status is read-only")
        return status(args.status_source, args.require_idle)
    if args.require_idle:
        parser.error("--require-idle needs --status-source")
    session = Session()
    try:
        telemetry(session)
        if any(vars(args).values()):
            session.exercise(args)
    finally:
        session.close()


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError) as error:
        sys.exit(f"USB batch: {error}")
