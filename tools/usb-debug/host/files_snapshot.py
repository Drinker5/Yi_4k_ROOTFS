"""Read-only Files preflight for the working YI card. Python 3.12+, PowerShell 7."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


BLOCKED = {"bootcmd.sh", "autoexec.ash", "firmware.bin", "firmware_force.bin", "yi-wifi-debug", "yi18"}


def volume(destination):
    # Resolve mount points before checking that the backup is on a local fixed disk.
    dest = destination.resolve()
    if len(dest.drive) != 2 or not dest.drive[0].isascii() or not dest.drive[0].isalpha():
        raise ValueError("use a local drive for the snapshot")
    probe = r"""
    $ErrorActionPreference = 'Stop'
    $disks = @(Get-Disk | Where-Object {
        $_.BusType -eq 'USB' -and $_.FriendlyName.Trim() -eq 'XiaoYi SportCamera 2'
    })
    if ($disks.Count -ne 1 -or $disks[0].Size -ne 62537072640 -or $disks[0].IsOffline) {
        throw 'Expected the working YI card in Files mode'
    }
    $parts = @($disks[0] | Get-Partition | Where-Object { $_.DriveLetter -match '^[A-Z]$' })
    if ($parts.Count -ne 1) { throw 'Ambiguous YI partition' }
    $v = $parts[0] | Get-Volume
    if ($v.HealthStatus -ne 'Healthy' -or $v.FileSystem -ne 'exFAT' -or $v.Size -ne 62533926912) {
        throw 'Unexpected YI volume'
    }
    $local = Get-Volume -DriveLetter $env:YI_SNAPSHOT_DRIVE
    if ($local.DriveType -ne 'Fixed' -or $local.DriveLetter -eq $v.DriveLetter) {
        throw 'Snapshot must be on the PC'
    }
    [string]$v.DriveLetter
    """
    try:
        result = subprocess.run(["pwsh", "-NoProfile", "-NonInteractive", "-Command", probe],
                                env=dict(os.environ, YI_SNAPSHOT_DRIVE=dest.drive[0]),
                                stdout=subprocess.PIPE, check=True, timeout=30, text=True)
    except subprocess.SubprocessError as error:
        raise RuntimeError("volume check failed or timed out") from error
    letter = result.stdout.strip()
    if len(letter) != 1 or letter not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        raise RuntimeError("no unique YI drive letter")
    return Path(letter + ":/")


def digest(path):
    with path.open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()


def scan(root, *, trial=False):
    entries = {}

    def visit(folder):
        if folder.is_symlink() or folder.is_junction():
            raise ValueError("unexpected directory link")
        for path in folder.iterdir():
            if folder == root and trial and path.name in ("autoexec.ash", "yi18"):
                continue  # The reboot client verifies these separately.
            if folder == root and path.name.casefold() in BLOCKED:
                raise ValueError("startup, update or debug path present")
            name = path.relative_to(root).as_posix()
            if path.is_symlink():
                raise ValueError("unexpected link")
            if path.is_dir():
                entries[name + "/"] = None
                visit(path)
            elif path.is_file():
                entries[name] = digest(path)
            else:
                raise ValueError("unexpected entry")

    visit(root)
    if "DCIM/" not in entries or "wifi.conf" not in entries:
        raise ValueError("expected DCIM and wifi.conf")
    return entries


def compare(expected, actual):
    added = len(actual.keys() - expected.keys())
    missing = len(expected.keys() - actual.keys())
    changed = sum(actual[k] != expected[k] for k in actual.keys() & expected.keys())
    if added or missing or changed:
        raise ValueError(f"snapshot mismatch: {added} added, {missing} missing, {changed} changed")


def snapshot(destination, create):
    destination = destination.resolve()
    root = volume(destination)
    tree = destination / "card"
    manifest = destination / "manifest.json"
    if create:
        destination.mkdir()
        expected = scan(root)
        tree.mkdir()
        # Copy only inventoried entries, including empty directories and zero-byte files.
        for name, sha in expected.items():
            if sha is None:
                (tree / name).mkdir()
            else:
                with (root / name).open("rb") as src, (tree / name).open("xb") as out:
                    shutil.copyfileobj(src, out)
    else:
        expected = json.loads(manifest.read_bytes())
        if not isinstance(expected, dict):
            raise ValueError("expected a Files manifest")
        compare(expected, scan(root))
    compare(expected, scan(tree))
    if volume(destination) != root:
        raise RuntimeError("YI drive changed")
    compare(expected, scan(root))
    if create:
        with manifest.open("x", encoding="utf-8", newline="\n") as out:
            json.dump(expected, out, sort_keys=True, indent=2)
            out.write("\n")
    print(f"Files {root}: {len(expected)} paths verified; manifest SHA-256 {digest(manifest)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--backup", type=Path, help="new directory on the PC")
    group.add_argument("--verify", type=Path, help="existing Files snapshot on the PC")
    args = parser.parse_args()
    try:
        snapshot(args.backup or args.verify, args.backup is not None)
    except (OSError, ValueError, RuntimeError) as error:
        sys.exit(f"Files check failed: {error}")
