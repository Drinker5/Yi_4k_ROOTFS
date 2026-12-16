"""Read only REC-03 snapshot files. Run without arguments for offline tests."""
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

FIELDS = {'key': (0xA13C82D8, 8), 'state': (0xA19C9EC9, 2), 'rec': (0xA069B3C8, 8)}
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
    key, state, rec = (read_field(root, name, index) for name in FIELDS)
    flag = int(bool(rec & 0x100000)) if isinstance(rec, int) else rec
    return key, state if key == SLOT else 'unverified slot', flag


def check():
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        assert snapshot(root, 0) == ('missing', 'unverified slot', 'missing')
        for name, value in zip(FIELDS, (SLOT, 0, 0x100004)):
            addr, width = FIELDS[name]
            (root / f'{name}0.log').write_bytes(f'0x{addr:08x}: 0x{value:0{width}x} \r\n'.encode())
        assert snapshot(root, 0) == (SLOT, 0, 1)
        for raw, expected in [(b'', 'empty'), (b'0xA19C9EC9: 0x03', 3),
                              (b'0xA19C9EC9: 0x0', 'invalid'),
                              (b'0xA19C9EC8: 0x02', 'invalid')]:
            (root / 'state0.log').write_bytes(raw)
            assert snapshot(root, 0)[1] == expected
        (root / 'state0.log').write_bytes(b'0xA19C9EC9: 0x02')
        for key in (0, SLOT+0x150):
            (root / 'key0.log').write_bytes(f'0xA13C82D8: 0x{key:08X}'.encode())
            assert snapshot(root, 0)[1] == 'unverified slot'
    print('PASS valid zero, missing, empty, changed slot, wrong address and truncated value')


if __name__ == '__main__':
    if len(sys.argv) == 1:
        check()
    else:
        directory = Path(sys.argv[1])
        if not directory.is_dir():
            raise SystemExit('Missing snapshot directory')
        for i, label in enumerate(('before', 'early', 'late')):
            key, state, flag = snapshot(directory, i)
            key = hex(key) if isinstance(key, int) else key
            print(f'{label} key={key} state={state} REC_flag={flag}')
