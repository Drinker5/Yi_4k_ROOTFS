"""Read DTB nodes independently of firmware libfdt; no device access."""
import argparse
import hashlib
import json
from pathlib import Path
import struct


def nodes(raw):
    magic, total, tree, strings, reserve, version, compatible, cpu, nstrings, ntree = struct.unpack_from('>10I', raw)
    if magic != 0xD00DFEED or total > len(raw) or tree+ntree > total or strings+nstrings > total:
        raise ValueError('invalid FDT bounds')
    result = {}
    stack = []
    at = tree
    while at < tree+ntree:
        token = struct.unpack_from('>I', raw, at)[0]
        at += 4
        if token == 1:
            end = raw.index(0, at, tree+ntree)
            stack.append(raw[at:end].decode('ascii'))
            at = (end+4) & ~3
            result['/'+'/'.join(stack[1:])] = {}
        elif token == 2:
            stack.pop()
        elif token == 3:
            size, name = struct.unpack_from('>2I', raw, at)
            at += 8
            if name >= nstrings or at+size > tree+ntree:
                raise ValueError('invalid FDT property bounds')
            end = raw.index(0, strings+name, strings+nstrings)
            key = raw[strings+name:end].decode('ascii')
            result['/'+'/'.join(stack[1:])][key] = raw[at:at+size]
            at = (at+size+3) & ~3
        elif token == 4:
            continue
        elif token == 9:
            if stack:
                raise ValueError('unterminated FDT nodes')
            return result
        else:
            raise ValueError(('unknown FDT token', token))
    raise ValueError('missing FDT end')


def memory_summary(raw):
    result = {}
    for path, props in nodes(raw).items():
        kind = props.get('device_type', b'').rstrip(b'\0').decode('ascii')
        if kind in ('memory', 'ppm2'):
            reg = props.get('reg', b'')
            if len(reg) != 8:
                raise ValueError('expected one 32-bit memory range')
            start, size = struct.unpack('>2I', reg)
            result[path] = dict(device_type=kind, start=hex(start), size=hex(size), end=hex(start+size))
    result['chosen_bootargs'] = nodes(raw).get('/chosen', {}).get('bootargs', b'').rstrip(b'\0').decode('ascii')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dtb', type=Path)
    args = parser.parse_args()
    raw = args.dtb.read_bytes()
    print(json.dumps(dict(sha256=hashlib.sha256(raw).hexdigest(), memory=memory_summary(raw)), indent=2))
