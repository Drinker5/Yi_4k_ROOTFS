"""Offline Z16V13L Linux RPMsg half-bench. No USB, mounts or image writes."""

import argparse
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import struct
import unittest

from unicorn import (
    UC_ARCH_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE,
    UC_MODE_ARM, Uc, UcError,
)
from unicorn.arm_const import (
    UC_CPU_ARM_CORTEX_A9,
    UC_ARM_REG_CPSR, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0,
    UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP,
)

LINUX, RAM = 0x40008000, 0x41000000
RETURN, STACK = RAM, RAM + 0x3FF0
THREAD, TASK = RAM + 0x2000, RAM + 0x800
RPROC, VDEV, DRIVER, ARG = (RAM + n for n in (0x4000, 0x5010, 0x6000, 0x7000))
PEER_PROBE, PEER_CALLBACK = RAM + 4, RAM + 8
SHARED, IPC, TIMER = 0xDC000000, 0xE001C000, 0xE800B044
NBUF, BUF = 1024, 2048
NS, PEER, LOCAL = 53, 0x400, 0x401
CHANNEL_NAME = b"yi-boot-test"
LINKCTRL_NAME = b"AmbaRpdev_LinkCtrl".ljust(32, b"\0")
HEADER = struct.Struct("<IIIHH")
ARGS = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)
U32 = (1 << 32) - 1
TX, GET_TX_BUFFER, RPROC_IRQ = 0x402F3824, 0x402F3748, 0x402F3058
LINKCTRL_PROBE = 0x40020414
INITCALL_RPROC, INITCALL_RPMSG, INITCALL_PHY, INITCALL_LINKCTRL = (
    0x40549284, 0x40549288, 0x405492A8, 0x4054930C,
)
KERNEL_HASH = "d2a56ebe33f42866466b37b4a8ac29cf79a5c60c035ea776c431567ddeec1f7f"
SCRIPTS = {
    "etc/inittab": "0aa282933c06f9f5a3dc7abbb549ead8dcce553bd2cdc834c6f3ffbdfd40e222",
    "etc/init.d/rcS": "78c40f54f0dc04a6c17706c495ddc9053d9ad408af7d01838affcbbf38b1d280",
    "etc/init.d/S50service": "0dd298cfc873e34b7aab99903e9777ee35ec8607c45cbbfb6a1d989ebc6d661f",
}


def require(condition, detail):
    if not condition:
        raise AssertionError(detail)


def verified(path, digest):
    blob = path.read_bytes()
    if sha256(blob).hexdigest() != digest:
        raise ValueError(f"unexpected SHA-256: {path}")
    return blob


@lru_cache(maxsize=1)
def load_kernel(stage):
    """Keep immutable, hash-verified input; each Unicorn instance gets fresh RAM."""
    return verified(Path(stage) / "base-parts/_part_lnx.a9s", KERNEL_HASH)


class LinuxRpmsg:
    """Linux transport with an in-RAM virtio peer and an inert test endpoint."""

    def __init__(self, stage):
        image = load_kernel(stage)
        self.cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        self.cpu.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A9)
        for addr, size in ((LINUX, 0x5C0000), (RAM, 0x40000),
                           (SHARED, 0x450000), (IPC, 0x1000), (TIMER & ~0xFFF, 0x1000)):
            self.cpu.mem_map(addr, size)
        self.cpu.mem_write(LINUX, image)
        self.cpu.reg_write(UC_ARM_REG_CPSR, 0x13)  # SVC, not user mode
        self.heap = RAM + 0x8000
        self.mmio, self.registrations, self.irqs, self.work, self.rx = [], [], {}, [], []
        self.channel = None
        self.peer = PEER
        self.local = None
        self.peer_avail = [0, 0]
        self.phase = "initcalls"
        # The binary's percpu base pointer is runtime state. One CPU, no BOSS
        # spinlock peer; one synthetic task with thread_info at the stack base.
        self.w32(0x40557D40, RAM + 0x700)
        self.w32(THREAD + 0xC, TASK)
        self.w32(TASK + 4, THREAD)
        self.w32(TIMER, 0x12345678)  # profiling timer read; no real counter
        self.stubs = {
            # Driver/device core, DMA mask, workqueue initialization boundary.
            0x4026E450: self._register,
            0x4026C070: self._register,
            0x40014824: 1,
            0x402F1678: self._alloc_rproc,
            0x402F160C: 0,  # rproc_add: firmware discovery not emulated
            0x402F1128: 0,  # rproc_boot: peer modeled, no remote boot
            0x4026D510: 0,
            0x40020D4C: 0,
            0x4008379C: self._request_irq,
            0x4003F2B8: self._queue_work,
            0x400CE7E0: lambda size, *_: self._alloc(size),
            0x400CE95C: self._alloc_cache,
            0x402697F8: self._find_child,
            0x40269258: 0,  # dev_set_name
            0x4026AE9C: self._register_channel,
            PEER_PROBE: 0,
            PEER_CALLBACK: self._deliver,
            # Logging only. Copy, SG, vring, IDR and callback dispatch are ARM.
            0x40207A24: 0,
            0x4026A000: 0,
            0x4026A0A0: 0,
            0x4026A128: 0,
        }
        self.cpu.hook_add(UC_HOOK_CODE, self._stub)
        for entry in (0x4053BD2C, 0x402B1414, 0x4022C714, 0x402B0F9C):
            self.cpu.hook_add(UC_HOOK_CODE, self._forbidden, begin=entry, end=entry)
        self.cpu.hook_add(UC_HOOK_MEM_WRITE, self._mmio_write, begin=0xE0000000, end=U32)
        self.cpu.hook_add(UC_HOOK_MEM_READ, self._mmio_read, begin=0xE0000000, end=U32)
        self._early_init()
        self._start_transport()
        self.phase = "pre-S50service"

    def r16(self, addr):
        return struct.unpack("<H", self.cpu.mem_read(addr, 2))[0]

    def w16(self, addr, value):
        self.cpu.mem_write(addr, struct.pack("<H", value & 0xFFFF))

    def r32(self, addr):
        return struct.unpack("<I", self.cpu.mem_read(addr, 4))[0]

    def w32(self, addr, value):
        self.cpu.mem_write(addr, struct.pack("<I", value & U32))

    def _stub(self, cpu, pc, _size, _data):
        if pc not in self.stubs:
            return
        stub = self.stubs[pc]
        result = stub(*(cpu.reg_read(reg) for reg in ARGS)) if callable(stub) else stub
        cpu.reg_write(UC_ARM_REG_R0, result & U32)
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    def _forbidden(self, _cpu, pc, _size, _data):
        raise AssertionError(f"USB path executed at {pc:#x}")

    def _mmio_read(self, _cpu, _access, addr, size, _value, _data):
        require((addr, size) == (TIMER, 4), f"unexpected MMIO read: {addr:#x}/{size}")

    def _mmio_write(self, _cpu, _access, addr, size, value, _data):
        require((addr, size) in ((IPC + 0x4C, 4), (IPC + 0x50, 4)),
                f"unexpected MMIO write: {addr:#x}/{size}")
        allowed = (12, 13) if addr == IPC + 0x4C else (10, 11)
        require(value in allowed, f"unexpected IPC IRQ value: {value}")
        self.mmio.append((addr, value))

    def call(self, pc, *args, extra=()):
        self.cpu.reg_write(UC_ARM_REG_SP, STACK)
        self.cpu.reg_write(UC_ARM_REG_LR, RETURN)
        for i, value in enumerate(extra):
            self.w32(STACK + 4 * i, value)
        for reg, value in zip(ARGS, (*args, 0, 0, 0, 0)):
            self.cpu.reg_write(reg, value & U32)
        try:
            self.cpu.emu_start(pc, RETURN, count=500000)
        except UcError as exc:
            raise AssertionError(f"ARM entry {pc:#x}, pc={self.cpu.reg_read(UC_ARM_REG_PC):#x}: {exc}") from exc
        require(self.cpu.reg_read(UC_ARM_REG_PC) == RETURN,
                f"ARM entry {pc:#x} did not return (pc={self.cpu.reg_read(UC_ARM_REG_PC):#x})")
        n = self.cpu.reg_read(UC_ARM_REG_R0)
        return n if n < 1 << 31 else n - (1 << 32)

    def _stack_arg(self, i):
        return self.r32(self.cpu.reg_read(UC_ARM_REG_SP) + i * 4)

    def _alloc(self, size):
        ptr = self.heap
        self.heap += (size + 15) & ~15
        require(self.heap <= RAM + 0x40000, "fixture heap exhausted")
        return ptr

    def _alloc_cache(self, cache, _flags, *_):
        sizes = {1: 0x40, 2: 0x90, 3: 0x120, 4: 0x430}
        return self._alloc(sizes[cache])

    def _register(self, driver, *_):
        self.registrations.append(driver)
        return 0

    def _alloc_rproc(self, dev, _name, ops, _firmware):
        self.w32(RPROC + 0x20, ops)
        self.w32(RPROC + 0x28, dev)
        return RPROC

    def _request_irq(self, irq, handler, thread, _flags):
        require(not thread and irq not in self.irqs, "unexpected IRQ registration")
        self.irqs[irq] = handler, self._stack_arg(1)
        return 0

    def _queue_work(self, _cpu, _queue, work, _unused):
        self.work.append(work)
        return 1

    def _find_child(self, _parent, info, match, _unused):
        require(match == 0x402F48BC, "unexpected child lookup")
        if self.channel is None:
            return 0
        name = bytes(self.cpu.mem_read(info, 32))
        dst = self.r32(info + 36)
        if name == bytes(self.cpu.mem_read(self.channel + 0xE0, 32)) and dst == self.peer:
            return self.channel + 8
        return 0

    def _register_channel(self, dev, *_):
        require(self.channel is None, "more than one channel requested")
        self.channel = dev - 8
        return 0

    def _deliver(self, rpdev, payload, length, priv):
        require(rpdev == self.channel and priv == 0, "unexpected endpoint callback")
        self.rx.append((self._stack_arg(0), bytes(self.cpu.mem_read(payload, length))))
        return 0

    def _early_init(self):
        dev = self.r32(0x40545954)
        self.pdata = self.r32(dev + 0x58)
        require(bytes(self.cpu.mem_read(self.r32(dev), 10)) == b"c0_and_c1\0", "board")
        require(struct.unpack("<4I", self.cpu.mem_read(self.pdata + 0x0C, 16)) ==
                (76, 75, 77, 74), "IPC IRQs")
        require(self.r32(self.pdata + 0x20) == SHARED, "shared memory")
        require(self.r32(0x40557710) == SHARED, "PPM translation")
        self.shared_phys = self.r32(0x40557714) << 12
        # Model only the policy decision: do NOT call the built-in PHY init.
        require(self.r32(INITCALL_PHY) == 0x4053BD2C, "PHY initcall entry")
        for entry in (INITCALL_RPROC, INITCALL_RPMSG, INITCALL_LINKCTRL):
            require(self.call(self.r32(entry)) == 0, f"initcall at {entry:#x}")
        require(self.registrations == [0x40576F3C, 0x40577140, 0x40577180, 0x40557C3C],
                "selected early driver registrations")
        require(self.call(self.r32(0x40576F28), dev) == 0, "tambarella_rproc_probe")
        require(set(self.irqs) == {74, 75}, "RPMsg IRQ registration")

    def _start_transport(self):
        for slot, token in ((0x4059DC90, 1), (0x4059DC94, 2), (0x4059DC9C, 3), (0x4059FA58, 4)):
            self.w32(slot, token)
        # Use the board's generated resource table. The framework's
        # rproc_handle_vdev plumbing is represented by these object links.
        rsc = self.call(self.r32(self.pdata + 0x44), ARG)
        require(self.r32(ARG) == 0x58, "resource size")
        self.w32(RPROC + 0x194, rsc)
        self.w32(VDEV - 8, RPROC)
        self.w32(VDEV - 0x10 + 0x150, self.r32(rsc + 0x10) + 4)
        self.w32(VDEV + 0xF0, VDEV + 0xF0)
        self.w32(VDEV + 0xF4, VDEV + 0xF0)
        self.w32(VDEV + 0x4C, 0x40577180)
        self.w32(VDEV + 0xE8, 0x4042AD8C)
        self.w32(VDEV + 0xF8, 1)  # negotiated NS, no optional ring features
        self.rings = []
        for queue in range(2):
            da, align, n, _, _ = struct.unpack("<5I", self.cpu.mem_read(rsc + 0x30 + 20 * queue, 20))
            require((da, align, n) == (SHARED + (0x400000, 0x40A000)[queue], 4096, NBUF),
                    f"unexpected resource for vring {queue}")
            self.rings.append(da)
            for off, value in ((0x114, da), (0x118, n), (0x11C, da), (0x120, align),
                               (0x128, VDEV - 0x10)):
                self.w32(VDEV - 0x10 + 0x20 * queue + off, value)
        require(self.call(self.r32(0x405771C8), VDEV) == 0, "virtio RPMsg probe")
        self.vrp = self.r32(VDEV + 0xFC)
        require(self.r32(self.vrp + 0xC) == SHARED and self.r32(self.vrp + 0x10) == SHARED + 0x200000,
                "unexpected RPMsg data pools")
        require(self._avail_idx(0) == NBUF and self._avail_idx(1) == 0, "initial RX/TX buffers")

    def _avail(self, queue):
        return self.rings[queue] + 16 * NBUF

    def _used(self, queue):
        return (self._avail(queue) + 6 + 2 * NBUF + 4095) & ~4095

    def _avail_idx(self, queue):
        return self.r16(self._avail(queue) + 2)

    def _next_available(self, queue):
        cursor = self.peer_avail[queue]
        if cursor == self._avail_idx(queue):
            return None
        head = self.r16(self._avail(queue) + 4 + 2 * (cursor & (NBUF - 1)))
        require(head < NBUF, "bad avail head")
        phys, size, flags, _ = struct.unpack("<QIHH", self.cpu.mem_read(self.rings[queue] + 16 * head, 16))
        addr = phys - self.shared_phys + SHARED
        base = SHARED + queue * NBUF * BUF
        require(base <= addr < base + NBUF * BUF and (addr - base) % BUF == 0 and
                size <= BUF and flags == (2 if queue == 0 else 0), "unexpected descriptor")
        self.peer_avail[queue] = (cursor + 1) & 0xFFFF
        return head, addr, size

    def _used_entry(self, queue, head, size):
        used = self._used(queue)
        idx = self.r16(used + 2)
        self.cpu.mem_write(used + 4 + 8 * (idx & (NBUF - 1)), struct.pack("<II", head, size))
        self.w16(used + 2, idx + 1)

    def _irq(self, irq):
        handler, pdata = self.irqs[irq]
        require(handler == RPROC_IRQ and self.call(handler, irq, pdata) == 1, "IPC interrupt")
        while self.work:
            work = self.work.pop(0)
            self.call(self.r32(work + 0xC), work)

    def open_channel(self, *, peer=PEER, local=LOCAL, announcement=None):
        """Consume a peer NS create (synthetic by default) and bind the test driver."""
        if self.channel is not None:
            raise RuntimeError("channel already present")
        if not (0 <= peer < U32 and peer != NS and
                (local is None or 0 <= local < 0x7FFFFFFF and local != NS)):
            raise ValueError("invalid test endpoint address (53 is reserved for NS)")
        body = CHANNEL_NAME.ljust(32, b"\0") + struct.pack("<II", peer, 0)
        expected = HEADER.pack(peer, NS, 0, len(body), 0) + body
        if announcement is None:
            announcement = expected
        require(announcement == expected, "unexpected NS CREATE")
        require(not self.inject_frame(announcement), "NS CREATE reached application callback")
        require(self.channel is not None, "no channel created by target NS callback")
        self.peer = peer
        require(self.r32(self.channel + 0x104) == peer, "NS channel destination")
        require(self.r32(self.channel + 0x100) == U32, "NS channel did not request a dynamic source")
        if local is not None:
            self.w32(self.channel + 0x100, local)  # explicit test driver source before bind
        self.w32(self.channel + 8 + 0x44, DRIVER)
        self.w32(DRIVER + 0x40, PEER_PROBE)
        self.w32(DRIVER + 0x48, PEER_CALLBACK)
        require(self.call(self.r32(0x40577160), self.channel + 8) == 0, "RPMsg endpoint bind")
        self.local = self.r32(self.channel + 0x100)
        return self.local

    def _send_raw(self, payload, src, dst):
        self.cpu.mem_write(ARG, payload)
        return self.call(TX, self.channel, src, dst, ARG, extra=(len(payload), 0))

    def reply_to_announcement(self):
        """Model the test driver's reply using Linux TX, not the global LinkCtrl service."""
        if self.local is None:
            raise RuntimeError("no local endpoint")
        name = bytes(self.cpu.mem_read(self.channel + 0xE0, 32))
        return self._send_raw(name + struct.pack("<II", self.peer, 0), self.local, self.peer)

    def send(self, payload, *, buffer_available=True):
        """Queue exactly 16 bytes without waiting. Return 0 or a negative errno."""
        if len(payload) != 16:
            raise ValueError("expected a 16-byte payload")
        if self.local is None:
            return -19  # caller guard: no rpmsg_device to pass to the kernel
        if buffer_available:
            return self._send_raw(bytes(payload), self.local, self.peer)
        # Optional one-call peer fault for the paired harness, independent
        # of the unmodified get_tx_buffer path tested with a truly full ring.
        self.stubs[GET_TX_BUFFER] = 0
        try:
            return self._send_raw(bytes(payload), self.local, self.peer)
        finally:
            del self.stubs[GET_TX_BUFFER]

    def take_tx(self):
        """Read the next available Linux TX wire frame and return its descriptor as used."""
        desc = self._next_available(1)
        if desc is None:
            return None
        head, addr, size = desc
        frame = bytes(self.cpu.mem_read(addr, size))
        self._used_entry(1, head, size)
        return frame

    def _post_rx(self, frame):
        if not HEADER.size <= len(frame) <= BUF:
            raise ValueError("expected RPMsg header and up to 2032 bytes of data")
        desc = self._next_available(0)
        if desc is None:
            raise BufferError("no RX descriptor posted")
        head, addr, size = desc
        require(len(frame) <= size, "RX descriptor too small")
        self.cpu.mem_write(addr, frame)
        self._used_entry(0, head, len(frame))

    def inject_frame(self, frame):
        """Complete a posted RX buffer and raise the modeled IRQ. Return [(src, payload)]."""
        before = len(self.rx)
        self._post_rx(frame)
        self._irq(74)  # work for notifyid 0 (the first/RX vring here)
        return self.rx[before:]

    def receive(self, payload, *, src=None, dst=None):
        """Inject 16 bytes from the peer; optional wire addresses override channel defaults."""
        if len(payload) != 16:
            raise ValueError("expected a 16-byte payload")
        if dst is None and self.local is None:
            raise RuntimeError("no local endpoint; provide an explicit wire destination")
        return self.inject_frame(HEADER.pack(
            self.peer if src is None else src, self.local if dst is None else dst, 0, 16, 0
        ) + bytes(payload))


class Tests(unittest.TestCase):
    def setUp(self):
        self.b = LinuxRpmsg(self.stage)
        self.payload = struct.pack("<4s4sQ", b"YIB1", b"RDY!", 0x1020304050607080)
        self.init_mmio = self.b.mmio[:]
        self.b.mmio.clear()

    def test_selected_init_before_userspace(self):
        self.assertEqual(self.b.phase, "pre-S50service")
        tree = Path(self.stage) / "base-tree"
        files = {path: verified(tree / path, digest).decode() for path, digest in SCRIPTS.items()}
        self.assertIn("::sysinit:/etc/init.d/rcS", files["etc/inittab"])
        self.assertIn("for i in /etc/init.d/S??*", files["etc/init.d/rcS"])
        s50 = files["etc/init.d/S50service"]
        self.assertLess(s50.index("mount -t ambafs c: /tmp/SD0"), s50.index("/usr/bin/ipcbind -b"))
        self.assertEqual(self.init_mmio, [(IPC + 0x4C, 13)])

    def test_tx_wire_frame_and_notify(self):
        local = self.b.open_channel()
        self.assertEqual(local, 0x401)
        self.b.mmio.clear()
        self.assertEqual(self.b.send(self.payload), 0)
        self.assertEqual(self.b.take_tx(), HEADER.pack(local, PEER, 0, 16, 0) + self.payload)
        self.assertIsNone(self.b.take_tx())
        self.assertEqual(self.b.mmio, [(IPC + 0x4C, 12)])

    def test_rx_irq_delivery_reposts_buffer(self):
        local = self.b.open_channel()
        self.b.mmio.clear()
        before = self.b._avail_idx(0)
        self.assertEqual(self.b.receive(self.payload, dst=local), [(PEER, self.payload)])
        self.assertEqual(self.b._avail_idx(0), before + 1)
        self.assertEqual(self.b.mmio, [(IPC + 0x50, 10), (IPC + 0x4C, 13)])

    def test_rx_needs_completion_and_right_dispatch(self):
        local = self.b.open_channel()
        self.b._irq(74)
        self.assertEqual(self.b.rx, [])
        self.b._post_rx(HEADER.pack(PEER, local, 0, 16, 0) + self.payload)
        self.assertEqual(self.b.rx, [])
        self.b._irq(75)
        self.assertEqual(self.b.rx, [])
        self.b._irq(74)
        self.assertEqual(self.b.rx, [(PEER, self.payload)])

    def test_no_channel_and_no_endpoint(self):
        self.assertEqual(self.b.send(self.payload), -19)
        self.assertIsNone(self.b.take_tx())
        self.assertEqual(self.b.mmio, [])
        self.assertEqual(self.b.receive(self.payload, dst=0x400), [])
        self.assertEqual(self.b._avail_idx(0), NBUF + 1)
        self.assertEqual(self.b.open_channel(local=None), 0x400)
        self.assertEqual(self.b.receive(self.payload, dst=0x402), [])
        self.assertEqual(self.b.receive(self.payload), [(PEER, self.payload)])

    def test_channel_exists_but_destination_unspecified(self):
        local = self.b.open_channel()
        self.b.mmio.clear()
        self.assertEqual(self.b._send_raw(self.payload, local, U32), -22)
        self.assertIsNone(self.b.take_tx())
        self.assertEqual(self.b.mmio, [])

    def test_explicit_addresses_and_ns_reservation(self):
        with self.assertRaises(ValueError):
            self.b.open_channel(local=NS)
        with self.assertRaises(ValueError):
            self.b.open_channel(peer=NS)
        self.assertEqual(self.b.open_channel(peer=0x405, local=0x502), 0x502)
        self.assertEqual(self.b.send(self.payload), 0)
        self.assertEqual(self.b.take_tx(), HEADER.pack(0x502, 0x405, 0, 16, 0) + self.payload)
        self.assertEqual(self.b.receive(self.payload), [(0x405, self.payload)])

    def test_nowait_real_buffer_exhaustion_and_reuse(self):
        self.b.open_channel()
        self.b.mmio.clear()
        for _ in range(NBUF):
            self.assertEqual(self.b.send(self.payload), 0)
        self.assertEqual(self.b.send(self.payload), -12)
        self.assertEqual(self.b._avail_idx(1), NBUF)
        self.assertEqual(len(self.b.mmio), NBUF)
        # Real wait path, deterministic scheduler boundary: the modeled
        # sleep expires without the peer completing any TX descriptors.
        waits, result = [], []
        self.b.stubs[0x403FEE00] = lambda ticks, *_: waits.append(ticks) or 0

        def capture(cpu, _pc, _size, _data):
            result.append(cpu.reg_read(UC_ARM_REG_R0) & U32)

        self.b.cpu.mem_write(self.b.channel + 0xE0, LINKCTRL_NAME)
        self.b.cpu.hook_add(UC_HOOK_CODE, capture, begin=0x4002047C, end=0x4002047C)
        self.assertEqual(self.b.call(LINKCTRL_PROBE, self.b.channel), 0)
        self.assertEqual(waits, [1500])
        self.assertEqual(result, [-512 & U32])
        self.assertEqual(self.b._avail_idx(1), NBUF)
        self.assertEqual(len(self.b.mmio), NBUF)
        self.assertEqual(self.b.take_tx()[HEADER.size:], self.payload)
        self.assertEqual(self.b.send(self.payload), 0)
        self.assertEqual(self.b._avail_idx(1), NBUF + 1)

    def test_linkctrl_namespace_probe_puts_control_frame_on_wire(self):
        local = self.b.open_channel()
        self.b.cpu.mem_write(self.b.channel + 0xE0, LINKCTRL_NAME)
        self.assertEqual(self.b.call(LINKCTRL_PROBE, self.b.channel), 0)
        self.assertEqual(
            self.b.take_tx(), HEADER.pack(local, PEER, 0, 40, 0) +
            LINKCTRL_NAME + struct.pack("<II", PEER, 0),
        )
        self.assertEqual(self.b.rx, [])

    def test_queued_is_not_notification_or_delivery(self):
        self.b.open_channel()
        self.b.mmio.clear()
        self.b.w16(self.b._used(1), 1)  # VRING_USED_F_NO_NOTIFY, set by modeled peer
        self.assertEqual(self.b.send(self.payload), 0)
        self.assertEqual(self.b.mmio, [])
        self.assertEqual(self.b.rx, [])
        self.assertEqual(self.b.take_tx()[HEADER.size:], self.payload)

    def test_one_call_buffer_fault_leaves_queue_unchanged(self):
        self.b.open_channel()
        self.b.mmio.clear()
        self.assertEqual(self.b.send(self.payload, buffer_available=False), -12)
        self.assertIsNone(self.b.take_tx())
        self.assertEqual(self.b.mmio, [])
        self.assertEqual(self.b.send(self.payload), 0)
        self.assertEqual(self.b.take_tx()[HEADER.size:], self.payload)

    def test_transport_is_not_generation_validation(self):
        self.b.open_channel()
        hello1 = struct.pack("<4s4sQ", b"YIB1", b"HELO", 1)
        hello2 = struct.pack("<4s4sQ", b"YIB1", b"HELO", 2)
        for payload in (hello1, hello2, hello1):
            self.assertEqual(self.b.receive(payload), [(PEER, payload)])
        self.assertEqual(self.b.receive(hello1, src=PEER + 5), [(PEER + 5, hello1)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=Path, help="directory with base-parts and base-tree")
    Tests.stage = parser.parse_args().stage
    unittest.main(argv=[__file__], verbosity=2)
