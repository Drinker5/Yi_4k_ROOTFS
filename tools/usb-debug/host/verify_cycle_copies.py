"""Compare two quiescent PC copies with an independent Files manifest, offline."""
import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys

sys.dont_write_bytecode = True
import files_snapshot


class Unverifiable(Exception):
    pass


def _component_ok(name):
    # Apply Windows rules even when inspecting a manifest on another platform.
    stem = name.split(".", 1)[0].upper()
    return (bool(name) and name not in (".", "..") and name[-1] not in " ."
            and not any(ord(c) < 32 or c in '<>:"/\\|?*' for c in name)
            and stem not in {"CON", "PRN", "AUX", "NUL",
                             *(f"COM{i}" for i in range(1, 10)),
                             *(f"LPT{i}" for i in range(1, 10))})


def _local_path(value):
    path = Path(value)
    if not path.is_absolute():
        raise Unverifiable()
    # Windows: reject UNC, mapped network drives, removable drives and device paths.
    if os.name == "nt":
        drive = path.drive
        if not re.fullmatch(r"[A-Za-z]:", drive):
            raise Unverifiable()
        if ctypes.windll.kernel32.GetDriveTypeW(drive + "\\") != 3:
            raise Unverifiable()
    # Check ancestors before descendants: never traverse an unverified reparse point.
    components = path.parts
    current = Path(path.anchor)
    for index in range(len(components)):
        if index:
            if not _component_ok(components[index]):
                raise Unverifiable()
            current = current / components[index]
        info = current.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            raise Unverifiable()
        if index < len(components) - 1 and not stat.S_ISDIR(info.st_mode):
            raise Unverifiable()
    return current


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise Unverifiable()
        result[key] = value
    return result


def _manifest(path, trusted_hash):
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if trusted_hash is not None:
        if not re.fullmatch(r"[0-9a-fA-F]{64}", trusted_hash):
            raise Unverifiable()
        if digest != trusted_hash.lower():
            raise Unverifiable()
    data = json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs)
    if not isinstance(data, dict) or not data:
        raise Unverifiable()
    folded = set()
    for name, value in data.items():
        if not isinstance(name, str) or not name or "\\" in name:
            raise Unverifiable()
        directory = name.endswith("/")
        parts = name[:-1].split("/") if directory else name.split("/")
        if any(not _component_ok(p) for p in parts):
            raise Unverifiable()
        key = "/".join(parts).casefold()
        if key in folded:
            raise Unverifiable()
        folded.add(key)
        if directory:
            if value is not None:
                raise Unverifiable()
        elif not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
            raise Unverifiable()
        for i in range(1, len(parts)):
            if data.get("/".join(parts[:i]) + "/", False) is not None:
                raise Unverifiable()
    if data.get("DCIM/", False) is not None or not isinstance(data.get("wifi.conf"), str):
        raise Unverifiable()
    return data


def _identities(root):
    """Reject reparse points, mount transitions and unsupported objects before scan."""
    identities = set()
    device = root.lstat().st_dev
    pending = [root]
    while pending:
        path = pending.pop()
        info = path.lstat()
        if (stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400
                or info.st_dev != device or (path != root and os.path.ismount(path))):
            raise Unverifiable()
        if not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
            raise Unverifiable()
        if not info.st_ino:
            raise Unverifiable()
        identity = (info.st_dev, info.st_ino)
        if identity in identities:
            raise Unverifiable()
        identities.add(identity)
        if stat.S_ISDIR(info.st_mode):
            children = list(path.iterdir())
            names = set()
            for child in children:
                if not _component_ok(child.name) or child.name.casefold() in names:
                    raise Unverifiable()
                names.add(child.name.casefold())
            pending.extend(children)
    return identities


def verify(copy_a, copy_b, manifest, trusted_hash=None):
    """Return matched/mismatch/unverifiable; all inputs must remain quiescent."""
    if sys.version_info < (3, 12):
        return "unverifiable"
    try:
        a, b, m = map(_local_path, (copy_a, copy_b, manifest))
        if (not a.is_dir() or not b.is_dir() or not m.is_file()
                or a == b or a in b.parents or b in a.parents
                or m == a or m == b or a in m.parents or b in m.parents):
            raise Unverifiable()
        ids_a, ids_b = _identities(a), _identities(b)
        ms = m.lstat()
        if not ms.st_ino or ids_a & ids_b or (ms.st_dev, ms.st_ino) in ids_a | ids_b:
            raise Unverifiable()
        expected = _manifest(m, trusted_hash)
        # Scan both before deciding: an error must not become a mere mismatch.
        actual_a = files_snapshot.scan(a)
        actual_b = files_snapshot.scan(b)
        # Detect obvious changes of directory/file identities during the scan.
        if ids_a != _identities(a) or ids_b != _identities(b):
            raise Unverifiable()
        mismatch = False
        for actual in (actual_a, actual_b):
            try:
                files_snapshot.compare(expected, actual)
            except ValueError:
                mismatch = True
        return "mismatch" if mismatch else "matched"
    except (OSError, ValueError, UnicodeError, RecursionError, Unverifiable):
        return "unverifiable"


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(2, "Invalid arguments; see --help.\n")


class _Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest, None) is not None:
            parser.error("repeated argument")
        setattr(namespace, self.dest, values)


def main(argv=None):
    if sys.version_info < (3, 12):
        print("Python 3.12 or newer is required; data integrity: unverifiable.", file=sys.stderr)
        return 2
    parser = _Parser(allow_abbrev=False, description=(
        "Offline read-only comparison of two quiescent local fixed-disk PC copies "
        "against a separate files_snapshot manifest. No device actions. "
        "Inputs must remain unchanged throughout; paths do not prove physical independence."))
    parser.add_argument("--copy-a", required=True, action=_Once, help="absolute path to first PC copy")
    parser.add_argument("--copy-b", required=True, action=_Once, help="absolute path to second PC copy")
    parser.add_argument("--manifest", required=True, action=_Once, help="absolute path to separate JSON manifest")
    parser.add_argument("--manifest-sha256", action=_Once, help="trusted SHA-256 of exact manifest bytes")
    args = parser.parse_args(argv)
    result = verify(args.copy_a, args.copy_b, args.manifest, args.manifest_sha256)
    print("Data integrity:", result)
    print("Reboot: NOT CONFIRMED; FLUSH_DONE: NOT CONFIRMED.")
    print("Manifest hash:", ("supplied; verification incomplete" if result == "unverifiable"
                             else "checked against supplied value") if args.manifest_sha256
          else "not independently authenticated")
    return {"matched": 0, "mismatch": 1, "unverifiable": 2}[result]


if __name__ == "__main__":
    sys.exit(main())
