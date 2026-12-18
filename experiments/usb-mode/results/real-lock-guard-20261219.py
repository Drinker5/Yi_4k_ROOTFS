"""Real 523634af PipeDelete lock refusal -> guard -> retry, offline only."""
from pathlib import Path
import hashlib, struct
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import *

IMAGE = Path(r"F:\TEMP\opencode\yi-rtos-523634af.experimental.a9s")
SHA = "523634af1198d5929cd7e5542fde6e5e95c16016d26789c72fd21ff56acae4c7"
BASE, END, BUDGET = 0xA0100000, 0xA2000100, 10000
DELETE, LOCK, GUARD = BASE + 0x11E658, 0xA03D4FF4, 0xA03D4FE4
raw = IMAGE.read_bytes()
assert hashlib.sha256(raw).hexdigest() == SHA and len(raw) == 7491432
CODE = {
    0x2D4BF4: bytes.fromhex("9f2f9ce1"),  # LDREX r2,[ip]
    0x2D4BF8: bytes.fromhex("000052e3"),  # CMP r2,#0
    0x2D4BFC: bytes.fromhex("0c00001a"),  # BNE busy
    0x2D4C34: bytes.fromhex("1ff07ff5"),  # CLREX
    0x2D4C38: bytes.fromhex("0000e0e3"),  # MVN r0,#0
    0x2D4C3C: bytes.fromhex("1eff2fe1"),  # BX lr
    0x2D4D44: bytes.fromhex(""),          # caller store is traced dynamically
}
for off, expected in CODE.items():
    if expected:
        assert raw[off:off+4] == expected

u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
u.mem_map(BASE, 0x2000000)
u.mem_write(BASE, raw)
for off, expected in CODE.items():
    if expected:
        assert bytes(u.mem_read(BASE+off,4)) == expected
def get(addr): return struct.unpack("<I", u.mem_read(addr, 4))[0]
def put(addr, val): u.mem_write(addr, struct.pack("<I", val))

# Synthetic startup inputs only. Guard remains the raw image's zero bytes.
put(0xA1055CD4, 0xA1800000)
put(0xA0FB334C, 0)
put(0xA069B3C4, 0)
events, writes, pcs, calls = [], [], [], []
stage = ["startup"]
def mem_hook(uc, access, addr, size, value, data):
    if addr < GUARD + 4 and addr + size > GUARD:
        row = (stage[0], uc.reg_read(UC_ARM_REG_PC), addr, size, value,
               uc.reg_read(UC_ARM_REG_R0), get(LOCK))
        writes.append(row)
def hook(uc, pc, size, data):
    off = pc - BASE
    pcs.append((stage[0], pc))
    if pc == END:
        uc.emu_stop()
        return
    if stage[0] == "startup" and off == 0x135EC:
        uc.emu_stop()
        return
    # Keep unrelated platform / logging services at their prior explicit
    # modeled boundary. Crucially, raw 0x11e658 is NOT intercepted.
    if off in (0x1A70EC, 0x2BC320, 0xE6598, 0x11F798, 0x11F7C0,
               0x11E218, 0x11D998, 0x11E1A0):
        events.append(("MODELED_SERVICE", stage[0], off,
                       uc.reg_read(UC_ARM_REG_LR), uc.reg_read(UC_ARM_REG_R0)))
        uc.reg_write(UC_ARM_REG_R0, 0)
        uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
        return
    if off in (0x13808, 0x15D84, 0x282E0, 0x290A8, 0x290FC,
               0x2D4BF4, 0x2D4BF8, 0x2D4BFC, 0x2D4C00, 0x2D4C04,
               0x2D4C08, 0x2D4C0C, 0x2D4C34, 0x2D4C38, 0x2D4C3C,
               0x2D4D44, 0x2D4E7C):
        events.append(("ARM", stage[0], off, uc.reg_read(UC_ARM_REG_R0),
                       get(LOCK), get(GUARD)))
    if off == 0x11E658:
        calls.append((stage[0], pc, uc.reg_read(UC_ARM_REG_R0),
                      uc.reg_read(UC_ARM_REG_LR)))
def run(entry, limit=BUDGET):
    u.reg_write(UC_ARM_REG_SP, 0xA200F000)
    u.reg_write(UC_ARM_REG_LR, END)
    u.emu_start(entry, END, count=limit)
    assert u.reg_read(UC_ARM_REG_PC) in (END, BASE + 0x135EC), hex(u.reg_read(UC_ARM_REG_PC))

u.hook_add(UC_HOOK_MEM_WRITE, mem_hook, begin=GUARD, end=GUARD+3)
u.hook_add(UC_HOOK_CODE, hook)
run(BASE + 0x13594)
assert get(0xA0FB3364) == 0xA01282E0
for off, expected in CODE.items():
    if expected:
        assert bytes(u.mem_read(BASE+off,4)) == expected
print("STARTUP", hex(u.reg_read(UC_ARM_REG_PC)), "lock", hex(get(LOCK)),
      "guard", hex(get(GUARD)))
assert get(LOCK) == 0 and get(GUARD) == 0

# Transient busy lock: exercise real wrapper -> real LDREX busy path.
stage[0] = "busy"
put(LOCK, 1)
u.reg_write(UC_ARM_REG_R0, 0xE2001005)
u.reg_write(UC_ARM_REG_R1, 1280)
u.reg_write(UC_ARM_REG_R2, 720)
run(BASE + 0x13808)
busy_return = u.reg_read(UC_ARM_REG_R0)
busy_guard = get(GUARD)
print("BUSY_RETURN", hex(busy_return), "guard", hex(busy_guard),
      "lock", hex(get(LOCK)), "delete_calls", calls)

# External owner-completion fixture: change only lock to free. Do not edit guard.
stage[0] = "retry"
put(LOCK, 0)
before_guard = get(GUARD)
u.reg_write(UC_ARM_REG_R0, 0xE2001005)
u.reg_write(UC_ARM_REG_R1, 1280)
u.reg_write(UC_ARM_REG_R2, 720)
run(BASE + 0x13808)
retry_return = u.reg_read(UC_ARM_REG_R0)
print("RETRY_RETURN", hex(retry_return), "guard_before",
      hex(before_guard), "guard_after", hex(get(GUARD)), "lock", hex(get(LOCK)))

print("DELETE_CALLS", [(s, hex(pc), hex(r0), hex(lr)) for s,pc,r0,lr in calls])
print("GUARD_WRITES", [(s,hex(pc),hex(addr),size,hex(val),hex(r0),hex(lock))
                       for s,pc,addr,size,val,r0,lock in writes])
print("KEY_ARM", [(item[1],hex(item[2]),hex(item[3]),hex(item[4]),hex(item[5]))
                  for item in events if item[0] == "ARM" and item[1] in ("busy","retry")])
print("EXCLUSIVE_SUPPORT", "passed" if any(p == BASE+0x2D4BF4 for _,p in pcs) else "not reached")
assert any(p == BASE + 0x2D4BF4 for _,p in pcs), "LDREX path not executed"
assert busy_return == 0xFFFFFFFF and busy_guard == 0xFFFFFFFF
assert len(writes) == 1 and writes[0][1] == BASE + 0x2D4D44
assert len(calls) == 1 and calls[0][0] == "busy"
assert retry_return == 0xFFFFFFFF and before_guard == get(GUARD)
assert get(LOCK) == 0 and not any(s == "retry" for s, *_ in calls)
assert u.reg_read(UC_ARM_REG_R0) == 0xFFFFFFFF and get(GUARD) == 0xFFFFFFFF
