# Preview gate: offline

Reproduce: Z:\opencode\yi-fifo-check-venv\Scripts\python.exe -B experiments/usb-mode/results/preview-gate-20261219.py

Exact experimental and stock SHA verified by script; 3359 bytes differ. A32 little-endian. Raw 43e2c4 is the PREVIEW diagnostic. No c4 e2 53 a0 literal; raw 2a530 c4020ee3 MOVW r0,e2c4 and 2a538 53004ae3 MOVT r0,a053 form pointer a053e2c4.

Descriptor a069b3b0 corresponds to raw 59b3b0, registered at 9d698-9d6a0. Offset +28 hex holds a0113808, handler raw 13808. Handler raw 14a04 tests e2001005, 15d84 calls [a0fb334c+18] with selector 49 and dimensions. Initializer 135b4-135e8 writes a01282e0 there. Its table word at raw 28420 is a01290a8. These mappings are checked for these locations, not assumed universal; names and structure bounds are inferred.

Stock gate raw 290a8 MOVW r3,334c (4c3303e3), MOVT a0fb, LDRB and compare zero: nonzero branches to raw 2a530: log, sleep 50, enqueue e2001005 with saved dimensions, return zero. Zero proceeds to start calls raw 11e218, 11e658, 11d998, 11e1a0. PREVIEW=0 is inferred from diagnostic and branch, not enum source.

Experimental 290a8 is 45af0aea, B raw 2d4dc4. Guard reads a03d4fe4 (a03d4fc0+24 hex): nonzero returns -1 through 2d4e7c, before state check, event resend or start calls. With +24=0,+8=0 it proceeds to state check. With +8 nonzero additional object and pointer checks apply. Further trampolines at 290f4/f8/fc/29100 can skip stock calls when guard or preceding results fail; conditional EQ flag set is at 2910c-29114. Structure fields are provisional.

Paired Unicorn script: with guard+24=0 and state=1 both images enqueue mocked e2001005,1280,720 and return zero; state=0 both reach raw 290f4. With guard+24=1 and state=0 stock reaches 290f4, experimental returns ffffffff without event or 290f4. Guard+8=0, other RAM synthetic; log, sleep, setters and queue are mocked. No camera or DSP modeled.

Filter raw 99a14 unchanged stock/experimental. Under nonmatching app id, successful 95498 and byte a1055cd8+2f=0, E200 is not E002 and reaches return zero at 99b88. With +2f=1 E200 reaches return zero via 99cfc-99d2c; with +2f=2 and +2e nonzero it also returns zero. Full dispatcher delivery and other conditions are not tested.

Do not remove guard from this evidence. Next offline discriminating step: paired full preceding-operation Unicorn with initialized guard and success/failure injection, checking whether +24 becomes nonzero and retry reaches preview. Actual camera state is unknown; no hardware cause established.
