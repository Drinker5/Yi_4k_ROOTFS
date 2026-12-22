"""Stage the pinned 2752r tick module into a copy of the exact 2751r RTOS."""
import argparse
import hashlib
import json
from pathlib import Path

BASE = 0xA0100000
START, END = 0x54E4F8, 0x54E700
SOURCE_SHA = "dc612a31cc4bd4fd51e729ec9d48534189907ac52414a3e442726dc344a5ac6f"
MODULE_SHA = "dd84d6e6a535e4704e781ac6f9d4efc97226840127f79d804def37723ca95678"
HOOKS = {
    "0xa021d6cc": "89c310ea", "0xa04703b4": "557807ea",
    "0xa046d660": "af8307ea", "0xa0232fe4": "546d10ea",
    "0xa02330e8": "196d10ea", "0xa0233134": "0b6d10ea",
    "0xa029dd38": "0fc20eea",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("source", "module", "map", "out-dir"):
        p.add_argument("--" + arg, type=Path, required=True)
    a = p.parse_args()
    source, module = a.source.read_bytes(), a.module.read_bytes()
    mapping = json.loads(a.map.read_text(encoding="utf-8"))
    require(len(source) == 7491432 and digest(source) == SOURCE_SHA, "wrong source")
    require(len(module) == 506 and digest(module) == MODULE_SHA, "wrong module")
    require(mapping["in_place_hook_words"] == HOOKS, "map hook whitelist mismatch")
    require(mapping["linked_bytes"] == 506 and mapping["reservation_bytes"] == 520
            and mapping["symbols"]["end"] == "0xa064e6f2"
            and mapping["short_variant"]["path"] == "c:\\U"
            and mapping["short_variant"]["command"] == "u", "wrong map")
    for va, word in HOOKS.items():
        pos = int(va, 16) - BASE
        require(source[pos:pos + 4] == bytes.fromhex(word), "wrong hook " + va)
    require(source[0x441ADC:0x441AE2] == b"2751r\0", "wrong Build")
    staged = bytearray(source)
    staged[START:END] = module + bytes(END - START - len(module))
    staged[0x441ADF] = ord("2")
    require(staged[0x441ADC:0x441AE2] == b"2752r\0", "wrong staged Build")
    require(staged[0x441AE0:0x441AE2] == b"r\0", "shared read mode changed")
    require(staged[0x54E48C:START] == source[0x54E48C:START], "busy region changed")
    changed = [i for i, (x, y) in enumerate(zip(source, staged)) if x != y]
    require(len(staged) == len(source) and all(START <= i < END or i == 0x441ADF
                                                for i in changed), "unexpected diff")
    require(0x441ADF in changed and any(START <= i < END for i in changed), "empty diff")
    out = a.out_dir.resolve()
    require(not out.exists(), "output already exists")
    require(all(out not in x.resolve().parents for x in (a.source, a.module, a.map)),
            "output contains input")
    out.mkdir()
    (out / "staged.a9s").write_bytes(staged)
    report = {
        "status": "OFFLINE_NOT_ADMITTED",
        "source": str(a.source.resolve()), "source_sha256": SOURCE_SHA,
        "module": str(a.module.resolve()), "module_sha256": MODULE_SHA,
        "map": str(a.map.resolve()), "map_sha256": digest(a.map.read_bytes()),
        "staged_sha256": digest(staged), "size": len(staged),
        "mapping": "runtime VA = 0xa0100000 + file offset",
        "reserve": [hex(START), hex(END)], "padding_bytes": 14,
        "build": "2752r", "hooks": HOOKS,
        "changed_byte_count": len(changed),
        "changed_offsets_hex": [hex(i) for i in changed],
        "argv": __import__("sys").argv,
    }
    (out / "stage-manifest.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "changed_offsets_hex"}, indent=2))


if __name__ == "__main__":
    main()
