# Offline ARM relocatable object build

Builds only a test object from the four adjacent `manual-mode` / `usb-choice`
sources. It does not link an executable, use firmware packers, inject binary
data, or access a camera or card.

## Run (Windows PowerShell)

From the repository root:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File `
  tools/usb-webcam/manual-mode/arm-build/build.ps1
```

The launcher snapshots the four source files into a unique directory under
`F:\TEMP\opencode` (override with `-TempRoot`), mounts that snapshot read-only,
and writes the object only into its isolated `out` directory. Docker runs the
compiler container with `--network none`, `--read-only`, and `--rm`.

The first run builds a reusable local toolchain image. Only that image-build
step uses Docker's default network to fetch Debian packages; subsequent builds
reuse the labeled image and compile offline. The base is Debian 12 amd64
manifest `debian@sha256:e67eeead736ff7bbe258ef088bff683635c561b1fcfefad0806c1df4ab49ce0e`.
The observed base image ID was
`sha256:b1cc73e64d14d8ef890b767427fe0cc67eb4b78ee513cc7166e739f25e2de095`;
both identifiers are recorded as labels in the toolchain image.
The pinned compiler package is `gcc-12-arm-linux-gnueabi=12.2.0-14cross1`;
the image build asserts GCC `12.2.0`. No existing Debian/Ubuntu image is
removed.

Compiler options match the checked object: `-std=c11 -ffreestanding -Wall
-Wextra -Werror -mcpu=cortex-a9 -marm -mfloat-abi=soft -mabi=aapcs-linux
-fno-common -fno-pic`. The relocatable result is checked with `readelf -h`,
`readelf -A`, `readelf -rW`, `nm -u` (must be empty), `size -A`, and SHA-256.
No load address is assigned.

The validated baseline object SHA-256 is
`c174ebe65999757778ab7d833086a5625a507c6c0947c2b0f6ce2660d599746a`.
Reproducibility can depend on GCC/binutils package versions and source bytes;
the object includes no build path or timestamp. Debian package metadata is
resolved when the reusable toolchain image is first built.
