#!/usr/bin/env python3
"""Read-only inventory; exit 77 until the offline integration is portable."""
import argparse
import hashlib
from pathlib import Path

FIXTURE = {
    "builder_v2.py": "4e8d7897af2339b61415b0c93a3595264ea5d2e5f7c23811f70411e4f8cd9482",
    "fourth_geometry.py": "e6f69070555f47f6a99d2b5a4077421f3bafab33df5d3a9e4d6be15c60ae4bce",
    "geometry_bound.py": "f3e017053356a18cf3ea56c358bad8a7339d09e3500ac18ed0132042dd1a71fe",
    "integration.py": "22d365eb278df72b87055cda2105670d90bc74d2379c09aa946c154eb2fbba4a",
    "component.py": "e810973ee20846a2ad08dff239715477d226749017f168cb0e81d401d5ca0efe",
    "compare.py": "6e22ac256f3ef6a3163830998c76b79bd396ff6c962ac511755101dcd07a356b",
    "test-usb-handoff.py": "a7c78dd81976dfc5786f5d4cdac65261119a330b0a5f01fac7d7b22bbcc16cc2",
}
INPUTS = {
    "_part_lrtos.a9s": "c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141",
    "_part_lnx.a9s": "d2a56ebe33f42866466b37b4a8ac29cf79a5c60c035ea776c431567ddeec1f7f",
}
ASSETS = {
    "test-indices.rle": "2c50fb02269358b0d4f4a66f3199c6b618ab3d40448b664fa95492c51aea7671",
    "test-indices.raw": "a575808d2c28e3573c8993d7c780067f650a7848d4a5053371c03e8e4f8255fe",
}


def inventory(label, root, entries):
    if root is None:
        print(f"{label}: not supplied")
        return
    for name, expected in entries.items():
        try:
            with (root / name).open("rb") as f:
                digest = hashlib.file_digest(f, "sha256").hexdigest()
            print(f"{label}/{name}: {'match' if digest == expected else 'MISMATCH'}")
        except OSError as exc:
            print(f"{label}/{name}: unavailable ({exc.strerror})")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fixture-dir", type=Path)
    p.add_argument("--image-dir", type=Path)
    p.add_argument("--asset-dir", type=Path)
    a = p.parse_args()
    inventory("fixture", a.fixture_dir, FIXTURE)
    inventory("images", a.image_dir, INPUTS)
    inventory("assets", a.asset_dir, ASSETS)
    print("SKIP: portable single-trace harness not implemented; no experiment ran.")
    return 77


if __name__ == "__main__":
    raise SystemExit(main())
