# Offline RTOS UI model

This is a Unicorn-only experiment, not a patch generator or an existing camera
menu item. It reads a separately supplied unpacked RTOS partition and checks its
SHA-256 before execution. Install Unicorn 2.x in Python or set `PYTHONPATH` to
an existing installation, then:

```powershell
py -3 -B tools/usb-webcam/rtos-ui-model/test_ui_model.py <path-to-_part_lrtos.a9s> -v
```

The raw image base is `0xa0100000`. In private emulator memory only, the USB
menu resource count at `0xa06a3cec` changes from 3 to 4. The real dispatcher
accepts type `0x20` and IDs `0x234..0x25b` in this branch; `0x237` yields
index 3. This establishes only **local** routing: global ID uniqueness and
real UI event generation are not established. The original size rejects index
3. This experiment neither allocates a visible label nor changes a binary.

The ordered path tested is `0xa0138f84 → 0xa013b520 → 0xa01385a4 →
0xa013872c → 0xa0134d9c → 0xa0169a60`. At the last address a Unicorn hook,
only for index 3, implements a proposed transient callback in separate RAM.
Other indices execute the original handler, with the mocked dependencies listed
in the test. The handler's GUI selection byte is modified in emulator RAM; the
test checks the persisted preference bytes, not a real flash device.

For synthetic CONNECT calls, unchanged ARM code executes the `SetupPref+0x77`
read at `0xa0192550`; a hook at `0xa0192554` substitutes `r4` when the
session flag is set. Tests stop at the MSC, UART, Amage or UVC class entry.
This hook alone is a **false positive** for the earlier control-plane reads.
With `APP+0x16=0`, `APP+7=0x20`, `APP+0x1a2=0`, switch status 0 and
`SetupPref+0xb9=0`, stored 0 (including with that single hook) reaches the
external BLX with `r0=0xf0010314`, whereas stored 3 bypasses it. Both
`0xa0191c34 → 0xa0191cc0` and `0xa0192004 → 0xa0192090` are executed;
the test stops **before** BLX, or at the bypass/deferred branch.

An optional test-only contract presents session mode in `r3` immediately
after the two LDRB instructions (hooks `0xa0191cc4` and `0xa0192094`) as
well as the original `r4` hook. For the tested fixture and negative gate
controls, those three branches match stored 3 while preference bytes remain
stored 0. No global memory reads are intercepted; GUI getter is a stub and
actual serialization is **not tested**. This is not a proven integration
point or complete list of readers.

Synthetic Files clears the flag before delivering stock event `0x235`; reset
clears the model flag. These are proposed lifecycle rules, not proven device
cleanup. Repeated synthetic CONNECT is not a VBUS electrical or polling
simulation. The early MSC selector `0xa0175698/0xa0175980`, handoff and
fourth-label generation remain unresolved; `0xa019f5e8` is not traced.

Logger, screen transition, string helpers, preference getter, stop/start and
save are stubbed; save calls are recorded but flash is not emulated. Neither
backend execution nor controller/IRQ, delayed events, cache, storage ownership,
actual frames, Wi-Fi Live, reboot or recovery are tested. Existing preference
mutations by stock options may invoke the save stub. No assumption of safe
concurrent Files/UVC ownership follows from a passing model.
