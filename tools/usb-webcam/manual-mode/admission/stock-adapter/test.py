#!/usr/bin/env python3
import os
from pathlib import Path
import subprocess
import tempfile

here = Path(__file__).resolve().parent
with tempfile.TemporaryDirectory(prefix="yi-stock-adapter-") as tmp:
    exe = Path(tmp) / ("test.exe" if os.name == "nt" else "test")
    subprocess.run([os.environ.get("CC", "gcc"), "-std=c11", "-Wall",
                    "-Wextra", "-Werror", str(here / "../admission.c"),
                    str(here / "adapter.c"), str(here / "test.c"),
                    "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
print("stock-adapter tests: PASS")
