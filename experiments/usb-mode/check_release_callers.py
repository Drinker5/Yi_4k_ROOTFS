"""Native release failures: actual guard, caller epilogues and switch dispatch.

Platform calls are modeled. This does not execute the entire boot/UI path.
"""
from pathlib import Path
import struct
import sys

from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM
from capstone.arm import ARM_OP_IMM
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn import arm_const as arm

from release_callers import CALLERS
from rtos_link import BASE, STATE, integrated

END, STACK, FREE = 0xa2000000, 0xa2100000, 0xa021e658


def put(cpu, at, value):
    cpu.mem_write(at, struct.pack('<I', value))


def make(data):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.reg_write(arm.UC_ARM_REG_FPEXC, 1 << 30)
    cpu.mem_map(BASE, 0x2100000)
    cpu.mem_write(BASE, data)
    cpu.reg_write(arm.UC_ARM_REG_SP, STACK)
    cpu.reg_write(arm.UC_ARM_REG_LR, END)
    return cpu


def word(cpu, at):
    return int.from_bytes(cpu.mem_read(at, 4), 'little')


def continuation_tests(raw, patched):
    cs = Cs(CS_ARCH_ARM, CS_MODE_ARM)
    for site, epilogue, original in CALLERS:
        if site < 0xa0180000:
            locals_size, fp_count, reg_count = 0x6c, 0, 4
        elif site < 0xa01b0000:
            locals_size, fp_count, reg_count = 0x11f4, 1, 8
        else:
            locals_size, fp_count, reg_count = 0x58, 0, 3
        for error in (0xffffffff, 13):
            cpu = make(patched)
            saved = [0x44440000+i for i in range(reg_count)]
            vector = 0x123456789abcdef0
            if fp_count:
                cpu.mem_write(STACK+locals_size, struct.pack('<Q', vector))
            cpu.mem_write(STACK+locals_size+8*fp_count,
                          struct.pack('<'+'I'*(reg_count+1), *saved, END))
            if error == 0xffffffff:
                put(cpu, STATE+52, 1)  # real pending-start guard refuses
            else:
                put(cpu, 0xa13c8224, END+0x1000)
                put(cpu, END+0x1000, END+0x2000)
            resources = bytes(cpu.mem_read(0xa13c8210, 0xd0))
            helpers = []

            def hook(u, pc, size, user):
                if pc == 0xa045c19c:
                    helpers.append(pc)
                    u.reg_write(arm.UC_ARM_REG_R0, 13)
                    u.reg_write(arm.UC_ARM_REG_PC, u.reg_read(arm.UC_ARM_REG_LR))
                elif pc == 0xa02a70ec:
                    u.reg_write(arm.UC_ARM_REG_R0, 0)
                    u.reg_write(arm.UC_ARM_REG_PC, u.reg_read(arm.UC_ARM_REG_LR))

            cpu.hook_add(UC_HOOK_CODE, hook)
            cpu.emu_start(site-4, END, count=10000)
            assert cpu.reg_read(arm.UC_ARM_REG_PC) == END, hex(site)
            assert cpu.reg_read(arm.UC_ARM_REG_R0) == error, hex(site)
            assert cpu.reg_read(arm.UC_ARM_REG_SP) == STACK+locals_size+8*fp_count+4*(reg_count+1)
            assert [cpu.reg_read(getattr(arm, 'UC_ARM_REG_R'+str(n)))
                    for n in range(4, 4+reg_count)] == saved
            if fp_count:
                assert cpu.reg_read(arm.UC_ARM_REG_D8) == vector
            assert bytes(cpu.mem_read(0xa13c8210, 0xd0)) == resources
            assert word(cpu, STATE+52) == (1 if error == 0xffffffff else 0)
            assert len(helpers) == (error == 13)
            print('PASS native release error', hex(site-4), hex(error), 'ABI/resources preserved')

        # Compare the displaced success instruction with the stock bytes.
        for data in (raw, patched):
            cpu = make(data)
            cpu.reg_write(arm.UC_ARM_REG_R0, 0)
            cpu.reg_write(arm.UC_ARM_REG_R4, END+0x1000)
            cpu.reg_write(arm.UC_ARM_REG_R5, 0x1234)
            put(cpu, END+0x1004, 0x5678)
            calls = []

            def success_hook(u, pc, size, user):
                if original.startswith('bl '):
                    target = int(original.split()[1], 16)
                    if pc == target:
                        calls.append(target)
                        u.reg_write(arm.UC_ARM_REG_R0, 0x9876)
                        u.reg_write(arm.UC_ARM_REG_PC, u.reg_read(arm.UC_ARM_REG_LR))

            cpu.hook_add(UC_HOOK_CODE, success_hook)
            target = int(original.split()[1], 16) if original.startswith('b ') else site+4
            cpu.emu_start(site, target, count=1000)
            assert cpu.reg_read(arm.UC_ARM_REG_PC) == target
            actual = tuple(cpu.reg_read(getattr(arm, 'UC_ARM_REG_R'+str(n))) for n in range(8))
            if data is raw:
                expected, expected_calls = actual, calls
            else:
                assert actual == expected and calls == expected_calls, hex(site)
        print('PASS native release success continuation', hex(site))


def switch_tests(raw, patched):
    # These are actual switch cases, not synthetic jumps into the body.
    expected = {10: 0xa0174a60, 1: 0xa0174bf8, 8: 0xa0174f04,
                3: 0xa0174f6c, 9: 0xa0175044}
    cs = Cs(CS_ARCH_ARM, CS_MODE_ARM)
    cs.detail = True
    calls = {}
    for offset in range(0x749ac, 0x75348, 4):
        for instruction in cs.disasm(raw[offset:offset+4], BASE+offset):
            if instruction.mnemonic in ('bl', 'blx'):
                calls[instruction.address] = instruction
    for case, free_call in expected.items():
        cpu = make(patched)
        saved = [0x55550000+i for i in range(8)]
        for n, value in enumerate(saved, 4):
            cpu.reg_write(getattr(arm, 'UC_ARM_REG_R'+str(n)), value)
        cpu.reg_write(arm.UC_ARM_REG_R0, case)
        cpu.reg_write(arm.UC_ARM_REG_R1, 0xe8020200 if case == 9 else 0)
        put(cpu, STATE+52, 1)
        seen, after = [], []

        def hook(u, pc, size, user):
            if pc not in calls:
                return
            instruction = calls[pc]
            target = (instruction.operands[0].imm & 0xffffffff
                      if instruction.operands[0].type == ARM_OP_IMM else None)
            if target == FREE:
                seen.append(pc)
                return
            if seen:
                after.append(pc)
            u.reg_write(arm.UC_ARM_REG_R0, 1 if target == 0xa0231048 else 0)
            u.reg_write(arm.UC_ARM_REG_LR, pc+4)
            u.reg_write(arm.UC_ARM_REG_PC, pc+4)

        cpu.hook_add(UC_HOOK_CODE, hook)
        cpu.emu_start(0xa01749ac, END, count=10000)
        assert cpu.reg_read(arm.UC_ARM_REG_PC) == END
        assert cpu.reg_read(arm.UC_ARM_REG_R0) == 0xffffffff
        assert cpu.reg_read(arm.UC_ARM_REG_SP) == STACK
        assert seen == [free_call] and not after, (case, seen, after)
        assert word(cpu, 0xa0fd25b0) == word(cpu, 0xa0fd25b4) == 0
        assert [cpu.reg_read(getattr(arm, 'UC_ARM_REG_R'+str(n)))
                for n in range(4, 12)] == saved
        print('PASS actual switch case', case, 'reaches', hex(free_call), 'and propagates refusal')


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('assertions required')
    raw = Path(sys.argv[1]).read_bytes()
    patched = integrated(raw)
    continuation_tests(raw, patched)
    switch_tests(raw, patched)
