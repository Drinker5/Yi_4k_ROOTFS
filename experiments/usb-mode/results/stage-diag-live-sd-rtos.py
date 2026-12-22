"""Stage allowlisted 2749r live-SD modules in new offline RTOS copies."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct

BASE = 0xA0100000
BUSY, CODE, END = 0xA064E48C, 0xA064E4F8, 0xA064E700
SOURCE_SHA = "38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9"
MODULE_SHA = "689f1ef51541b00a79361029a1682b89deb6b93e93621789073f1e6935c75840"
PROFILES = {
    "full_live_sd_on": (476, MODULE_SHA),
    "full_live_sd_one_shot": (
        488, "df4be6ca4f7b07a4554b4be21f1fd254ae322dc5264957afa51ea510b0bdc0fd"
    ),
    "full_live_sd_one_shot_window": (
        520, "07b7dc340167a29b4e51ca0b442297fabdfb9e6c98d417d4967da6dc1d901338"
    ),
    "full_live_sd_one_shot_remove": (
        520, "d29149641447152a54c1fd84602f51a9017752e15bc9520eef8235b3d5d1dbe9"
    ),
    "full_live_sd_text_append": (
        492, "4f3798765f6cb80b783630334d8adae70fd38f8721325fbd037bda774108b643"
    ),
    "full_live_sd_text_append_build_status": (
        520, "3f8fbda739916b4151870044b2330fcd100c14d36a8de845b7e80320284d8ab6"
    ),
    "full_live_sd_text_append_shell": (
        512, "223fed086057f6b2eeb447452891332c72d9c03c132adb8ac3c40bf588108e66"
    ),
}
HOOKS = {
    0xA021D6CC: (0xE250B000, "89c310ea"),
    0xA04703B4: (0xEAFFFF73, "557807ea"),
    0xA046D660: (0xE3A00000, "af8307ea"),
    0xA0232FE4: (0xE30F3B60, "546d10ea"),
    0xA02330E8: (0xEAFFFF73, "196d10ea"),
    0xA0233134: (0xEAFFFF60, "0b6d10ea"),
    0xA02A66F4: (0xEB0005F5, "b39f0efa"),
}
UNCHANGED = {0xA01059DC: 0xEB068480, 0xA029D570: 0xEBFFFF8F, 0xA0105964: 0xE583C014}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def checked_patch(source, module, mapping):
    require(len(source) == 7491432 and sha256(source).hexdigest() == SOURCE_SHA, "wrong 2749r")
    profile = mapping["layout"]
    require(profile in PROFILES and mapping["observed_sites"] == list(range(1, 7)),
            "incorrect linked map profile")
    if profile == "full_live_sd_one_shot_window":
        require(mapping.get("window_raw_ticks") == 4096, "wrong pinned raw-tick window")
    module_size, module_sha = PROFILES[profile]
    require(len(module) == module_size and sha256(module).hexdigest() == module_sha,
            "wrong pinned full live-SD module")
    hooks = HOOKS | {
        0xA022EFE8: (0xEAFEDD6B, "637d10ea"),
        0xA02A66F4: (0xEB0005F5, "b79f0efa"),
    } if profile == "full_live_sd_one_shot_remove" else HOOKS
    if profile == "full_live_sd_text_append_build_status":
        hooks = hooks | {
            0xA012D47C: (0xE3012ADC, "f8260ee3"),
            0xA012D480: (0xE34A2054, "64204ae3"),
        }
    if profile == "full_live_sd_text_append_shell":
        hooks = {a: pair for a, pair in hooks.items() if a != 0xA02A66F4}
        hooks[0xA029DD38] = (0xE5804008, "0fc20eea")
        require(struct.unpack_from("<I", source, 0xA02A66F4 - BASE)[0] == 0xEB0005F5,
                "wrong preserved logger hook")
    require(mapping["in_place_hook_words"] == {hex(a): replacement for a, (_, replacement) in hooks.items()},
            "incorrect linked hook words")
    require(source[CODE - BASE:END - BASE] == bytes(END - CODE), "dirty reservation")
    require(CODE + len(module) <= END, "module outside reserve")
    expected_words = {a: before for a, (before, _) in hooks.items()} | UNCHANGED
    for va, expected in expected_words.items():
        require(struct.unpack_from("<I", source, va - BASE)[0] == expected, f"wrong word {va:08x}")
    changes = {va - BASE: bytes.fromhex(replacement) for va, (_, replacement) in hooks.items()}
    changes[CODE - BASE] = module
    if profile in ("full_live_sd_text_append", "full_live_sd_text_append_shell"):
        require(source[0x441ACC:0x441ADC] == b"   Build  %s\0\0\0\0"
                and source[0x441ADC:0x441AE2] == b"2749r\0", "wrong Build anchor")
        if profile == "full_live_sd_text_append_shell":
            changes[0x441ADE] = b"51"  # Preserve the shared autoexec open mode r\0.
        else:
            changes[0x441AE0] = b"a"  # Historical reproduction only; see report.
    result = bytearray(source)
    last_end = 0
    for offset, payload in sorted(changes.items()):
        end = offset + len(payload)
        require(last_end <= offset < end <= len(source), "overlap/out-of-bounds")
        require(result[last_end:offset] == source[last_end:offset], "unexpected diff")
        result[offset:end] = payload
        last_end = end
    require(len(result) == len(source) and result[last_end:] == source[last_end:],
            "RTOS changed outside selected ranges")
    require(result[BUSY - BASE:CODE - BASE] == source[BUSY - BASE:CODE - BASE], "busy altered")
    return bytes(result), {
        "status": "OFFLINE_DERIVATIVE_NOT_FOR_INSTALL",
        "layout": profile, "source_sha256": SOURCE_SHA, "module_sha256": module_sha,
        "visible_build": {"full_live_sd_text_append": "2749a",
                          "full_live_sd_text_append_build_status": "D000a (initial)",
                          "full_live_sd_text_append_shell": "2751r",
                          }.get(profile, "2749r"),
        "rtos_sha256": sha256(result).hexdigest(), "rtos_size": len(result),
        "edited_ranges": [[hex(BASE + a), len(b)] for a, b in sorted(changes.items())],
        "unchanged_poweroff_and_autoexec": True, "busy_untouched": True,
        "physical_sd_delivery_and_session": "NOT_TESTED",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "module_dir", "out_dir"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    source = args.source.read_bytes()
    module = bytes.fromhex((args.module_dir / "linked-module.hex").read_text())
    mapping = json.loads((args.module_dir / "map.json").read_text())
    result, report = checked_patch(source, module, mapping)
    args.out_dir.mkdir()
    with (args.out_dir / "offline-full-live-sd.a9s").open("xb") as file:
        file.write(result)
    text = json.dumps(report, indent=2) + "\n"
    (args.out_dir / "stage-manifest.json").write_text(text, encoding="utf-8")
    print(text, end="")


if __name__ == "__main__":
    main()
