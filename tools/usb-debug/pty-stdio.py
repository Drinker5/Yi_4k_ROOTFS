#!/usr/bin/env python3
"""Connect the Windows integration test's redirected pipes to a Linux PTY."""

import os
import selectors
import subprocess
import sys
import time
import tty


def forward(source, destination):
    remaining = memoryview(os.read(source, 4096))
    if not remaining:
        return False
    while remaining:
        remaining = remaining[os.write(destination, remaining):]
    return True


def bridge(command):
    master, slave = os.openpty()
    try:
        tty.setraw(slave)
        path = os.ttyname(slave)
        child = subprocess.Popen(
            [path if argument == "{tty}" else argument for argument in command],
            stdin=subprocess.DEVNULL,
            stdout=sys.stderr,
        )
        try:
            input_fd = sys.stdin.fileno()
            output_fd = sys.stdout.fileno()
            with selectors.DefaultSelector() as selector:
                selector.register(master, selectors.EVENT_READ, output_fd)
                selector.register(input_fd, selectors.EVENT_READ, master)
                input_closed_at = None
                while True:
                    events = selector.select(timeout=0.1)
                    for key, _ in events:
                        if forward(key.fd, key.data):
                            continue
                        if key.fd != input_fd:
                            raise OSError("PTY closed before the responder exited")
                        selector.unregister(input_fd)
                        input_closed_at = time.monotonic()
                    if child.poll() is not None:
                        # The slave stays open here so output queued by stop survives exit.
                        if input_closed_at is None:
                            selector.unregister(input_fd)
                        while selector.select(timeout=0):
                            forward(master, output_fd)
                        return child.returncode
                    if input_closed_at is not None and time.monotonic() - input_closed_at >= 2:
                        print("Responder did not exit after input closed", file=sys.stderr)
                        return 1
        finally:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()
    finally:
        os.close(slave)
        os.close(master)


if __name__ == "__main__":
    if "{tty}" not in sys.argv[1:]:
        sys.exit("usage: pty-stdio.py COMMAND [ARGUMENT ...] {tty} [ARGUMENT ...]")
    sys.exit(bridge(sys.argv[1:]))
