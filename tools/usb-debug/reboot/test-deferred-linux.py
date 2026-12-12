"""19ж: run selected Z16V13L ARM paths in RAM, not a Linux/RTOS boot."""

import argparse
from hashlib import sha256
from pathlib import Path
import struct
import unittest

from elftools.elf.elffile import ELFFile
from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UC_MODE_ARM, Uc, UcError
from unicorn.arm_const import (
    UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1,
    UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP,
)

LINUX, RTOS, MOD = 0x40008000, 0xA0100000, 0x41100000
RETURN, STACK = 0x41000000, 0x4100FFF0
PDEV, PHY, NODE = 0x41010000, 0x41011000, 0x41012000
DEV_DRIVER, OCP, SELECT = 0x40574EF8, 0xE001B00C, 0xE8170088
REGS = (0xE8170050, OCP, SELECT)
U32 = (1 << 32) - 1
ARGS = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)
HASHES = {
    "_part_lnx.a9s": "d2a56ebe33f42866466b37b4a8ac29cf79a5c60c035ea776c431567ddeec1f7f",
    "_part_lrtos.a9s": "c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141",
    "_part_fdt.a9s": "3c0ecea9d98f0f60051811bbf58a41ab049f73335b53eafb70cedf9a28454e9f",
    "ambarella_udc.ko": "52fa226e897cbe7e454116220558841cb719215d936c9154ab3c35c27e629608",
}


def verify(path):
    data = path.read_bytes()
    if sha256(data).hexdigest() != HASHES[path.name]:
        raise ValueError(f"unexpected SHA-256: {path}")
    return data


def fdt_nodes(blob):
    """Read the pinned read-only FDT's nodes and properties."""
    cursor, strings = struct.unpack_from(">2I", blob, 8)
    path, nodes = [], {}
    while True:
        token, = struct.unpack_from(">I", blob, cursor)
        cursor += 4
        if token == 1:
            end = blob.index(b"\0", cursor)
            path.append(blob[cursor:end].decode())
            cursor = (end + 4) & ~3
            nodes["/".join(path)] = {}
        elif token == 2:
            path.pop()
        elif token == 3:
            count, name = struct.unpack_from(">2I", blob, cursor)
            cursor += 8
            end = blob.index(b"\0", strings + name)
            nodes["/".join(path)][blob[strings + name:end].decode()] = blob[cursor:cursor + count]
            cursor = (cursor + count + 3) & ~3
        elif token == 9:
            return nodes
        elif token != 4:
            raise ValueError(f"unknown FDT token {token}")


class Bench(unittest.TestCase):
    def setUp(self):
        self.cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        for addr, size, data in (
            (LINUX, 0x5C0000, self.linux), (RTOS, 0x728000, self.rtos),
            (RETURN, 0x20000, b""), (MOD, 0x10000, self.udc_text),
            (0xA1445000, 0x1000, b""),
            (0xA1796000, 0x2000, b""), (0xA17E0000, 0x1000, b""),
            (0xE001B000, 0x1000, b""), (0xE8170000, 0x1000, b""),
            (0xE0003000, 0x1000, b""), (0xE001C000, 0x1000, b""),
            (0xE8009000, 0x1000, b""),
            (0xE8010000, 0x1000, b""), (0xE8011000, 0x1000, b""),
        ):
            self.cpu.mem_map(addr, size)
            if data:
                self.cpu.mem_write(addr, data)
        self.stubs, self.jumps, self.calls, self.mmio = {}, {}, [], []
        self.cpu.hook_add(UC_HOOK_CODE, self.code)
        self.cpu.hook_add(UC_HOOK_MEM_WRITE, self.store, begin=0xE0000000, end=0xEFFFFFFF)

    def word(self, addr, value):
        self.cpu.mem_write(addr, struct.pack("<I", value & U32))

    def read(self, addr):
        return struct.unpack("<I", self.cpu.mem_read(addr, 4))[0]

    def store(self, cpu, access, addr, size, value, data):
        self.mmio.append((addr, size, value))

    def code(self, cpu, addr, size, data):
        # A .ko callsite stub replaces the unrelocated BL itself. All other
        # stubs intercept a callee whose caller has already set LR.
        module_callsite = MOD <= addr < MOD + len(self.udc_text)
        if addr in self.jumps:
            if module_callsite:
                cpu.reg_write(UC_ARM_REG_LR, addr + 4)
            cpu.reg_write(UC_ARM_REG_PC, self.jumps[addr])
        elif addr in self.stubs:
            args = [cpu.reg_read(reg) for reg in ARGS]
            self.calls.append((addr, args))
            stub = self.stubs[addr]
            result = stub(*args) if callable(stub) else stub
            cpu.reg_write(UC_ARM_REG_R0, result & U32)
            cpu.reg_write(UC_ARM_REG_PC, addr + 4 if module_callsite else cpu.reg_read(UC_ARM_REG_LR))

    def call(self, addr, *args, extra=()):
        self.cpu.reg_write(UC_ARM_REG_SP, STACK)
        self.cpu.reg_write(UC_ARM_REG_LR, RETURN)
        for i, value in enumerate(extra):
            self.word(STACK + 4 * i, value)
        for reg, value in zip(ARGS, (*args, 0, 0, 0, 0)):
            self.cpu.reg_write(reg, value & U32)
        self.cpu.emu_start(addr, RETURN, count=5000)
        self.assertEqual(self.cpu.reg_read(UC_ARM_REG_PC), RETURN)
        value = self.cpu.reg_read(UC_ARM_REG_R0)
        return value if value < (1 << 31) else value - (1 << 32)

    def called(self, addr):
        return [args for pc, args in self.calls if pc == addr]

    def test_target_phy_pins_and_shared_phandle(self):
        phy = self.dt["/rct@70170000/usbphy@70170050"]
        pins = self.dt["/apb@70000000/pinctrl@70009000/uhc0@0"]
        self.assertEqual(phy["pinctrl-names"], b"default\0")
        self.assertEqual(phy["pinctrl-0"], pins["phandle"])
        self.assertEqual(struct.unpack(">4I", pins["amb,pinmux-ids"]), (0x1007, 0x1009, 0x1060, 0x1061))
        for name, irq in (("udc@60006000", 4), ("ehci@60018000", 73)):
            node = self.dt["/ahb@60000000/" + name]
            self.assertEqual(node["amb,usbphy"], phy["phandle"])
            self.assertEqual(struct.unpack(">2I", node["interrupts"]), (irq, 4))

    def test_phy_registration_is_before_binding(self):
        # Compare stock initcall with skipping it. driver_register (including
        # bus match/default pinctrl) is deliberately not simulated here.
        self.stubs[0x4026E450] = 0
        self.assertEqual(self.call(0x4053BD2C), 0)
        self.assertEqual(self.called(0x4026E450)[0][0], DEV_DRIVER)
        self.calls.clear()
        self.stubs[0x4053BD2C] = 0  # hypothetical policy: skip early registration
        self.assertEqual(self.call(0x4053BD2C), 0)
        self.assertFalse(self.called(0x4026E450))
        self.assertEqual(self.mmio, [])

    def test_phy_default_pin_group_changes_gpio_mux(self):
        controller = self.dt["/apb@70000000/pinctrl@70009000"]
        self.assertNotIn(b"iomux", controller["reg-names"].split(b"\0"))
        state = self.dt["/apb@70000000/pinctrl@70009000/uhc0@0"]
        pins = struct.unpack(">4I", state["amb,pinmux-ids"])
        # Model the parsed group as produced by amb_pinctrl_parse_group.
        self.word(PDEV + 0x3C, NODE)
        for offset, value in ((8, 0xE8009000), (0x14, 0xE8010000)):
            self.word(PDEV + offset, value)
        self.word(NODE + 4, NODE + 0x40)
        self.word(NODE + 8, len(pins))
        self.word(NODE + 12, NODE + 0x60)
        for i, pin in enumerate(pins):
            self.word(NODE + 0x40 + 4 * i, pin & 0xFFF)
        self.cpu.mem_write(NODE + 0x60, bytes(pin >> 12 for pin in pins))
        self.stubs[0x40226B6C] = PDEV
        self.assertEqual(self.call(0x4022C714, PHY, 0, 0), 0)
        self.assertEqual(len(self.mmio), 8)
        self.assertEqual(self.mmio[0], (0xE8009018, 4, 0x80))
        self.assertEqual(self.read(0xE8009018), 0x280)
        self.assertEqual(self.read(0xE8010018), 3)

    def phy_probe_stubs(self, missing):
        state = self.dt["/rct@70170000/usbphy@70170050"]

        def property_u32(node, name, out, count):
            prop = bytes(self.cpu.mem_read(name, 32)).split(b"\0")[0].decode()
            return_val = state.get(prop)
            if return_val is None:
                return -22
            self.word(out, int.from_bytes(return_val, "big"))
            return 0

        self.stubs.update({
            0x40272414: lambda dev, n, *_: PHY if n == 0x84 else PHY + 0x100,
            0x402B1018: lambda dev, i, *_: 0 if i == missing else REGS[i],
            0x402EA598: property_u32, 0x402EA09C: 0, 0x40231724: -2,
            0x4001D520: 0, 0x4012D51C: NODE, 0x4026D510: 0, 0x402B0B4C: 0,
            0x4026D2C8: PHY,
        })

    def test_stock_probe_writes_before_publication(self):
        self.phy_probe_stubs(None)
        self.word(OCP, 0x2004)
        self.word(SELECT, 0x60)
        self.assertEqual(self.call(0x402B1414, PDEV), 0)
        self.assertEqual(self.mmio, [
            (OCP, 4, 4), (OCP, 4, 4),  # OCP polarity specified in DTB
            (OCP, 4, 4), (OCP, 4, 4), (0xE0003024, 4, 1),
            (0xE000302C, 4, 1), (SELECT, 4, 0x40),
        ])
        self.assertTrue(self.called(0x402B0B4C))

    def test_no_primary_mapping_means_no_phy_publication(self):
        self.phy_probe_stubs(0)
        self.assertEqual(self.call(0x402B1414, PDEV), -6)
        self.assertFalse(self.called(0x402B0B4C))
        self.assertEqual(self.mmio, [])

    def test_missing_second_mapping_is_not_a_defer_strategy(self):
        self.phy_probe_stubs(1)
        self.assertEqual(self.call(0x402B1414, PDEV), 0)
        self.assertTrue(self.called(0x402B0B4C))
        self.word(PDEV + 0x44, DEV_DRIVER)
        with self.assertRaisesRegex(UcError, "Invalid memory write"):
            self.call(0x4026FA04, PDEV)

    def test_udc_converts_deferred_phy_to_enxio(self):
        syscalls = {
            0x2640: 0, 0x2650: PHY, 0x2670: NODE, 0x2690: REGS[0],
            0x26AC: NODE, 0x26CC: SELECT, 0x26E4: 4, 0x2704: 0, 0x2B8C: 0,
        }
        self.assertEqual(self.udc_rels[0x2728], "devm_usb_get_phy_by_phandle")
        self.assertEqual(self.udc_rels[0x2A4C], "boss_set_irq_owner")
        self.stubs.update({MOD + pc: val for pc, val in syscalls.items()})
        self.jumps[MOD + 0x2728] = 0x402B07B8
        self.word(PDEV + 0xB4, NODE)
        self.word(0x40557D40, PDEV + 0x200)
        self.word(0x40574EDC, 0x40574EDC)  # usb_phy list, empty
        self.stubs.update({
            0x402EA224: NODE, 0x40271EA4: PHY + 0xF00,
            0x400522E4: 0, 0x400523CC: 0, 0x402729F8: 0,
        })
        self.assertEqual(self.call(0x402B07B8, PDEV + 0x10, NODE, 0), -517)
        self.assertEqual(self.call(MOD + 0x260C, PDEV), -6)
        self.assertEqual(self.called(MOD + 0x2B8C)[0][2], (-517) & U32)
        self.assertEqual(self.mmio, [])

    def test_platform_driver_probe_without_bound_device_is_one_shot(self):
        driver, private = PDEV, NODE
        self.word(driver + 0x4C, private)
        self.word(private + 0x24, private + 0x24)  # no device bound
        self.stubs.update({0x4026E450: 0, 0x4026E6B4: 0, 0x400522E4: 0, 0x400523CC: 0})
        self.assertEqual(self.udc_init_rels[0x10], "platform_driver_probe")
        self.assertEqual(self.call(0x40270264, driver, MOD + 0x260C), -19)
        self.assertEqual(self.read(driver), 0)
        self.assertEqual(self.read(driver + 0x30), 0x4026F864)
        self.assertTrue(self.called(0x4026E6B4))

    def test_restore_with_saved_driver_replays_but_unbound_does_not(self):
        self.word(OCP, 0x44)
        self.word(SELECT, 0x60)
        self.stubs[0x4026D2C8] = PHY
        self.assertEqual(self.call(0x4026FA04, PDEV), 0)
        self.assertEqual(self.mmio, [])
        self.word(PDEV + 0x44, DEV_DRIVER)  # saved driver pointer in a legacy image
        for off, value in ((0x54, OCP), (0x5C, SELECT), (0x7C, 4), (0x80, 0x40)):
            self.word(PHY + off, value)
        self.assertEqual(self.call(0x4026FA04, PDEV), 0)
        self.assertEqual(self.mmio, [(OCP, 4, 4), (SELECT, 4, 0x40)])

    def test_hiber_header_check_is_not_build_identity(self):
        self.stubs[0xA02A70EC] = 0
        self.word(PDEV + 0x3F4, 5)
        self.word(PDEV + 0x3F8, 3)
        self.assertEqual(self.call(0xA03C5730, PDEV), -1)
        self.word(PDEV + 0x3F0, 0x19531110)
        self.assertEqual(self.call(0xA03C5730, PDEV), 0)
        self.word(PDEV + 0x3F8, 5)
        self.assertEqual(self.call(0xA03C5730, PDEV), -1)

    def test_rtos_cold_branch_avoids_both_restore_paths(self):
        self.stubs.update({
            0xA0484F80: 0, 0xA04A3BD4: 0, 0xA02A70EC: 0, 0xA03C78E4: 0,
            0xA03BC4AC: 0, 0xA04A1E24: 0, 0xA03C71A8: 0, 0xA03C7764: 0,
            0xA03BC4E8: 0, 0xA03CD86C: 0, 0xA048E63C: 0, 0xA0484F84: 0,
        })
        self.word(0x4059BA0C, 1)  # Linux noresume flag does not affect the RTOS worker
        for retained, restore in ((0, 0xA03C71A8), (1, 0xA03C7764)):
            self.stubs[0xA04A1E24] = retained
            self.call(0xA03CEC94)
            self.assertTrue(self.called(restore))
            self.assertFalse(self.called(0xA0484F84))
            self.calls.clear()
        self.jumps[0xA03CED08] = 0xA03CED70  # model only: refuse both old contexts
        self.call(0xA03CEC94)
        self.assertFalse(self.called(0xA03C71A8) or self.called(0xA03C7764))
        self.assertEqual(self.called(0xA0484F84)[0][:2], [1, 4])
        self.assertTrue(self.called(0xA03BC4E8))

    def test_linkctrl_namespace_send_is_not_ready_ack(self):
        sent = []

        def copy(dst, src, count, _):
            self.cpu.mem_write(dst, bytes(self.cpu.mem_read(src, count)))
            return dst

        def send(dev, src, dst, payload):
            sp = self.cpu.reg_read(UC_ARM_REG_SP)
            count = self.read(sp)
            sent.append((dev, src, dst, self.read(sp + 4), bytes(self.cpu.mem_read(payload, count))))
            return -12

        self.stubs.update({0x401F4040: copy, 0x402F3824: send})
        name = b"AmbaRpdev_LinkCtrl".ljust(32, b"\0")
        self.cpu.mem_write(PDEV + 0xE0, name)
        self.word(PDEV + 0x100, 0x400)
        self.word(PDEV + 0x104, 0x401)
        self.assertEqual(self.call(0x40020414, PDEV), 0)
        self.assertEqual(sent, [(PDEV, 0x400, 0x401, 1, name + struct.pack("<2I", 0x401, 0))])
        self.assertEqual(self.mmio, [])

    def test_rproc_kick_uses_target_board_data_not_usb_irq(self):
        dev = self.read(0x40545954)
        name, pdata = self.read(dev), self.read(dev + 0x58)
        self.assertEqual(bytes(self.cpu.mem_read(name, 10)), b"c0_and_c1\0")
        self.assertEqual(struct.unpack("<4I", self.cpu.mem_read(pdata + 0xC, 16)), (76, 75, 77, 74))
        self.word(PDEV + 0x1C, pdata)
        self.call(0x402F2F30, PDEV, 0)
        self.call(0x402F2F30, PDEV, 1)
        self.assertEqual(self.mmio, [(0xE001C04C, 4, 13), (0xE001C04C, 4, 12)])

    def test_rpmsg_transport_nowait_can_return_no_buffer(self):
        self.stubs.update({0x402F4BE4: 0, 0x402F3748: 0})
        self.word(PDEV, NODE)
        self.assertEqual(self.call(0x402F3824, PDEV, 0x400, 0x401, PHY, extra=(12, 0)), -12)
        self.assertEqual(self.mmio, [])

    def test_rtos_linkctrl_namespace_wait_has_no_deadline(self):
        # Drive only the RTOS namespace registration callback. The lower-level
        # lookup, transmit and event waits are boundaries of this test.
        def wait(*args):
            self.assertEqual(self.read(self.cpu.reg_read(UC_ARM_REG_SP)), U32)
            return 0

        self.stubs.update({0xA03C97C4: NODE, 0xA03C95C0: 0, 0xA03BC4AC: wait})
        self.word(0xA17979BC, 0)  # cold path
        self.assertEqual(self.call(0xA03C982C, PDEV, PHY), 0)
        self.assertEqual(self.called(0xA03C95C0)[0][2], 0x35)
        self.assertEqual(self.called(0xA03BC4AC)[0][:3], [PDEV, 1, 3])
        self.assertEqual(self.mmio, [])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=Path, help="directory with base-parts and base-tree")
    args = parser.parse_args()
    parts = args.stage / "base-parts"
    Bench.linux = verify(parts / "_part_lnx.a9s")
    Bench.rtos = verify(parts / "_part_lrtos.a9s")
    Bench.dt = fdt_nodes(verify(parts / "_part_fdt.a9s"))
    module, = (args.stage / "base-tree/lib/modules").rglob("ambarella_udc.ko")
    verify(module)
    with module.open("rb") as stream:
        elf = ELFFile(stream)
        Bench.udc_text = elf.get_section_by_name(".text").data()
        symbols = elf.get_section_by_name(".symtab")
        for section, attr in ((".rel.text", "udc_rels"), (".rel.init.text", "udc_init_rels")):
            relocs = elf.get_section_by_name(section)
            setattr(Bench, attr, {
                r["r_offset"]: symbols.get_symbol(r["r_info_sym"]).name for r in relocs.iter_relocations()
            })
    unittest.main(argv=[__file__], verbosity=2)
