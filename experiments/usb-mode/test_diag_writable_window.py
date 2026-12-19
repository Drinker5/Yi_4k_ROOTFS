"""Offline 2749r diagnostic-state reservation and MMU/restore audit.

Run: python test_diag_writable_window.py STOCK_RAW EXACT_2749R_RAW
Requires the project's Keystone and Unicorn dependencies. No image output.
The existing MMU harness is instrumented in memory; its source is not changed.
"""
import hashlib
import sys
from pathlib import Path

import rtos_link

STOCK_SHA = "c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141"
EXACT_SHA = "38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9"
BASE = 0xA0100000
LO, HI = 0xA064E600, 0xA064E700


def main(stock_path, exact_path):
    stock, exact = Path(stock_path).read_bytes(), Path(exact_path).read_bytes()
    assert len(stock) == len(exact) == 7491432
    assert hashlib.sha256(stock).hexdigest() == STOCK_SHA
    assert hashlib.sha256(exact).hexdigest() == EXACT_SHA
    assert (LO, HI) == (0xA064E600, rtos_link.REGIONS[-1][1])
    assert rtos_link.REGIONS[-1][0] <= LO
    assert not any(stock[LO-BASE:HI-BASE])
    assert not any(exact[LO-BASE:HI-BASE])
    linked = rtos_link.link(stock, recovery=True, teardown=True,
                            automatic=True, pool_guard=True)
    assert all(not (at < HI and LO < at + size)
               for at, size in linked.writes.items())
    # 2749r has a separate local-busy adaptor in this same window. Require its
    # exact source-built bytes, not just a zero scan of the candidate tail.
    from importlib.util import spec_from_file_location, module_from_spec
    adaptor_path = Path(__file__).parent / "results/local-busy-adaptor-v2-raw-patch-20261219.py"
    spec = spec_from_file_location("local_busy_adaptor", adaptor_path)
    adaptor = module_from_spec(spec)
    spec.loader.exec_module(adaptor)
    assert adaptor.SLOT_VA + adaptor.SLOT_SIZE <= LO
    rebuilt = bytearray(linked.data)
    rebuilt[adaptor.SLOT_RAW:adaptor.SLOT_RAW + adaptor.SLOT_SIZE] = adaptor.payload()
    assert exact[0x54E400:0x54E700] == rebuilt[0x54E400:0x54E700]
    print("layout: raw [0x54e600,0x54e700), VA [0xa064e600,0xa064e700), 256 bytes")
    print("stock integrated cursor", hex(linked.cursor[-1]),
          "2749r nonzero upper window end",
          hex(BASE + max(i for i in range(0x54e400, 0x54e700) if exact[i]) + 1))

    source_path = Path(__file__).with_name("check_mmu_runtime.py")
    source = source_path.read_text(encoding="utf-8")
    source = source.replace("SHA = '523634af1198d5929cd7e5542fde6e5e95c16016d26789c72fd21ff56acae4c7'",
                            f"SHA = '{EXACT_SHA}'")
    # This span is state, not immutable code, in this isolated experiment.
    old = "(0xA03D4DA0, 0xA03D4F80), (0xA064E400, 0xA064E700))"
    assert source.count(old) == 1
    source = source.replace(old, "(0xA03D4DA0, 0xA03D4F80), (0xA064E400, 0xA064E600))")
    before_backup = "    # Execute the real backup creator's memory phase"
    assert source.count(before_backup) == 1
    source = source.replace(before_backup, """
    # Execute ARM STR/LDR with MMU enabled, not Unicorn's host mem_write API.
    from unicorn.arm_const import UC_ARM_REG_R4
    test_code = 0xA210B000
    u.mem_write(test_code, struct.pack('<3I', 0xE5801000, 0xE5902000, 0xE12FFF1E))
    sentinel = bytes((i * 37 + 11) & 255 for i in range(256))
    for offset in range(0, 256, 4):
        u.reg_write(UC_ARM_REG_R0, 0xA064E600 + offset)
        value = struct.unpack_from('<I', sentinel, offset)[0]
        u.reg_write(UC_ARM_REG_R1, value)
        u.reg_write(UC_ARM_REG_LR, 0xA2000000)
        run(test_code, 0xA2000000)
        if u.reg_read(UC_ARM_REG_R2) != value:
            raise AssertionError('ARM state write/read failed')
    l1 = word((cp(2) & ~0x3FFF) + (0xA064E600 >> 20) * 4)
    pte_at = (l1 & ~1023) + ((0xA064E600 >> 12) & 255) * 4
    pte = word(pte_at)
    if pte != 0x0064E43E:
        raise AssertionError(('unexpected diagnostic mapping', hex(l1), hex(pte)))
    print('MMU state: L1', hex(l1), 'PTE', hex(pte),
          '256 bytes ARM store/load OK')
""" + before_backup)
    after_restore = "    backup_result = dict(backup_at=hex(backup_at), metadata=hex(metadata),"
    assert source.count(after_restore) == 1
    source = source.replace(after_restore, """
    if bytes(u.mem_read(0xA064E600, 256)) != sentinel:
        raise AssertionError('diagnostic state modified by backup/restore')
    print('backup/restore preserved all 256 state bytes')
""" + after_restore)
    final_check = "    code = []"
    assert source.count(final_check) == 1
    source = source.replace(final_check, """
    if bytes(u.mem_read(0xA064E600, 256)) != sentinel:
        raise AssertionError('diagnostic state modified by CP15 roundtrip')
    print('CP15 context roundtrips preserved all 256 state bytes')
""" + final_check)
    # Do not silently run an uninstrumented harness after an upstream change.
    assert f"SHA = '{EXACT_SHA}'" in source
    namespace = {"__name__": "diag_mmu_audit", "__file__": str(source_path)}
    exec(compile(source, str(source_path), "exec"), namespace)
    result = namespace["check"](exact)
    print("MMU/backup/context controls passed; CP15 and fixture details in harness result")
    print("result keys:", ", ".join(sorted(result)))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
