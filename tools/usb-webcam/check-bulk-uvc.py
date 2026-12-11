"""Verify the synthetic USB transfer stream independently of the C code."""

import argparse
import struct
from pathlib import Path

def verify_descriptors(blob, packet_size):
    descriptors = []
    offset = 0
    while offset < len(blob):
        length = blob[offset]
        assert length >= 2 and offset + length <= len(blob)
        descriptors.append(blob[offset:offset + length])
        offset += length

    iad, vc, vc_head, camera, terminal, vs, vs_head, fmt, frame, color, ep = descriptors
    assert iad == bytes.fromhex("08 0b 03 02 0e 03 00 00")
    assert vc == bytes.fromhex("09 04 03 00 00 0e 01 00 00")
    assert vc_head[:3] == b"\x0d\x24\x01"
    assert struct.unpack_from("<HHIBB", vc_head, 3) == (0x100, 40, 48000000, 1, 4)
    assert sum(map(len, (vc_head, camera, terminal))) == 40
    assert camera == bytes.fromhex("12 24 02 01 01 02 00 00 00 00 00 00 00 00 03 00 00 00")
    assert terminal == bytes.fromhex("09 24 03 02 01 01 00 01 00")
    assert vs == bytes.fromhex("09 04 04 00 01 0e 02 00 00")
    assert vs_head == bytes.fromhex("0e 24 01 01 4d 00 85 00 02 00 00 00 01 00")
    assert sum(map(len, (vs_head, fmt, frame, color))) == 77
    assert fmt[:5] == b"\x1b\x24\x04\x01\x01"
    assert fmt[5:21] == bytes.fromhex("59 55 59 32 00 00 10 00 80 00 00 aa 00 38 9b 71")
    assert fmt[21:] == b"\x10\x01\x00\x00\x00\x00"
    assert frame[:5] == b"\x1e\x24\x05\x01\x00"
    assert struct.unpack_from("<HHIIIIBI", frame, 5) == (
        160, 120, 1536000, 1536000, 38400, 2000000, 1, 2000000
    )
    assert color == b"\x06\x24\x0d\x01\x01\x04"
    assert ep == struct.pack("<BBBBHB", 7, 5, 0x85, 2, packet_size, 0)


def verify_payloads(stream, expected):
    for number in range(3):
        frame = bytearray()
        for index in range(76):
            length, = struct.unpack("<H", stream.read(2))
            payload = stream.read(length)
            final = index == 75
            assert length == (152 if final else 512)
            assert len(payload) == length
            assert payload[0] == 2
            assert payload[1] == 0x80 | (number & 1) | (2 if final else 0)
            frame.extend(payload[2:])
        assert len(frame) == 38400
        assert frame == expected.read(38400)
    assert stream.read(1) == b""
    assert expected.read(1) == b""


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run this checker without Python -O")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("raw_frames", type=Path)
    args = parser.parse_args()
    with args.capture.open("rb") as stream, args.raw_frames.open("rb") as expected:
        verify_descriptors(stream.read(150), 64)
        verify_descriptors(stream.read(150), 512)
        ctrl = struct.unpack("<HBBIHHHHHII", stream.read(26))
        assert ctrl == (1, 1, 1, 2000000, 0, 0, 0, 0, 0, 38400, 512)
        verify_payloads(stream, expected)
    print("OK: FS/HS descriptors, Probe reply and three reconstructed bulk frames")
