"""Observe one stock asynchronous MSC WRITE(10) with the offline SD model.

USBX fixtures, task scheduling, and SD MMIO/IRQ are modeled. No card I/O,
durability, or drain proof. --events emits one verified JSON line per case;
use a unittest case name to select just one run.
"""
from importlib import import_module
import json
import sys
import unittest
from unittest.mock import patch

from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE

msc = import_module("test-msc-transfer")
sd = import_module("test-sd-status")

STORE_RESULT = msc.STORE + 0x124
UNSET = 0xDEADBEEF
LUN, DRIVE, CHANNEL, LBA, BLOCKS = 0, 2, 0, 7, 1
MSC_WRITE = 0xA022F230
WORKER, BACKEND_CALL, WORKER_STOP = 0xA04BF9D4, 0xA04B48E0, 0xA04BFA68
QUEUE_RETURN, COMPLETE_RETURN = 0xA04BFEE4, 0xA04BFA64
C_PATH = (0xA0330148, 0xA048D7D4)


class MscObserver(msc.TransferBench):
    def reset_cpu(self):
        # Select the stock ARM core before the inherited bench maps memory.
        new_cpu = msc.usb.Uc

        def cortex_a9(*args):
            cpu = new_cpu(*args)
            cpu.ctl_set_cpu_model(sd.UC_CPU_ARM_CORTEX_A9)
            return cpu

        with patch.object(msc.usb, "Uc", cortex_a9):
            super().reset_cpu()

    def setUp(self):
        self.observing = False
        super().setUp()
        # Run the real event-set path so SD IRQs update the SD event group.
        del self.stubs[0xA03BC4E8]
        self.events = []
        self.c_hits = []
        self.word(STORE_RESULT, UNSET)
        # Preserve the MSC fixture's adapter and replace its synthetic backing
        # write with the stock callback for media drive 2 (SD channel 0).
        self.cpu.mem_write(0xA1A49841 + LUN, bytes((DRIVE,)))
        self.word(0xA1A498A4 + DRIVE * 0x6C, 1)
        self.word(0xA1A49720, MSC_WRITE)
        self.assertNotIn(MSC_WRITE, self.stubs)
        self.assertNotIn(sd.WRITE, self.stubs)

        model = self.sd = sd.SD(self.rtos, slot=CHANNEL)
        # Move the existing model's initial registers and minimal RAM state
        # to the same CPU that executes the USB command and worker.
        for page in (*sd.PORTS, 0xF0002000):
            self.cpu.mem_map(page, 0x1000)
        for addr, length in (
            (model.port + sd.PRESENT, 4), (model.port + sd.CLOCK, 4),
            (model.card, 4), (model.card + 0xB4, 3), (model.req + 0x34, 4),
            (0xA06F22A0, 4), (0xA1A3A4B8, 4),
        ):
            self.cpu.mem_write(addr, bytes(model.u.mem_read(addr, length)))
        model.u = self.cpu
        self.cpu.hook_add(UC_HOOK_CODE, model.hook)
        self.cpu.hook_add(UC_HOOK_MEM_READ, model.read_mmio,
                          begin=model.port, end=model.port + 0xFFF)
        self.cpu.hook_add(UC_HOOK_MEM_WRITE, model.write_mmio,
                          begin=model.port, end=model.port + 0xFFF)
        self.cpu.hook_add(UC_HOOK_MEM_WRITE, self.result_store,
                          begin=STORE_RESULT, end=STORE_RESULT + 3)
        self.observing = True

    def record(self, name, pc, **fields):
        self.events.append(dict(seq=len(self.events) + 1, event=name, pc=pc,
                                work_flags=self.flags[msc.WRITE_EVENT],
                                worker_result=self.read(STORE_RESULT), **fields))

    def result_store(self, cpu, access, addr, size, value, data):
        self.assertEqual((addr, size), (STORE_RESULT, 4))
        self.record("result-store", cpu.reg_read(sd.UC_ARM_REG_PC), value=value)

    def hook(self, cpu, pc, size, data):
        if not self.observing:
            super().hook(cpu, pc, size, data)
            return
        if pc in C_PATH:
            self.c_hits.append(pc)
            self.fail(f"unexpected C: callback path at {pc:#x}")
        if pc in (msc.CARD_WRITE, msc.CARD_READ):
            self.fail(f"unexpected synthetic backing I/O at {pc:#x}")

        reg = cpu.reg_read
        if pc == QUEUE_RETURN:
            self.assertEqual(reg(sd.UC_ARM_REG_R0), 0)
            lun, buf, blocks, lba = (self.read(msc.STORE + off)
                                     for off in (0x114, 0x118, 0x11C, 0x120))
            self.assertEqual((lun, buf, lba, blocks), (LUN, msc.STAGING, LBA, BLOCKS))
            self.assertEqual(cpu.mem_read(buf, 512), msc.BLOCK)
            self.record("queued", pc, lun=lun, lba=lba, blocks=blocks)
        elif pc == MSC_WRITE:
            drive, buf, lba, blocks = (reg(r) for r in sd.RS)
            self.assertTrue(self.locked)
            self.assertEqual((drive, buf, lba, blocks), (DRIVE, msc.STAGING, LBA, BLOCKS))
            self.record("msc-write", pc, drive=drive, lba=lba, blocks=blocks)
        elif pc == sd.WRITE:
            channel, req, _, _ = (reg(r) for r in sd.RS)
            blocks, lba, buf = (self.read(req + offset) for offset in (0, 4, 8))
            self.assertEqual((channel, blocks, lba, buf), (CHANNEL, BLOCKS, LBA, msc.STAGING))
            self.assertEqual(cpu.mem_read(buf, 512), msc.BLOCK)
            self.record("sd-write", pc, channel=channel, lba=lba, blocks=blocks)
        elif pc == sd.WAIT and self.sd.pending:
            channel, mask, option, timeout = (reg(r) for r in sd.RS)
            self.assertEqual((channel, mask, option, timeout), (CHANNEL, 3, 3, 2000))
            command, lba, mode = self.sd.trace[-1]
            self.record("sd-wait", pc, channel=channel, command=command, lba=lba,
                        transfer_mode=mode, mask=mask)
        elif pc == 0xA022F25C:
            self.record("sd-return", pc, status=reg(sd.UC_ARM_REG_R0))
        elif pc == 0xA04BFA48:
            self.record("adapter-return", pc, status=reg(sd.UC_ARM_REG_R0))
        elif pc == COMPLETE_RETURN:
            self.assertEqual(reg(sd.UC_ARM_REG_R0), 0)
            self.record("worker-complete", pc)

        endpoint = pc == 0xA04B13AC and reg(sd.UC_ARM_REG_R0) == msc.EP_IN + 0x44
        csw = endpoint and reg(sd.UC_ARM_REG_R1) == 13
        super().hook(cpu, pc, size, data)
        if csw:
            self.check_status(0)
            self.record("csw", pc, tag=self.tag, status=self.csw[-1], residue=0)

    def run_worker(self, attempts):
        cpu = self.cpu
        main = cpu.context_save()
        self.call(WORKER, msc.CLASS, stop=BACKEND_CALL, stack=msc.usb.STACK - 0x20000)
        self.assertTrue(self.locked)
        self.assertEqual(self.sd.trace, [])
        self.assertEqual((self.flags[msc.WRITE_EVENT], self.read(STORE_RESULT)), (0, UNSET))
        self.record("pre-sd-cut", BACKEND_CALL)

        entry = BACKEND_CALL
        for completed in range(attempts + 1):
            cpu.emu_start(entry, WORKER_STOP, count=200000)
            pc = cpu.reg_read(sd.UC_ARM_REG_PC)
            if not self.sd.pending:
                self.assertEqual(pc, WORKER_STOP)
                self.assertEqual(completed, attempts)
                break
            self.assertLess(completed, attempts)
            self.assertEqual(pc, sd.WAIT)
            self.assertEqual(self.flags[msc.WRITE_EVENT], 0)
            self.assertEqual(self.read(STORE_RESULT), UNSET)
            ctx = cpu.context_save()
            self.sd.pending = False
            self.sd.waits.pop()  # the stock wait will run again after IRQ
            for irq in self.sd.irq_sequence:
                self.sd.interrupt_status |= irq
                self.sd.begin(sd.IRQ_FUN[CHANNEL], (), stack=sd.STACK - 0x800)
                self.assertEqual(cpu.reg_read(sd.UC_ARM_REG_PC), sd.RETURN)
                self.assertEqual(self.sd.interrupt_status, 0)
                self.sd.irq_calls += 1
            cpu.context_restore(ctx)
            entry = sd.WAIT
        cpu.context_restore(main)

    def check_write(self, error):
        self.sd.irq_sequence = (0x208000,) if error else (1, 2)
        attempts, result = (3, 0xFF) if error else (1, 0)
        self.command(msc.WRITE)
        self.assertEqual(self.trace, ["queued", "status"])
        self.assertEqual(self.sd.trace, [])
        self.assertEqual(self.flags[msc.WRITE_EVENT], 0x10)
        self.assertEqual(self.read(STORE_RESULT), UNSET)
        self.run_worker(attempts)
        self.assertEqual(self.trace, ["queued", "status"])
        self.check_status(0)
        self.assertEqual(self.c_hits, [])
        self.assertEqual(self.sd.trace, [(24, LBA, 1)] * attempts)
        self.assertEqual(self.sd.waits, [(CHANNEL, 3, 3, 2000)] * attempts)
        self.assertEqual(self.sd.irq_calls, attempts * len(self.sd.irq_sequence))
        self.assertEqual((self.sd.timeouts, self.sd.response_reads), (0, []))
        self.assertEqual([x["event"] for x in self.events],
                         ["queued", "csw", "pre-sd-cut", "msc-write", "sd-write"]
                         + ["sd-wait"] * attempts
                         + ["sd-return", "adapter-return", "result-store", "worker-complete"])
        self.assertEqual([x["work_flags"] for x in self.events],
                         [0x10, 0x10] + [0] * (len(self.events) - 3) + [1])
        self.assertTrue(all(x["worker_result"] == UNSET for x in self.events[:-1]))
        driver, adapter, stored, complete = self.events[-4:]
        self.assertEqual(driver["status"], 0xFFFFFFFE if error else 0)
        self.assertEqual(adapter["status"], result)
        self.assertEqual(stored["pc"], 0xA04BFAE0 if error else 0xA04BFA4C)
        self.assertEqual(stored["value"], result)
        self.assertEqual(complete["worker_result"], result)
        self.assertEqual(self.read(STORE_RESULT), result)
        self.assertEqual(self.flags[msc.WRITE_EVENT], 1)
        if "--events" in sys.argv:
            print(json.dumps(dict(schema="msc-sd-observation-v1",
                                  scenario="crc" if error else "success",
                                  c_callback_hits=len(self.c_hits), events=self.events),
                             separators=(",", ":")))

    def test_write_success(self):
        self.check_write(False)

    def test_write_crc(self):
        self.check_write(True)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: test-sd-msc-observer.py base-parts [--events] [-v] [test]")
    unittest.main(argv=[sys.argv[0], *[a for a in sys.argv[2:] if a != "--events"]])
