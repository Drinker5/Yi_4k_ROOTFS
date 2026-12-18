"""Offline: parse the exact image's embedded VS descriptor table, not a live USB capture."""
import hashlib
import json
import struct
from pathlib import Path

root = Path(__file__).resolve().parents[3]
raw = Path("F:/TEMP/opencode/yi-rtos-523634af.experimental.a9s").read_bytes()
assert hashlib.sha256(raw).hexdigest() == "523634af1198d5929cd7e5542fde6e5e95c16016d26789c72fd21ff56acae4c7"
start = raw.index(bytes.fromhex("0b24060103000100000000"))
end = start + 11 + 3 * 50 + 28 + 3 * 50
data = raw[start:end]
offset = 0
current = None
frames = {}
while offset < len(data):
    length, typ, subtype = data[offset:offset+3]
    assert typ == 0x24 and length >= 3 and offset + length <= len(data)
    d = data[offset:offset+length]
    if subtype in (6, 16):
        current = "mjpeg" if subtype == 6 else "h264"
        frames[current] = []
        print(f"format={current} index={d[3]} frames={d[4]} offset=0x{start+offset:x}")
    elif subtype in (7, 17):
        width, height = struct.unpack_from("<HH", d, 5)
        default = struct.unpack_from("<I", d, 21 if subtype == 7 else 17)[0]
        count = d[25 if subtype == 7 else 21]
        intervals = list(struct.unpack_from("<" + "I"*count, d, 26 if subtype == 7 else 26))
        frames[current].append((width, height, intervals))
        print(f"frame={d[3]} {width}x{height} default={default} intervals={intervals}")
    else:
        raise AssertionError(subtype)
    offset += length
assert offset == len(data)
for codec, size in (("mjpeg", (848, 480)), ("h264", (1280, 720))):
    match = [f for f in frames[codec] if f[:2] == size]
    assert len(match) == 1 and 333333 in match[0][2]
    print(f"PASS embedded {codec} {size[0]}x{size[1]} interval=333333 (nominal 30fps)")
for name in ("live-mjpeg-manifest.json", "h264-attempt.json"):
    path = root / "experiments/usb-mode/results/install-429728b6-20261217" / name
    j = json.loads(path.read_text(encoding="utf-8"))
    print(f"{name} command={j['command']}")
    assert "--live" in j["command"]
print("LIMIT: image table is not a captured descriptor or negotiated PROBE/COMMIT.")
