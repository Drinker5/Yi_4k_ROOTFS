#!/usr/bin/env python3
"""Bounded libusb host test for bulk-UVC on dummy_hcd in an isolated Linux guest.

This intentionally has no discovery fallback: every run needs VID/PID, bus,
port path, explicit dummy_hcd and no-passthrough confirmations, and a guest
whose visible USB host controllers all bind to dummy_hcd. It never detaches a
driver. It pins `libusb_ref_device`, opens that object, and checks
`libusb_get_device(handle)` plus sysfs devnum/path before transfers; it does not
reopen a device by name. This cannot protect against privileged host-kernel
reconfiguration outside the isolated guest.
"""
import argparse
import ctypes
import ctypes.util
import os
import pathlib
import stat
import sys
import tempfile
import time
from unittest.mock import patch

FRAME_BYTES = 160 * 120 * 2
PROBE_BYTES = 26
YI_INTERVAL = 2_000_000
BIT_RATE = FRAME_BYTES * 5 * 8
LIBUSB_ERROR_PIPE = -9
LIBUSB_ERROR_NOT_FOUND = -5
USBFS_MAJOR = 189
USBFS_MINOR_STRIDE = 128


def make_device_number(major, minor):
    makedev = getattr(os, "makedev", None)
    if makedev:
        return makedev(major, minor)
    return ((major & 0xFFF) << 8) | (minor & 0xFF) | \
           ((minor & ~0xFF) << 12) | ((major & ~0xFFF) << 32)
LIBUSB_ENDPOINT_IN = 0x80
LIBUSB_TRANSFER_TYPE_MASK = 0x03
LIBUSB_TRANSFER_TYPE_BULK = 0x02
LIBUSB_CLASS_VIDEO = 0x0E
LIBUSB_SUBCLASS_VS = 0x02
YUY2_GUID = bytes.fromhex("5955593200001000800000aa00389b71")
SYSFS_USB = pathlib.Path("/sys/bus/usb/devices")
SYSFS_DEVICES = pathlib.Path("/sys/devices")


class SkipTest(Exception):
    pass


class IdentityChanged(RuntimeError):
    pass


class SysfsTargetAbsent(IdentityChanged):
    pass


class DeviceDescriptor(ctypes.Structure):
    _fields_ = [
        ("bLength", ctypes.c_uint8), ("bDescriptorType", ctypes.c_uint8),
        ("bcdUSB", ctypes.c_uint16), ("bDeviceClass", ctypes.c_uint8),
        ("bDeviceSubClass", ctypes.c_uint8), ("bDeviceProtocol", ctypes.c_uint8),
        ("bMaxPacketSize0", ctypes.c_uint8), ("idVendor", ctypes.c_uint16),
        ("idProduct", ctypes.c_uint16), ("bcdDevice", ctypes.c_uint16),
        ("iManufacturer", ctypes.c_uint8), ("iProduct", ctypes.c_uint8),
        ("iSerialNumber", ctypes.c_uint8), ("bNumConfigurations", ctypes.c_uint8),
    ]


class LibUSB:
    def __init__(self):
        name = ctypes.util.find_library("usb-1.0")
        if not name:
            raise RuntimeError("libusb-1.0 missing; device test is unavailable")
        self.lib = ctypes.CDLL(name)
        p = ctypes.c_void_p
        L = self.lib
        L.libusb_init.argtypes = [ctypes.POINTER(p)]
        L.libusb_init.restype = ctypes.c_int
        L.libusb_exit.argtypes = [p]
        L.libusb_exit.restype = None
        L.libusb_get_device_list.argtypes = [p, ctypes.POINTER(ctypes.POINTER(p))]
        L.libusb_get_device_list.restype = ctypes.c_ssize_t
        L.libusb_free_device_list.argtypes = [ctypes.POINTER(p), ctypes.c_int]
        L.libusb_free_device_list.restype = None
        L.libusb_get_device_descriptor.argtypes = [p, ctypes.POINTER(DeviceDescriptor)]
        L.libusb_get_device_descriptor.restype = ctypes.c_int
        L.libusb_get_bus_number.argtypes = [p]
        L.libusb_get_bus_number.restype = ctypes.c_uint8
        L.libusb_get_port_numbers.argtypes = [p, ctypes.POINTER(ctypes.c_uint8), ctypes.c_int]
        L.libusb_get_port_numbers.restype = ctypes.c_int
        L.libusb_get_device_address.argtypes = [p]
        L.libusb_get_device_address.restype = ctypes.c_uint8
        L.libusb_close.argtypes = [p]
        L.libusb_close.restype = None
        L.libusb_get_device.argtypes = [p]
        L.libusb_get_device.restype = p
        configure_wrap_api(L)
        L.libusb_control_transfer.argtypes = [
            p, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint16, ctypes.c_uint16,
            ctypes.POINTER(ctypes.c_uint8), ctypes.c_uint16, ctypes.c_uint,
        ]
        L.libusb_control_transfer.restype = ctypes.c_int
        L.libusb_get_configuration.argtypes = [p, ctypes.POINTER(ctypes.c_int)]
        L.libusb_get_configuration.restype = ctypes.c_int
        L.libusb_claim_interface.argtypes = [p, ctypes.c_int]
        L.libusb_claim_interface.restype = ctypes.c_int
        L.libusb_release_interface.argtypes = [p, ctypes.c_int]
        L.libusb_release_interface.restype = ctypes.c_int
        L.libusb_set_interface_alt_setting.argtypes = [p, ctypes.c_int, ctypes.c_int]
        L.libusb_set_interface_alt_setting.restype = ctypes.c_int
        L.libusb_kernel_driver_active.argtypes = [p, ctypes.c_int]
        L.libusb_kernel_driver_active.restype = ctypes.c_int
        L.libusb_bulk_transfer.argtypes = [
            p, ctypes.c_ubyte, ctypes.POINTER(ctypes.c_ubyte), ctypes.c_int,
            ctypes.POINTER(ctypes.c_int), ctypes.c_uint,
        ]
        L.libusb_bulk_transfer.restype = ctypes.c_int
        self.ctx = p()
        self.check(L.libusb_init(ctypes.byref(self.ctx)), "libusb_init")

    @staticmethod
    def check(code, op):
        if code < 0:
            raise RuntimeError("%s failed (libusb %d)" % (op, code))

    def devices(self):
        array = ctypes.POINTER(ctypes.c_void_p)()
        count = self.lib.libusb_get_device_list(self.ctx, ctypes.byref(array))
        if count < 0:
            self.check(count, "enumerate")
        try:
            yield from (array[i] for i in range(count))
        finally:
            self.lib.libusb_free_device_list(array, 1)

    def close(self):
        self.lib.libusb_exit(self.ctx)


def configure_wrap_api(lib):
    try:
        wrap = lib.libusb_wrap_sys_device
    except AttributeError as exc:
        raise RuntimeError("libusb_wrap_sys_device unavailable; refusing name-based fallback") from exc
    wrap.argtypes = [ctypes.c_void_p, ctypes.c_ssize_t,
                     ctypes.POINTER(ctypes.c_void_p)]
    wrap.restype = ctypes.c_int
    return wrap


def parse_path(text):
    try:
        parts = [int(x, 10) for x in text.split(".")]
        if not parts or any(x < 1 or x > 255 for x in parts):
            raise ValueError()
        return parts
    except ValueError:
        raise argparse.ArgumentTypeError("port path must be dot-separated numbers, e.g. 2.3")


def target_device(usb, args):
    for dev in usb.devices():
        desc = DeviceDescriptor()
        if usb.lib.libusb_get_device_descriptor(dev, ctypes.byref(desc)) < 0:
            raise RuntimeError("libusb_get_device_descriptor failed; target not classified")
        if desc.idVendor != args.vid or desc.idProduct != args.pid:
            continue
        if usb.lib.libusb_get_bus_number(dev) != args.bus:
            continue
        path = (ctypes.c_uint8 * 8)()
        n = usb.lib.libusb_get_port_numbers(dev, path, len(path))
        if n < 0:
            raise RuntimeError("libusb_get_port_numbers failed; target not classified")
        if n == len(args.port_path) and list(path[:n]) == args.port_path:
            identity = {
                "bus": int(usb.lib.libusb_get_bus_number(dev)),
                "ports": tuple(path[:n]),
                "address": int(usb.lib.libusb_get_device_address(dev)),
            }
            if identity["address"] == 0:
                raise RuntimeError("libusb target has unassigned device address")
            identity["vid"] = desc.idVendor
            identity["pid"] = desc.idProduct
            return desc, identity
    return None, None


def attest_dummy_topology(args, libusb_identity, root=SYSFS_USB,
                          devices_root=SYSFS_DEVICES, platform=sys.platform):
    """Attest the exact libusb bus/port/address against the current sysfs node."""
    if not platform.startswith("linux"):
        raise RuntimeError("device access requires Linux dummy_hcd; platform is %s" %
                           platform)
    if not getattr(args, "confirm_isolated_guest", False):
        raise RuntimeError("device access requires isolated guest/no-USB-passthrough confirmation")
    attest_guest_usb_controllers(root, devices_root)
    name = "%d-%s" % (args.bus, ".".join(map(str, args.port_path)))
    entry = pathlib.Path(root) / name
    if not entry.is_symlink():
        if not entry.exists():
            raise SysfsTargetAbsent("exact USB sysfs target is absent")
        raise RuntimeError("sysfs topology missing or not a USB device symlink: %s" % entry)
    try:
        resolved = entry.resolve(strict=True)
    except FileNotFoundError as exc:
        raise SysfsTargetAbsent("exact USB sysfs target disappeared during attestation") from exc
    try:
        resolved.relative_to(pathlib.Path(devices_root).resolve(strict=True))
    except ValueError:
        raise RuntimeError("USB sysfs device is outside /sys/devices")
    attrs = {}
    for key in ("busnum", "devpath", "devnum", "idVendor", "idProduct", "speed"):
        try:
            attrs[key] = (entry / key).read_text(encoding="ascii").strip()
        except OSError as exc:
            raise RuntimeError("cannot read USB sysfs %s: %s" % (key, exc))
    # Walk from the selected device toward its root hub/controller. The first
    # non-hub driver is the host controller, not an arbitrary ancestor further up.
    driver = controller_driver(resolved)
    attrs["sysfs_path"] = str(resolved)
    attrs["controller_driver"] = driver
    attrs = validate_topology(args, attrs, driver, libusb_identity)
    attrs["pin"] = PinnedSysfs(entry, attrs)
    return attrs


class PinnedSysfs:
    """Keep the original sysfs kobject directory inode alive until close."""
    KEYS = ("busnum", "devpath", "devnum", "idVendor", "idProduct", "speed")

    def __init__(self, entry, attrs, *, open_fn=os.open, fstat_fn=os.fstat,
                 stat_fn=os.stat, close_fn=os.close, read_attrs=None, opath=None):
        self.entry = pathlib.Path(entry)
        self.path = self.entry.resolve(strict=True)
        self._fstat = fstat_fn
        self._stat = stat_fn
        self._close = close_fn
        self._read_attrs = read_attrs or self._read
        flags = opath if opath is not None else getattr(os, "O_PATH", 0)
        if not flags:
            raise RuntimeError("Linux O_PATH is required to pin sysfs identity")
        flags |= getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_CLOEXEC", 0)
        self.fd = open_fn(str(self.path), flags)
        try:
            held = self._fstat(self.fd)
            self.st_dev, self.st_ino = held.st_dev, held.st_ino
            self.snapshot = {key: attrs[key] for key in self.KEYS}
            self.snapshot["sysfs_path"] = str(self.path)
            self.verify_current()
        except Exception:
            self.close()
            raise

    def _read(self, key):
        return (self.path / key).read_text(encoding="ascii").strip()

    def token(self, identity):
        return (identity["bus"], tuple(identity["ports"]), identity["address"],
                self.snapshot["devnum"], self.st_dev, self.st_ino,
                self.snapshot["sysfs_path"])

    def usbfs_rdev(self):
        flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0)
        fd = os.open("dev", flags, dir_fd=self.fd)
        try:
            value = os.read(fd, 64).decode("ascii").strip()
        finally:
            os.close(fd)
        try:
            major, minor = (int(part, 10) for part in value.split(":", 1))
        except (ValueError, TypeError) as exc:
            raise RuntimeError("pinned sysfs dev attribute is malformed") from exc
        return make_device_number(major, minor)

    def verify_current(self):
        try:
            current_path = self.entry.resolve(strict=True)
            current_stat = self._stat(str(self.entry))
            held_stat = self._fstat(self.fd)
            current = {key: self._read_attrs(key) for key in self.KEYS}
        except FileNotFoundError as exc:
            raise IdentityChanged("sysfs identity disappeared: %s" % exc) from exc
        except OSError as exc:
            raise RuntimeError("sysfs identity cannot be verified: %s" % exc) from exc
        if str(current_path) != self.snapshot["sysfs_path"]:
            raise IdentityChanged("sysfs link now names a different path")
        if ((held_stat.st_dev, held_stat.st_ino) != (self.st_dev, self.st_ino)
                or (current_stat.st_dev, current_stat.st_ino) != (self.st_dev, self.st_ino)):
            raise IdentityChanged("sysfs path/inode no longer matches pinned generation")
        for key, value in self.snapshot.items():
            if key in self.KEYS and current[key].lower() != value.lower():
                raise IdentityChanged("sysfs %s changed" % key)
        return True

    def is_current(self):
        try:
            self.verify_current()
            return True
        except IdentityChanged:
            return False

    def close(self):
        fd = getattr(self, "fd", None)
        if fd is not None:
            self.fd = None
            self._close(fd)


def controller_driver(device_path):
    for parent in pathlib.Path(device_path).parents:
        link = parent / "driver"
        if link.is_symlink():
            found = link.resolve(strict=True).name
            if found != "hub":
                return found
    return None


def attest_guest_usb_controllers(root=SYSFS_USB, devices_root=SYSFS_DEVICES):
    """Reject guest-visible physical/forwarded USB host controllers."""
    roots = [p for p in pathlib.Path(root).glob("usb[0-9]*") if p.is_symlink()]
    devices_path = pathlib.Path(devices_root).resolve(strict=True)
    drivers = []
    for hub in roots:
        resolved = hub.resolve(strict=True)
        try:
            resolved.relative_to(devices_path)
        except ValueError:
            raise RuntimeError("USB root hub is outside /sys/devices")
        drivers.append(controller_driver(resolved))
    validate_guest_controllers(drivers)


def validate_guest_controllers(drivers):
    if not drivers:
        raise RuntimeError("no USB root hubs in guest sysfs")
    if any(driver != "dummy_hcd" for driver in drivers):
        raise RuntimeError("guest exposes non-dummy USB controller(s): %r" % drivers)


def validate_topology(args, attrs, driver, libusb_identity):
    expected = {
        "busnum": str(args.bus),
        "devpath": ".".join(map(str, args.port_path)),
        "idVendor": "%04x" % args.vid,
        "idProduct": "%04x" % args.pid,
    }
    if libusb_identity is not None:
        expected["devnum"] = str(libusb_identity["address"])
    for key, value in expected.items():
        if attrs[key].lower() != value.lower():
            raise RuntimeError("sysfs %s mismatch: expected %s, got %s" %
                               (key, value, attrs[key]))
    if libusb_identity is not None and (libusb_identity["bus"] != args.bus or
            tuple(libusb_identity["ports"]) != tuple(args.port_path)):
        raise RuntimeError("libusb target instance bus/port chain changed")
    if driver != "dummy_hcd":
        raise RuntimeError("selected USB topology controller is %r, not dummy_hcd" %
                           driver)
    if attrs["speed"] != "480":
        raise RuntimeError("dummy UVC fixture must enumerate at high speed (480 Mbps), got %s" %
                           attrs["speed"])
    return attrs


def control(usb, handle, request_type, request, value, index, size, timeout,
            live=None):
    if live:
        live()
    data = (ctypes.c_uint8 * max(size, 1))()
    n = usb.lib.libusb_control_transfer(
        handle, request_type, request, value, index, data, size, timeout)
    if live:
        live()
    if n < 0:
        return n, b""
    return n, bytes(data[:n])


def inspect_config(cfg):
    # Walk all descriptor boundaries; locate an alt-0 VideoStreaming interface
    # with a bulk IN endpoint, rejecting malformed lengths.
    if len(cfg) < 9 or cfg[0] != 9 or cfg[1] != 2:
        raise RuntimeError("configuration descriptor identity/length invalid")
    if int.from_bytes(cfg[2:4], "little") != len(cfg):
        raise RuntimeError("configuration total length mismatch")
    current = None
    candidates = []
    current_format = False
    current_frame = False
    i = 0
    while i < len(cfg):
        if i + 2 > len(cfg) or cfg[i] < 2 or i + cfg[i] > len(cfg):
            raise RuntimeError("malformed configuration descriptor at offset %d" % i)
        length, dtype = cfg[i], cfg[i + 1]
        d = cfg[i:i + length]
        if dtype == 4 and length >= 9:
            current = (d[2], d[3], d[5], d[6])
            current_format = False
            current_frame = False
        elif dtype == 0x24 and current and current[2] == LIBUSB_CLASS_VIDEO:
            if d[2] == 4:
                current_format = (length == 27 and d[3] == 1 and d[4] == 1
                                  and d[5:21] == YUY2_GUID and d[21] == 16)
            elif d[2] == 5 and current_format:
                current_frame = (length == 30 and d[3] == 1 and d[4] == 0
                                 and int.from_bytes(d[5:7], "little") == 160
                                 and int.from_bytes(d[7:9], "little") == 120
                                 and int.from_bytes(d[9:13], "little") == BIT_RATE
                                 and int.from_bytes(d[13:17], "little") == BIT_RATE
                                 and int.from_bytes(d[17:21], "little") == FRAME_BYTES
                                 and int.from_bytes(d[21:25], "little") == YI_INTERVAL
                                 and d[25] == 1
                                 and int.from_bytes(d[26:30], "little") == YI_INTERVAL)
        elif dtype == 5 and length >= 7 and current:
            if (current[1] == 0 and current[2] == LIBUSB_CLASS_VIDEO
                    and current[3] == LIBUSB_SUBCLASS_VS
                    and d[2] & LIBUSB_ENDPOINT_IN and (d[2] & 0x0F) != 0
                    and not (d[2] & 0x70)
                    and d[3] == LIBUSB_TRANSFER_TYPE_BULK
                    and (d[4] | d[5] << 8) == 512
                    and d[6] == 0 and current_format and current_frame):
                candidates.append((current[0], d[2], 512))
        i += length
    if not candidates:
        raise RuntimeError("no exact high-speed 160x120 YUY2 alt-0 bulk-IN descriptor")
    return candidates[0]


def descriptors(usb, handle, timeout, live=None):
    n, dev = control(usb, handle, 0x80, 6, 0x0100, 0, 18, timeout, live)
    if n != 18 or dev[1] != 1:
        raise RuntimeError("device descriptor read/validation failed")
    n, cfg_head = control(usb, handle, 0x80, 6, 0x0200, 0, 9, timeout, live)
    if n != 9 or cfg_head[1] != 2:
        raise RuntimeError("configuration descriptor header read failed")
    total = cfg_head[2] | cfg_head[3] << 8
    if total < 9 or total > 4096:
        raise RuntimeError("configuration descriptor length outside safe bounds")
    n, cfg = control(usb, handle, 0x80, 6, 0x0200, 0, total, timeout, live)
    if n != total:
        raise RuntimeError("short configuration descriptor (%d/%d)" % (n, total))
    if dev[7] != 64:
        raise RuntimeError("unexpected EP0 max packet size")
    return inspect_config(cfg)


def stream_control(usb, h, interface, selector, timeout, agreed_probe=None,
                   live=None):
    # Probe is seeded once; Commit must be the exact control returned by GET_CUR.
    buf = bytearray(PROBE_BYTES)
    buf[0:2] = (1).to_bytes(2, "little")
    buf[2:4] = b"\x01\x01"
    buf[4:8] = YI_INTERVAL.to_bytes(4, "little")
    buf[18:22] = FRAME_BYTES.to_bytes(4, "little")
    buf[22:26] = (512).to_bytes(4, "little")
    if selector == 2:
        buf = bytearray(commit_payload(agreed_probe))
    data = (ctypes.c_uint8 * PROBE_BYTES).from_buffer_copy(buf)
    if live:
        live()
    n = usb.lib.libusb_control_transfer(
        h, 0x21, 1, selector << 8, interface, data, PROBE_BYTES, timeout)
    if live:
        live()
    usb.check(n, "SET_CUR %s" % ("PROBE" if selector == 1 else "COMMIT"))
    if n != PROBE_BYTES:
        raise RuntimeError("SET_CUR returned %d bytes, expected %d" %
                           (n, PROBE_BYTES))
    n, reply = control(usb, h, 0xA1, 0x81, selector << 8, interface,
                       PROBE_BYTES, timeout, live)
    if n != PROBE_BYTES:
        raise RuntimeError("GET_CUR returned invalid %s" %
                           ("PROBE" if selector == 1 else "COMMIT"))
    validate_stream_control(reply, "PROBE" if selector == 1 else "COMMIT")
    return reply


def commit_payload(agreed_probe):
    if agreed_probe is None or len(agreed_probe) != PROBE_BYTES:
        raise RuntimeError("Commit requires the exact GET_CUR Probe bytes")
    return bytes(agreed_probe)


def validate_stream_control(reply, stage):
    expected = bytearray(PROBE_BYTES)
    expected[0:2] = (1).to_bytes(2, "little")
    expected[2:4] = b"\x01\x01"
    expected[4:8] = YI_INTERVAL.to_bytes(4, "little")
    expected[18:22] = FRAME_BYTES.to_bytes(4, "little")
    expected[22:26] = (512).to_bytes(4, "little")
    if reply != bytes(expected):
        raise RuntimeError("GET_CUR %s differs from exact prototype control" % stage)


class FrameAssembler:
    def __init__(self):
        self.data = bytearray()
        self.fid = None
        self.done = False

    def feed(self, payload):
        if self.done:
            raise RuntimeError("payload received after EOF")
        if len(payload) < 3 or payload[0] != 2:
            raise RuntimeError("invalid UVC bHeaderLength/payload length")
        if len(payload) > 512:
            raise RuntimeError("UVC payload exceeds negotiated 512-byte maximum")
        flags = payload[1]
        if not flags & 0x80 or flags & 0x7C:
            raise RuntimeError("invalid UVC EOH/reserved header bits")
        fid = flags & 1
        if self.fid is None:
            self.fid = fid
        elif fid != self.fid:
            raise RuntimeError("FID changed before EOF")
        chunk = payload[2:]
        if not flags & 2 and len(payload) != 512:
            raise RuntimeError("non-EOF payload lacks required 512-byte boundary")
        if flags & 2 and len(payload) != 152:
            raise RuntimeError("EOF payload length differs from prototype (152)")
        self.data.extend(chunk)
        if len(self.data) > FRAME_BYTES:
            raise RuntimeError("frame exceeds advertised YUY2 size")
        if flags & 2:
            if len(self.data) != FRAME_BYTES:
                raise RuntimeError("EOF at %d bytes, expected %d" %
                                   (len(self.data), FRAME_BYTES))
            self.done = True
        elif len(self.data) == FRAME_BYTES:
            raise RuntimeError("complete frame missing EOF")
        return self.done


def capture_frame(usb, handle, endpoint, timeout, live=None):
    frame = FrameAssembler()
    deadline = time.monotonic() + timeout / 1000.0
    while not frame.done:
        # One libusb read is one prototype UVC payload (512 B max); larger
        # reads could merge payload headers and destroy framing information.
        buf = (ctypes.c_uint8 * 512)()
        transferred = ctypes.c_int()
        if live:
            live()
        left = int((deadline - time.monotonic()) * 1000)
        if left <= 0:
            raise RuntimeError("frame capture timed out")
        rc = usb.lib.libusb_bulk_transfer(
            handle, endpoint, buf, len(buf), ctypes.byref(transferred), left)
        if live:
            live()
        usb.check(rc, "bulk IN")
        packet = bytes(buf[:transferred.value])
        frame.feed(packet)
        if len(packet) == 512:
            # Prototype payloads exactly filling an HS packet are terminated
            # by a ZLP, per fixture contract. Consume and require that boundary.
            zlp = (ctypes.c_uint8 * 1)()
            zlp_n = ctypes.c_int()
            if live:
                live()
            zlp_left = int((deadline - time.monotonic()) * 1000)
            if zlp_left <= 0:
                raise RuntimeError("frame capture timed out before ZLP")
            zlp_rc = usb.lib.libusb_bulk_transfer(
                handle, endpoint, zlp, 1, ctypes.byref(zlp_n), zlp_left)
            if live:
                live()
            usb.check(zlp_rc, "bulk IN payload ZLP")
            if zlp_n.value != 0:
                raise RuntimeError("512-byte UVC payload missing its ZLP boundary")
    if len(frame.data) % 4:
        raise RuntimeError("YUY2 frame pixel alignment mismatch")
    return bytes(frame.data), frame.fid


def require_confirmation(args):
    if not args.confirm_dummy_hcd:
        raise RuntimeError("device access blocked: --confirm-dummy-hcd is required")
    if not getattr(args, "confirm_isolated_guest", False):
        raise RuntimeError("device access blocked: isolated guest/no passthrough not confirmed")


def pointer_value(pointer):
    return pointer.value if isinstance(pointer, ctypes.c_void_p) else pointer


def handle_identity(usb, handle):
    dev = usb.lib.libusb_get_device(handle)
    if not dev:
        raise RuntimeError("wrapped handle has no libusb device")
    desc = DeviceDescriptor()
    usb.check(usb.lib.libusb_get_device_descriptor(dev, ctypes.byref(desc)),
              "get wrapped device descriptor")
    ports = (ctypes.c_uint8 * 8)()
    n = usb.lib.libusb_get_port_numbers(dev, ports, len(ports))
    if n < 0:
        usb.check(n, "get wrapped device port path")
    result = {
        "bus": int(usb.lib.libusb_get_bus_number(dev)),
        "address": int(usb.lib.libusb_get_device_address(dev)),
        "vid": int(desc.idVendor),
        "pid": int(desc.idProduct),
    }
    if n > 0:
        result["ports"] = tuple(ports[:n])
    return result


def verify_identity_record(actual, expected):
    for key in ("bus", "address", "vid", "pid"):
        expected_value = expected[key]
        if actual[key] != expected_value:
            raise RuntimeError("wrapped handle %s differs from attested device" % key)
    if "ports" in actual and tuple(actual["ports"]) != tuple(expected["ports"]):
        raise RuntimeError("wrapped handle port chain conflicts with pinned sysfs")


def verify_handle_identity(usb, handle, expected):
    verify_identity_record(handle_identity(usb, handle), expected)


def verify_sysfs_instance(pin):
    return pin.verify_current()


def require_distinct_instance(old_token, new_token):
    # Token: bus, ports, address, devnum, st_dev, st_ino, sysfs path.
    if old_token[0:2] != new_token[0:2] or old_token[6] != new_token[6]:
        raise RuntimeError("reattach did not return to the exact bus/port sysfs path")
    if old_token[4:6] == new_token[4:6]:
        raise RuntimeError("reattach reused the old sysfs inode generation")


def expected_usbfs_rdev(bus, devnum):
    if not (1 <= bus <= 255 and 1 <= devnum < USBFS_MINOR_STRIDE):
        raise RuntimeError("USB bus/devnum outside usbfs numbering bounds")
    minor = (bus - 1) * USBFS_MINOR_STRIDE + (devnum - 1)
    return make_device_number(USBFS_MAJOR, minor)


def validate_usbfs_stat(st, bus, devnum, sysfs_rdev=None):
    if not stat.S_ISCHR(st.st_mode):
        raise RuntimeError("usbfs target is not a character device")
    expected = expected_usbfs_rdev(bus, devnum)
    if sysfs_rdev is not None and sysfs_rdev != expected:
        raise RuntimeError("pinned sysfs dev disagrees with bus/devnum")
    if st.st_rdev != (sysfs_rdev if sysfs_rdev is not None else expected):
        raise RuntimeError("usbfs node major/minor does not match sysfs bus/devnum")


def open_usbfs_device(args, topology, pin, *, open_fn=os.open, fstat_fn=os.fstat,
                      close_fn=os.close):
    busnum = int(topology["busnum"])
    devnum = int(topology["devnum"])
    path = "/dev/bus/usb/%03d/%03d" % (busnum, devnum)
    flags = os.O_RDWR | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    fd = open_fn(path, flags)
    try:
        pin.verify_current()
        validate_usbfs_stat(fstat_fn(fd), busnum, devnum, pin.usbfs_rdev())
        pin.verify_current()
        return fd
    except Exception:
        close_fn(fd)
        raise


def open_attested(usb, args, identity, topology, handle,
                  open_fn=os.open, fstat_fn=os.fstat, close_fn=os.close,
                  pin_check=None):
    pin = topology["pin"]
    usb_fd = None
    try:
        validate_topology(args, topology, topology["controller_driver"], identity)
        pin.verify_current()
        if pin_check:
            pin_check(pin)
        usb_fd = open_usbfs_device(args, topology, pin, open_fn=open_fn,
                                   fstat_fn=fstat_fn, close_fn=close_fn)
        pin.verify_current()
        if pin_check:
            pin_check(pin)
        usb.check(usb.lib.libusb_wrap_sys_device(
            usb.ctx, usb_fd, ctypes.byref(handle)), "wrap exact usbfs FD")
        if not handle.value:
            raise RuntimeError("libusb_wrap_sys_device succeeded with NULL handle")
        verify_handle_identity(usb, handle, identity)
        pin.verify_current()
        if pin_check:
            pin_check(pin)
        return topology, usb_fd
    except Exception:
        close_usb_session(usb, handle, usb_fd, close_fd=close_fn, pin=pin)
        raise


def close_usb_session(usb, handle, usb_fd, claimed=None, *,
                      close_fd=os.close, pin=None):
    """Release interface, close wrapped handle, then caller-owned usbfs FD."""
    try:
        if claimed is not None and handle.value:
            usb.lib.libusb_release_interface(handle, claimed)
    finally:
        try:
            if handle.value:
                usb.lib.libusb_close(handle)
                handle.value = None
        finally:
            try:
                if usb_fd is not None:
                    close_fd(usb_fd)
            finally:
                if pin is not None:
                    pin.close()


def test_once(usb, args, allow_absent=False, required_instance=None,
              sysfs_root=SYSFS_USB, devices_root=SYSFS_DEVICES,
              platform=sys.platform):
    require_confirmation(args)
    handle = ctypes.c_void_p()
    topology = None
    usb_fd = None
    pin = None
    claimed = None
    completed = False
    try:
        try:
            topology = attest_dummy_topology(args, None, sysfs_root,
                                             devices_root, platform)
        except SysfsTargetAbsent:
            _desc, missing = target_device(usb, args)
            if missing is None and allow_absent:
                raise SkipTest("exact target absent before a run")
            raise RuntimeError("sysfs target missing while USB device enumerates")
        pin = topology["pin"]
        desc, identity = target_device(usb, args)
        if identity is None:
            if allow_absent:
                raise SkipTest("exact target absent before a run")
            raise RuntimeError("exact target disappeared before open")
        # Pin first, then enumerate and cross-check address/devnum; a detach
        # between those steps invalidates the held inode before usbfs open.
        validate_topology(args, topology, topology["controller_driver"], identity)
        pin.verify_current()
        token = pin.token(identity)
        if required_instance is not None and token != required_instance:
            raise RuntimeError("wrapped device is not the observed reattach generation")
        def verify_generation(current_pin):
            current_pin.verify_current()
            if required_instance is not None and current_pin.token(identity) != required_instance:
                raise RuntimeError("device generation differs from observed reattach")
        topology, usb_fd = open_attested(
            usb, args, identity, topology, handle, pin_check=verify_generation)

        def live():
            verify_handle_identity(usb, handle, identity)
            verify_sysfs_instance(pin)

        # This generation check is before any control request, including the
        # first UVC descriptor/control request.
        live()
        config = ctypes.c_int()
        usb.check(usb.lib.libusb_get_configuration(handle, ctypes.byref(config)),
                  "get configuration")
        live()
        if config.value == 0:
            raise RuntimeError("device has no active configuration; refusing to set one")
        interface, endpoint, max_packet = descriptors(usb, handle, args.timeout_ms, live)
        if max_packet != 512 or topology["speed"] != "480":
            raise RuntimeError("endpoint MPS/speed is not exact HS (512/480)")
        live()
        active = usb.lib.libusb_kernel_driver_active(handle, interface)
        live()
        if active == 1:
            raise RuntimeError("kernel driver owns target interface; refusing detach")
        if active < 0 and active != LIBUSB_ERROR_NOT_FOUND:
            usb.check(active, "kernel driver check")
        live()
        usb.check(usb.lib.libusb_claim_interface(handle, interface), "claim interface")
        claimed = interface
        live()
        usb.check(usb.lib.libusb_set_interface_alt_setting(handle, interface, 0),
                  "select VideoStreaming alt 0")
        live()
        probe = stream_control(usb, handle, interface, 1, args.timeout_ms, live=live)
        stream_control(usb, handle, interface, 2, args.timeout_ms, probe, live)
        # Invalid class request selector/request is rejected at SETUP, for
        # which this fixture promises a STALL; no malformed Commit payload.
        rc, _ = control(usb, handle, 0xA1, 0xFF, 0x0100, interface, 1,
                        args.timeout_ms, live)
        if rc != LIBUSB_ERROR_PIPE:
            raise RuntimeError("invalid setup request did not STALL (result %d)" % rc)
        frames = [capture_frame(usb, handle, endpoint, args.timeout_ms, live)
                  for _ in range(args.frames)]
        live()
        if len({frame for frame, _ in frames}) < 2:
            raise RuntimeError("captured frames do not vary")
        for i in range(1, len(frames)):
            if frames[i][1] == frames[i - 1][1]:
                raise RuntimeError("FID did not toggle between frames")
        summary = "%04x:%04x bus %d port %s address %d, interface %d endpoint 0x%02x; %d YUY2 frames, Probe/Commit, bad-setup STALL" % (
            desc.idVendor, desc.idProduct, args.bus,
            ".".join(map(str, args.port_path)), identity["address"],
            interface, endpoint, len(frames))
        completed = True
        return summary, token, pin
    finally:
        try:
            close_usb_session(usb, handle, usb_fd, claimed)
        finally:
            if pin is not None and not completed:
                pin.close()


def observed_instance(usb, args, root=SYSFS_USB, devices_root=SYSFS_DEVICES):
    try:
        topology = attest_dummy_topology(args, None, root, devices_root)
    except SysfsTargetAbsent:
        return None
    pin = topology["pin"]
    try:
        _desc, identity = target_device(usb, args)
        if identity is None:
            return None
        validate_topology(args, topology, topology["controller_driver"], identity)
        pin.verify_current()
        return pin.token(identity)
    finally:
        pin.close()


def wait_for_reconnect(observe, old_pin, old_instance, timeout=60, poll=0.05,
                       clock=time.monotonic, sleep=time.sleep):
    """Keep old O_PATH identity until absent/replaced, then require a new inode."""
    if timeout <= 0 or poll <= 0:
        raise ValueError("reconnect timeout and poll interval must be positive")
    deadline = clock() + timeout
    detached = False
    while clock() < deadline:
        if not old_pin.is_current():
            detached = True
        current = observe()
        if current is None:
            detached = True
        if current is not None and current != old_instance:
            require_distinct_instance(old_instance, current)
            detached = True  # path now resolves to a distinct generation
            return current
        if detached and current is not None:
            raise RuntimeError("reattach has not produced a distinct sysfs inode")
        sleep(poll)
    if not detached:
        raise RuntimeError("detach was not proven within %d seconds" % timeout)
    raise RuntimeError("reattach with a distinct sysfs inode not observed")


def selftest():
    import types
    # Minimal synthetic configuration: one alt-0 VS interface, YUY2 format,
    # and bulk-IN endpoint 0x81.
    interface = bytes([9, 4, 3, 0, 1, 0x0e, 2, 0, 0])
    fmt = bytes([27, 0x24, 4, 1, 1]) + YUY2_GUID + bytes([16]) + bytes(5)
    frame = (bytes([30, 0x24, 5, 1, 0, 160, 0, 120, 0])
             + BIT_RATE.to_bytes(4, "little") * 2
             + FRAME_BYTES.to_bytes(4, "little")
             + YI_INTERVAL.to_bytes(4, "little") + bytes([1])
             + YI_INTERVAL.to_bytes(4, "little"))
    endpoint = bytes([7, 5, 0x81, 2, 0, 2, 0])
    body = interface + fmt + frame + endpoint
    config = bytes([9, 2, 9 + len(body), 0, 1, 1, 0, 0x80, 50])
    sample = config + body
    assert inspect_config(sample) == (3, 0x81, 512)
    bad_mps = sample[:-7] + bytes([7, 5, 0x81, 2, 0, 1, 0])
    try:
        inspect_config(bad_mps)
        raise AssertionError("incorrect endpoint MPS accepted")
    except RuntimeError as err:
        assert "exact high-speed" in str(err)
    for bad_ep in (bytes([7, 5, 0x01, 2, 0, 2, 0]),
                   bytes([7, 5, 0x80, 2, 0, 2, 0])):
        try:
            inspect_config(sample[:-7] + bad_ep)
            raise AssertionError("OUT/EP0 endpoint accepted")
        except RuntimeError:
            pass
    bad_bpp = bytearray(sample)
    bad_bpp[18 + 21] = 15
    try:
        inspect_config(bytes(bad_bpp))
        raise AssertionError("non-16-bpp format accepted")
    except RuntimeError:
        pass
    try:
        inspect_config(sample[:-7] + bytes([1, 5, 0x81, 2, 0, 2, 0]))
        raise AssertionError("malformed descriptor accepted")
    except RuntimeError as err:
        assert "malformed" in str(err)
    assert parse_path("2.3") == [2, 3]
    probe = bytearray(PROBE_BYTES)
    probe[0:2] = (1).to_bytes(2, "little")
    probe[2:4] = b"\x01\x01"
    probe[4:8] = YI_INTERVAL.to_bytes(4, "little")
    probe[18:22] = FRAME_BYTES.to_bytes(4, "little")
    probe[22:26] = (512).to_bytes(4, "little")
    validate_stream_control(bytes(probe), "mock")
    assert commit_payload(bytes(probe)) == bytes(probe)
    try:
        commit_payload(bytes(probe[:-1]))
        raise AssertionError("short Probe accepted as Commit")
    except RuntimeError:
        pass
    try:
        bad_probe = bytearray(probe)
        bad_probe[22:26] = (500).to_bytes(4, "little")
        validate_stream_control(bytes(bad_probe), "mock")
        raise AssertionError("mismatched control accepted")
    except RuntimeError:
        pass
    class ShortSetCurMock:
        def __init__(self):
            self.lib = self
        @staticmethod
        def check(code, op):
            if code < 0:
                raise RuntimeError("%s failed" % op)
        @staticmethod
        def libusb_control_transfer(*_):
            return PROBE_BYTES - 1
    try:
        stream_control(ShortSetCurMock(), None, 3, 1, 100)
        raise AssertionError("short SET_CUR completion accepted")
    except RuntimeError as err:
        assert "SET_CUR returned" in str(err)
    class TransferMock:
        def __init__(self):
            self.calls = 0
            self.lib = self
        def libusb_control_transfer(self, *_):
            self.calls += 1
            return 0
    before_detach = TransferMock()
    try:
        control(before_detach, None, 0xA1, 1, 0, 0, 0, 100,
                live=lambda: (_ for _ in ()).throw(IdentityChanged("detached")))
        raise AssertionError("detach before control did not fail")
    except IdentityChanged:
        pass
    assert before_detach.calls == 0
    during_detach = TransferMock()
    live_calls = iter((None, IdentityChanged("detached during transfer")))
    try:
        control(during_detach, None, 0xA1, 1, 0, 0, 0, 100,
                live=lambda: (lambda result: (_ for _ in ()).throw(result)
                              if isinstance(result, Exception) else None)(next(live_calls)))
        raise AssertionError("detach during control did not fail")
    except IdentityChanged:
        pass
    assert during_detach.calls == 1
    try:
        configure_wrap_api(types.SimpleNamespace())
        raise AssertionError("missing wrap_sys_device accepted")
    except RuntimeError as err:
        assert "unavailable" in str(err)

    # Mock libusb proves capture_frame consumes each 512-byte payload boundary
    # via ZLP, then the short EOF payload; a missing ZLP is rejected.
    class BulkMock:
        def __init__(self, packets):
            self.packets = list(packets)
            self.lib = self
            self.calls = 0
        @staticmethod
        def check(code, op):
            if code < 0:
                raise RuntimeError("%s failed" % op)
        def libusb_bulk_transfer(self, _handle, _endpoint, buf, size, transferred, _timeout):
            self.calls += 1
            if not self.packets:
                return -1
            packet = self.packets.pop(0)
            n = min(len(packet), size)
            if n:
                ctypes.memmove(buf, packet, n)
            ctypes.cast(transferred, ctypes.POINTER(ctypes.c_int))[0] = n
            return 0
    payloads = []
    for _ in range(75):
        payloads.extend((bytes([2, 0x80]) + bytes(510), b""))
    payloads.append(bytes([2, 0x82]) + bytes(150))
    data, fid = capture_frame(BulkMock(payloads), None, 0x81, 5000)
    assert len(data) == FRAME_BYTES and fid == 0
    try:
        capture_frame(BulkMock([bytes([2, 0x80]) + bytes(510),
                                bytes([2, 0x80]) + bytes(510)]),
                      None, 0x81, 5000)
        raise AssertionError("missing UVC payload ZLP accepted")
    except RuntimeError as err:
        assert "ZLP" in str(err)
    timed = BulkMock([bytes([2, 0x80]) + bytes(510), b""])
    with patch.object(time, "monotonic", side_effect=(0.0, 0.0, 2.0)):
        try:
            capture_frame(timed, None, 0x81, 1000)
            raise AssertionError("expired ZLP deadline accepted")
        except RuntimeError as err:
            assert "before ZLP" in str(err)
    assert timed.calls == 1

    # Frame reassembly tests exact payload sizes, EOF, FID and bHeaderLength.
    assembler = FrameAssembler()
    for i in range(75):
        assert not assembler.feed(bytes([2, 0x80]) + bytes(510))
    assert assembler.feed(bytes([2, 0x82]) + bytes(150))
    assert len(assembler.data) == FRAME_BYTES
    for bad in (bytes([1, 0x80]) + bytes(510),
                bytes([2, 0x80]) + bytes(509)):
        try:
            FrameAssembler().feed(bad)
            raise AssertionError("bad UVC payload accepted")
        except RuntimeError:
            pass
    changed_fid = FrameAssembler()
    changed_fid.feed(bytes([2, 0x80]) + bytes(510))
    try:
        changed_fid.feed(bytes([2, 0x81]) + bytes(510))
        raise AssertionError("FID change accepted")
    except RuntimeError:
        pass
    short_eof = FrameAssembler()
    try:
        short_eof.feed(bytes([2, 0x82]) + bytes(150))
        raise AssertionError("short EOF accepted")
    except RuntimeError:
        pass

    try:
        require_confirmation(types.SimpleNamespace(
            confirm_dummy_hcd=True, confirm_isolated_guest=False))
        raise AssertionError("unconfirmed guest isolation accepted")
    except RuntimeError as err:
        assert "isolated guest" in str(err)
    topology_args = types.SimpleNamespace(
        confirm_dummy_hcd=True, confirm_isolated_guest=True, bus=1,
        port_path=[2, 3], vid=0x1234, pid=0x5678)
    args = types.SimpleNamespace(bus=1, port_path=[2, 3], vid=0x1234,
                                 pid=0x5678, confirm_dummy_hcd=True,
                                 confirm_isolated_guest=True)
    identity = {"bus": 1, "ports": (2, 3), "address": 9}
    attrs = {"busnum": "1", "devpath": "2.3", "devnum": "9",
             "idVendor": "1234", "idProduct": "5678", "speed": "480",
             "sysfs_path": "/sys/devices/dummy/1-2.3"}
    assert validate_topology(args, attrs, "dummy_hcd", identity)["speed"] == "480"
    for bad_attrs, bad_driver in (
            (dict(attrs, devpath="2.4"), "dummy_hcd"),
            (attrs, "xhci_hcd"),
            (dict(attrs, speed="12"), "dummy_hcd"),
            (dict(attrs, devnum="10"), "dummy_hcd")):
        try:
            validate_topology(args, bad_attrs, bad_driver, identity)
            raise AssertionError("unattested topology accepted")
        except RuntimeError:
            pass
    try:
        validate_topology(args, attrs, "dummy_hcd",
                          dict(identity, address=10))
        raise AssertionError("mismatched libusb device address accepted")
    except RuntimeError:
        pass
    expected_rdev = make_device_number(USBFS_MAJOR, 0)
    assert expected_usbfs_rdev(1, 1) == expected_rdev
    validate_usbfs_stat(types.SimpleNamespace(
        st_mode=stat.S_IFCHR | 0o600, st_rdev=expected_rdev),
        1, 1, expected_rdev)
    verify_identity_record(
        {"bus": 1, "address": 9, "vid": 0x1234, "pid": 0x5678},
        {"bus": 1, "ports": (2, 3), "address": 9,
         "vid": 0x1234, "pid": 0x5678})
    try:
        verify_identity_record(
            {"bus": 1, "ports": (2, 4), "address": 9,
             "vid": 0x1234, "pid": 0x5678},
            {"bus": 1, "ports": (2, 3), "address": 9,
             "vid": 0x1234, "pid": 0x5678})
        raise AssertionError("conflicting wrapped port chain ignored")
    except RuntimeError:
        pass

    class PinMock:
        def __init__(self, stale=False, token_value=None):
            self.stale = stale
            self.token_value = token_value
        def verify_current(self):
            if self.stale: raise IdentityChanged("stale generation")
        def usbfs_rdev(self): return expected_rdev
        def token(self, _identity): return self.token_value
        def close(self): pass
    class WrapMock:
        def __init__(self): self.wrap_calls = self.control_calls = 0
        def libusb_wrap_sys_device(self, *_): self.wrap_calls += 1; return 0
        def libusb_control_transfer(self, *_): self.control_calls += 1; return 0
        def libusb_close(self, *_): pass
    class USBMock:
        def __init__(self):
            self.ctx = None
            self.lib = WrapMock()
        @staticmethod
        def check(code, op):
            if code < 0: raise RuntimeError("%s failed" % op)
    observed_token = ("observed-generation",)
    for mode in ("stale", "new"):
        fake_usb = USBMock()
        fake_pin = PinMock(stale=(mode == "stale"),
                           token_value=("different-generation",) if mode == "new"
                           else observed_token)
        fake_topology = dict(attrs, pin=fake_pin, controller_driver="dummy_hcd")
        def check_generation(current):
            current.verify_current()
            if current.token(dict(identity, vid=args.vid, pid=args.pid)) != observed_token:
                raise RuntimeError("reattach token mismatch")
        try:
            open_attested(
                fake_usb, args, dict(identity, vid=args.vid, pid=args.pid),
                fake_topology, ctypes.c_void_p(),
                open_fn=lambda *_: 77,
                fstat_fn=lambda _fd: types.SimpleNamespace(
                    st_mode=stat.S_IFCHR | 0o600, st_rdev=expected_rdev),
                close_fn=lambda _fd: None,
                pin_check=check_generation)
            raise AssertionError("stale/new generation reached wrap")
        except RuntimeError:
            pass
        assert fake_usb.lib.wrap_calls == 0
        assert fake_usb.lib.control_calls == 0
    validate_guest_controllers(["dummy_hcd", "dummy_hcd"])
    for bad_controllers in ([], ["dummy_hcd", "xhci_hcd"]):
        try:
            validate_guest_controllers(bad_controllers)
            raise AssertionError("guest with physical/unknown USB controller accepted")
        except RuntimeError:
            pass
    try:
        attest_dummy_topology(args, identity,
                              platform="win32")
        raise AssertionError("non-Linux topology attestation accepted")
    except RuntimeError as err:
        assert "requires Linux" in str(err)

    class Clock:
        def __init__(self): self.t = 0.0
        def now(self): return self.t
        def sleep(self, seconds): self.t += seconds
    with tempfile.TemporaryDirectory() as temp:
        temp = pathlib.Path(temp)
        entry = temp / "1-2.3"
        entry.mkdir()
        generation = {"inode": 101}
        pinned_attrs = {
            "busnum": "1", "devpath": "2.3", "devnum": "9",
            "idVendor": "1234", "idProduct": "5678", "speed": "480",
        }
        fake_stat = lambda _path: types.SimpleNamespace(st_dev=1, st_ino=generation["inode"])
        closed = []
        pin = PinnedSysfs(
            entry, pinned_attrs, open_fn=lambda *_: 44,
            fstat_fn=lambda _fd: types.SimpleNamespace(st_dev=1, st_ino=101),
            stat_fn=fake_stat, close_fn=closed.append,
            read_attrs=lambda key: pinned_attrs[key], opath=1)
        generation["inode"] = 102
        try:
            pin.verify_current()
            raise AssertionError("same sysfs path/devnum with a new inode accepted")
        except IdentityChanged:
            pass
        pin.close()
        assert closed == [44]

    old = (1, (2, 3), 9, "9", 10, 20, "/sys/devices/dummy/1-2.3")
    new = (1, (2, 3), 10, "10", 10, 21, "/sys/devices/dummy/1-2.3")
    class Pin:
        def __init__(self, alive=True): self.alive = alive
        def is_current(self): return self.alive
    require_distinct_instance(old, new)
    for reused in (
            (1, (2, 3), 10, "10", 10, 20, old[6]),
            (1, (2, 4), 10, "10", 10, 21, old[6]),
            (1, (2, 3), 10, "10", 10, 21, "/sys/devices/other")):
        try:
            require_distinct_instance(old, reused)
            raise AssertionError("same-generation/wrong-path reattach accepted")
        except RuntimeError:
            pass
    # Fast detach/reattach does not require observing an absent sample, but
    # must prove a distinct sysfs inode and exact port path.
    clock = Clock()
    assert wait_for_reconnect(lambda: new, Pin(), old, timeout=1,
                              clock=clock.now, sleep=clock.sleep) == new
    observations = iter((old, None, new))
    clock = Clock()
    assert wait_for_reconnect(lambda: next(observations), Pin(), old, timeout=1,
                              clock=clock.now, sleep=clock.sleep) == new
    clock = Clock()
    try:
        wait_for_reconnect(lambda: old, Pin(), old, timeout=1,
                           clock=clock.now, sleep=clock.sleep)
        raise AssertionError("same devnum/path with old inode accepted")
    except RuntimeError as err:
        assert "detach" in str(err)
    clock = Clock()
    try:
        wait_for_reconnect(lambda: (1, (2, 4), 10, "10", 10, 21, old[6]),
                           Pin(False), old, timeout=1,
                           clock=clock.now, sleep=clock.sleep)
        raise AssertionError("replacement on wrong port path accepted")
    except RuntimeError:
        pass
    for observe, expected in (
            (lambda: old, "detach"),
            (lambda: None, "reattach")):
        clock = Clock()
        try:
            wait_for_reconnect(observe, Pin(), old, timeout=1,
                               clock=clock.now, sleep=clock.sleep)
            raise AssertionError("reconnect timeout not detected")
        except RuntimeError as err:
            assert expected in str(err)
    print("PASS: selftest (synthetic checks; identity/topology, descriptor/control, payload/ZLP, reconnect; no USB)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--vid", type=lambda x: int(x, 0))
    parser.add_argument("--pid", type=lambda x: int(x, 0))
    parser.add_argument("--bus", type=int)
    parser.add_argument("--port-path", type=parse_path, help="USB port chain, e.g. 2.3")
    parser.add_argument("--confirm-dummy-hcd", action="store_true",
                        help="confirm this exact target is the dummy_hcd fixture")
    parser.add_argument("--confirm-isolated-guest-no-usb-passthrough",
                        dest="confirm_isolated_guest", action="store_true",
                        help="confirm isolated Linux guest with no physical/forwarded USB")
    parser.add_argument("--reconnect-wait", action="store_true",
                        help="required for full PASS: observe detach/reattach and rerun at the same bus/port")
    parser.add_argument("--frames", type=int, default=3)
    parser.add_argument("--timeout-ms", type=int, default=5000,
                        help="per control or frame timeout (1..30000)")
    args = parser.parse_args()
    if args.self_test:
        selftest()
        return 0
    if not args.confirm_dummy_hcd:
        parser.error("device test requires --confirm-dummy-hcd; physical USB is unsupported")
    if args.vid is None or args.pid is None or args.bus is None or args.port_path is None:
        parser.error("--vid, --pid, --bus and --port-path are all required")
    if not (1 <= args.vid <= 0xffff and 1 <= args.pid <= 0xffff and
            1 <= args.bus <= 255 and 3 <= args.frames <= 100 and
            1 <= args.timeout_ms <= 30000):
        parser.error("VID/PID, bus, frames (3..100), or timeout outside safe bounds")
    usb = None
    old_pin = None
    new_pin = None
    try:
        require_confirmation(args)
        if not sys.platform.startswith("linux"):
            raise RuntimeError("device access requires an isolated Linux guest")
        # Refuse guest-visible physical/forwarded host controllers before
        # initializing libusb; selected-device sysfs identity is checked later.
        attest_guest_usb_controllers()
        usb = LibUSB()
        first, old_instance, old_pin = test_once(usb, args, allow_absent=True)
        if not args.reconnect_wait:
            old_pin.close()
            old_pin = None
            print("INCOMPLETE: reconnect not requested; " + first, flush=True)
            return 3
        new_instance = wait_for_reconnect(
            lambda: observed_instance(usb, args), old_pin, old_instance)
        second, checked_instance, new_pin = test_once(
            usb, args, required_instance=new_instance)
        if checked_instance != new_instance:
            raise RuntimeError("post-reconnect test opened a different device instance")
        # Keep the old O_PATH fd until the replacement has been independently
        # pinned, wrapped, and its generation checked before UVC requests.
        old_pin.close()
        old_pin = None
        print("PASS: complete initial+detach+reattach+second-run; %s; %s" %
              (first, second), flush=True)
        return 0
    except SkipTest as exc:
        print("SKIP: %s" % exc)
        return 77
    except Exception as exc:
        print("FAIL: %s" % exc, file=sys.stderr)
        return 1
    finally:
        if new_pin is not None:
            new_pin.close()
        if old_pin is not None:
            old_pin.close()
        if usb is not None:
            usb.close()


if __name__ == "__main__":
    sys.exit(main())
