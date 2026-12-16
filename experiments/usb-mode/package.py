"""Build separate offline ZIPs with an empty one-shot directory."""
from pathlib import Path
from zipfile import ZipFile
from hashlib import sha256
from tempfile import mkdtemp

root = Path(__file__).resolve().parent
dest = Path(mkdtemp(prefix="yi-usb-mode-"))
for mode in ("msc", "uvc"):
    folder = root / mode
    once = f"yi{mode}/once/"
    package = dest / (mode + ".zip")
    names = [f"yi{mode}/mark.txt", "autoexec.ash"]
    with ZipFile(package, "x") as archive:
        archive.writestr(once, b"")
        for name in names:
            data = (folder / name).read_bytes()
            record = sha256(data).hexdigest().upper() + "  " + mode + "\\" + name.replace("/", "\\")
            if record not in (root / "README.md").read_text(encoding="utf-8"):
                raise ValueError(name)
            archive.writestr(name, data)
    with ZipFile(package) as archive:
        if archive.namelist() != [once, *names] or not archive.getinfo(once).is_dir():
            raise ValueError(package)
        for name in names:
            if archive.read(name) != (folder / name).read_bytes():
                raise ValueError(name)
    print(package)
