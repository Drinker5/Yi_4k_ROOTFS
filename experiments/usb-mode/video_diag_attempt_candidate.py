"""Offline limited diagnostic raw generator. Never install on a device.

Cold-boot fixture only. State at A064E600 (256 bytes): u32 gate (only 1 is
ON), version=1, count, incomplete=1 ALWAYS, overflow_lost, lock, then 16
two-word (event,sequence) entries. Event 1 = START_POST_ATTEMPT at A02333AC;
event 2 = FIFO_CREATE_ATTEMPT at A02335C4. Neither implies success. Sequence
is the one-based record slot; loss counts overflow only. Trylock contention
can lose events without incrementing loss, hence incomplete is ALWAYS 1.
Direct gate changes are not synchronized, do not reset anything, and cannot
guarantee quiescence. Dumps may tear and always remain UNKNOWN.

Build starts from pinned stock, uses existing source linker and the existing
source-built local-busy adaptor and verifies exact marked 2749r reproduction
before instrumenting. It never writes flash, SD, or a firmware container.
No authorization, compatibility or hardware safety is inferred.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path

from keystone import Ks, KS_ARCH_ARM, KS_MODE_ARM
import rtos_link

BASE = 0xa0100000
CODE = 0xa064e4f8
STATE = 0xa064e600
SITES = ((0xa02333ac, bytes.fromhex("79ccfeeb")),
         (0xa02335c4, bytes.fromhex("047508eb")))
STOCK_SHA = "c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141"
BASELINE_SHA = "523634af1198d5929cd7e5542fde6e5e95c16016d26789c72fd21ff56acae4c7"
BUSY_SHA = "6b6bffb49acb49c5c2f34b4f3fe978b94eca5525afa414866fd3c401b7fd76cd"
MARKED_SHA = "38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9"
SOURCE = """
    push {r0-r3,r12,lr}
    mrs r12,cpsr
    push {r12}
    movw r12,#0xe600
    movt r12,#0xa064
    ldr r0,[r12]
    cmp r0,#1
    bne route
    add r1,r12,#20
    ldrex r0,[r1]
    cmp r0,#0
    bne busy
    mov r0,#1
    strex r2,r0,[r1]
    cmp r2,#0
    bne busy
    dmb ish
    ldr r0,[r12]
    cmp r0,#1
    bne unlock
    ldr r0,[r12,#8]
    cmp r0,#16
    bhi unlock
    beq full
    movw r3,#0x33b0
    movt r3,#0xa023
    cmp lr,r3
    moveq r3,#1
    movne r3,#2
    add r2,r12,#24
    add r2,r2,r0,lsl #3
    str r3,[r2]
    add r0,r0,#1
    str r0,[r2,#4]
    str r0,[r12,#8]
    b unlock
full:
    ldr r0,[r12,#16]
    cmn r0,#1
    addne r0,r0,#1
    strne r0,[r12,#16]
unlock:
    dmb ish
    mov r0,#0
    str r0,[r1]
    b route
busy:
    clrex
route:
    movw r3,#0x33b0
    movt r3,#0xa023
    cmp lr,r3
    beq start
    pop {r12}
    msr cpsr_f,r12
    pop {r0-r3,r12,lr}
    b 0xa04509dc
start:
    pop {r12}
    msr cpsr_f,r12
    pop {r0-r3,r12,lr}
    b 0xa01e6598
"""


def digest(b):
    return hashlib.sha256(b).hexdigest()


def assemble():
    ks = Ks(KS_ARCH_ARM, KS_MODE_ARM)
    code = bytes(ks.asm(SOURCE, CODE)[0])
    if not code or CODE + len(code) > STATE:
        raise ValueError(f"diagnostic code exceeds reservation: {len(code)}")
    return code


def build(stock):
    if len(stock) != 7491432 or digest(stock) != STOCK_SHA:
        raise ValueError("stock identity mismatch")
    section = rtos_link.link(stock, recovery=True, teardown=True, automatic=True, pool_guard=True)
    b = bytearray(section.data)
    if digest(b) != BASELINE_SHA:
        raise ValueError("generator baseline mismatch")
    path = Path(__file__).parent / "results/local-busy-adaptor-v2-raw-patch-20261219.py"
    spec = importlib.util.spec_from_file_location("diag_busy", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if b[mod.SITE_RAW:mod.SITE_RAW+4] != mod.SITE_EXPECTED or b[mod.SLOT_RAW:mod.SLOT_RAW+mod.SLOT_SIZE] != mod.SLOT_EXPECTED:
        raise ValueError("busy adaptor preconditions")
    b[mod.SLOT_RAW:mod.SLOT_RAW+mod.SLOT_SIZE] = mod.payload()
    b[mod.SITE_RAW:mod.SITE_RAW+4] = mod.a32_branch(mod.SITE_VA, mod.SLOT_VA, link=True)
    if digest(b) != BUSY_SHA:
        raise ValueError("busy baseline mismatch")
    marker = 0x441adc
    if b[marker:marker+6] != b"2748r\0":
        raise ValueError("marker precondition")
    b[marker:marker+6] = b"2749r\0"
    if digest(b) != MARKED_SHA:
        raise ValueError("marked baseline mismatch")
    baseline = bytes(b)
    code = assemble()
    if (CODE, STATE) != (rtos_link.DIAG_CODE[0], rtos_link.DIAG_STATE[0]):
        raise ValueError("reservation mismatch")
    if any(b[CODE-BASE:STATE-BASE]) or any(b[STATE-BASE:STATE-BASE+256]):
        raise ValueError("reserved range occupied")
    if any(a < STATE + 256 and CODE < a+n for a,n in section.writes.items()):
        raise ValueError("existing linker reservation collision")
    ks = Ks(KS_ARCH_ARM, KS_MODE_ARM)
    b[CODE-BASE:CODE-BASE+len(code)] = code
    b[STATE-BASE:STATE-BASE+24] = bytes.fromhex("000000000100000000000000010000000000000000000000")
    for site, expected in SITES:
        off = site - BASE
        if b[off:off+4] != expected:
            raise ValueError(f"unexpected hook instruction {site:#x}")
        branch = bytes(ks.asm(f"bl 0x{CODE:x}", site)[0])
        if branch != mod.a32_branch(site, CODE, link=True):
            raise ValueError("branch encoding mismatch")
        b[off:off+4] = branch
    if b[marker:marker+6] != b"2749r\0":
        raise ValueError("2749r marker missing")
    b[marker:marker+6] = b"2750d\0"
    ranges = [(CODE-BASE, CODE-BASE+len(code)), (STATE-BASE, STATE-BASE+24),
              (marker, marker+6)] + [(s-BASE, s-BASE+4) for s,_ in SITES]
    changed = [i for i,(old,new) in enumerate(zip(baseline,b)) if old != new]
    if any(not any(lo <= i < hi for lo,hi in ranges) for i in changed):
        raise ValueError("diff outside whitelist")
    spans = []
    for i in changed:
        if spans and spans[-1][1] == i:
            spans[-1][1] = i + 1
        else:
            spans.append([i, i + 1])
    return bytes(b), ranges, len(code), spans


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stock", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--manifest", type=Path, required=True)
    a = p.parse_args()
    data,ranges,code_len,spans = build(a.stock.read_bytes())
    if a.out.exists() or a.manifest.exists():
        raise FileExistsError("output or manifest already exists")
    with a.out.open("xb") as f:
        f.write(data)
    if a.out.read_bytes() != data:
        raise OSError("readback mismatch")
    result = {"sha256":digest(data), "stock":STOCK_SHA, "baseline":MARKED_SHA,
              "code_bytes":code_len, "changed_bytes":sum(end-start for start,end in spans),
              "raw_diff_spans":[[hex(start),hex(end)] for start,end in spans],
              "raw_diff_whitelist":[[hex(start),hex(end)] for start,end in ranges],
              "gate":hex(STATE), "marker":"2750d",
              "scope":"attempt-only, incomplete always; no container"}
    text = json.dumps(result, indent=2) + "\n"
    with a.manifest.open("x", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print(text, end="")


if __name__ == "__main__":
    main()
