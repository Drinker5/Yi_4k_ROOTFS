"""Read only REC-05 snapshot files. Run without arguments for offline tests."""
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

FIELDS = {
    'manager': (0xA13A211C, 8),
    'object': (0xA13A215C, 8),
    'inner': (0xA19C9EDC, 8),
    'count': (0xA19C6F50, 8),
    'owner': (0xA19C6F54, 8),
    'handle': (0xA13C8224, 8),
    'key': (0xA13C82D8, 8),
    'state': (0xA19C9EC9, 2),
    'flags': (0xA069B3C8, 8),
    'worker': (0xA19C9DD8, 8),
    'depth': (0xA19C9E90, 8),
}
SLOT = 0xA19C9EC0


def read_field(root, name, index):
    addr, width = FIELDS[name]
    path = root / f'{name}{index}.log'
    if not path.is_file():
        return 'missing'
    with path.open('rb') as stream:
        raw = stream.read(129)
    if not raw.strip():
        return 'empty'
    match = re.fullmatch(rb'\s*0x([0-9a-f]{8}):\s+0x([0-9a-f]+)\s*', raw, re.I)
    if len(raw) > 128 or not match or len(match[2]) != width or int(match[1], 16) != addr:
        return 'invalid'
    return int(match[2], 16)


def snapshot(root, index):
    values = {k: read_field(root,k,index) for k in FIELDS}
    if values['key'] != SLOT:
        values['state'] = 'unverified slot'
    return ' '.join(f'{k}={hex(v) if isinstance(v,int) else v}' for k,v in values.items())


if __name__ == '__main__':
    if len(sys.argv) == 2:
        for index, label in enumerate(('before','early','late')):
            print(label, snapshot(Path(sys.argv[1]),index))
    else:
        with TemporaryDirectory() as temp:
            root = Path(temp)
            for k,(addr,width) in FIELDS.items():
                p = root / f'{k}0.log'
                assert read_field(root,k,0)=='missing'
                p.write_bytes(b'')
                assert read_field(root,k,0)=='empty'
                p.write_text(f'0x00000000: 0x{1:0{width}x}')
                assert read_field(root,k,0)=='invalid'
                p.write_text(f'0x{addr:08x}: 0x{1:0{width}x}')
                assert read_field(root,k,0)==1
            assert 'unverified slot' in snapshot(root,0)
            (root/'key0.log').write_text('0xa13c82d8: 0xa19c9ec0')
            assert 'state=0x1' in snapshot(root,0)
            print('PASS')
