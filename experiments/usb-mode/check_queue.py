"""Exercise the actual ThreadX FIFO and ARM worker on a secondary encoder."""
import struct
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0 as R0, UC_ARM_REG_R1 as R1,
                               UC_ARM_REG_LR as LR, UC_ARM_REG_SP as SP, UC_ARM_REG_PC as PC)


def exercise(u, word, run):
    queue, buf = 0xa19c9e80, 0xa2002000
    count, slot, key = 0xa03d4ff4, 0xa19ca010, 0xa13c8210
    end, start, teardown, free = 0xa2000000, 0xa046eaa4, 0xa021e658, 0xa04704fc
    get, setreg = u.reg_read, u.reg_write

    def put(a, v):
        u.mem_write(a, struct.pack("<I", v))

    def stub(cpu, pc, size, data):
        setreg(R0, 0)
        setreg(PC, get(LR))

    # CPU critical sections, logger, mutex release and platform cleanup.
    for pc in (0xa03c13b0, 0xa03c1428, 0xa02a70ec, 0xa03bc498, 0xa021064c,
               0xa03c0d08, 0xa03c0d4c):
        u.hook_add(UC_HOOK_CODE, stub, begin=pc, end=pc)
    u.mem_write(queue, struct.pack("<10I", 0x51554555, 0, 4, 2, 0, 2,
                                  buf, buf+32, buf, buf) + bytes(24))
    put(key, slot)
    put(slot, slot)
    put(slot+8, 1)
    put(slot+0x44, 1)
    assert word(count) == 0

    def call(pc, expected, mode=1):
        saved = u.context_save()
        setreg(SP, 0xa2100000)
        setreg(LR, end)
        setreg(R0, slot)
        setreg(R1, mode)
        run(pc, end)
        assert get(R0) == expected & 0xffffffff, (hex(pc),hex(get(R0)))
        assert get(SP) == 0xa2100000
        u.context_restore(saved)

    def receive():
        saved = u.context_save()
        setreg(SP, 0xa2120000)
        # Initialize the worker's persistent registers through its real prologue.
        run(0xa046ec00, 0xa046ec44)
        run(0xa046ec44, 0xa046ec54)
        assert get(R0) == 0 and word(get(SP)+0x1c) == slot
        run(0xa046ec54, 0xa046ec44)
        assert word(slot+8) == 0x201
        u.context_restore(saved)

    call(start, 0)
    call(start, 0)
    assert word(count) == 2 and word(queue+16) == 2
    call(start, -1)
    assert word(count) == 2 and word(queue+16) == 2
    print("PASS two queued starts, full queue unwinds rejected send")
    for remaining in (1, 0):
        call(teardown, -1)
        call(free, -1)
        assert word(slot+8) == 1 and word(key) == slot
        receive()
        assert word(count) == word(queue+16) == remaining
        call(teardown, -1)
        call(free, -1)
        put(slot+8, 1)  # model completed stop
    print("PASS delayed FIFO completion, busy state and direct free")
    setreg(SP, 0xa2110000)
    setreg(LR, end)
    run(teardown, 0xa021e67c)
    assert word(count) == 0xffffffff
    call(start, -1)
    call(teardown, -1)
    call(free, -1)
    run(0xa021e67c, end)
    assert word(count) == word(key) == word(slot+8) == 0
    call(start, -1)
    assert word(count) == word(queue+16) == 0
    print("PASS teardown wins, concurrent start rejected, stale slot rejected")
    put(key, slot)
    put(slot+8, 1)
    setreg(R0, slot)
    setreg(R1, 1)
    setreg(LR, end)
    run(start, 0xa046eadc)
    assert word(count) == 2 and get(R0) == 0
    receive()
    assert word(count) == 1
    put(slot+8, 1)
    call(teardown, -1)
    run(0xa046eadc, end)
    assert word(count) == get(R0) == 0
    call(teardown, 0)
    assert word(count) == word(key) == word(slot+8) == 0
    print("PASS reused slot, worker returns before sender, final teardown")
