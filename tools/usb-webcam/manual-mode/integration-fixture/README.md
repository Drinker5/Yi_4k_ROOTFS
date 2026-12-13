# Offline Windows integration fixture

The runner executes one Unicorn component trace. It does not create a
flashable image, patch an image, or access camera hardware. Requirements:
Windows, Python 3.11+ with Unicorn, GCC on `PATH`, the checkout's existing
`tools/usb-debug/reboot/test-usb-handoff.py` and `manual-mode` C sources,
and read-only stock partitions plus the previously validated bitmap test
files `test-indices.raw` and `test-indices.rle`.

PowerShell example; substitute your own paths:

```powershell
py -3 -B tools/usb-webcam/manual-mode/integration-fixture/run.py `
  --repo . `
  --rtos C:\inputs\_part_lrtos.a9s `
  --linux C:\inputs\_part_lnx.a9s `
  --romfs C:\inputs\_part_romfs.a9s `
  --asset-dir C:\inputs\bitmap-test `
  --unicorn-path C:\python-libs
```

Omit `--unicorn-path` when Unicorn is already importable. Without `--arm-elf`,
the DLL is compiled
from the current checkout's C sources inside a temporary directory, removed
after execution. The fixture checks the RTOS, Linux, and asset SHA-256 values;
ROMFS slice and decompressed data have CRC32 checks. Input mismatches and test
failures return nonzero; unavailable inputs/compiler/Unicorn return **77 SKIP**.
Success is exit **0**, not SKIP. Run without Python optimization: the fixture
uses assertions. `check.py` remains a separate read-only historical inventory.

## ARM C policy in the same Unicorn scene

Add `--arm-elf C:\inputs\manual-test.elf` to the command above. This mode needs
`pyelftools` as well as Unicorn but does not invoke GCC or load a host policy
DLL. The input is a **linked scratch ELF**, not the relocatable `.o`, and must
match SHA-256 `46df7b54cdbcbd150a5a44acf7387d4dba1e1434b69bc83e585d1cd5c0e12570`.
The runner also checks the four associated source/header hashes. A missing
ELF returns 77; a different ELF or changed source returns 1, not SKIP. This
strict pin means a newly built artifact requires independent verification and
an intentional pin update.

The verified ELF was linked by the separate Docker build/link workflow from
the yi-build ARM relocatable object SHA-256
`c174ebe65999757778ab7d833086a5625a507c6c0947c2b0f6ce2660d599746a`.
Its disposable Debian bookworm container used GNU ARM ld 2.40:

```
arm-none-eabi-ld -Ttext=0x100000 -e manual_mode_init --build-id=none -o manual-test.elf manual-mode-armv7.o
```

Ask the Docker/build agent for that exact linked artifact; neither the object
nor ELF is included in this repository. The loader checks ELF32 little-endian
ARM EABI5, segment bounds, non-overlapping emulated mappings, stack alignment,
callee-saved registers and ARM policy write bounds. Its instruction trace is
written inside the temporary working directory and removed after the run;
redirect stdout externally if a persistent summary is needed.

The trace exercises private USB4 table/owner bindings, the stock ARM builder,
resolver and scratch draw, synthetic click, current C policy, modelled ACK and
fresh stock CONNECT to UVC entry, checking no MSC entry, late rejection,
unchanged stock owner/table and SetupPref. The postboot active flag, layout
binding, file I/O, touch, queue/ACK and USBMode bridge are explicit fixture
inputs. This is not evidence of actual menu visibility, focus, real USB, or
camera behavior.
