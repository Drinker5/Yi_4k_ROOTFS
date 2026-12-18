"""Execute the original Python run_case with fake memory, never firmware."""
import ast
import contextlib
import importlib.util
import io
from pathlib import Path
import struct
import types
import unittest

HERE = Path(__file__).parent


def load_local(name):
    spec = importlib.util.spec_from_file_location(name, HERE / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class IntegrationTests(unittest.TestCase):
    def exercise(self, mode, registered=True):
        helper = load_local("uvc_fake_driver")
        queues = load_local("uvc_queue")
        source = HERE / "check_uvc_fifo_link.py"
        tree = ast.parse(source.read_text(encoding="utf-8"))
        ns = {"__file__": str(source), "struct": struct, "Path": Path,
              "PendingQueues": queues.PendingQueues, "UC_HOOK_CODE": 1}
        for i, name in enumerate(("R0", "R1", "R2", "R3", "R4", "R6",
                                  "R7", "SP", "LR", "PC")):
            ns[name] = i
        # Reuse actual constant assignments, without executing module imports.
        for node in tree.body:
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant):
                exec(compile(ast.Module(body=[node], type_ignores=[]),
                             str(source), "exec"), ns)
        starts = []

        class CPU(helper.FakeCPU):
            def invoke(self, address, **regs):
                for name, value in regs.items():
                    self.reg_write(ns[name], value)
                for callback in list(self.hooks):
                    callback(self, address, 4, None)

            def emu_start(self, begin, until, count=0):
                starts.append(begin)
                if begin == ns["PUBLISH"]:
                    self.mem_write(0x5000, b"A" * 16)
                    self.invoke(0xA03BC598, R0=ns["scheduler_queue"],
                                R1=0x5000, R2=0, R3=0, LR=begin + 16)
                elif mode != "pending":
                    self.invoke(0xA03BC4AC, R0=ns["scheduler_queue"],
                                R1=0, R3=0x6000, R7=0x7000)
                    if mode == "payload":
                        self.mem_write(0x5000, b"B" * 20)
                        self.invoke(0xA03BC598, R0=ns["payload_fifo"],
                                    R1=0x5000)
                        self.invoke(0xA03BC56C, R0=ns["payload_fifo"],
                                    R1=0x6100)
                self.reg_write(ns["PC"], begin if mode == "budget" else until)

        manager = types.SimpleNamespace(Uc=CPU, trial=None)
        original = manager.Uc

        def replay(*args):
            if mode == "exception":
                raise ValueError("injected replay failure")
            cpu = manager.Uc()
            def word(address, value):
                cpu.mem_write(address, struct.pack("<I", value))
            producer, virtual = 0xA3000000, 0xA3000D90
            for address, value in (
                (0xA19CA388, producer), (0xA1966190, producer),
                (producer + 4, producer), (producer + 8, ns["SUBSCRIBER"]),
                (0xA13C82D8, ns["SUBSCRIBER"]), (producer + 12, 1),
                (0xA142FB60, virtual), (virtual + 16, producer)):
                word(address, value)
            cpu.hook_add(1, lambda *args: None)

        ns["importlib"] = types.SimpleNamespace(import_module=lambda _: manager)
        ns["runpy"] = types.SimpleNamespace(run_path=lambda *a, **k: {"replay": replay})
        helper.compile_harness_functions(source, ["run_case"], ns)
        output = io.StringIO()
        try:
            with contextlib.redirect_stdout(output):
                result = ns["run_case"](b"", 1, registered)
            return result, starts, output.getvalue()
        finally:
            self.assertIs(manager.Uc, original)

    def test_scheduler_drain_both_controls(self):
        for registered in (True, False):
            _, starts, _ = self.exercise("drain", registered)
            self.assertEqual(len(starts), 2)

    def test_pending_fails_both_controls(self):
        for registered in (True, False):
            with self.assertRaisesRegex(RuntimeError, "queue budget"):
                self.exercise("pending", registered)

    def test_budget_fails(self):
        with self.assertRaisesRegex(RuntimeError, "publish stopped"):
            self.exercise("budget")

    def test_exception_restores_constructor(self):
        with self.assertRaisesRegex(ValueError, "injected replay"):
            self.exercise("exception")

    def test_payload_report(self):
        _, _, output = self.exercise("payload")
        self.assertIn("0xa142fa30", output)
        self.assertIn((b"B" * 20).hex(), output)


if __name__ == "__main__":
    unittest.main()
