# Offline synthetic GUI → ARM admission → stock queue

Windows component experiment only; not a firmware integration or camera test.
It reuses the checkout's `integration-fixture` and `test-usb-handoff.py`
read-only. Requirements: Python 3, Unicorn, pyelftools, stock read-only RTOS,
Linux and ROMFS inputs, the previously validated two bitmap test files, and
the **linked scratch ELF** generated from the independently built ARM object.

PowerShell example; substitute paths:

```powershell
py -3 -B tools/usb-webcam/manual-mode/admission/fixture/run.py `
  --repo . `
  --rtos C:\inputs\_part_lrtos.a9s `
  --linux C:\inputs\_part_lnx.a9s `
  --romfs C:\inputs\_part_romfs.a9s `
  --asset-dir C:\inputs\bitmap-test `
  --arm-elf C:\inputs\admission-fix-test.elf `
  --unicorn-path C:\python-libs
```

Omit `--unicorn-path` if the Python dependencies are already importable.
Required ELF SHA-256:
`f1eda30bce7708eb5ce485d12ed8716fed3dfeb85ee01ac1a44a935736e7e97a`.
It was linked in the Docker ARM toolchain from admission ARM object SHA-256
`7c24c0e11b94ee3467af360b8b30d18592626499232df68c0194f775fa89fa13`:

```text
arm-linux-gnueabi-ld -Ttext=0x100000 -e admission_init --build-id=none -o admission-fix-test.elf admission-armv7.o
```

The object and ELF are not included. Get the exact verified linked ELF from
the build agent. The launcher checks source/fixture hashes and copies the
verified ELF only to a temporary directory. Missing dependencies return 77;
hash mismatches and replay failures return nonzero; success returns 0. Run
without Python optimization: the fixture uses assertions.

The replay runs stock builder/resolver and a scratch ARM draw, then sends a
synthetic click to the current USB4 record. At the proposed callback seam it
pauses the emulator, calls ARM `admission_arm_uvc`, and synchronously models
the UI acceptance; no request/ACK event is generated. Stock producer and
ThreadX queue then deliver CONNECT. In this *serial fixture*, the initially
empty queue, observed send, backing slot and matching dequeue establish the
fresh message; early ARM claim selects a scoped mode 3 at `0xa0192554`. The
stock handler runs to UVC backend **entry**, with MSC entry absent. A later
stock `0xe8010201` event is allowed; it is not an admission ACK.

The active flag, layout binding, file I/O, touch, callback seam, readiness,
queue ordering and mode bridge are models. The fixture does not establish
hardware shareability, real GUI visibility/focus, genuine first-CONNECT
identity in a concurrent system, actual backend startup or USB behavior.
SetupPref, sector and stock menu table are checked unchanged.
