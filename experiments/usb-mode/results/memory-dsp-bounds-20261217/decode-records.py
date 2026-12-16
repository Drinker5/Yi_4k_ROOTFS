import json
import struct
from pathlib import Path

HERE = Path(__file__).resolve().parent

def decode(filename, base, offsets):
    blob = bytes.fromhex(json.loads((HERE / filename).read_text())['structuredContent']['hex'])
    records = []
    for off in offsets:
        word = lambda field: struct.unpack_from('<I', blob, off + field)[0]
        records.append({
            'address': f'0x{base + off:08X}',
            'stride_byte_49': blob[off + 0x49],
            'count_byte_4a': blob[off + 0x4A],
            **{f'word_{field:02x}': f'0x{word(field):08X}' for field in (0x34, 0x38, 0x3C, 0x50, 0x54)},
        })
    return records

print(json.dumps({
    'table': decode('read-551a40.json', 0xA0651A40, [0, 0x58]),
    'explicit': decode('read-5504a0.json', 0xA06504A0, [0]),
}, indent=2))
