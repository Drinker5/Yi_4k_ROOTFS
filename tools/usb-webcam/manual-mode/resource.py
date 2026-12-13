"""Standalone index test only: no claim about stock palette or transparency."""
from hashlib import sha256
from pathlib import Path
import argparse

W, H = 520, 120
HEADER = bytes.fromhex("81 08 08 02 78 00")
# Original hand-drawn 5x7 test masks, not a font or camera asset.
GLYPHS = {
    'В': ("11110","10001","10001","11110","10001","10001","11110"),
    'е': ("00000","00000","01110","10001","11111","10000","01111"),
    'б': ("00111","01000","10000","11110","10001","10001","01110"),
    '-': ("00000","00000","00000","11111","00000","00000","00000"),
    'к': ("00000","00000","10010","10100","11000","10100","10010"),
    'а': ("00000","00000","01110","00001","01111","10001","01111"),
    'м': ("00000","00000","10001","11011","10101","10001","10001"),
    'р': ("00000","00000","11110","10001","11110","10000","10000"),
}

def encode(pixels):
    if len(pixels) != W * H:
        raise ValueError("wrong image size")
    out = bytearray()
    for y in range(H):
        row = pixels[y*W:(y+1)*W]
        x = 0
        while x < W:
            end = x + 1
            while end < W and end - x < 128 and row[end] == row[x]:
                end += 1
            out.extend((end - x - 1, row[x]))
            x = end
    return bytes(out)

def decode(encoded):
    # Independent decoder: consume pairs while tracking each row boundary.
    result = bytearray()
    pos = 0
    for _ in range(H):
        remaining = W
        while remaining:
            if pos + 2 > len(encoded):
                raise ValueError("partial row or pair")
            n, value = (encoded[pos] & 0x7f) + 1, encoded[pos + 1]
            pos += 2
            if n > remaining:
                raise ValueError("run crosses row")
            result.extend(bytes([value]) * n)
            remaining -= n
    if pos != len(encoded):
        raise ValueError("trailing bytes")
    return bytes(result)

def make_mask():
    pixels = bytearray(W * H)
    text = "Веб-камера"
    scale = 8
    x0 = (W - len(text) * 6 * scale) // 2
    y0 = (H - 7 * scale) // 2
    for i, char in enumerate(text):
        for y, row in enumerate(GLYPHS[char]):
            for x, bit in enumerate(row):
                if bit == '1':
                    for dy in range(scale):
                        for dx in range(scale):
                            pixels[(y0+y*scale+dy)*W+x0+i*6*scale+x*scale+dx] = 1
    return bytes(pixels)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path, help="existing output directory, outside the source tree")
    args = parser.parse_args()
    if not args.output.is_dir():
        parser.error("output must be an existing directory")
    pixels = make_mask()
    encoded = encode(pixels)
    assert decode(encoded) == pixels
    assert not any(b & 0x80 for b in encoded[::2])
    # Explicitly exercise the subset extremes and split at row boundaries.
    for img in (bytes(W*H), bytes((x % 2 for x in range(W*H)))):
        assert decode(encode(img)) == img
    assert encode(bytes(W*H))[:10] == bytes([127,0,127,0,127,0,127,0,7,0])
    for bad in (bytes([127,0,127,0,127,0,127,0,8,0]), encoded[:-1], encoded + b'\0\0'):
        try:
            decode(bad)
        except ValueError:
            pass
        else:
            raise AssertionError("malformed stream accepted")
    path = args.output
    (path / "test-indices.rle").write_bytes(encoded)
    (path / "test-indices.raw").write_bytes(pixels)
    print("header reference only:", HEADER.hex(" "))
    print("raw", len(pixels), sha256(pixels).hexdigest())
    print("rle", len(encoded), sha256(encoded).hexdigest())
    print("roundtrip 62400, MSB clear, run 1/128, split, overrun, partial and trailing: PASS")
    print("Synthetic indices 0/1 only; stock palette and transparency unproven.")
    print("Stock control unavailable: no bitmaps_us.bin located.")

if __name__ == "__main__":
    main()
