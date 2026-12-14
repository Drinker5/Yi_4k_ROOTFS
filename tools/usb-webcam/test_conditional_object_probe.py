#!/usr/bin/env python3
"""Pure-host contract tests. Never imports Unicorn or creates a CPU."""
import ast
import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import unittest
from unittest import mock


MODULE_PATH = Path(__file__).with_name("conditional_object_probe.py")
MANIFEST_PATH = MODULE_PATH.with_name("conditional_object_probe.environment.json")
SPEC = importlib.util.spec_from_file_location("conditional_object_probe", MODULE_PATH)
probe = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(probe)


class HostContractTests(unittest.TestCase):
    def test_exact_environment_manifest_schema_and_pin(self):
        raw = MANIFEST_PATH.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), probe.MANIFEST_SHA256)
        manifest = probe.validate_manifest_bytes(raw)
        self.assertEqual(manifest["python"]["version"], "3.12.3")
        self.assertEqual(len(manifest["distribution"]["files"]), 36)
        self.assertTrue(manifest["bytecode_policy"]["source_contains_record_pyc_without_hash"])
        self.assertEqual(manifest["schema"], "conditional-object-probe-environment/v2")
        self.assertEqual(set(manifest["integration_constraints"]), {
            "verify_source_allowlist_in_place_before_use",
            "use_only_verified_bindings_from_approved_source",
            "exclude_unverified_bytecode",
            "trusted_environment_unchanged_from_verification_through_completion",
            "no_staging_or_output_files",
            "preload_native_dll_from_same_held_handle",
            "verify_loaded_dll_identity_before_cpu_creation",
            "assumes_no_protection_against_admin_hostile_same_user_or_active_path_swap",
            "no_cpu_emulation_or_guest_execution_is_authorized_by_this_manifest",
        })
        self.assertTrue(all(value is True
                            for value in manifest["integration_constraints"].values()))
        self.assertEqual(manifest["distribution"]["native_library"]["sha256"],
                         probe.UNICORN_DLL_SHA256)

    def test_manifest_corruption_and_manifest_scope_mutations_fail(self):
        raw = MANIFEST_PATH.read_bytes()
        for changed in (
            raw.replace(b"Windows", b"windows", 1),
            raw.replace(b"source_contains_record_pyc_without_hash",
                        b"source_contains_record_pyc_without_hass", 1),
        ):
            with self.subTest(changed=changed[:64]), self.assertRaises(probe.ProbeError):
                probe.validate_manifest_bytes(changed)

    def test_path_and_stop_are_exact_22_instructions(self):
        self.assertEqual(len(probe.PATH), 22)
        self.assertEqual(probe.INSTRUCTION_BUDGET, 23)
        probe.validate_code_trace(probe.PATH_PCS, probe.STOP)
        for trace, stop in ((probe.PATH_PCS[::-1], probe.STOP),
                            (probe.PATH_PCS, probe.STOP + 4),
                            (probe.PATH_PCS[:-1], probe.STOP)):
            with self.subTest(trace=trace, stop=stop), self.assertRaises(probe.ProbeError):
                probe.validate_code_trace(trace, stop)
        probe.validate_registers(dict(probe.FINAL_REGS), probe.FINAL_REGS)
        probe.validate_stop_observation(probe.PATH_PCS, probe.STOP, True)
        with self.assertRaises(probe.ProbeError):
            probe.validate_stop_observation(probe.PATH_PCS, probe.STOP, False)

    def test_raw_validator_rejects_bad_size_and_instruction_data(self):
        with self.assertRaises(probe.ProbeError):
            probe.validate_image(b"wrong size")
        good_shape = bytearray(probe.RAW_SIZE)
        for pc, encoded in probe.PATH:
            offset = pc - probe.BASE
            good_shape[offset:offset + 4] = bytes.fromhex(encoded)
        with self.assertRaises(probe.ProbeError):
            probe.validate_image(good_shape)

    def test_write_allowlist_accepts_only_four_exact_word_events(self):
        probe.validate_write_events(probe.WORD_WRITES)
        bad = (
            probe.WORD_WRITES[:-1],
            (probe.WORD_WRITES[0],) * 4,
            ((0xA03C3B88, probe.STACK_WRITE_BASE, 16, 0),),
            tuple((pc, addr, 8, value) for pc, addr, _, value in probe.WORD_WRITES),
        )
        for events in bad:
            with self.subTest(events=events), self.assertRaises(probe.ProbeError):
                probe.validate_write_events(events)

    def test_read_register_stack_contracts(self):
        probe.validate_read_events((probe.EXPECTED_READ,))
        with self.assertRaises(probe.ProbeError):
            probe.validate_read_events(((0xA03C3B90, probe.OBJECT, 8),))
        probe.validate_registers(dict(probe.FINAL_REGS), probe.FINAL_REGS)
        with self.assertRaises(probe.ProbeError):
            probe.validate_registers(dict(probe.FINAL_REGS, r7=1), probe.FINAL_REGS)
        probe.validate_stack_bytes(probe.WRITE_BYTES)
        with self.assertRaises(probe.ProbeError):
            probe.validate_stack_bytes(bytes(len(probe.WRITE_BYTES)))

    def test_stdout_receiver_accepts_only_complete_exact_result(self):
        run_id = "0123456789abcdef0123456789abcdef"
        result = {
            "schema": "conditional-object-probe-worker/v1", "run_id": run_id,
            "raw_sha256": probe.RAW_SHA256,
            "manifest_sha256": probe.MANIFEST_SHA256,
            "python_sha256": probe.PYTHON_SHA256,
            "unicorn_dll_sha256": probe.UNICORN_DLL_SHA256,
            "unicorn_file_list_sha256": probe.UNICORN_LIST_SHA256,
            "observation": "STOP", "stop_pc": "0xA03C0D08",
            "path": [f"0x{pc:08X}" for pc in probe.PATH_PCS],
            "instruction_count": 22,
            "reads": [list(probe.EXPECTED_READ)],
            "writes": [list(event) for event in probe.WORD_WRITES],
            "registers": {name: f"0x{value:08X}"
                          for name, value in probe.FINAL_REGS.items()},
            "second_call": False, "cp15_executed": False,
        }
        payload = json.dumps(result, separators=(",", ":")).encode()
        self.assertEqual(probe.validate_stdout_result(
            payload, eof=True, returncode=0, run_id=run_id), result)
        self.assertEqual(probe.validate_stdout_result(
            b" \t\r\n" + payload + b"\r\n \t", eof=True,
            returncode=0, run_id=run_id), result)
        with self.assertRaises(probe.ProbeError):
            probe.validate_public_result(result)
        cases = (
            (payload[:-1], True, 0, run_id),
            (payload + b"{}", True, 0, run_id),
            (payload + b"\nnoise", True, 0, run_id),
            (b"\v" + payload, True, 0, run_id),
            (b"\xc2\xa0" + payload, True, 0, run_id),
            (payload + b"\v", True, 0, run_id),
            (payload + b"\xc2\xa0", True, 0, run_id),
            (b" " + payload + b" {}", True, 0, run_id),
            (payload, False, 0, run_id),
            (payload, True, 1, run_id),
            (payload, True, 0, "f" * 32),
            (payload.replace(b'"STOP"', b'"FAIL"'), True, 0, run_id),
            (payload.replace(b'"instruction_count":22', b'"instruction_count":23'),
             True, 0, run_id),
            (payload.replace(b'"instruction_count":22', b'"instruction_count":22.0'),
             True, 0, run_id),
            (payload.replace(b'"second_call":false', b'"second_call":0'),
             True, 0, run_id),
            (payload.replace(b'"reads":[[', b'"reads":[[', 1).replace(
                b',4]],"writes"', b',true]],"writes"', 1), True, 0, run_id),
            (payload[:-1] + b',"unexpected":true}', True, 0, run_id),
            (b'{"schema":"x","schema":"y"}', True, 0, run_id),
            (b'{"x":NaN}', True, 0, run_id),
        )
        for data, eof, code, expected_id in cases:
            with self.subTest(data=data[:30]), self.assertRaises(probe.ProbeError):
                probe.validate_stdout_result(
                    data, eof=eof, returncode=code, run_id=expected_id
                )

    def test_controller_accepts_only_complete_fake_child_exchange(self):
        run_id = "0123456789abcdef0123456789abcdef"
        result = {
            "schema": "conditional-object-probe-worker/v1", "run_id": run_id,
            "raw_sha256": probe.RAW_SHA256,
            "manifest_sha256": probe.MANIFEST_SHA256,
            "python_sha256": probe.PYTHON_SHA256,
            "unicorn_dll_sha256": probe.UNICORN_DLL_SHA256,
            "unicorn_file_list_sha256": probe.UNICORN_LIST_SHA256,
            "observation": "STOP", "stop_pc": "0xA03C0D08",
            "path": [f"0x{pc:08X}" for pc in probe.PATH_PCS],
            "instruction_count": 22, "reads": [list(probe.EXPECTED_READ)],
            "writes": [list(event) for event in probe.WORD_WRITES],
            "registers": {name: f"0x{value:08X}"
                          for name, value in probe.FINAL_REGS.items()},
            "second_call": False, "cp15_executed": False,
        }
        record = json.dumps(result, separators=(",", ":")).encode()
        def fake_child(exchange):
            def run(child_id, raw):
                self.assertEqual(child_id, run_id)
                self.assertEqual(raw, b"controller-owned-input")
                return exchange
            return run

        good = (record, b"", 0, True)
        def through_controller(exchange):
            with mock.patch.object(
                probe, "_preflight",
                return_value=(b"controller-owned-input", probe.RAW_SHA256,
                              {}, Path("unused"), {}, Path("unused"), 1, (0, 0, 0)),
            ), mock.patch.object(probe, "_close_windows_handle") as close_handle, \
                    mock.patch.object(probe, "_run_one_guest",
                                      side_effect=AssertionError("guest path reached")):
                returned = probe.execute_once(
                    "unused-raw-path", run_id, child_runner=fake_child(exchange)
                )
                close_handle.assert_called_once_with(1)
                return returned

        accepted = dict(result)
        accepted["schema"] = "conditional-object-probe-accepted/v1"
        accepted["result"] = "PASS"
        accepted["acceptance"] = "controller-validated-eof-exit0-runid-schema"
        del accepted["observation"]
        self.assertIs(probe.validate_public_result(accepted), accepted)
        self.assertEqual(through_controller(good), accepted)
        self.assertEqual(accepted["schema"], "conditional-object-probe-accepted/v1")
        self.assertEqual(accepted["result"], "PASS")
        wrong_id = dict(result, run_id="f" * 32)
        rejected = (
            (json.dumps(wrong_id).encode(), b"", 0, True),
            (record[:-1], b"", 0, True),
            (record + b"{}", b"", 0, True),
            (record, b"child failed", 7, True),
            (record, b"", 0, False),
        )
        for exchange in rejected:
            with self.subTest(exchange=exchange[1:]), self.assertRaises(probe.ProbeError):
                through_controller(exchange)

    def test_worker_requires_literal_execute_before_stdin_or_worker_call(self):
        run_id = "0123456789abcdef0123456789abcdef"

        class NoStdinRead:
            @property
            def buffer(self):
                raise AssertionError("unauthorized worker read stdin")

        for argv in (
            ["--_worker", "--run-id", run_id],
            ["--_w", "--execute", "--run-id", run_id],
            ["--_worker", "--exec", "--run-id", run_id],
        ):
            with self.subTest(argv=argv), \
                    mock.patch.object(probe.sys, "stdin", NoStdinRead()), \
                    mock.patch.object(probe, "_worker_execute") as worker, \
                    contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as caught:
                    probe.main(argv)
                self.assertEqual(caught.exception.code, 2)
                worker.assert_not_called()

    def test_python_gate_requires_exact_pinned_isolated_context(self):
        manifest = probe.validate_manifest_bytes(MANIFEST_PATH.read_bytes())
        valid = dict(
            platform_name="win32", machine="AMD64", version=(3, 12, 3),
            implementation="CPython", executable=manifest["python"]["executable"],
            executable_sha256=probe.PYTHON_SHA256,
            flags=type("Flags", (), {"isolated": True, "no_site": True,
                                     "dont_write_bytecode": True})(),
            environ={}, loaded_modules={},
            sys_path=[r"C:\Python312", r"C:\Python312\Lib"],
            base_prefixes=(r"C:\Python312",),
        )
        probe.validate_python_environment(manifest, **valid)
        overrides = (
            {"platform_name": "linux"}, {"machine": "ARM64"},
            {"version": (3, 12, 10)}, {"executable_sha256": "0" * 64},
            {"loaded_modules": {"unicorn": object()}},
            {"environ": {"LIBUNICORN_PATH": "elsewhere"}},
            {"sys_path": [r"C:\untrusted"]},
        )
        for change in overrides:
            args = dict(valid)
            args.update(change)
            with self.subTest(change=change), self.assertRaises(probe.ProbeError):
                probe.validate_python_environment(manifest, **args)

    def test_allowlist_verifies_all_36_and_fails_before_read_on_bad_kind(self):
        manifest = probe.validate_manifest_bytes(MANIFEST_PATH.read_bytes())
        root = Path(manifest["distribution"]["source_root"])
        def source_path(relative):
            return root.joinpath(*Path(relative).parts)
        verified = probe.validate_source_files(
            manifest, file_reader=lambda rel: source_path(rel).read_bytes(),
            path_kind=lambda rel: "regular" if source_path(rel).is_file() else "missing",
        )
        self.assertEqual(len(verified), 36)
        read = []
        with self.assertRaises(probe.ProbeError):
            probe.validate_source_files(
                manifest, file_reader=lambda rel: read.append(rel),
                path_kind=lambda _: "reparse",
            )
        self.assertEqual(read, [])

    def test_guest_cpu_and_emulation_confined_to_guest_function(self):
        tree = ast.parse(MODULE_PATH.read_text(encoding="utf-8"))
        parents = {}
        for parent in ast.walk(tree):
            for child in ast.iter_child_nodes(parent):
                parents[child] = parent
        emu = [node for node in ast.walk(tree)
               if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
               and node.func.attr == "emu_start"]
        self.assertEqual(len(emu), 1)
        enclosing = emu[0]
        while enclosing in parents and not isinstance(enclosing, ast.FunctionDef):
            enclosing = parents[enclosing]
        self.assertEqual(enclosing.name, "_run_one_guest")
        cpu_calls = [node for node in ast.walk(tree)
                     if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                     and node.func.id == "Uc"]
        self.assertEqual(len(cpu_calls), 1)
        self.assertEqual(probe.validate_stdout_result.__name__,
                         "validate_stdout_result")
        check = next(node for node in ast.walk(tree)
                     if isinstance(node, ast.FunctionDef)
                     and node.name == "check_environment")
        names = {node.id for node in ast.walk(check) if isinstance(node, ast.Name)}
        attrs = {node.attr for node in ast.walk(check)
                 if isinstance(node, ast.Attribute)}
        self.assertNotIn("Uc", names)
        self.assertNotIn("emu_start", attrs)
        self.assertNotIn("_run_one_guest", names)
        worker = next(node for node in ast.walk(tree)
                      if isinstance(node, ast.FunctionDef)
                      and node.name == "_worker_execute")
        worker_names = {node.id for node in ast.walk(worker)
                        if isinstance(node, ast.Name)}
        self.assertNotIn("_controller_accept_worker_result", worker_names)
        controller = next(node for node in ast.walk(tree)
                          if isinstance(node, ast.FunctionDef)
                          and node.name == "_collect_child_result")
        validate_line = next(node.lineno for node in ast.walk(controller)
                             if isinstance(node, ast.Call)
                             and isinstance(node.func, ast.Name)
                             and node.func.id == "validate_stdout_result")
        accept_line = next(node.lineno for node in ast.walk(controller)
                           if isinstance(node, ast.Call)
                           and isinstance(node.func, ast.Name)
                           and node.func.id == "_controller_accept_worker_result")
        self.assertLess(validate_line, accept_line)

    def test_stdout_cli_has_explicit_execute_and_no_file_output_surface(self):
        tree = ast.parse(MODULE_PATH.read_text(encoding="utf-8"))
        source = MODULE_PATH.read_text(encoding="utf-8")
        self.assertIn("allow_abbrev=False", source)
        for removed in ("WINDOWS_OUTPUT_HANDLE_LOCK_READY", "_write_report_exclusive",
                        "_stage_allowlist", "_create_fresh_output", "--output-root"):
            self.assertNotIn(removed, source)
        self.assertNotIn("os.open(", source)
        self.assertNotIn("mkdir(", source)


if __name__ == "__main__":
    unittest.main()
