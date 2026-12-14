#!/usr/bin/env python3
"""One synthetic USB-UI conditional-path model; never a camera snapshot."""
import argparse
import ctypes
import hashlib
import importlib
import importlib.abc
import importlib.util
import json
import os
from pathlib import Path, PureWindowsPath
import platform
import re
import subprocess
import struct
import sys


ROOT = Path(__file__).resolve().parent
MANIFEST_PATH = ROOT / "conditional_object_probe.environment.json"
MANIFEST_SHA256 = "618362c5558a9bfe13c91a6fb2280781d534aec63dcdf924803e079344d2ab34"
RAW_DEFAULT = Path(
    r"F:\TEMP\opencode\yi-057-independent-77b2a257d09b4a848bbc962a10c9a11d"
) / "_part_lrtos.a9s"
RAW_SHA256 = "c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141"
RAW_SIZE = 0x724F68
BASE = 0xA0100000
START = 0xA029E0C0
STOP = 0xA03C0D08
OBJECT = 0xA1446708
STACK_BASE = 0xA139F000
STACK_SIZE = 0x1000
STACK_POINTER = 0xA139FED0
STACK_WRITE_BASE = 0xA139FEC0
STACK_CANARY = 0xA5
MAGIC = 0x4D555445
INSTRUCTION_BUDGET = 23  # 22 path instructions; next code hook stops before target.
PYTHON_SHA256 = "15b41a488c356c0e331facdea6c836a6cec021f12d5fde9844e7ca4a1aa0361a"
UNICORN_DLL_SHA256 = "010d85dce84b8f6ffaec3d5420f1b5f7768f859eb831be574c7da23e656ee8f1"
UNICORN_LIST_SHA256 = "1abbfdf43c8d00ed3692df2209e4db10208037721f10a4cf903a3eb84ca1a869"

# The 22 exact ARM32 instruction bytes, verified against the pinned raw.
PATH = (
    (0xA029E0C0, "130050e3"), (0xA029E0C4, "2e00008a"),
    (0xA029E0C8, "080706e3"), (0xA029E0CC, "0010e0e3"),
    (0xA029E0D0, "44014ae3"), (0xA029E0D4, "e47804eb"),
    (0xA03BC46C, "010071e3"), (0xA03BC470, "0700000a"),
    (0xA03BC494, "b91d00ea"), (0xA03C3B80, "000050e3"),
    (0xA03C3B84, "0700000a"), (0xA03C3B88, "38402de9"),
    (0xA03C3B8C, "453405e3"), (0xA03C3B90, "002090e5"),
    (0xA03C3B94, "553d44e3"), (0xA03C3B98, "030052e1"),
    (0xA03C3B9C, "0300000a"), (0xA03C3BB0, "000051e3"),
    (0xA03C3BB4, "0150a0e1"), (0xA03C3BB8, "0040a0e1"),
    (0xA03C3BBC, "0900000a"), (0xA03C3BC0, "50f4ffeb"),
)
PATH_PCS = tuple(pc for pc, _ in PATH)
STACK_WORDS = (
    (0xA139FEC0, 0x00707061), (0xA139FEC4, 0xA05648C8),
    (0xA139FEC8, 0x000023E4), (0xA139FECC, 0xA029E0D8),
)
WRITE_BYTES = struct.pack("<4I", *(value for _, value in STACK_WORDS))
INITIAL_REGS = {
    "r0": 3, "r1": 0x80000000, "r2": 0x1F, "r3": 0x00707061,
    "r4": 0xA05648C8, "r5": 0x23E4, "r6": 0xA01A4F34,
    "r7": 0, "r8": 0, "r9": 0, "r10": 0, "r11": 0,
    "r12": 0x01010101, "sp": STACK_POINTER, "lr": START,
    "cpsr": 0x800001D3,
}
FINAL_REGS = {
    "r0": OBJECT, "r1": 0xFFFFFFFF, "r2": MAGIC, "r3": MAGIC,
    "r4": OBJECT, "r5": 0xFFFFFFFF, "r6": 0xA01A4F34,
    "r7": 0, "r8": 0, "r9": 0, "r10": 0, "r11": 0,
    "r12": 0x01010101, "sp": STACK_WRITE_BASE,
    "lr": 0xA03C3BC4, "cpsr": 0xA00001D3,
}
EXPECTED_READ = (0xA03C3B90, OBJECT, 4)
WORD_WRITES = tuple((0xA03C3B88, addr, 4, value) for addr, value in STACK_WORDS)
MANIFEST_FIELDS = {
    "schema": "conditional-object-probe-environment/v2",
    "purpose": "offline environment evidence only; not an executable recipe or proof of load selection",
    "platform": {"os": "Windows", "architecture": "AMD64",
                 "wheel_tag": "cp37-abi3-win_amd64"},
    "python": {
        "executable": r"C:\Users\mytho\AppData\Local\Programs\Python\Python312\python.exe",
        "version": "3.12.3", "implementation": "CPython",
        "sha256": PYTHON_SHA256,
    },
    "distribution": {
        "name": "unicorn", "version": "2.1.4",
        "wheel_tag": "cp37-abi3-win_amd64",
        "source_root": r"F:\TEMP\opencode\yi-handoff-19b-libs",
    },
}


class ProbeError(RuntimeError):
    """A fail-closed input, environment, output, or result validation error."""


JSON_WHITESPACE = " \t\r\n"


def validate_stdout_result(stdout, *, eof, returncode, run_id):
    """Validate one internal worker record; it is not a public accepted result."""
    if eof is not True or type(returncode) is not int or returncode != 0:
        raise ProbeError("result stream is incomplete or process failed")
    if not isinstance(run_id, str) or not re.fullmatch(r"[0-9a-f]{32}", run_id):
        raise ProbeError("invalid expected run id")
    if not isinstance(stdout, bytes):
        raise ProbeError("result stream must be bytes")

    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ProbeError("duplicate JSON key")
            result[key] = value
        return result

    try:
        text = stdout.decode("utf-8")
        decoder = json.JSONDecoder(object_pairs_hook=unique_object,
                                   parse_constant=lambda _: (_ for _ in ()).throw(
                                       ProbeError("invalid JSON constant")))
        start = 0
        while start < len(text) and text[start] in JSON_WHITESPACE:
            start += 1
        doc, end = decoder.raw_decode(text, start)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProbeError("invalid or truncated result JSON") from exc
    if any(char not in JSON_WHITESPACE for char in text[end:]):
        raise ProbeError("extra stdout after result")
    expected = {
        "schema": "conditional-object-probe-worker/v1",
        "run_id": run_id,
        "raw_sha256": RAW_SHA256,
        "manifest_sha256": MANIFEST_SHA256,
        "python_sha256": PYTHON_SHA256,
        "unicorn_dll_sha256": UNICORN_DLL_SHA256,
        "unicorn_file_list_sha256": UNICORN_LIST_SHA256,
        "observation": "STOP",
        "stop_pc": "0xA03C0D08",
        "path": [f"0x{pc:08X}" for pc in PATH_PCS],
        "instruction_count": 22,
        "reads": [[pc, address, size] for pc, address, size in (EXPECTED_READ,)],
        "writes": [list(event) for event in WORD_WRITES],
        "registers": {name: f"0x{value:08X}" for name, value in FINAL_REGS.items()},
        "second_call": False,
        "cp15_executed": False,
    }
    if not _strict_json_equal(doc, expected):
        raise ProbeError("result schema, identity, hashes or STOP mismatch")
    return doc


def _controller_accept_worker_result(worker_record):
    """Only the controller converts a validated child observation into PASS."""
    accepted = dict(worker_record)
    accepted["schema"] = "conditional-object-probe-accepted/v1"
    accepted["result"] = "PASS"
    accepted["acceptance"] = "controller-validated-eof-exit0-runid-schema"
    del accepted["observation"]
    validate_public_result(accepted)
    return accepted


def validate_public_result(record):
    if not isinstance(record, dict):
        raise ProbeError("public result must be an object")
    expected = {
        "schema": "conditional-object-probe-accepted/v1",
        "run_id": record.get("run_id"),
        "raw_sha256": RAW_SHA256,
        "manifest_sha256": MANIFEST_SHA256,
        "python_sha256": PYTHON_SHA256,
        "unicorn_dll_sha256": UNICORN_DLL_SHA256,
        "unicorn_file_list_sha256": UNICORN_LIST_SHA256,
        "result": "PASS",
        "acceptance": "controller-validated-eof-exit0-runid-schema",
        "stop_pc": "0xA03C0D08",
        "path": [f"0x{pc:08X}" for pc in PATH_PCS],
        "instruction_count": 22,
        "reads": [[pc, address, size] for pc, address, size in (EXPECTED_READ,)],
        "writes": [list(event) for event in WORD_WRITES],
        "registers": {name: f"0x{value:08X}" for name, value in FINAL_REGS.items()},
        "second_call": False,
        "cp15_executed": False,
    }
    if not isinstance(expected["run_id"], str) or not re.fullmatch(
        r"[0-9a-f]{32}", expected["run_id"]
    ) or not _strict_json_equal(record, expected):
        raise ProbeError("public accepted result does not match the controller schema")
    return record


def _strict_json_equal(actual, expected):
    """JSON equality that never conflates bool/int or int/float."""
    if type(actual) is not type(expected):
        return False
    if isinstance(expected, dict):
        return (actual.keys() == expected.keys()
                and all(_strict_json_equal(actual[key], value)
                        for key, value in expected.items()))
    if isinstance(expected, list):
        return (len(actual) == len(expected)
                and all(_strict_json_equal(a, b)
                        for a, b in zip(actual, expected)))
    return actual == expected


def validate_image(data):
    if len(data) != RAW_SIZE:
        raise ProbeError(f"raw size mismatch: {len(data):#x}")
    digest = hashlib.sha256(data).hexdigest()
    if digest != RAW_SHA256:
        raise ProbeError(f"raw SHA-256 mismatch: {digest}")
    for pc, encoded in PATH:
        offset = pc - BASE
        if offset < 0 or data[offset:offset + 4] != bytes.fromhex(encoded):
            raise ProbeError(f"instruction bytes mismatch at {pc:#x}")
    return digest


def validate_code_trace(trace, stopped_pc):
    if tuple(trace) != PATH_PCS or stopped_pc != STOP:
        raise ProbeError("ordered PC path or pre-instruction STOP mismatch")


def validate_stop_observation(trace, stopped_pc, stop_hook_seen):
    if stop_hook_seen is not True:
        raise ProbeError("pre-instruction STOP hook was not observed")
    validate_code_trace(trace, stopped_pc)


def validate_write_events(events):
    """Require four exact 32-bit writes; aggregate/unknown events fail closed."""
    if tuple(events) != WORD_WRITES:
        raise ProbeError(f"four-word stack write allowlist mismatch: {tuple(events)!r}")


def validate_read_events(events):
    if tuple(events) != (EXPECTED_READ,):
        raise ProbeError(f"data read allowlist mismatch: {tuple(events)!r}")


def validate_registers(actual, expected):
    if actual != expected:
        differences = {
            name: (expected.get(name), actual.get(name))
            for name in expected.keys() | actual.keys()
            if expected.get(name) != actual.get(name)
        }
        raise ProbeError(f"register mismatch: {differences!r}")


def validate_stack_bytes(data):
    if data != WRITE_BYTES:
        raise ProbeError("final stack words mismatch")


def validate_manifest_bytes(raw):
    if hashlib.sha256(raw).hexdigest() != MANIFEST_SHA256:
        raise ProbeError("environment manifest SHA-256 mismatch")
    try:
        doc = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProbeError(f"invalid environment manifest JSON: {exc}") from exc
    for name, value in MANIFEST_FIELDS.items():
        if name == "distribution":
            continue
        if doc.get(name) != value:
            raise ProbeError(f"manifest field mismatch: {name}")
    distribution = doc.get("distribution")
    if not isinstance(distribution, dict) or any(
        distribution.get(key) != value
        for key, value in MANIFEST_FIELDS["distribution"].items()
    ):
        raise ProbeError("manifest field mismatch: distribution")
    files = distribution.get("files")
    if not isinstance(files, list) or len(files) != 36:
        raise ProbeError("manifest package scope must contain exactly 36 files")
    paths = []
    for item in files:
        if not isinstance(item, dict):
            raise ProbeError("invalid package-file record")
        rel = PureWindowsPath(item.get("path", ""))
        if rel.is_absolute() or rel.drive or ".." in rel.parts or not rel.parts:
            raise ProbeError("unsafe package-relative path")
        if rel.suffix.lower() == ".pyc":
            raise ProbeError("unverified bytecode is forbidden")
        if (type(item.get("size")) is not int or item["size"] < 0
                or not re.fullmatch(r"[0-9a-f]{64}", item.get("sha256", ""))
                or item.get("record_hash_verified") is not True):
            raise ProbeError("incomplete package-file evidence")
        paths.append(rel.as_posix())
    if len(set(paths)) != 36:
        raise ProbeError("duplicate package path")
    native = distribution.get("native_library")
    dll = next((entry for entry in files
                if entry["path"] == "unicorn/lib/unicorn.dll"), None)
    if (not isinstance(native, dict) or dll is None
            or native.get("path") != dll["path"]
            or native.get("sha256") != UNICORN_DLL_SHA256
            or dll["sha256"] != UNICORN_DLL_SHA256
            or native.get("size") != dll["size"]):
        raise ProbeError("native DLL evidence mismatch")
    record = distribution.get("record")
    if not isinstance(record, dict) or record.get("rows") != 63:
        raise ProbeError("RECORD evidence mismatch")
    bytecode = doc.get("bytecode_policy")
    if (not isinstance(bytecode, dict)
            or bytecode.get("source_contains_record_pyc_without_hash") is not True
            or bytecode.get("must_not_copy_or_use_unverified_bytecode") is not True
            or bytecode.get("must_not_modify_source_tree") is not True):
        raise ProbeError("bytecode policy mismatch")
    constraints = doc.get("integration_constraints")
    expected_constraints = {
        "verify_source_allowlist_in_place_before_use": True,
        "use_only_verified_bindings_from_approved_source": True,
        "exclude_unverified_bytecode": True,
        "trusted_environment_unchanged_from_verification_through_completion": True,
        "no_staging_or_output_files": True,
        "preload_native_dll_from_same_held_handle": True,
        "verify_loaded_dll_identity_before_cpu_creation": True,
        "assumes_no_protection_against_admin_hostile_same_user_or_active_path_swap": True,
        "no_cpu_emulation_or_guest_execution_is_authorized_by_this_manifest": True,
    }
    if not _strict_json_equal(constraints, expected_constraints):
        raise ProbeError("integration constraints mismatch")
    return doc


def validate_python_environment(manifest, *, platform_name, machine, version,
                                implementation, executable, executable_sha256,
                                flags, environ, loaded_modules, sys_path,
                                base_prefixes):
    if platform_name != "win32" or machine.upper() != "AMD64":
        raise ProbeError("runtime requires pinned Windows AMD64")
    expected = manifest["python"]
    if (implementation != expected["implementation"]
            or tuple(version) != (3, 12, 3)
            or str(PureWindowsPath(executable)).casefold()
            != expected["executable"].casefold()
            or executable_sha256 != expected["sha256"]):
        raise ProbeError("Python runtime does not match pinned interpreter")
    if not (flags.isolated and flags.no_site and flags.dont_write_bytecode):
        raise ProbeError("runtime requires Python -I -S -B")
    forbidden = ("LIBUNICORN_PATH", "PYTHONPATH", "PYTHONHOME",
                 "PYTHONUSERBASE", "UNICORN_PATH")
    if any(environ.get(name) for name in forbidden):
        raise ProbeError("Python/Unicorn import override is set")
    if any(name == "unicorn" or name.startswith("unicorn.")
           for name in loaded_modules):
        raise ProbeError("a Unicorn module is already imported")
    prefixes = tuple(str(PureWindowsPath(p)).casefold() for p in base_prefixes)
    for entry in sys_path:
        normalized = str(PureWindowsPath(entry)).casefold()
        if not any(normalized == prefix or normalized.startswith(prefix + "\\")
                   for prefix in prefixes):
            raise ProbeError(f"non-standard import path: {entry}")


def validate_source_files(manifest, *, file_reader, path_kind):
    """Verify exactly the manifest's source allowlist without reading pyc."""
    verified = []
    for item in manifest["distribution"]["files"]:
        relative = PureWindowsPath(item["path"]).as_posix()
        if path_kind(relative) != "regular":
            raise ProbeError(f"listed package path is not a regular file: {relative}")
        data = file_reader(relative)
        if (len(data) != item["size"]
                or hashlib.sha256(data).hexdigest() != item["sha256"]):
            raise ProbeError(f"package file hash/size mismatch: {relative}")
        verified.append((relative, data))
    if len(verified) != 36:
        raise ProbeError("in-place source allowlist verification is incomplete")
    return tuple(verified)


def _source_path(manifest, relative):
    root = Path(manifest["distribution"]["source_root"])
    return root.joinpath(*PureWindowsPath(relative).parts)


def _read_manifest():
    return validate_manifest_bytes(MANIFEST_PATH.read_bytes())


def _host_environment(manifest):
    exe_hash = hashlib.sha256(Path(sys.executable).read_bytes()).hexdigest()
    validate_python_environment(
        manifest, platform_name=sys.platform, machine=platform.machine(),
        version=sys.version_info[:3], implementation=platform.python_implementation(),
        executable=sys.executable, executable_sha256=exe_hash, flags=sys.flags,
        environ=os.environ, loaded_modules=sys.modules, sys_path=sys.path,
        base_prefixes=(sys.base_prefix, sys.base_exec_prefix),
    )
    root = Path(manifest["distribution"]["source_root"])

    def kind(relative):
        path = _source_path(manifest, relative)
        if path.is_symlink() or not path.is_file():
            return "other"
        return "regular"

    verified = validate_source_files(
        manifest, file_reader=lambda rel: _source_path(manifest, rel).read_bytes(),
        path_kind=kind,
    )
    if len(verified) != 36 or not root.is_dir():
        raise ProbeError("approved Unicorn source root or manifest allowlist invalid")
    return root, dict(verified)


class _PinnedSourceLoader(importlib.abc.Loader):
    def __init__(self, path):
        self.path = path

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        module.__file__ = str(self.path)
        code = compile(self.path.read_bytes(), str(self.path), "exec")
        exec(code, module.__dict__)


class _PinnedSourceFinder(importlib.abc.MetaPathFinder):
    def __init__(self, root, source_map):
        self.root, self.source_map = root, source_map

    def find_spec(self, fullname, path=None, target=None):
        del path, target
        if fullname != "unicorn" and not fullname.startswith("unicorn."):
            return None
        rel = fullname.replace(".", "/")
        candidates = (rel + ".py", rel + "/__init__.py")
        match = next((name for name in candidates if name in self.source_map), None)
        if match is None:
            raise ImportError(f"module outside pinned source allowlist: {fullname}")
        file_path = self.root.joinpath(*PureWindowsPath(match).parts)
        is_package = match.endswith("/__init__.py") or match == "unicorn/__init__.py"
        spec = importlib.util.spec_from_loader(
            fullname, _PinnedSourceLoader(file_path), origin=str(file_path),
            is_package=is_package,
        )
        if is_package:
            spec.submodule_search_locations = [str(file_path.parent)]
        return spec


def _hash_open_windows_file(path):
    """Open with read sharing only, hash that held handle, and return it for lifetime."""
    if os.name != "nt":
        raise ProbeError("pinned DLL check requires Windows")
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    create = kernel.CreateFileW
    create.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                       wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
    create.restype = wintypes.HANDLE
    handle = create(str(path), 0x80000000, 0x00000001, None, 3, 0x80, None)
    if handle == wintypes.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    read = kernel.ReadFile
    read.argtypes = (wintypes.HANDLE, wintypes.LPVOID, wintypes.DWORD,
                     ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID)
    read.restype = wintypes.BOOL
    chunks = []
    while True:
        buf = ctypes.create_string_buffer(1024 * 1024)
        count = wintypes.DWORD()
        if not read(handle, buf, len(buf), ctypes.byref(count), None):
            raise ctypes.WinError(ctypes.get_last_error())
        if not count.value:
            break
        chunks.append(buf.raw[:count.value])
    digest = hashlib.sha256(b"".join(chunks)).hexdigest()
    identity = _file_identity(handle)
    return handle, digest, identity


def _file_identity(handle):
    from ctypes import wintypes

    class FILETIME(ctypes.Structure):
        _fields_ = (("low", wintypes.DWORD), ("high", wintypes.DWORD))

    class BY_HANDLE_FILE_INFORMATION(ctypes.Structure):
        _fields_ = (
            ("attributes", wintypes.DWORD),
            ("creation", FILETIME), ("access", FILETIME), ("write", FILETIME),
            ("volume", wintypes.DWORD), ("size_high", wintypes.DWORD),
            ("size_low", wintypes.DWORD), ("links", wintypes.DWORD),
            ("index_high", wintypes.DWORD), ("index_low", wintypes.DWORD),
        )

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    function = kernel.GetFileInformationByHandle
    function.argtypes = (wintypes.HANDLE,
                         ctypes.POINTER(BY_HANDLE_FILE_INFORMATION))
    function.restype = wintypes.BOOL
    info = BY_HANDLE_FILE_INFORMATION()
    if not function(wintypes.HANDLE(handle), ctypes.byref(info)):
        raise ctypes.WinError(ctypes.get_last_error())
    return (info.volume, info.index_high, info.index_low)


def _file_identity_for_path(path):
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    create = kernel.CreateFileW
    create.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                       wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
    create.restype = wintypes.HANDLE
    handle = create(str(path), 0x80000000, 0x00000001, None, 3, 0x80, None)
    if handle == wintypes.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return _file_identity(handle)
    finally:
        kernel.CloseHandle(wintypes.HANDLE(handle))


def _module_path(handle):
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    fn = kernel.GetModuleFileNameW
    fn.argtypes = (wintypes.HMODULE, wintypes.LPWSTR, wintypes.DWORD)
    fn.restype = wintypes.DWORD
    buf = ctypes.create_unicode_buffer(32768)
    size = fn(wintypes.HMODULE(handle), buf, len(buf))
    if not size or size >= len(buf):
        raise ProbeError("cannot identify loaded Unicorn DLL")
    return Path(buf.value)


def _import_pinned_unicorn(root, source_map, dll_path, held_dll,
                           held_identity):
    """Import only pinned Python source and force the binding to the verified DLL."""
    import ctypes.util
    import importlib.resources
    source_root = str(root)
    sys.path.insert(0, source_root)
    finder = _PinnedSourceFinder(root, source_map)
    sys.meta_path.insert(0, finder)
    original = ctypes.cdll.LoadLibrary
    original_files = importlib.resources.files
    approved = str(dll_path.resolve()).casefold()
    native = ctypes.WinDLL(
        approved, winmode=0x00000100 | 0x00000800
    )  # DLL_LOAD_DIR | SYSTEM32; no CWD/PATH search

    def only_verified(name):
        if str(name).casefold() != approved:
            raise OSError("DLL load denied outside verified Unicorn DLL")
        return native

    ctypes.cdll.LoadLibrary = only_verified
    importlib.resources.files = lambda package: root / "unicorn"
    try:
        unicorn = importlib.import_module("unicorn")
        binding = sys.modules["unicorn.unicorn_py3.unicorn"]
        if unicorn.__version__ != "2.1.4" or binding.uclib._handle != native._handle:
            raise ProbeError("Unicorn binding selected an unexpected DLL")
        loaded_path = _module_path(binding.uclib._handle)
        if (loaded_path.resolve() != dll_path.resolve()
                or _file_identity_for_path(loaded_path) != held_identity):
            raise ProbeError("loaded Unicorn DLL path mismatch")
        for name, module in tuple(sys.modules.items()):
            if name == "unicorn" or name.startswith("unicorn."):
                p = Path(module.__file__).resolve()
                if not p.is_relative_to(root.resolve()) or p.suffix != ".py":
                    raise ProbeError(f"Unicorn import escaped pinned source: {name}")
        return unicorn, native, loaded_path
    finally:
        ctypes.cdll.LoadLibrary = original
        importlib.resources.files = original_files
        del ctypes.util
        # held_dll intentionally remains referenced by caller for process lifetime
        _ = held_dll


def _preflight(raw_path):
    raw = Path(raw_path).read_bytes()
    return _preflight_buffer(raw)


def _preflight_buffer(raw):
    digest = validate_image(raw)
    manifest = _read_manifest()
    root, source_map = _host_environment(manifest)
    dll_path = root / "unicorn" / "lib" / "unicorn.dll"
    held, dll_hash, identity = _hash_open_windows_file(dll_path)
    if dll_hash != UNICORN_DLL_SHA256:
        raise ProbeError("verified DLL handle hash mismatch")
    return raw, digest, manifest, root, source_map, dll_path, held, identity


def _collect_child_result(run_id, raw, child_runner):
    """Run an injected child transport and validate its complete exchange."""
    stdout, stderr, returncode, eof = child_runner(run_id, raw)
    if eof is not True:
        raise ProbeError("child stdout did not reach EOF")
    try:
        result = validate_stdout_result(
            stdout, eof=eof, returncode=returncode, run_id=run_id
        )
    except ProbeError as exc:
        diagnostic = stderr.decode("utf-8", errors="replace").strip()
        if diagnostic:
            raise ProbeError(f"{exc}; child stderr: {diagnostic}") from exc
        raise
    if stderr:
        sys.stderr.buffer.write(stderr)
        sys.stderr.buffer.flush()
    return _controller_accept_worker_result(result)


def _spawn_worker(run_id, raw):
    command = [
        sys.executable, "-I", "-S", "-B", str(Path(__file__).resolve()),
        "--execute", "--_worker", "--run-id", run_id,
    ]
    process = subprocess.Popen(
        command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    stdout, stderr = process.communicate(input=raw)
    return stdout, stderr, process.returncode, True


def execute_once(raw_path, run_id, *, child_runner=None):
    """Controller owns the expected ID and accepts only a complete child record."""
    if not isinstance(run_id, str) or not re.fullmatch(r"[0-9a-f]{32}", run_id):
        raise ProbeError("run id must be supplied as 32 lowercase hex characters")
    raw, _, _, _, _, _, held, _ = _preflight(raw_path)
    try:
        result = _collect_child_result(
            run_id, raw, child_runner or _spawn_worker
        )
    finally:
        _close_windows_handle(held)
    return result


def _close_windows_handle(handle):
    if os.name == "nt":
        from ctypes import wintypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        kernel.CloseHandle.restype = wintypes.BOOL
        if not kernel.CloseHandle(wintypes.HANDLE(handle)):
            raise ctypes.WinError(ctypes.get_last_error())


def _worker_execute(raw, run_id):
    if not isinstance(run_id, str) or not re.fullmatch(r"[0-9a-f]{32}", run_id):
        raise ProbeError("invalid worker run id")
    raw, digest, manifest, root, source_map, dll_path, held, identity = _preflight_buffer(raw)
    unicorn, native, loaded_path = _import_pinned_unicorn(
        root, source_map, dll_path, held, identity
    )
    return _run_one_guest(
        raw, digest, manifest, unicorn, native, loaded_path, run_id
    )


def check_environment(raw_path):
    _, digest, _, root, source_map, dll_path, held, identity = _preflight(raw_path)
    unicorn, native, loaded_path = _import_pinned_unicorn(
        root, source_map, dll_path, held, identity
    )
    if unicorn.__version__ != "2.1.4" or native._handle != sys.modules[
        "unicorn.unicorn_py3.unicorn"
    ].uclib._handle:
        raise ProbeError("host-only Unicorn environment verification failed")
    return {
        "raw_sha256": digest, "python_sha256": PYTHON_SHA256,
        "manifest_sha256": MANIFEST_SHA256, "unicorn_dll_sha256": UNICORN_DLL_SHA256,
        "unicorn_file_list_sha256": UNICORN_LIST_SHA256,
        "loaded_dll": str(loaded_path), "python_files_verified": 36,
        "binding_version": unicorn.__version__, "cpu_created": False,
    }


def _run_one_guest(raw, raw_digest, manifest, unicorn, native_handle,
                   actual_dll, run_id):
    from unicorn import (
        Uc, UC_ARCH_ARM, UC_HOOK_CODE, UC_HOOK_MEM_INVALID,
        UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_HOOK_INSN_INVALID,
        UC_MEM_READ, UC_MEM_WRITE, UC_MODE_ARM, UC_PROT_EXEC,
        UC_PROT_READ, UC_PROT_WRITE,
    )
    from unicorn.arm_const import (
        UC_ARM_REG_CPSR, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0,
        UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4,
        UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8,
        UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11, UC_ARM_REG_R12,
        UC_ARM_REG_SP,
    )
    del native_handle, actual_dll
    page = 0x1000
    code_size = (len(raw) + page - 1) & ~(page - 1)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(BASE, code_size, UC_PROT_READ | UC_PROT_WRITE)
    cpu.mem_write(BASE, raw)
    cpu.mem_protect(BASE, code_size, UC_PROT_READ | UC_PROT_EXEC)
    cpu.mem_map(STACK_BASE, STACK_SIZE, UC_PROT_READ | UC_PROT_WRITE)
    cpu.mem_write(STACK_BASE, bytes([STACK_CANARY]) * STACK_SIZE)
    object_page = OBJECT & ~(page - 1)
    cpu.mem_map(object_page, page, UC_PROT_READ | UC_PROT_WRITE)
    cpu.mem_write(OBJECT, struct.pack("<I", MAGIC))
    cpu.mem_protect(object_page, page, UC_PROT_READ)
    regs = {
        "r0": UC_ARM_REG_R0, "r1": UC_ARM_REG_R1, "r2": UC_ARM_REG_R2,
        "r3": UC_ARM_REG_R3, "r4": UC_ARM_REG_R4, "r5": UC_ARM_REG_R5,
        "r6": UC_ARM_REG_R6, "r7": UC_ARM_REG_R7, "r8": UC_ARM_REG_R8,
        "r9": UC_ARM_REG_R9, "r10": UC_ARM_REG_R10, "r11": UC_ARM_REG_R11,
        "r12": UC_ARM_REG_R12, "sp": UC_ARM_REG_SP, "lr": UC_ARM_REG_LR,
        "cpsr": UC_ARM_REG_CPSR,
    }
    for name, value in INITIAL_REGS.items():
        cpu.reg_write(regs[name], value)
    cpu.reg_write(UC_ARM_REG_PC, START)
    trace, reads, writes = [], [], []
    state = {"fatal": None, "stop": None, "stop_hook_seen": False}

    def halt(reason, fatal=False):
        if state["stop"] is None:
            state["stop"] = reason
        if fatal:
            state["fatal"] = reason
        cpu.emu_stop()

    def on_code(uc, address, size, _):
        del uc
        if address == STOP:
            state["stop_hook_seen"] = True
            if size == 4 and tuple(trace) == PATH_PCS:
                halt("STOP before 0xA03C0D08")
            else:
                halt("unexpected pre-instruction STOP state", fatal=True)
            return
        index = len(trace)
        if index >= len(PATH) or (address, size) != (PATH[index][0], 4):
            halt(f"unexpected PC/instruction size {address:#x}/{size}", fatal=True)
            return
        trace.append(address)

    def on_memory(uc, access, address, size, value, _):
        pc = uc.reg_read(UC_ARM_REG_PC)
        if access == UC_MEM_READ:
            event = (pc, address, size)
            if event != EXPECTED_READ or reads:
                halt(f"unexpected data read {event!r}", fatal=True)
            else:
                reads.append(event)
            return
        if access == UC_MEM_WRITE:
            # Normal memory hooks are not a pre-access barrier: a rejected STM
            # may finish. Its entire address space is disposable synthetic RAM;
            # fatal state prevents PASS/reporting regardless of final write.
            if size != 4:
                halt(f"unexpected non-word write {pc:#x}/{address:#x}/{size}", fatal=True)
                return
            event = (pc, address, size, value)
            writes.append(event)
            if tuple(writes) != WORD_WRITES[:len(writes)]:
                halt(f"unexpected data write {event!r}", fatal=True)
            return
        halt(f"unexpected memory access kind {access}", fatal=True)

    def on_invalid(uc, access, address, size, value, _):
        del value
        halt(f"invalid memory {uc.reg_read(UC_ARM_REG_PC):#x}/{access}/{address:#x}/{size}",
             fatal=True)
        return False

    def on_bad_instruction(uc, _):
        del uc
        halt("invalid instruction", fatal=True)
        return False

    cpu.hook_add(UC_HOOK_CODE, on_code)
    cpu.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, on_memory)
    cpu.hook_add(UC_HOOK_MEM_INVALID, on_invalid)
    cpu.hook_add(UC_HOOK_INSN_INVALID, on_bad_instruction)
    try:
        cpu.emu_start(START, 0, count=INSTRUCTION_BUDGET)
    except Exception as exc:
        halt(f"emulator exception: {type(exc).__name__}: {exc}", fatal=True)
    if state["fatal"]:
        raise ProbeError(state["fatal"])
    pc = cpu.reg_read(UC_ARM_REG_PC)
    validate_stop_observation(trace, pc, state["stop_hook_seen"])
    validate_read_events(reads)
    validate_write_events(writes)
    actual = {name: cpu.reg_read(regs[name]) for name in FINAL_REGS}
    validate_registers(actual, FINAL_REGS)
    validate_stack_bytes(bytes(cpu.mem_read(STACK_WRITE_BASE, 16)))
    untouched = (
        bytes(cpu.mem_read(STACK_BASE, STACK_WRITE_BASE - STACK_BASE))
        + bytes(cpu.mem_read(STACK_WRITE_BASE + 16,
                             STACK_BASE + STACK_SIZE - STACK_WRITE_BASE - 16))
    )
    if untouched != bytes([STACK_CANARY]) * (STACK_SIZE - 16):
        raise ProbeError("stack canary changed outside STM range")
    return {
        "schema": "conditional-object-probe-worker/v1",
        "run_id": run_id,
        "raw_sha256": raw_digest,
        "manifest_sha256": MANIFEST_SHA256,
        "python_sha256": PYTHON_SHA256,
        "unicorn_dll_sha256": UNICORN_DLL_SHA256,
        "unicorn_file_list_sha256": UNICORN_LIST_SHA256,
        "observation": "STOP",
        "stop_pc": f"0x{pc:08X}",
        "path": [f"0x{value:08X}" for value in trace],
        "instruction_count": len(trace),
        "reads": [list(event) for event in reads],
        "writes": [list(event) for event in writes],
        "registers": {name: f"0x{value:08X}" for name, value in actual.items()},
        "second_call": False,
        "cp15_executed": False,
    }


def preflight_raw(raw_path):
    return validate_image(Path(raw_path).read_bytes())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--raw", type=Path, default=RAW_DEFAULT)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--check-environment", action="store_true")
    parser.add_argument("--run-id")
    parser.add_argument("--_worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args._worker:
        # Reject unauthorized worker invocation before touching stdin or runtime setup.
        if not args.execute or args.check_environment or args.run_id is None:
            parser.error("invalid internal worker invocation")
        try:
            result = _worker_execute(sys.stdin.buffer.read(), args.run_id)
        except (OSError, ProbeError) as exc:
            print(f"WORKER BLOCKED: {exc}", file=sys.stderr)
            return 1
        print(json.dumps(result, separators=(",", ":")))
        return 0
    if args.execute and args.check_environment:
        parser.error("--execute and --check-environment are mutually exclusive")
    if args.execute and args.run_id is None:
        parser.error("--execute requires caller-supplied --run-id")
    if not args.execute and args.run_id is not None:
        parser.error("--run-id is valid only with --execute")
    if not args.execute and not args.check_environment:
        try:
            digest = preflight_raw(args.raw)
        except (OSError, ProbeError) as exc:
            print(f"PREFLIGHT BLOCKED: {exc}", file=sys.stderr)
            return 1
        print(json.dumps({
            "schema": "conditional-object-probe-preflight/v1",
            "raw_sha256": digest, "manifest_sha256": MANIFEST_SHA256,
            "cpu_created": False, "unicorn_imported": False,
        }, separators=(",", ":")))
        return 0
    try:
        if args.check_environment:
            result = check_environment(args.raw)
        else:
            result = execute_once(args.raw, args.run_id)
    except (OSError, ProbeError) as exc:
        print(f"BLOCKED: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
