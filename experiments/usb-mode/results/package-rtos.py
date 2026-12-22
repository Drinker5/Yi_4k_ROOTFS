"""Package a supplied RTOS into a verified YDXJ_Z16 container, offline only."""
import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

if not __debug__:
    raise SystemExit("ERROR: Python assertions must be enabled")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from check_image_container import inspect


def digest(data):
    return hashlib.sha256(data).hexdigest()


def check_shared_read_mode(raw):
    # Z16 1.10.52: the last character of Build doubles as fopen("r")
    # for firmware.bin and autoexec.ash. Check the actual staged payload.
    if raw[0x441AE0:0x441AE2] != b"r\0":
        raise ValueError("unsafe RTOS: shared firmware.bin read mode at 0xa0541ae0")


def checked_input(path, expected, size=None):
    data = path.read_bytes()
    if len(expected) != 64 or digest(data) != expected.lower():
        raise ValueError(f"SHA-256 mismatch: {path}")
    if size is not None and len(data) != size:
        raise ValueError(f"size mismatch: {path}")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("parent", "rtos", "packer", "out-dir"):
        parser.add_argument("--" + arg, type=Path, required=True)
    for arg in ("parent-sha256", "rtos-sha256", "packer-sha256"):
        parser.add_argument("--" + arg, required=True)
    parser.add_argument("--parent-size", type=int, required=True)
    parser.add_argument("--rtos-size", type=int, required=True)
    parser.add_argument("--purpose", required=True,
                        choices=("packaging-selftest", "rtos-package"))
    args = parser.parse_args()
    parent_path, raw_path, packer = (p.resolve(strict=True) for p in
                                      (args.parent, args.rtos, args.packer))
    out = args.out_dir.resolve()
    if out.exists():
        raise ValueError(f"output directory already exists: {out}")
    if any(p == out or out in p.parents for p in (parent_path, raw_path, packer)):
        raise ValueError("output directory would contain an input")
    parent = checked_input(parent_path, args.parent_sha256, args.parent_size)
    raw = checked_input(raw_path, args.rtos_sha256, args.rtos_size)
    packer_data = checked_input(packer, args.packer_sha256)
    before = inspect(parent)
    rtos = next(part for part in before if part["index"] == 4)
    if len(raw) != rtos["payload_size"]:
        raise ValueError("RTOS size differs from parent RTOS payload")
    check_shared_read_mode(raw)
    out.mkdir(parents=False, exist_ok=False)
    parts = out / "parts"
    verify = out / "verify"
    work = out / "work"
    parts.mkdir()
    verify.mkdir()
    work.mkdir()
    private_packer = work / "amba_fwpak_yi.py"
    with private_packer.open("xb") as stream:
        stream.write(packer_data)
    if digest(private_packer.read_bytes()) != args.packer_sha256.lower():
        raise ValueError("private packer copy SHA-256 mismatch")
    commands = []

    def run(label, *arguments):
        if digest(private_packer.read_bytes()) != args.packer_sha256.lower():
            raise ValueError(f"private packer changed before {label}")
        command = [sys.executable, "-B", str(private_packer), "-vvv", *map(str, arguments)]
        log = out / (label + ".log")
        with log.open("xb") as stream:
            result = subprocess.run(command, cwd=out, stdout=stream, stderr=subprocess.STDOUT)
        commands.append({"argv": command, "log": str(log), "exit_code": result.returncode})
        if digest(private_packer.read_bytes()) != args.packer_sha256.lower():
            raise ValueError(f"private packer changed during {label}")
        if result.returncode:
            raise RuntimeError(f"{label} exited {result.returncode}; see {log}")

    copy = out / "parent.bin"
    copy.write_bytes(parent)
    run("extract-parent", "-x", "-f", copy, "-d", parts)
    old_parts = {p.name: p.read_bytes() for p in parts.glob("*.a9s")}
    if len(old_parts) != 9 or "_part_lrtos.a9s" not in old_parts:
        raise ValueError("unexpected extracted section set")
    start = rtos["payload_offset"]
    if old_parts["_part_lrtos.a9s"] != parent[start:start + len(raw)]:
        raise ValueError("extracted RTOS differs from parent payload")
    control = out / "control.bin"
    run("pack-control", "-p", "-f", control, "-d", parts)
    if control.read_bytes() != parent:
        raise ValueError("parent extract/repack is not byte-identical")
    (parts / "_part_lrtos.a9s").write_bytes(raw)
    image = out / "packaged.bin"
    run("pack-result", "-p", "-f", image, "-d", parts)
    result = image.read_bytes()
    after = inspect(result)
    if len(result) != len(parent) or len(before) != len(after):
        raise ValueError("container structure changed")
    for old, new in zip(before, after):
        if {k: v for k, v in old.items() if k != "sha256"} != {
                k: v for k, v in new.items() if k != "sha256"}:
            raise ValueError("partition layout changed")
    if result[start:start + len(raw)] != raw:
        raise ValueError("packed RTOS differs from supplied raw")
    normalized = bytearray(result)
    for offset in [32, rtos["header_offset"], len(parent) - 4] + [
            40 + 8 * p["index"] for p in before if p["index"] >= 4]:
        normalized[offset:offset + 4] = parent[offset:offset + 4]
    normalized[start:start + len(raw)] = parent[start:start + len(raw)]
    if normalized != parent:
        raise ValueError("changes outside RTOS and container CRC fields")
    run("extract-result", "-x", "-f", image, "-d", verify)
    new_parts = {p.name: p.read_bytes() for p in verify.glob("*.a9s")}
    if old_parts.keys() != new_parts.keys():
        raise ValueError("extracted section set changed")
    diffs = {}
    for name, old in sorted(old_parts.items()):
        new = new_parts[name]
        expected = raw if name == "_part_lrtos.a9s" else old
        if new != expected:
            raise ValueError(f"extracted section mismatch: {name}")
        diffs[name] = {"before_sha256": digest(old), "after_sha256": digest(new),
                       "size": len(new), "changed": old != new}
    final = image.read_bytes()
    if len(final) != len(result) or digest(final) != digest(result) or final != result:
        raise ValueError("final packaged image changed after verification snapshot")
    retained_parent = copy.read_bytes()
    retained_control = control.read_bytes()
    if retained_parent != parent or retained_control != parent or retained_parent != retained_control:
        raise ValueError("retained parent/control changed after roundtrip verification")
    manifest = {
        "status": "PACKAGING SELFTEST" if args.purpose == "packaging-selftest"
                  else "OFFLINE RTOS PACKAGE; FUNCTIONAL INTEGRATION NOT VERIFIED",
        "parent": {"path": str(parent_path), "size": len(parent), "sha256": digest(parent)},
        "rtos": {"path": str(raw_path), "size": len(raw), "sha256": digest(raw)},
        "packer": {"original_path": str(packer), "original_snapshot_sha256": digest(packer_data),
                   "size": len(packer_data), "private_copy_path": str(private_packer),
                   "private_copy_sha256": digest(private_packer.read_bytes())},
        "output": {"path": str(image), "size": len(final), "sha256": digest(final)},
        "builder": {"path": str(Path(__file__).resolve()),
                    "sha256": digest(Path(__file__).read_bytes())},
        "python": sys.version, "builder_argv": sys.argv, "commands": commands,
        "parent_roundtrip_identical": True, "sections": diffs,
        "partition_layout": after,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": manifest["status"], "output": manifest["output"],
                      "manifest": str(out / "manifest.json")}, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, AssertionError, StopIteration) as error:
        print(f"ERROR: {type(error).__name__}: {error}", file=sys.stderr)
        raise SystemExit(1)
