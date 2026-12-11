"""Loopback only. Requires Windows OpenSSH Client and asyncssh in a test venv."""
import argparse
import asyncio
import csv
import json
import re
import subprocess
import tempfile
from pathlib import Path

import asyncssh


async def test(shell, scratch):
    client = Path(__file__).with_name("yid-client.ps1").resolve()
    with tempfile.TemporaryDirectory(dir=scratch) as name:
        root = Path(name)
        sid = next(csv.reader([subprocess.check_output(
            ["whoami", "/user", "/fo", "csv", "/nh"], text=True).strip()]))[1]
        subprocess.run(["icacls", str(root), "/inheritance:r", "/grant:r", f"*{sid}:(OI)(CI)F"],
                       check=True, stdout=subprocess.DEVNULL)
        key = asyncssh.generate_private_key("ssh-ed25519")
        host = asyncssh.generate_private_key("ssh-ed25519")
        identity = root / "client key"
        key.write_private_key(identity)
        authorized = root / "authorized_keys"
        key.write_public_key(authorized)
        pins = root / "host pins"

        for mode, status in (("normal", 0), ("failed", 17), ("hang", None), ("late", None)):
            async def responder(proc):
                if (proc.command != "yid1" or proc.get_extra_info("username") != "root"
                        or proc.term_type or await proc.stdin.readline() != b"\x18\n"):
                    proc.exit(90)
                    return
                req = re.fullmatch(rb"YID1 REQ ([a-f0-9]{32}) stop\n", await proc.stdin.readline())
                if not req:
                    proc.exit(91)
                    return
                # This fake OK on stderr must never outrun the real reply.
                proc.stderr.write(b"YID1 OK " + req[1] + b" stderr\n")
                if mode == "late":
                    await asyncio.sleep(1.1)
                proc.stdout.write(b"\x18\nYID1 OK " + req[1] + b" stopping\n")
                if mode == "late":
                    # A fresh 3s budget at ACK would incorrectly accept this.
                    try:
                        await asyncio.wait_for(proc.wait_closed(), 2.3)
                    except asyncio.TimeoutError:
                        proc.exit(0)
                elif status is None:
                    await proc.wait_closed()
                else:
                    await asyncio.sleep(.2)
                    proc.exit(status)

            async with asyncssh.listen("127.0.0.1", 0, server_host_keys=[host],
                                       authorized_client_keys=str(authorized), encoding=None,
                                       process_factory=responder) as listener:
                port = listener.get_port()
                pins.write_bytes(f"[127.0.0.1]:{port} ".encode() + host.export_public_key())
                log = root / f"{mode}.jsonl"
                ps = await asyncio.create_subprocess_exec(
                    shell, "-NoProfile", "-NonInteractive", "-File", str(client),
                    "-SshAddress", "127.0.0.1", "-SshPort", str(port),
                    "-IdentityFile", str(identity), "-KnownHostsFile", str(pins),
                    "-Command", "stop", "-TimeoutMs", "3000", "-OutFile", str(log))
                try:
                    rc = await asyncio.wait_for(ps.wait(), 15)
                finally:
                    if ps.returncode is None:
                        ps.kill()
                        await ps.wait()
                rows = [json.loads(s) for s in log.read_text(encoding="utf-8").splitlines()]
                code, event = {"normal": (0, "ok"), "failed": (4, "transport-error"),
                               "hang": (3, "timeout"), "late": (3, "timeout")}[mode]
                assert (rc, [r["event"] for r in rows]) == (code, ["attempt", "stop-ack", event]), rows
                assert rows[0]["id"] == rows[1]["responseId"] == rows[2]["responseId"]
                assert rows[1]["payload"] == "stopping"
                assert rows[2]["stopConfirmed"] is (status == 0)
                assert rows[2].get("sshExitCode") == status
                print(f"{mode}: ACK -> {event}, client={rc}, ssh={status}")


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--shell", choices=["powershell", "pwsh"], default="powershell")
    args.add_argument("--scratch", help="existing private local temp directory")
    opts = args.parse_args()
    asyncio.run(test(opts.shell, opts.scratch))
