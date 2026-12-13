"""Offline execution of callback C and native SD reinitialization.

Controller IRQs, responses, power, clocks and ThreadX waits are fixtures.
The finite script is not a full SD card or DMA/storage model. Channel setup
is preconfigured, not executed. No persistence or cache flush is demonstrated.
"""
from hashlib import sha256
from importlib import import_module
from pathlib import Path
import sys
import unittest

from unicorn import UC_HOOK_MEM_WRITE
from unicorn.arm_const import (
    UC_ARM_REG_C1_C0_2, UC_ARM_REG_FPEXC, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1,
)

sd = import_module("test-sd-status")
CALLBACK, INIT, INIT_RETURN = 0xA0330148, 0xA048D928, 0xA048D864
COMPLETED = 0xA1B05000
POWER, SET_CLOCK, GET_CLOCK = 0xA1B06000, 0xA1B06004, 0xA1B06008
NEW_RCA = 0x5678
# Test-only 128-bit SDHCI R2 payloads; not read from a real card.
CID = 0x0353445445535431323456789ABC0100
CSD_V2 = 0x400E00325B590000EDC97F800A404000
SCR = bytes.fromhex("0205000000000000")


class Bench(sd.SD):
    def __init__(self, firmware, bad_echo=False, lose_cmd13=False, fail_retry=False):
        super().__init__(firmware)
        # RTOS memory routines use NEON; model enabled coprocessor state.
        self.u.reg_write(UC_ARM_REG_C1_C0_2, 0xF << 20)
        self.u.reg_write(UC_ARM_REG_FPEXC, 1 << 30)
        self.bad_echo = bad_echo
        self.lose_cmd13 = lose_cmd13
        self.fail_retry = fail_retry
        self.calls, self.writes, self.events = [], [], []
        self.active_cmd = None
        self.init_pending = False
        prefix = [(24, 0x345)] * 3 + [(0, 0), (5, 0), (0, 0), (8, 0x1AA)]
        if bad_echo:
            prefix += [(0, 0)]
        prefix += [(55, 0), (41, 0)] * 3
        prefix += [(55, 0), (41, 0x51FF8000)] * 3
        prefix += [(2, 0), (3, 0), (9, NEW_RCA << 16),
                   (7, NEW_RCA << 16), (13, NEW_RCA << 16)]
        if not lose_cmd13:
            prefix += [(55, NEW_RCA << 16), (42, 0),
                       (55, NEW_RCA << 16), (6, 2), (16, 512),
                       (6, 1), (17, 0)] + [(18, 0x4000)] * 3
            prefix += [(55, NEW_RCA << 16), (51, 0)]
            prefix += [(24, 0x345)] * (3 if fail_retry else 1)
        self.expected_commands = prefix
        self.put(0xA078B180, 2)
        self.put(self.card + 0x5C, POWER)
        self.put(self.card + 0x350, SET_CLOCK)
        self.put(self.card + 0x34C, GET_CLOCK)
        self.put(self.card + 0x74, 24000000)
        self.u.hook_add(UC_HOOK_MEM_WRITE, self.observe_card,
                        begin=self.card + 0xB6, end=self.card + 0xB6)
        self.u.hook_add(UC_HOOK_MEM_WRITE, self.observe_rca,
                        begin=self.req + 0x34, end=self.req + 0x35)

    def observe_card(self, u, access, addr, size, value, data):
        before = u.mem_read(self.card + 0xB6, 1)[0]
        self.writes.append((u.reg_read(UC_ARM_REG_PC), value, size))
        self.events.append(("initialized", u.reg_read(UC_ARM_REG_PC), value, size, before))

    def observe_rca(self, u, access, addr, size, value, data):
        self.events.append(("rca", addr, size, value, u.reg_read(UC_ARM_REG_PC)))

    def read_mmio(self, u, access, addr, size, value, data):
        super().read_mmio(u, access, addr, size, value, data)
        if addr == self.port + sd.RESP and self.active_cmd in (13, 41, 55):
            self.events.append(("response-read", self.active_cmd, self.get(addr),
                                u.reg_read(UC_ARM_REG_PC)))

    def hook(self, u, pc, size, data):
        if pc == sd.WRITE:
            p = u.reg_read(UC_ARM_REG_R1)
            event = ("write", u.reg_read(UC_ARM_REG_R0),
                     tuple(self.get(p + 4*i) for i in range(3)))
            self.calls.append(event)
            self.events.append(event)
        elif pc == 0xA048D87C:
            event = ("write-return", u.reg_read(UC_ARM_REG_R0))
            self.calls.append(event)
            self.events.append(event)
        elif pc == INIT:
            self.calls.append(("init", u.reg_read(UC_ARM_REG_R0)))
            self.events.append(self.calls[-1])
            self.init_pending = True
        elif pc == INIT_RETURN and self.init_pending:
            event = ("init-return", u.reg_read(UC_ARM_REG_R0))
            self.calls.append(event)
            self.events.append(event)
            self.init_pending = False
        elif pc == 0xA033016C:
            event = ("wrapper-return", u.reg_read(UC_ARM_REG_R0))
            self.calls.append(event)
            self.events.append(event)
        elif pc in (POWER, SET_CLOCK, GET_CLOCK, 0xA03BC320):
            if pc != 0xA03BC320:
                self.events.append(("boundary", pc, u.reg_read(UC_ARM_REG_R0),
                                    u.reg_read(UC_ARM_REG_R1)))
            self.ret(24000000 if pc == GET_CLOCK else 0)
            return
        timeouts = self.timeouts
        super().hook(u, pc, size, data)
        if self.timeouts != timeouts:
            self.events.append(("timeout",))

    def write_mmio(self, u, access, addr, size, value, data):
        if addr == self.port + sd.CMD and size == 4:
            cmd = (value >> 24) & 63
            n = len(self.trace)
            arg = self.get(self.port + sd.ARG)
            if n >= len(self.expected_commands) or (cmd, arg) != self.expected_commands[n]:
                raise AssertionError(f"unexpected command #{n}: CMD{cmd} argument {arg:#x}")
            self.active_cmd = cmd
            self.events.append(("cmd", cmd, arg))
            self.irq_sequence = (() if self.lose_cmd13 and cmd == 13 else
                                 (0x208000,) if n < 3 or
                                 (self.fail_retry and cmd == 24) else (1, 2))
            self.default_r1 = {8: 0x1AB if self.bad_echo else 0x1AA,
                               3: NEW_RCA << 16, 13: 0x900,
                               55: 0x920 if arg else 0x120,
                               41: 0xC0FF8000}.get(cmd, 0)
            if cmd in (13, 41, 55):
                self.events.append(("response-offered", cmd, self.default_r1))
        super().write_mmio(u, access, addr, size, value, data)
        if addr == self.port + sd.CMD and size == 4:
            if cmd in (2, 9):
                # The native R2 accessor reconstructs the response by shifting
                # SDHCI's four response words left eight bits.
                r2 = (CID if cmd == 2 else CSD_V2) >> 8
                for i in range(4):
                    self.put(self.port + sd.RESP + 4*i, (r2 >> (32*i)) & 0xFFFFFFFF)
            elif cmd == 51:
                # Card-to-host data at the native request buffer, not a sector.
                self.u.mem_write(self.get(self.req + 0x24), SCR)

    def callback(self):
        self.put(sd.STACK, COMPLETED)
        self.put(COMPLETED, 0xDEADBEEF)
        result = self.run(CALLBACK, 0x10302, sd.BUFFER, 0x345, 1)
        if len(self.trace) != len(self.expected_commands):
            raise AssertionError("command script ended prematurely")
        return result


class Reinit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = (Path(sys.argv[1]) / "_part_lrtos.a9s").read_bytes()
        if sha256(cls.image).hexdigest() != "c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141":
            raise ValueError("unexpected RTOS")

    def check_reinit(self, bad_echo):
        b = Bench(self.image, bad_echo=bad_echo)
        result = b.callback()
        self.assertEqual((result, b.get(COMPLETED)), (0, 1))
        req = ("write", 0, (1, 0x345, sd.BUFFER))
        self.assertEqual(b.calls, [req, ("write-return", 0xFFFFFFFE), ("init", 0),
                                   ("init-return", 0), req, ("write-return", 0),
                                   ("wrapper-return", 0)])
        cmds = [(e[1], e[2]) for e in b.events if e[0] == "cmd"]
        self.assertEqual(cmds[:3], [(24, 0x345)] * 3)
        self.assertEqual([x for x in cmds if x[0] == 24], [(24, 0x345)] * 4)
        self.assertEqual([x for x in cmds if x[0] == 13], [(13, NEW_RCA << 16)])
        self.assertEqual(cmds[-1], (24, 0x345))
        self.assertNotEqual(NEW_RCA, 0x1234)
        self.assertEqual(b.get(b.req + 0x34) & 0xFFFF, NEW_RCA)
        self.assertEqual(b.writes, [(0xA048C5B8, 1, 1)])
        self.assertEqual(b.u.mem_read(b.card + 0xB6, 1)[0], 1)
        events = b.events
        self.assertIn(("response-read", 41, 0xC0FF8000, 0xA04938D0), events)
        self.assertIn(("response-read", 13, 0x900, 0xA04938D0), events)
        self.assertIn(("response-offered", 55, 0x120), events)
        self.assertIn(("response-offered", 55, 0x920), events)
        self.assertFalse(any(e[:2] == ("response-read", 55) for e in events))
        boundaries = [e for e in events if e[0] == "boundary"]
        self.assertEqual([(e[1], e[2], e[3]) for e in boundaries[:2]],
                         [(POWER, 0, 0), (POWER, 0, 21)])
        self.assertEqual([e[2] for e in boundaries if e[1] == SET_CLOCK],
                         [24000000, 25000000, 0])
        self.assertEqual(sum(e[1] == GET_CLOCK for e in boundaries), 3)
        cmd3 = events.index(("cmd", 3, 0))
        cmd2 = events.index(("cmd", 2, 0))
        ocr = events.index(("response-read", 41, 0xC0FF8000, 0xA04938D0))
        rca = next(i for i, e in enumerate(events)
                   if e[0] == "rca" and e[3] == NEW_RCA and i > cmd3)
        select = events.index(("cmd", 7, NEW_RCA << 16))
        status = events.index(("cmd", 13, NEW_RCA << 16))
        initialized = events.index(("initialized", 0xA048C5B8, 1, 1, 0))
        driver_entries = [i for i, e in enumerate(events) if e == req]
        final_write = events.index(("cmd", 24, 0x345), status)
        self.assertEqual(len(driver_entries), 2)
        self.assertTrue(ocr < cmd2 < cmd3 < rca < select < status < initialized
                        < driver_entries[1] < final_write)
        cmd8 = cmds.index((8, 0x1AA))
        if bad_echo:
            self.assertEqual(cmds[cmd8 + 1], (0, 0))
        else:
            self.assertEqual(cmds[cmd8 + 1], (55, 0))

    def test_native_reinit(self):
        self.check_reinit(False)

    def test_bad_echo_can_fallback(self):
        self.check_reinit(True)

    def test_lost_cmd13_completion(self):
        b = Bench(self.image, lose_cmd13=True)
        self.assertEqual((b.callback(), b.get(COMPLETED)), (0xFFFFFFFF, 0))
        req = ("write", 0, (1, 0x345, sd.BUFFER))
        self.assertEqual(b.calls, [req, ("write-return", 0xFFFFFFFE), ("init", 0),
                                   ("init-return", 0xFFFFFFFF), req,
                                   ("write-return", 0xFFFFFFF8),
                                   ("wrapper-return", 0xFFFFFFF8)])
        self.assertEqual([x for x in b.trace if x[0] == 24], [(24, 0x345, 1)] * 3)
        self.assertEqual([x for x in b.trace if x[0] == 13], [(13, NEW_RCA << 16, 0)])
        self.assertFalse(any(value == 1 for _, value, _ in b.writes))
        self.assertEqual(b.u.mem_read(b.card + 0xB6, 1)[0], 0)
        events = b.events
        cmd3 = events.index(("cmd", 3, 0))
        rca = next(i for i, e in enumerate(events)
                   if e[0] == "rca" and e[3] == NEW_RCA and i > cmd3)
        select = events.index(("cmd", 7, NEW_RCA << 16))
        status = events.index(("cmd", 13, NEW_RCA << 16))
        timeout = events.index(("timeout",))
        init_return = events.index(("init-return", 0xFFFFFFFF))
        entries = [i for i, e in enumerate(events) if e == req]
        self.assertEqual(len(entries), 2)
        self.assertTrue(cmd3 < rca < select < status < timeout < init_return < entries[1])
        self.assertEqual(b.timeouts, 1)
        self.assertEqual((b.pending, b.interrupt_status, b.init_pending), (False, 0, False))
        power = [e[2:] for e in events if e[:2] == ("boundary", POWER)]
        self.assertEqual(power, [(0, 0), (0, 21), (0, 0)])

    def test_retry_write_crc_failure_after_successful_init(self):
        b = Bench(self.image, fail_retry=True)
        self.assertEqual((b.callback(), b.get(COMPLETED)), (0xFFFFFFFF, 0))
        req = ("write", 0, (1, 0x345, sd.BUFFER))
        self.assertEqual(b.calls, [req, ("write-return", 0xFFFFFFFE), ("init", 0),
                                   ("init-return", 0), req,
                                   ("write-return", 0xFFFFFFFE),
                                   ("wrapper-return", 0xFFFFFFFE)])
        self.assertEqual([x for x in b.trace if x[0] == 24], [(24, 0x345, 1)] * 6)
        self.assertEqual([x for x in b.trace if x[0] == 13], [(13, NEW_RCA << 16, 0)])
        self.assertEqual(b.writes, [(0xA048C5B8, 1, 1)])
        self.assertEqual(b.u.mem_read(b.card + 0xB6, 1)[0], 1)
        events = b.events
        status = events.index(("cmd", 13, NEW_RCA << 16))
        initialized = events.index(("initialized", 0xA048C5B8, 1, 1, 0))
        returned = events.index(("init-return", 0))
        entries = [i for i, e in enumerate(events) if e == req]
        self.assertEqual(len(entries), 2)
        retry_cmds = [i for i, e in enumerate(events) if e == ("cmd", 24, 0x345)
                      and i > entries[1]]
        self.assertEqual(len(retry_cmds), 3)
        self.assertTrue(status < initialized < returned < entries[1] < retry_cmds[0])
        self.assertEqual(b.timeouts, 0)

    def test_unexpected_command_rejected(self):
        b = Bench(self.image)
        b.expected_commands[0] = (25, 0x345)
        with self.assertRaisesRegex(AssertionError, "unexpected command #0"):
            b.callback()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: test-sd-reinit.py base-parts [-v]")
    unittest.main(argv=[sys.argv[0], *sys.argv[2:]])
