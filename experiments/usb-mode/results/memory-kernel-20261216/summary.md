# Linux kernel PPM2 mapping investigation

## Exact inputs

Kernel raw: `\\wsl.localhost\Ubuntu-22.04\home\gleb\yi-build-stage2\webcam-stop.9wtP94\original\_part_lnx.a9s`, 5,762,864 bytes, SHA-256 `d2a56ebe33f42866466b37b4a8ac29cf79a5c60c035ea776c431567ddeec1f7f`, load VA `0x40008000`.

RTOS-fixed FDT: `experiments/usb-mode/results/memory-inventory-20261216/fdt-fixed.experimental.dtb`, SHA-256 `57a2bbd9cb4d8adf3c6569521c02e78a8569696d6866b8ccec37ba93e54760e4`. Its `/ppm2` reg is `0x00100000 + 0x3BF00000`; `/memory` is `0x3CA00000 + 0x03600000`.

## PPM2 parser and map

The NUL `ppm2` string is file offset `0x496688` / VA `0x4049E688`. ARM MOVW/MOVT at `0x4052CC74/78` forms its address. Routine `0x4052CC50` reads `device_type`, compares it against `ppm2`, then reads `reg` (length must be 8). Its stores at `0x4052CCC8..CCFC` define the map row layout at `0x40557720`:

- `+8`: VA = `0xA0000000 + physical_start`
- `+0xC`: PFN = `physical_start >> 12`
- `+0x10`: length in bytes
- `+0x14`: map type (9 for PPM2)

Applying the actual fixed FDT gives VA `0xA0100000`, PFN `0x100` (physical `0x00100000`), length `0x3BF00000`, type 9. The walker at `0x4052CD0C` loops six entries (base `0x405576D8`, stride `0x18`, stop `base+0x90`) and submits nonzero-length rows to mapping builder `0x4052B734`. It emits six records; the seventh static `IAV` row is outside this loop. This is MMU mapping setup; it does not allocate those physical pages.

The three patch pages lie in the configured PPM2 interval and map linearly as follows:

| Physical page | Kernel VA |
|---|---|
| `0x003D2000` | `0xA03D2000` |
| `0x003D4000` | `0xA03D4000` |
| `0x0064E000` | `0xA064E000` |

## Linux memory filter

Function `0x4053C754` compares `device_type` with `memory` and only then parses `reg` and calls the add-memory path. The reproducible emulation confirms `/ppm2` returns before parsing `reg` or calling add-memory; `/memory` reaches the add wrapper with exact args base `0x3CA00000`, size `0x03600000`. Thus these three pages are mapped from PPM2 but excluded from Linux system RAM initialization and its normal allocator path. This does not resolve any RTOS-side pool ownership or prove live post-boot contents.

## TTBCR/TTBR1

ARM code at `0x400198E4/E8` reads TTBR1 into `r7` and TTBCR into `r11`; `0x400198F8` saves `{r6,r7,r8,r9,r10,r11}` at context `r0`. Restore `0x4001991C` loads that same set; `0x4001992C/30` restores TTBR1/TTBCR. The only other decoded ARM TTBCR writer is `0x40542CDC`, which writes `r10/sl` set to zero at `0x40542CD0`. No other ARM TTBCR writes were found in this exact raw; Thumb decodes overlapping the ARM save/restore bytes are wrong-mode aliases. The saved TTBCR slot is context `+0x14`, so the save/restore pair preserves the observed N=0 invariant.

## Reproduction files

- `inspect_kernel_memory.py` scans MOVW/MOVT references and mapping rows, pins kernel/FDT metadata, and writes `kernel_xrefs.json` plus `kernel_xrefs.log`.
- `check_kernel_ppm2.py` runs actual ARM parser, map walker, and early memory filter under Unicorn. It stubs only the FDT property accessor, descriptor insertion, printk, and add-memory side effects; it pins both SHA-256 values and asserts exact map/filter arguments.
- `kernel_ppm2_emulation.json` records actual register/memory outcomes.
- `literals.json` retains the initial aligned literal scan.
