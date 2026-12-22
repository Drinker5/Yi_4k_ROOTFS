"""Stage exact 2753r + the checked REC49 outcome module as 2754r, offline."""
import argparse
import hashlib
import json
from pathlib import Path

PARENT = "c8df39b055510387eba4b8d5cae51774516acabf4b2d7e0206457fa939342ff6"
RAW = "7cf1b064ca1c9fbd5e69d36b60b635bc2fe3d2b453fe7bcc132de71819c16acb"
MAP = "d6c502c2d32e0e91aeca7a5913b3a667db69fea98cabf913459467147d467a4e"
MODULE = "e7e26a178017c9bca77c6c91428b7027669281b11a8246f5868a5f209f344aac"
BASE, START, END = 0xA0100000, 0x54E4F8, 0x54E700
BUILD, RAW_OFF, RAW_SIZE = 0x441ADC, 423424, 7491432


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def stage(container, module, mapping):
    require(len(container) == 59188220 and digest(container) == PARENT, "parent mismatch")
    raw = container[RAW_OFF:RAW_OFF + RAW_SIZE]
    require(digest(raw) == RAW, "parent RTOS mismatch")
    require(len(module) == END - START and digest(module) == MODULE, "module mismatch")
    require(digest(mapping) == MAP, "map mismatch")
    require(raw[BUILD:BUILD + 6] == b"2753r\0", "parent Build mismatch")
    cfg = json.loads(mapping)
    require(len(cfg["hooks"]) == 13, "unexpected hook count")
    staged = bytearray(raw)
    staged[START:END] = module
    staged[BUILD + 3] = ord("4")
    allowed = [(START, END), (BUILD + 3, BUILD + 4)]
    for key, entry in cfg["hooks"].items():
        off = int(key, 0) - BASE
        old, new = (bytes.fromhex(entry[k]) for k in ("old", "new"))
        require(0 <= off <= RAW_SIZE - 4 and off % 4 == 0
                and len(old) == len(new) == 4 and old != new
                and raw[off:off + 4] == old, f"invalid hook {key}")
        allowed.append((off, off + 4))
        staged[off:off + 4] = new
    normalized = bytearray(staged)
    for lo, hi in allowed:
        require(raw[lo:hi] != staged[lo:hi], f"expected difference at {lo:#x}")
        normalized[lo:hi] = raw[lo:hi]
    require(normalized == raw and staged[BUILD:BUILD + 6] == b"2754r\0"
            and staged[BUILD + 4:BUILD + 6] == b"r\0", "unexpected stage delta")
    report = {"build": "2754r", "status": "STAGED_ONLY_NOT_ADMITTED",
              "mapping": cfg["mapping"], "parent_sha256": PARENT,
              "parent_rtos_offset": RAW_OFF, "parent_rtos_sha256": RAW,
              "module_sha256": MODULE, "map_sha256": MAP, "staged_sha256": digest(staged),
              "allowed_ranges_half_open": [[hex(lo), hex(hi)] for lo, hi in sorted(allowed)],
              "changed_count": sum(sum(x != y for x, y in zip(raw[lo:hi], staged[lo:hi]))
                                   for lo, hi in allowed)}
    return staged, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("parent", "module", "map", "out"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    staged, report = stage(args.parent.read_bytes(), args.module.read_bytes(), args.map.read_bytes())
    args.out.mkdir()
    (args.out / "staged.a9s").write_bytes(staged)
    (args.out / "stage-manifest.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
