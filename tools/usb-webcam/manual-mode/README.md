# Manual USB choice — offline prototype

These sources are ready for offline tests only. No stock menu layout, rendering,
RTOS hooks, USB backend or firmware integration is connected. No settings are
persisted. The test image uses synthetic indices; stock palette, transparency
and MSB semantics are not established. The generator emits only 1–128 runs and
never crosses a row; its header is a reference, not a finished resource.

Integrators must serialize all calls and callbacks (including interrupt events)
and supply trustworthy post-boot, cable-absent and USB-idle confirmations.
Never infer them merely from a VBUS observation. Call `manual_mode_ready`,
then `manual_mode_select`; only its accepted callback may update the menu.
Call `manual_mode_connect` once per monotonically increasing, nonzero session
ID; its callback receives exactly one action and must dispatch only that
backend. Duplicate and stale CONNECTs produce no action. The choice is locked
at CONNECT, including backend startup. On failed startup do not retry CONNECT:
require a confirmed detach and a new session. Call `manual_mode_detach` only
after confirmed detach; re-confirm all readiness inputs before another choice.
At initialization the default is Files. Callbacks do not report backend success.

Example offline tests (run from this directory, write output to a temporary dir):

```
cc -std=c99 -Wall -Wextra -Werror usb-choice.c test-usb-choice.c -o /tmp/test-choice
/tmp/test-choice
cc -std=c99 -Wall -Wextra -Werror usb-choice.c manual-mode.c test-manual-mode.c -o /tmp/test-manual
/tmp/test-manual
python resource.py /tmp
```

Not a deployable firmware or permission for a camera trial. Recovery, actual
render/layout, event ordering, backend ownership and physical/Windows behavior
need separate evidence and independent review before integration.
