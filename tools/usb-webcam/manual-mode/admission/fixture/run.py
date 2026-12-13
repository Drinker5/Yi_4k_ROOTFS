#!/usr/bin/env python3
"""Windows offline synthetic-GUI/stock-queue/ARM-admission component replay."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ELF_SHA = "f1eda30bce7708eb5ce485d12ed8716fed3dfeb85ee01ac1a44a935736e7e97a"
PINNED = {
    "tools/usb-webcam/manual-mode/admission/admission.c": "61543c980559c81e5e6e65125312fbfea145fd1cc7bee0e2ee66dfe004a09883",
    "tools/usb-webcam/manual-mode/admission/admission.h": "22c294700651051b5538bdec4ce2bac0fe9f1c4ae6309118c5eee0ee4d390ea5",
    "tools/usb-webcam/manual-mode/integration-fixture/fourth_geometry.py": "7b1c2e115b25d59693803bc09b4384b8aae555e511164a322914b896bc39a697",
    "tools/usb-webcam/manual-mode/integration-fixture/geometry_bound.py": "e9f014c099751063399e733546c35362185ab33b20890020a42a119fe9203f2c",
    "tools/usb-webcam/manual-mode/integration-fixture/component.py": "e810973ee20846a2ad08dff239715477d226749017f168cb0e81d401d5ca0efe",
    "tools/usb-webcam/manual-mode/integration-fixture/compare.py": "6e22ac256f3ef6a3163830998c76b79bd396ff6c962ac511755101dcd07a356b",
    "tools/usb-webcam/manual-mode/integration-fixture/integration.py": "f746e6a73118a68cd6a05545017ff0ef318f0b613c43f9fe475ed9bcc9b42797",
    "tools/usb-debug/reboot/test-usb-handoff.py": "a7c78dd81976dfc5786f5d4cdac65261119a330b0a5f01fac7d7b22bbcc16cc2",
}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("repo","rtos","linux","romfs","asset-dir","arm-elf","unicorn-path"):
        parser.add_argument("--"+name,type=Path)
    a=parser.parse_args()
    if sys.flags.optimize:
        print("ERROR: assertions must be enabled");return 2
    if sys.platform!="win32":
        print("SKIP: Windows is required");return 77
    if not all((a.repo,a.rtos,a.linux,a.romfs,a.asset_dir,a.arm_elf)):
        print("SKIP: missing required argument");return 77
    repo=a.repo.resolve()
    required=[a.rtos,a.linux,a.romfs,a.arm_elf,a.asset_dir/"test-indices.rle",
              a.asset_dir/"test-indices.raw",Path(__file__).with_name("scene.py"),
              *(repo/name for name in PINNED)]
    missing=[str(p) for p in required if not p.is_file()]
    if a.unicorn_path and not a.unicorn_path.is_dir():missing.append(str(a.unicorn_path))
    if missing:
        print("SKIP: missing files",missing);return 77
    for name,expected in PINNED.items():
        if hashlib.sha256((repo/name).read_bytes()).hexdigest()!=expected:
            print("ERROR: source or fixture changed:",name);return 1
    if a.arm_elf.stat().st_size>1024*1024:
        print("ERROR: scratch ELF too large");return 1
    elf=a.arm_elf.read_bytes()
    if hashlib.sha256(elf).hexdigest()!=ELF_SHA:
        print("ERROR: scratch ELF SHA-256 mismatch");return 1
    env=os.environ.copy()
    if a.unicorn_path:
        env["PYTHONPATH"]=str(a.unicorn_path.resolve())+os.pathsep+env.get("PYTHONPATH","")
    env["PYTHONDONTWRITEBYTECODE"]="1"
    probe=subprocess.run([sys.executable,"-B","-c","import unicorn, elftools"],
                         env=env,capture_output=True,text=True)
    if probe.returncode:
        print("SKIP: Unicorn/pyelftools unavailable:",probe.stderr.strip());return 77
    with tempfile.TemporaryDirectory(prefix="yi-admission-ui-") as directory:
        scratch=Path(directory)/"verified.elf"
        scratch.write_bytes(elf)
        env.update(YI_REPO=str(repo),YI_LRTOS=str(a.rtos.resolve()),
                   YI_LNX=str(a.linux.resolve()),YI_ROMFS=str(a.romfs.resolve()),
                   YI_ASSET_DIR=str(a.asset_dir.resolve()),YI_ARM_ELF=str(scratch))
        env.pop("YI_DLL",None)
        result=subprocess.run([sys.executable,"-B",str(Path(__file__).with_name("scene.py"))],env=env)
        print("scene exit:",result.returncode,flush=True)
        return 0 if result.returncode==0 else 1

if __name__=="__main__":
    sys.exit(main())
