"""Independent container CRC and byte-difference audit for an RTOS-only build."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import zlib


def sha(data):
    return hashlib.sha256(data).hexdigest()


def inspect(data):
    assert len(data) == 59188220
    assert data[:32].rstrip(b'\0') == b'YDXJ_Z16'
    assert data[-20:-4] == b'XiaoYi_zh-cn\0\0\0\0'
    assert zlib.crc32(data[:-20]) == struct.unpack_from('<I', data, len(data)-4)[0]
    position, cumulative = 356, 0xffffffff
    parts = []
    for index in range(16):
        length, expected = struct.unpack_from('<II', data, 36+8*index)
        if not length:
            assert expected == 0
            continue
        header = data[position:position+256]
        crc, version, date, size, address, flags, magic, flags2 = struct.unpack_from('<8I', header)
        assert magic == 0xa324eb90 and 256+size <= length
        payload = data[position+256:position+256+size]
        assert len(payload) == size and zlib.crc32(payload) == crc
        # Equivalent to the packer's raw (uncomplemented) reflected CRC,
        # implemented independently using zlib rather than its lookup tables.
        cumulative = zlib.crc32(header+payload, cumulative ^ 0xffffffff) ^ 0xffffffff
        assert cumulative == expected, index
        parts.append(dict(index=index, header_offset=position,
                          payload_offset=position+256, payload_size=size,
                          entry_size=length, sha256=sha(data[position:position+length])))
        position += length
    assert position == len(data)-20
    assert cumulative ^ 0xffffffff == struct.unpack_from('<I', data, 32)[0]
    assert [p['index'] for p in parts] == [0, 1, 2, 4, 5, 6, 7, 8]
    return parts


def check(base, candidate, section):
    assert sha(base) == 'd24ce6c53fa2811fe42a11290c23cffbf8f3a1e9b66789a3a04d30db19549c5b'
    old, new = inspect(base), inspect(candidate)
    rtos = next(p for p in old if p['index'] == 4)
    start, size = rtos['payload_offset'], rtos['payload_size']
    assert start == 423424 and size == len(section) == 7491432
    assert candidate[start:start+size] == section
    # Only CRC fields may change outside the RTOS payload. Include cumulative
    # checksums from entry 4 onward, the main checksum and the final CRC32.
    checksum_ranges = [(32, 4), (rtos['header_offset'], 4), (len(base)-4, 4)]
    checksum_ranges += [(40+8*i, 4) for i in (4, 5, 6, 7, 8)]
    normalized = bytearray(candidate)
    checksum_bytes_changed = 0
    for at, count in checksum_ranges:
        checksum_bytes_changed += sum(x != y for x, y in zip(base[at:at+count], candidate[at:at+count]))
        normalized[at:at+count] = base[at:at+count]
    normalized[start:start+size] = base[start:start+size]
    assert normalized == base, 'unexpected changes outside RTOS and checksum fields'
    for before, after in zip(old, new):
        assert {k:v for k,v in before.items() if k != 'sha256'} == {k:v for k,v in after.items() if k != 'sha256'}
        if before['index'] != 4:
            assert before['sha256'] == after['sha256']
    return dict(base_sha256=sha(base), image_sha256=sha(candidate), image_size=len(candidate),
                rtos_sha256=sha(section), rtos_size=size, partitions=new,
                checksum_bytes_changed=checksum_bytes_changed,
                allowed_checksum_ranges=checksum_ranges,
                result='PASS: all partition/cumulative/final CRCs; only RTOS and CRC fields differ')


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('assertions required')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('base', type=Path)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('section', type=Path)
    args = parser.parse_args()
    print(json.dumps(check(args.base.read_bytes(), args.candidate.read_bytes(),
                           args.section.read_bytes()), indent=2))
