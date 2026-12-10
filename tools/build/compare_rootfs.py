#!/usr/bin/env python3
"""Compare extracted rootfs trees; optionally copy baseline modes for a base build."""
import argparse
import collections
import hashlib
import os
import stat


def scan(root):
    if not stat.S_ISDIR(os.lstat(root).st_mode):
        raise ValueError(f"expected a directory, not a file or symlink: {root}")

    def fail_on_walk_error(error):
        raise error

    entries, links = {}, collections.defaultdict(list)
    for parent, directories, files in os.walk(root, onerror=fail_on_walk_error, followlinks=False):
        for name in ["."] + directories + files:
            path = os.path.join(parent, name)
            rel = os.path.relpath(path, root)
            if rel in entries:
                continue
            info = os.lstat(path)
            kind = stat.S_IFMT(info.st_mode)
            value = None
            if stat.S_ISREG(info.st_mode):
                digest = hashlib.sha256()
                with open(path, "rb") as stream:
                    for block in iter(lambda: stream.read(1024 * 1024), b""):
                        digest.update(block)
                value = digest.hexdigest()
                links[(info.st_dev, info.st_ino)].append(rel)
            elif stat.S_ISLNK(info.st_mode):
                value = os.readlink(path)
            elif stat.S_ISCHR(info.st_mode) or stat.S_ISBLK(info.st_mode):
                value = (os.major(info.st_rdev), os.minor(info.st_rdev))
            entries[rel] = (kind, stat.S_IMODE(info.st_mode), info.st_uid,
                            info.st_gid, value)
    groups = sorted(tuple(sorted(paths)) for paths in links.values() if len(paths) > 1)
    return entries, groups


def compare(source, target):
    a, al = scan(source)
    b, bl = scan(target)
    keys_a, keys_b = set(a), set(b)
    print("entries:", len(a), len(b))
    for label, paths in (("only source", keys_a - keys_b),
                         ("only target", keys_b - keys_a)):
        print(label + ":", len(paths))
        for path in sorted(paths):
            print(" ", repr(path))
    counts = collections.Counter()
    for path in sorted(keys_a & keys_b):
        for i, label in enumerate(("type", "mode", "uid", "gid", "content/target/device")):
            if a[path][i] != b[path][i]:
                counts[label] += 1
                print(label, repr(path), repr(a[path][i]), "->", repr(b[path][i]))
    print("differences:", dict(counts))
    print("hardlink groups:", len(al), len(bl), "equal:", al == bl)
    if al != bl:
        print("only source groups:", sorted(set(al) - set(bl)))
        print("only target groups:", sorted(set(bl) - set(al)))
    return a, b, counts, keys_a == keys_b, al == bl


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline")
    parser.add_argument("target")
    parser.add_argument("--restore-base-modes", action="store_true",
                        help="base build only; require identical paths, types, content, ownership and hardlinks")
    args = parser.parse_args()
    if os.path.realpath(args.baseline) == os.path.realpath(args.target):
        parser.error("baseline and target must differ")
    a, b, differences, paths_equal, links_equal = compare(args.baseline, args.target)
    if args.restore_base_modes:
        if not paths_equal or not links_equal or any(k != "mode" for k in differences):
            raise SystemExit("refusing chmod: baseline and target differ beyond modes")
        for rel in sorted(a, key=lambda p: 0 if p == "." else 1 + p.count(os.sep), reverse=True):
            if a[rel][1] != b[rel][1] and not stat.S_ISLNK(a[rel][0]):
                os.chmod(os.path.join(args.target, rel), a[rel][1], follow_symlinks=False)
        print("modes restored; rescanning")
        _, _, differences, paths_equal, links_equal = compare(args.baseline, args.target)
    if differences or not paths_equal or not links_equal:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
