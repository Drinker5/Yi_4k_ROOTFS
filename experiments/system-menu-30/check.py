"""Offline packaging check only. No shell, firmware or device execution."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

payload = Path(__file__).with_name("autoexec.ash").read_bytes()
assert sha256(payload).hexdigest() == "8238393d1bbf481dc2f0b3cf3de6735d8e1a29e66c15d49494490184432f7ac5"


def inspect_card(path):
    if not path.exists():
        return "absent"
    data = path.read_bytes()
    if data != b"sleep 20000\nt app msg 0xE0010030 0 0\n":
        return "reject"
    return "one message per boot"


with TemporaryDirectory() as tmp:
    card = Path(tmp) / "autoexec.ash"
    for case, data, expected in [
        ("baseline", None, "absent"),
        ("start", payload, "one message per boot"),
        ("repeat", payload, "one message per boot"),
        ("truncated", payload[:-5], "reject"),
        ("extra", payload + payload, "reject"),
        ("rollback", None, "absent"),
    ]:
        if data is None:
            card.unlink(missing_ok=True)
        else:
            card.write_bytes(data)
        result = inspect_card(card)
        assert result == expected, case
        print(case, result)
