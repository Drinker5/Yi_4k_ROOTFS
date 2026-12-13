#!/usr/bin/env python3
"""Windows offline component integration. No physical device access."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--rtos", type=Path, required=True)
    parser.add_argument("--linux", type=Path, required=True)
    parser.add_argument("--romfs", type=Path, required=True)
    parser.add_argument("--asset-dir", type=Path, required=True)
    parser.add_argument("--unicorn-path", type=Path)
    parser.add_argument("--arm-elf", type=Path,
                        help="verified linked scratch ARM ELF; no host policy DLL")
    args = parser.parse_args()
    if sys.flags.optimize:
        print("ERROR: assertions must be enabled", file=sys.stderr)
        return 2
    if sys.platform != "win32":
        print("SKIP: Windows is required")
        return 77
    repo = args.repo.resolve()
    sources = repo / "tools" / "usb-webcam" / "manual-mode"
    handoff = repo / "tools" / "usb-debug" / "reboot" / "test-usb-handoff.py"
    required = [args.rtos, args.linux, args.romfs, handoff,
                sources / "usb-choice.c", sources / "usb-choice.h",
                sources / "manual-mode.c", sources / "manual-mode.h",
                args.asset_dir / "test-indices.rle",
                args.asset_dir / "test-indices.raw"]
    required += [Path(__file__).resolve().with_name(name) for name in (
        "builder_v2.py", "fourth_geometry.py", "geometry_bound.py",
        "component.py", "integration.py", "compare.py")]
    if args.arm_elf:
        required += [args.arm_elf, Path(__file__).with_name("builder_arm.py"),
                     Path(__file__).with_name("arm_policy.py")]
    missing = [str(p) for p in required if not p.is_file()]
    gcc = None if args.arm_elf else shutil.which("gcc")
    if missing or (not args.arm_elf and not gcc):
        print("SKIP: missing inputs/compiler:", missing, "gcc:", gcc)
        return 77
    if args.unicorn_path and not args.unicorn_path.is_dir():
        print("SKIP: Unicorn path is not a directory")
        return 77
    env = os.environ.copy()
    paths = [str(handoff.parent)]
    if args.unicorn_path:
        paths.insert(0, str(args.unicorn_path.resolve()))
    if env.get("PYTHONPATH"):
        paths.append(env["PYTHONPATH"])
    env["PYTHONPATH"] = os.pathsep.join(paths)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    imports = "import unicorn, elftools" if args.arm_elf else "import unicorn"
    probe = subprocess.run([sys.executable, "-B", "-c", imports],
                           env=env, capture_output=True, text=True)
    if probe.returncode:
        print("SKIP: required Python dependency cannot be imported:", probe.stderr.strip())
        return 77
    env.update(YI_LRTOS=str(args.rtos.resolve()), YI_LNX=str(args.linux.resolve()),
               YI_ROMFS=str(args.romfs.resolve()), YI_ASSET_DIR=str(args.asset_dir.resolve()))
    with tempfile.TemporaryDirectory(prefix="yi-manual-integration-") as directory:
        if args.arm_elf:
            expected = {
                "usb-choice.c": "8c30d56662aeed7bdf037a41c6ad279ccbb3f8d5f64ad5dbd9480656004e465a",
                "manual-mode.c": "e9c6f15a20a449551b9f2d121785dea6bda690e8465af56bf87bc18175c8c4d8",
                "usb-choice.h": "179ec5bdb54d2cd439d31bb58f06a870cd5c9c8a278f03554b18bdba4b027e67",
                "manual-mode.h": "62071ba3927d10d8f93dccde7db49a98ded0e892bf657c6b6c1948cadb66c91f",
            }
            for name, digest in expected.items():
                if hashlib.sha256((sources / name).read_bytes()).hexdigest() != digest:
                    print("ERROR: ARM artifact source mismatch:", name)
                    return 1
            data = args.arm_elf.read_bytes()
            if hashlib.sha256(data).hexdigest() != "46df7b54cdbcbd150a5a44acf7387d4dba1e1434b69bc83e585d1cd5c0e12570":
                print("ERROR: unrecognized scratch ARM ELF SHA-256")
                return 1
            scratch = Path(directory) / "verified.elf"
            scratch.write_bytes(data)
            env["YI_ARM_ELF"] = str(scratch)
            env["YI_ARM_TRACE"] = str(Path(directory) / "arm-instruction-trace.txt")
            env.pop("YI_DLL", None)
            script = Path(__file__).resolve().with_name("builder_arm.py")
            print("Using verified scratch ARM ELF; no host policy DLL", flush=True)
        else:
            env.pop("YI_ARM_ELF", None)
            dll = Path(directory) / "manual.dll"
            command = [gcc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                       "-shared", "-o", str(dll), str(sources / "usb-choice.c"),
                       str(sources / "manual-mode.c")]
            print("Compiling current manual-mode sources into temporary directory", flush=True)
            compiled = subprocess.run(command)
            if compiled.returncode:
                print("ERROR: compiler returned", compiled.returncode)
                return 1
            env["YI_DLL"] = str(dll)
            script = Path(__file__).resolve().with_name("builder_v2.py")
        result = subprocess.run([sys.executable, "-B", str(script)], env=env)
        print("single-trace exit:", result.returncode, flush=True)
        return 0 if result.returncode == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
