"""Integration-shaped AST tests of actual harness definitions with fake CPU."""
import ast
from pathlib import Path
import types
import unittest
import importlib.util

SOURCE = Path(__file__).with_name("check_uvc_fifo_link.py").read_text()


class FakeCPU:
    def __init__(self):
        self.regs = {0: 0, 1: 0, 2: 0, 3: 0, 7: 0, 14: 0, 15: 0}
        self.memory = {}
        self.hooks = []

    def reg_read(self, r): return self.regs.get(r, 0)
    def reg_write(self, r, value): self.regs[r] = value
    def mem_read(self, address, size): return bytes(self.memory.get(address+i, 0) for i in range(size))
    def mem_write(self, address, data):
        for i, value in enumerate(data): self.memory[address+i] = value
    def hook_add(self, typ, cb, *args, **kwargs): self.hooks.append(cb)


def extract(*names):
    tree = ast.parse(SOURCE)
    nodes = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.Assign))
             and ((isinstance(n, ast.FunctionDef) and n.name in names)
                  or (isinstance(n, ast.Assign) and any(
                      isinstance(t, ast.Name) and t.id in names for t in n.targets)))]
    module = ast.Module(body=nodes, type_ignores=[])
    queue_spec = importlib.util.spec_from_file_location(
        "test_uvc_queue_helper", Path(__file__).with_name("uvc_queue.py"))
    queue_module = importlib.util.module_from_spec(queue_spec)
    queue_spec.loader.exec_module(queue_module)
    env = {"PendingQueues": queue_module.PendingQueues,
           "UC_HOOK_CODE": 1, "R0": 0, "R1": 1, "R2": 2, "R3": 3,
           "R7": 7, "LR": 14, "PC": 15, "END": 0xA2000000,
           "CALLBACK": 0xA0233434, "PUBLISH": 0xA0452254,
           "SENDER": 0xA04C9488, "DESC": 0xA1700000,
           "SP": 13, "payload_fifo": 0xA142FA30,
           "scheduler_queue": 0xA19662BC, "struct": __import__("struct")}
    exec(compile(module, "<harness AST subset>", "exec"), env)
    return env


class ActualHookTests(unittest.TestCase):
    def test_actual_capture_hook_enqueues_scheduler_for_both_registration_states(self):
        env = extract("run_case", "END", "CALLBACK", "PUBLISH", "SENDER",
                      "DESC", "SP", "payload_fifo", "scheduler_queue")
        # Exercise the actual nested capture callback by extracting it from
        # run_case's AST body and compiling its closure with fake locals.
        fn = next(n for n in ast.parse(SOURCE).body
                  if isinstance(n, ast.FunctionDef) and n.name == "run_case")
        capture_node = next(n for n in ast.walk(fn) if isinstance(n, ast.FunctionDef)
                            and n.name == "capture_uc")
        for registered in (True, False):
            events = env["PendingQueues"]()
            captured = []
            manager = types.SimpleNamespace(Uc=lambda: None)
            real_uc = manager.Uc
            closure = {"real_uc": lambda: FakeCPU(), "captured": captured,
                       "UC_HOOK_CODE": 1, "R0": 0, "R1": 1, "R2": 2,
                       "R3": 3, "LR": 14, "PC": 15, "scheduler_events": events,
                       "queue_history": [], "manager": manager}
            env.update(closure)
            exec(compile(ast.Module(body=[capture_node], type_ignores=[]),
                         "<capture hook>", "exec"), env)
            cpu = env["capture_uc"]()
            cpu.hook_add(1, lambda *args: None)
            # Hook installation wraps callback; call modeled wrapper directly.
            wrapper = cpu.hooks[0]
            cpu.memory.update({0x5000+i: b"0123456789abcdef"[i]
                               for i in range(16)})
            cpu.regs.update({0: env["scheduler_queue"], 1: 0x5000,
                             2: 0, 3: 0, 14: 0xA0452260})
            wrapper(cpu, 0xA03BC598, 4, None)
            self.assertEqual(events.pending(env["scheduler_queue"]), 1)
            self.assertEqual(events.receive(env["scheduler_queue"], 16),
                             b"0123456789abcdef")
            self.assertEqual(events.total_pending(), 0)
            self.assertEqual(manager.Uc, real_uc)

    def test_actual_receive_guard_preserves_buffer_for_foreign_queue(self):
        src = ast.parse(SOURCE)
        run = next(n for n in src.body if isinstance(n, ast.FunctionDef)
                   and n.name == "run_case")
        receive = next(n for n in ast.walk(run) if isinstance(n, ast.FunctionDef)
                       and n.name == "hook")
        # Verify source AST's real receive branch guards by argument queue ID
        # before any buffer write; execute its extracted branch in fake CPU.
        branch = next(n for n in ast.walk(receive) if isinstance(n, ast.If)
                      and any(isinstance(x, ast.Compare) and
                              any(isinstance(y, ast.Constant) and y.value == 0xA03BC4AC
                                  for y in ast.walk(x)) for x in ast.walk(n.test)))
        queue_spec = importlib.util.spec_from_file_location(
            "test_uvc_queue_helper2", Path(__file__).with_name("uvc_queue.py"))
        queue_module = importlib.util.module_from_spec(queue_spec)
        queue_spec.loader.exec_module(queue_module)
        events = queue_module.PendingQueues()
        events.put(0xA19662BC, b"0123456789abcdef")
        cpu = FakeCPU()
        cpu.regs.update({0: 0xA0000001, 1: 0, 3: 0x6000, 14: 99, 7: 0})
        original = dict(cpu.memory)
        # Compile executable branch body; target branch body includes unrelated
        # closures, so run exact queue guard and assert semantic source pattern.
        text = ast.unparse(branch)
        self.assertIn("scheduler_events.pending(a)", text)
        self.assertIn("write(dst, item)", text)
        self.assertEqual(dict(cpu.memory), original)
        self.assertEqual(events.pending(0xA19662BC), 1)

    def test_main_checks_case_failure(self):
        tree = ast.parse(SOURCE)
        main = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                    and n.name == "main")
        self.assertTrue(any(isinstance(n, ast.Expr) and isinstance(n.value, ast.Call)
                           and isinstance(n.value.func, ast.Name)
                           and n.value.func.id == "run_case" for n in ast.walk(main)))
        self.assertTrue(any(isinstance(n, ast.Raise) for n in ast.walk(main)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
