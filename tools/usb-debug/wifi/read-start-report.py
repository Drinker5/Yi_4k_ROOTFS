#!/usr/bin/env python3
"""Receive one temporary boot trace from the provisioned YI camera."""

import argparse
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from ipaddress import IPv4Address
import re
import time


PORT = 22223
STAGES = {
    "bootcmd-entered", "tmpfs-rejected", "lock-failed", "runtime-failed",
    "bundle-invalid", "copy-failed", "invoking-supervisor",
    "supervisor-config-rejected", "wifi-address-timeout",
    "supervisor-setup-failed", "dropbear-exec-failed",
    "dropbear-host-key-failed", "dropbear-interface-bind-failed",
    "dropbear-listen-failed", "dropbear-crypto-init-failed", "dropbear-startup-crash",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bind", type=IPv4Address, required=True)
    parser.add_argument("--camera", type=IPv4Address, required=True)
    parser.add_argument("--token", required=True)
    parser.add_argument("--seconds", type=int, default=180)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"[a-f0-9]{16}", args.token):
        parser.error("--token must be exactly 16 lowercase hexadecimal digits")
    if args.bind.is_unspecified or args.bind == args.camera or not 1 <= args.seconds <= 600:
        parser.error("use distinct addresses and a timeout from 1 to 600 seconds")

    class Receiver(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(2)

        def do_GET(self):
            prefix = f"/{args.token}/"
            stage = self.path[len(prefix):] if self.path.startswith(prefix) else ""
            if self.client_address[0] != str(args.camera) or not (
                stage in STAGES or re.fullmatch(r"listener-exit-[0-9]{1,3}", stage)
            ):
                self.send_error(404)
                return
            line = f"{datetime.now(timezone.utc).isoformat()} {stage}"
            log.write(line + "\n")
            log.flush()
            print(line, flush=True)
            self.send_response(204)
            self.end_headers()

        def log_message(self, *_):
            pass

    with HTTPServer((str(args.bind), PORT), Receiver) as server, open(args.out, "x", encoding="ascii") as log:
        deadline = time.monotonic() + args.seconds
        print(f"Waiting on {args.bind}:{PORT} for {args.camera}", flush=True)
        while (remaining := deadline - time.monotonic()) > 0:
            server.timeout = min(remaining, 1)
            server.handle_request()


if __name__ == "__main__":
    main()
