"""Build a guarded 2753r RTOS from exact 2752r; no container packaging."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

BASE = 0xA0100000
START, END = 0x54E4F8, 0x54E700
PARENT_SHA = "a7ec70465eb4931c6bfbd873f27d19f6944c3b3f90def786088cc54763c0b395"
RAW_SHA = "0cdbb98e82b49f78c89be84332e9e56df4a20813de75abe23dce17963c549f60"
MODULE_SHA = "02509e5979680337cef81b98e0ff77e0d60789f4258d0a716e0a3336fd16c1a2"
MARKED_SHA = "38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9"
LEGACY = {
    0xA021D6CC: "89c310ea", 0xA04703B4: "557807ea",
    0xA046D660: "af8307ea", 0xA0232FE4: "546d10ea",
    0xA02330E8: "196d10ea", 0xA0233134: "0b6d10ea",
    0xA029DD38: "0fc20eea",
}
RESTORE = {0xA0232FE4: "603b0fe3", 0xA02330E8: "73ffffea",
           0xA0233134: "60ffffea"}
NEW = {0xA02333B0: ("0000a0e3", "616c10ea", 0xA064E53C),
       0xA0115D84: ("4c3303e3", "f2e114ea", 0xA064E554),
       0xA01290A8: ("45af0aea", "2e9514ea", 0xA064E568)}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load(path, expected, size=None):
    data = path.read_bytes()
    require(sha(data) == expected, f"SHA-256 mismatch: {path}")
    require(size is None or len(data) == size, f"size mismatch: {path}")
    return data


def offset(va):
    return va - BASE


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("parent", "raw", "marked", "module", "map", "out-dir"):
        parser.add_argument("--" + arg, required=True, type=Path)
    a = parser.parse_args()
    parent = load(a.parent, PARENT_SHA, 59188220)
    raw = load(a.raw, RAW_SHA, 7491432)
    marked = load(a.marked, MARKED_SHA, 7491432)
    module = load(a.module, MODULE_SHA, 516)
    mapping = json.loads(a.map.read_text(encoding="utf-8"))
    require(parent[423424:423424 + len(raw)] == raw, "parent payload mismatch")
    require(mapping["origin"] == hex(BASE + START) and mapping["size"] == 516
            and mapping["reservation"] == 520 and mapping["remaining"] == 4,
            "module layout map mismatch")
    for va, word in LEGACY.items():
        require(raw[offset(va):offset(va)+4] == bytes.fromhex(word),
                f"legacy hook mismatch: {va:#x}")
    for va, word in RESTORE.items():
        require(marked[offset(va):offset(va)+4] == bytes.fromhex(word),
                f"marked original mismatch: {va:#x}")
    for va, (old, branch, target) in NEW.items():
        require(raw[offset(va):offset(va)+4] == bytes.fromhex(old),
                f"new hook original mismatch: {va:#x}")
        entry = mapping["hooks"][hex(va)]
        require(entry == {"offset": hex(offset(va)), "original": old,
                          "branch": branch, "target": hex(target)},
                f"map mismatch: {va:#x}")
    require(raw[0x441ADC:0x441AE2] == b"2752r\0", "incorrect parent build")
    staged = bytearray(raw)
    staged[START:END] = module + bytes(END-START-len(module))
    for va, word in RESTORE.items():
        staged[offset(va):offset(va)+4] = bytes.fromhex(word)
    for va, (_, word, _) in NEW.items():
        staged[offset(va):offset(va)+4] = bytes.fromhex(word)
    staged[0x441ADF] = ord("3")
    require(staged[0x441ADC:0x441AE2] == b"2753r\0", "incorrect build")
    require(staged[0x441AE0:0x441AE2] == b"r\0", "read mode changed")
    require(staged[0x54E48C:START] == raw[0x54E48C:START], "busy region changed")
    for va, word in LEGACY.items():
        expected = RESTORE.get(va, word)
        require(staged[offset(va):offset(va)+4] == bytes.fromhex(expected),
                f"final legacy word mismatch: {va:#x}")
    allowed = [(START, END), (0x441ADF, 0x441AE0)]
    allowed += [(offset(v), offset(v)+4) for v in (*RESTORE, *NEW)]
    changes = [i for i, (x, y) in enumerate(zip(raw, staged)) if x != y]
    require(len(raw) == len(staged) and changes and
            all(any(lo <= i < hi for lo, hi in allowed) for i in changes),
            "diff outside whitelist")
    require(all(any(lo <= i < hi for i in changes) for lo, hi in allowed),
            "required diff range unchanged")
    out = a.out_dir.resolve()
    require(not out.exists(), "output exists")
    require(all(out != p.resolve() and out not in p.resolve().parents
                for p in (a.parent, a.raw, a.marked, a.module, a.map)),
            "output contains input")
    out.mkdir()
    (out/"staged.a9s").write_bytes(staged)
    report = {"status": "STAGED_ONLY_NOT_PACKAGED_NOT_ADMITTED",
              "parent_sha256": PARENT_SHA, "raw_sha256": RAW_SHA,
              "marked_sha256": MARKED_SHA, "module_sha256": MODULE_SHA,
              "map_sha256": sha(a.map.read_bytes()), "staged_sha256": sha(staged),
              "size": len(staged), "parent_payload_offset": 423424,
              "mapping": "VA=0xa0100000+offset", "build": "2753r",
              "padding": 4, "changed_count": len(changes),
              "allowed_ranges_half_open": [[hex(lo), hex(hi)] for lo, hi in allowed],
              "changed_offsets": [hex(i) for i in changes], "argv": sys.argv}
    (out/"stage-manifest.json").write_text(json.dumps(report, indent=2)+"\n", encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k != "changed_offsets"}, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError) as error:
        print(f"ERROR: {type(error).__name__}: {error}", file=sys.stderr)
        raise SystemExit(1)
