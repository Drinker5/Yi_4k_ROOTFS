"""Reusable Python-only fake driver for compiling harness functions under AST."""
import ast
from pathlib import Path
import struct
import types


class FakeCPU:
    def __init__(self):
        self.regs = {i: 0 for i in range(16)}
        self.memory = {}
        self.hooks = []

    def reg_read(self, reg):
        return self.regs.get(reg, 0)

    def reg_write(self, reg, value):
        self.regs[reg] = value

    def mem_read(self, address, size):
        return bytes(self.memory.get(address + i, 0) for i in range(size))

    def mem_write(self, address, data):
        for i, value in enumerate(data):
            self.memory[address + i] = value

    def hook_add(self, kind, callback, *args, **kwargs):
        self.hooks.append(callback)

    def ctl_flush_tb(self):
        pass

    def emu_start(self, begin, until, count=0):
        self.regs[15] = until


def compile_harness_functions(source_path, function_names, namespace):
    """Compile selected complete function definitions, never module imports."""
    tree = ast.parse(Path(source_path).read_text(encoding="utf-8"))
    selected = [node for node in tree.body
                if isinstance(node, ast.FunctionDef)
                and node.name in set(function_names)]
    if {node.name for node in selected} != set(function_names):
        raise ValueError("requested harness function missing")
    exec(compile(ast.Module(body=selected, type_ignores=[]),
                 str(source_path), "exec"), namespace)
    return namespace


class FakeReplay:
    def __init__(self, cpu=None, error=None):
        self.cpu = cpu or FakeCPU()
        self.error = error

    def replay(self, *args):
        if self.error:
            raise self.error
        return self.cpu


def fake_manager(uc):
    return types.SimpleNamespace(Uc=uc, trial=lambda *args, **kwargs: None)


FAKE_STRUCT = struct
