"""python3 -B test-sd-observer-replay.py BASE_PARTS (Unicorn + C11 cc).

Replay only the single-sector callback cases below. Firmware executes against
the old benches' modeled controller/card/OS, not a physical storage stack.
"""
from importlib import import_module
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

reinit = import_module("test-sd-reinit")
wrapper = import_module("test-sd-wrapper")


class Direct(wrapper.Bench):
    """Capture wrapper observations at the hooks, not by joining final logs."""
    def __init__(self, image):
        super().__init__(image, [(1, 2)])
        self.events = []

    def hook(self, u, pc, size, data):
        super().hook(u, pc, size, data)
        if pc in (wrapper.sd.WRITE, wrapper.RET_WRITE):
            name, *args = self.calls[-1]
            self.events.append(("write-return" if name == "returned" else name, *args))
        elif pc == wrapper.RET_WRAPPER:
            self.events.append(("wrapper-return", self.wrapper_returns[-1]))

    def write_mmio(self, u, access, addr, size, value, data):
        super().write_mmio(u, access, addr, size, value, data)
        if addr == self.port + wrapper.sd.CMD and size == 4:
            cmd, arg, _ = self.trace[-1]
            self.events.append(("cmd", cmd, arg))


def replay(bench):
    result = bench.callback()
    completed = bench.get(reinit.COMPLETED)
    actions, attempts, status = [], [], []
    phase = "start"
    active = last_return = None
    for event in bench.events:
        kind = event[0]
        if kind == "write":
            assert phase in ("start", "retry")
            assert event[1:] == (0, (1, 0x345, reinit.sd.BUFFER))
            if phase == "start":
                actions.append("begin")
            attempts.append(0)
            phase = "driver"
        elif kind == "cmd":
            active = event[1]
            if phase == "driver":
                assert event[1:] == (24, 0x345)
                attempts[-1] += 1
            else:
                assert phase == "init" and active != 24
                if active == 13:
                    status.append("cmd13")
        elif kind == "write-return":
            assert phase == "driver"
            last_return = event[1]
            if last_return:
                actions.append("error")
            phase = "returned"
        elif kind == "init":
            assert phase == "returned" and last_return
            actions.append("init")
            phase = "init"
        elif kind == "timeout":
            assert phase == "init" and active == 13
            actions.append("lost")
            status.append("timeout")
        elif kind == "response-read" and event[1] == 13:
            # A register read is neither completion nor post-write evidence.
            assert phase == "init" and active == 13
            status.append(event[2])
        elif kind == "init-return":
            assert phase == "init"
            if not event[1]:
                actions.append("initialized")
            else:
                assert "lost" in actions
            phase = "retry"
        elif kind == "wrapper-return":
            assert phase == "returned" and last_return == event[1]
            phase = "done"
    assert phase == "done" and bool(result) == bool(last_return)
    actions.append("failed" if result else "ok")
    return actions, attempts, status, result, completed


def main():
    if not __debug__ or len(sys.argv) != 2:
        sys.exit(__doc__)
    reinit.Reinit.setUpClass()  # includes the pinned RTOS hash check
    image = reinit.Reinit.image
    recovery = ["begin", "error", "init"]
    retry = recovery + ["initialized"]
    cases = [
        ("direct", Direct(image), ["begin", "ok"], [1], []),
        ("retry", reinit.Bench(image), retry + ["ok"], [3, 1], ["cmd13", 0x900]),
        ("timeout", reinit.Bench(image, lose_cmd13=True),
         recovery + ["lost", "error", "failed"], [3, 0], ["cmd13", "timeout", 0x900]),
        ("crc", reinit.Bench(image, fail_retry=True),
         retry + ["error", "failed"], [3, 3], ["cmd13", 0x900]),
    ]
    with TemporaryDirectory() as tmp:
        exe = Path(tmp) / "replay"
        subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                        "test-sd-observer-replay.c", "sd-observer.c", "boot-drain.c",
                        "boot-link.c", "boot-choice.c", "-o", exe],
                       cwd=Path(__file__).resolve().parent, check=True)
        for name, bench, expected, commands, reads in cases:
            actions, attempts, status, result, completed = replay(bench)
            assert (actions, attempts, status) == (expected, commands, reads), name
            assert (result, completed) == ((0, 1) if expected[-1] == "ok"
                                           else (0xFFFFFFFF, 0)), name
            subprocess.run([exe, str(completed), *actions], check=True)
            print(name, "PASS")


if __name__ == "__main__":
    main()
