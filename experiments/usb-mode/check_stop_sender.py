"""Distinguish queued-stop ownership from the lifetime of its sender.

Historical negative control on the pinned pre-stop-interlock image.
Reference bookkeeping and preemption are modeled in Python. Current installed
ARM bookkeeping is tested separately by check_stop_lifetime.py; never overwrite
its references with this historical model.
"""
import hashlib
from pathlib import Path
import struct
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn import arm_const as arm
from pipe_unlock import BASE_SHA256
from rtos_link import BASE, STATE


def references(raw):
    expected = {
        0xa046e48c: ({0xa04708ac}, {0xa078a830}),
        0xa046eaa4: ({0xa0470a3c}, {0xa078a82c}),
    }
    for target, (branches, pointers) in expected.items():
        found_branches, found_pointers = set(), set()
        for offset, (word,) in enumerate(struct.iter_unpack('<I', raw)):
            at = BASE + offset * 4
            if word == target:
                found_pointers.add(at)
            if word >> 25 & 7 == 5 and word >> 28 != 15:
                dest = at + 8 + (((word & 0xffffff) ^ 0x800000) - 0x800000) * 4
                if dest == target:
                    found_branches.add(at)
        assert (found_branches, found_pointers) == (branches, pointers)
        print('PASS aligned references', hex(target),
              'branches', sorted(map(hex, branches)),
              'pointers', sorted(map(hex, pointers)))
    # Exact instructions independently returned by Ghidra at 0036E48C.
    assert raw[0x36e48c:0x36e494].hex() == 'f0412de918d04de2'
    assert raw[0x36e4c4:0x36e4c8].hex() == '3338fdeb'


def scenario(data, sender_ref):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(BASE, 0x2100000)
    cpu.mem_write(BASE, data)
    slot, queue, buf, end = 0xa19ca010, 0xa19c9e80, 0xa2002000, 0xa2000000

    def put(at, value):
        cpu.mem_write(at, struct.pack('<I', value))

    def word(at):
        return int.from_bytes(cpu.mem_read(at, 4), 'little')

    def stub(u, pc, size, user):
        u.reg_write(arm.UC_ARM_REG_R0, 0)
        u.reg_write(arm.UC_ARM_REG_PC, u.reg_read(arm.UC_ARM_REG_LR))

    for pc in (0xa03c13b0, 0xa03c1428, 0xa02a70ec, 0xa03bc498,
               0xa03c0d08, 0xa03c0d4c, 0xa03bc46c, 0xa03bc320, 0xa045fef4):
        cpu.hook_add(UC_HOOK_CODE, stub, begin=pc, end=pc)
    cpu.mem_write(queue, struct.pack('<10I', 0x51554555, 0, 4, 2, 0, 2,
                                     buf, buf+32, buf, buf) + bytes(24))
    put(slot, slot)
    put(slot+8, 1)
    put(slot+0x44, 1)

    def run(start, until):
        cpu.emu_start(start, until, count=100000)
        assert cpu.reg_read(arm.UC_ARM_REG_PC) == until

    original_sp = 0xa2100000
    cpu.reg_write(arm.UC_ARM_REG_SP, original_sp)
    cpu.reg_write(arm.UC_ARM_REG_LR, end)
    cpu.reg_write(arm.UC_ARM_REG_R0, slot)
    # Negative, untagged channel-one stop: sender waits after publication.
    cpu.reg_write(arm.UC_ARM_REG_R1, 0x80000000)
    run(0xa046e48c, 0xa046e4c8)
    assert word(queue+16) == 1
    assert cpu.reg_read(arm.UC_ARM_REG_R0) == 0
    sender = cpu.context_save()

    # Hypothetical guard reserved one queued ref and optionally a sender ref.
    put(STATE+52, 1 + sender_ref)
    cpu.reg_write(arm.UC_ARM_REG_SP, 0xa2120000)
    run(0xa046ec00, 0xa046ec44)
    run(0xa046ec44, 0xa046ec54)
    assert word(cpu.reg_read(arm.UC_ARM_REG_SP)+0x18) == 1
    run(0xa046ec54, 0xa046ec44)
    assert word(queue+16) == 0 and word(slot+8) == 1
    # Model removal of the queued reference only after successful worker exit.
    put(STATE+52, sender_ref)

    cpu.reg_write(arm.UC_ARM_REG_SP, 0xa2110000)
    cpu.reg_write(arm.UC_ARM_REG_LR, end)
    cpu.reg_write(arm.UC_ARM_REG_R0, slot)
    run(0xa04704fc, end)
    status = cpu.reg_read(arm.UC_ARM_REG_R0)
    assert status == (0xffffffff if sender_ref else 0)
    assert word(slot+8) == (1 if sender_ref else 0)

    cpu.context_restore(sender)
    # The real sender still dereferences its descriptor AFTER this free point.
    run(0xa046e4c8, 0xa046e4e8)
    assert cpu.reg_read(arm.UC_ARM_REG_R6) == slot
    assert word(cpu.reg_read(arm.UC_ARM_REG_R6)+8) == (1 if sender_ref else 0)
    run(0xa046e4e8, end)
    assert cpu.reg_read(arm.UC_ARM_REG_SP) == original_sp
    assert cpu.reg_read(arm.UC_ARM_REG_R0) == 0
    if sender_ref:
        assert word(STATE+52) == 1
        put(STATE+52, 0)  # model sender reference release at its actual return
        cpu.reg_write(arm.UC_ARM_REG_SP, 0xa2110000)
        cpu.reg_write(arm.UC_ARM_REG_LR, end)
        cpu.reg_write(arm.UC_ARM_REG_R0, slot)
        run(0xa04704fc, end)
        assert cpu.reg_read(arm.UC_ARM_REG_R0) == 0 and word(slot+8) == 0
        print('PASS modeled sender ref blocks free until actual sender return')
    else:
        print('RACE queued-only ref permits free before sender dereferences slot')


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('assertions required')
    raw = Path(sys.argv[1]).read_bytes()
    if hashlib.sha256(raw).hexdigest() != BASE_SHA256:
        raise ValueError('unexpected stock RTOS')
    references(raw)
    # This experiment intentionally predates sender/worker stop references.
    # Pin the complete legacy artifact rather than silently running the model
    # on the latest integrated() code, which already owns these references.
    image = Path(sys.argv[2]).read_bytes()
    if hashlib.sha256(image).hexdigest() != '8d6cb0f02977cbdeb758548e62c0d72635381d68c58a46e3c925a72e345a3541':
        raise ValueError('unexpected historical image')
    data = image[423424:423424+7491432]
    if hashlib.sha256(data).hexdigest() != '352f54da68dc1fdb851139d6c172069794e49e8a1e36c77d3f15ca81e98fe7ed':
        raise ValueError('unexpected historical RTOS')
    scenario(data, 0)
    scenario(data, 1)
