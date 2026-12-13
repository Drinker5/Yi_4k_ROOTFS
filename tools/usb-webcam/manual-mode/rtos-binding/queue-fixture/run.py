#!/usr/bin/env python3
"""Windows-only offline queue/AppHandler experiment; never writes firmware."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ELF_SHA = "3aea3c2413e471d4093c1552f5d4c2c181814928b5a9e1739bbbe626181f3c29"
SOURCES = {
    "rtos-binding/binding.c": "c81afc8ce71172a263bd8b64ff36bbb1cc2991cb120e450dfd925120d813c8de",
    "rtos-binding/binding.h": "fc599d8aeceab1a60fe6099f5c982f49cbe2fa8530b7e16b7bd505269e58ba17",
    "usb-choice.c": "8c30d56662aeed7bdf037a41c6ad279ccbb3f8d5f64ad5dbd9480656004e465a",
    "usb-choice.h": "179ec5bdb54d2cd439d31bb58f06a870cd5c9c8a278f03554b18bdba4b027e67",
    "manual-mode.c": "e9c6f15a20a449551b9f2d121785dea6bda690e8465af56bf87bc18175c8c4d8",
    "manual-mode.h": "62071ba3927d10d8f93dccde7db49a98ded0e892bf657c6b6c1948cadb66c91f",
}
DEPENDENCIES = {
    "tools/usb-debug/reboot/test-usb-handoff.py": "a7c78dd81976dfc5786f5d4cdac65261119a330b0a5f01fac7d7b22bbcc16cc2",
    "tools/usb-webcam/manual-mode/integration-fixture/component.py": "e810973ee20846a2ad08dff239715477d226749017f168cb0e81d401d5ca0efe",
    "tools/usb-webcam/manual-mode/integration-fixture/integration.py": "f746e6a73118a68cd6a05545017ff0ef318f0b613c43f9fe475ed9bcc9b42797",
    "tools/usb-webcam/manual-mode/integration-fixture/compare.py": "6e22ac256f3ef6a3163830998c76b79bd396ff6c962ac511755101dcd07a356b",
}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for flag in ("repo", "rtos", "linux", "arm-elf", "unicorn-path"):
        p.add_argument("--"+flag, type=Path)
    a = p.parse_args()
    if sys.flags.optimize:
        print("ERROR: assertions must be enabled")
        return 2
    if sys.platform != "win32":
        print("SKIP: Windows is required")
        return 77
    if not all((a.repo, a.rtos, a.linux, a.arm_elf)):
        print("SKIP: --repo, --rtos, --linux and --arm-elf are required")
        return 77
    repo = a.repo.resolve()
    manual = repo / "tools" / "usb-webcam" / "manual-mode"
    common = manual / "integration-fixture"
    files = [a.rtos, a.linux, a.arm_elf,
             repo / "tools" / "usb-debug" / "reboot" / "test-usb-handoff.py",
             Path(__file__).with_name("combined.py"),
             *(common / name for name in ("component.py", "integration.py", "compare.py")),
             *(manual / name for name in SOURCES)]
    missing = [str(x) for x in files if not x.is_file()]
    if a.unicorn_path and not a.unicorn_path.is_dir():
        missing.append(str(a.unicorn_path))
    if missing:
        print("SKIP: missing inputs:", missing)
        return 77
    for name, expected in SOURCES.items():
        if hashlib.sha256((manual / name).read_bytes()).hexdigest() != expected:
            print("ERROR: source does not match verified object:", name)
            return 1
    for name, expected in DEPENDENCIES.items():
        if hashlib.sha256((repo / name).read_bytes()).hexdigest() != expected:
            print("ERROR: reused fixture changed:", name)
            return 1
    if a.arm_elf.stat().st_size > 1024*1024:
        print("ERROR: scratch ELF too large")
        return 1
    elf = a.arm_elf.read_bytes()
    if hashlib.sha256(elf).hexdigest() != ELF_SHA:
        print("ERROR: scratch ELF SHA-256 mismatch")
        return 1
    env = os.environ.copy()
    if a.unicorn_path:
        env["PYTHONPATH"] = str(a.unicorn_path.resolve()) + os.pathsep + env.get("PYTHONPATH", "")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    probe = subprocess.run([sys.executable, "-B", "-c", "import unicorn, elftools"],
                           env=env, capture_output=True, text=True)
    if probe.returncode:
        print("SKIP: Unicorn/pyelftools unavailable:", probe.stderr.strip())
        return 77
    with tempfile.TemporaryDirectory(prefix="yi-queue-component-") as temp:
        scratch = Path(temp) / "verified.elf"
        scratch.write_bytes(elf)
        env.update(YI_REPO=str(repo), YI_LRTOS=str(a.rtos.resolve()),
                   YI_LNX=str(a.linux.resolve()), YI_ARM_ELF=str(scratch))
        env.pop("YI_DLL", None)
        run = subprocess.run([sys.executable, "-B", str(Path(__file__).with_name("combined.py"))],
                             env=env)
        print("combined exit:", run.returncode, flush=True)
        return 0 if run.returncode == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
