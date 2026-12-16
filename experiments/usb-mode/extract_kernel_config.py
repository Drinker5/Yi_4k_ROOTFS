"""Extract and pin embedded configuration of the exact offline Linux image."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path

SHA = 'd2a56ebe33f42866466b37b4a8ac29cf79a5c60c035ea776c431567ddeec1f7f'


def extract(raw):
    if hashlib.sha256(raw).hexdigest() != SHA:
        raise ValueError('unexpected Linux image')
    start = raw.index(b'IKCFG_ST')+8
    end = raw.index(b'IKCFG_ED', start)
    config = gzip.decompress(raw[start:end])
    required = ('CONFIG_PAGE_OFFSET=0x40000000', '# CONFIG_THUMB2_KERNEL is not set',
                '# CONFIG_ARM_LPAE is not set', 'CONFIG_PLAT_AMBARELLA_BOSS=y')
    lines = config.decode('ascii').splitlines()
    if not all(line in lines for line in required):
        raise ValueError('kernel architecture configuration drift')
    return config, dict(kernel_sha256=SHA, gzip_start=hex(start), gzip_end=hex(end),
                        config_sha256=hashlib.sha256(config).hexdigest(),
                        required=list(required),
                        relevant=[line for line in lines if any(name in line for name in
                                  ('AMBALINK', 'BOSS', 'THUMB2_KERNEL', 'ARM_LPAE', 'PAGE_OFFSET',
                                   'PHYS_OFFSET', 'HIGHMEM', 'CPU_V7', 'SUSPEND', 'HIBERNATION', 'PM_SLEEP'))])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kernel', type=Path)
    parser.add_argument('--config', type=Path, help='create a new extracted configuration file')
    args = parser.parse_args()
    config, metadata = extract(args.kernel.read_bytes())
    if args.config:
        with args.config.open('xb') as file:
            file.write(config)
    print(json.dumps(metadata, indent=2))
