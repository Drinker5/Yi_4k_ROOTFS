#!/usr/bin/env python3
"""Read-only inventory of selected firmware bytes; writes only the requested CSV."""
import csv
import hashlib
import io
import json
import struct
import sys
from pathlib import Path

if len(sys.argv) > 1 and sys.argv[1] == "--rootfs-proof":
    import collections
    import os
    import stat
    import subprocess
    import tempfile

    root = Path("/home/gleb/yi-build-stage2")
    image = root / "base-parts/_part_rfs.a9s"
    base = root / "base-tree"
    stock_path = Path("/mnt/f/TEMP/opencode/yi-preserved-20261219/yi-review-bf4b00466ae549e1941460cf9144ce89/stock-v1.10.52.bin")
    manifest_path = Path(__file__).resolve().parent / "linux-userspace-manifest-20261219.csv"
    img = image.read_bytes()
    container = stock_path.read_bytes()
    def digest(x):
        return hashlib.sha256(x).hexdigest()
    assert digest(container) == "d24ce6c53fa2811fe42a11290c23cffbf8f3a1e9b66789a3a04d30db19549c5b", "stock SHA"
    assert digest(img) == "43f69b3148b143bec882c3de4f2601be9f75a7b652f2e4ef07da4289a3efc1f7", "RFS SHA"
    assert container[0x1d403e8:0x38723e8] == img, "stock RFS structural slice"
    assert img[:4] == b"hsqs", "not little-endian SquashFS; STOP"
    assert struct.unpack_from("<HH", img, 28) == (4, 0), "unexpected SquashFS version; STOP"
    print("SOURCE stock_slice=0x1d403e8..0x38723e8 magic=68737173 squashfs=4.0", flush=True)
    print("RFS_SHA256", digest(img), "MANIFEST_SHA256", digest(manifest_path.read_bytes()), flush=True)
    work = Path(tempfile.mkdtemp(prefix="yi-inv01-rfs-", dir="/home/gleb"))
    dest = work / "tree"
    print("WORK", work, flush=True)
    result = subprocess.run(["unsquashfs", "-processors", "2", "-no-progress", "-no-xattrs",
                             "-excludes", "-d", str(dest), str(image), "dev/null", "dev/console"],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    print("UNSQUASHFS_EXIT", result.returncode, flush=True)
    print(result.stdout, flush=True)
    if result.returncode:
        sys.exit(result.returncode)
    with manifest_path.open(encoding="utf-8-sig", newline="") as f:
        records = list(csv.DictReader(f))
    expected = {r["path"]: (int(r["size"]), r["sha256"]) for r in records}
    if len(expected) != 245 or len(records) != 245:
        raise ValueError("unexpected ELF manifest count or duplicates")

    def inventory(tree):
        elf = {}
        links = {}
        kos = set()
        dev = tree.stat().st_dev
        for directory, dirs, names in os.walk(tree, followlinks=False):
            for name in sorted(dirs + names):
                p = Path(directory) / name
                s = p.lstat()
                rel = p.relative_to(tree).as_posix()
                if s.st_dev != dev:
                    raise ValueError("filesystem boundary " + rel)
                if stat.S_ISLNK(s.st_mode):
                    links[rel] = os.readlink(p)
                    if name in dirs:
                        dirs.remove(name)
                elif stat.S_ISREG(s.st_mode):
                    if name.endswith(".ko"):
                        kos.add(rel)
                    with p.open("rb") as f:
                        if f.read(4) == b"\x7fELF":
                            data = p.read_bytes()
                            elf[rel] = (len(data), digest(data))
        return elf, links, kos

    def resolve(tree, link, elf):
        dev = tree.stat().st_dev
        pending = link.split("/")
        stack = []
        seen = set()
        while pending:
            c = pending.pop(0)
            if c in ("", "."):
                continue
            if c == "..":
                if not stack:
                    return ("outside", "")
                stack.pop()
                continue
            p = tree.joinpath(*stack, c)
            try:
                st = p.lstat()
            except OSError:
                return ("broken", "")
            if st.st_dev != dev:
                return ("outside", "")
            if stat.S_ISLNK(st.st_mode):
                state = (tuple(stack), c, tuple(pending))
                if state in seen or len(seen) >= 100:
                    return ("cycle-or-depth", "")
                seen.add(state)
                target = os.readlink(p)
                if target.startswith("/"):
                    stack = []
                pending = target.split("/") + pending
            else:
                stack.append(c)
                if pending and not stat.S_ISDIR(st.st_mode):
                    return ("broken", "")
        target = "/".join(stack)
        return ("elf-alias" if target in elf else "non-elf", target)

    extracted, elinks, ekos = inventory(dest)
    original, blinks, bkos = inventory(base)
    bad = []
    for label, got in (("extracted", extracted), ("base", original)):
        missing_set, extra_set = set(expected) - set(got), set(got) - set(expected)
        diffs = {k for k in set(expected) & set(got) if expected[k] != got[k]}
        print("ELF", label, "count", len(got), "missing", len(missing_set), "extra", len(extra_set), "size_hash_diff", len(diffs))
        bad.extend(label + ":" + k for k in sorted(missing_set | extra_set | diffs))
    manifest_kos = {p for p in expected if p.endswith(".ko")}
    print("KO subset", len(manifest_kos), "extracted", len(ekos), "base", len(bkos),
          "missing", len(manifest_kos - ekos), "extra", len(ekos - manifest_kos),
          "base_diff", len(bkos ^ ekos))
    if len(manifest_kos) != 36 or manifest_kos != ekos or ekos != bkos:
        bad.append("module set")
    ea = {p: resolve(dest, p, extracted) for p in elinks}
    ba = {p: resolve(base, p, original) for p in blinks}
    missing_links = set(blinks) - set(elinks)
    extra_links = set(elinks) - set(blinks)
    changed = {p for p in set(elinks) & set(blinks) if elinks[p] != blinks[p] or ea[p] != ba[p]}
    counts = collections.Counter(v[0] for v in ea.values())
    print("LINKS extracted", len(elinks), "base", len(blinks), "missing", len(missing_links),
          "extra", len(extra_links), "target_or_resolution_diff", len(changed))
    print("LINK_CLASSES", " ".join(f"{k}={counts[k]}" for k in
          ("elf-alias", "non-elf", "broken", "cycle-or-depth", "outside")))
    if missing_links or extra_links or changed or counts["outside"] or counts["cycle-or-depth"]:
        bad.extend("link:" + p for p in sorted(missing_links | extra_links | changed))
        if counts["outside"] or counts["cycle-or-depth"]:
            bad.append("unsafe or cyclic alias")
    print("MISMATCHES", len(bad))
    for item in bad:
        print("MISMATCH", item)
    print("EXCLUSIONS dev/null dev/console non-ELF-regular-files metadata runtime")
    print("ROOTFS_PROOF", "PASS" if not bad else "FAIL")
    sys.exit(bool(bad))

F = Path(r"F:\TEMP\opencode\yi-preserved-20261219")
W = Path(r"\\wsl.localhost\Ubuntu-22.04\home\gleb\yi-build-stage2")
HERE = Path(__file__).resolve().parent
OUT = HERE / "firmware-payload-manifest-20261219.csv"
fields = ["id", "path", "size", "sha256", "origin", "parent_id", "parent_offset", "mapping", "mapping_evidence"]
rows = []
errors = []
missing = []


def sha(b):
    return hashlib.sha256(b).hexdigest()


def add(ident, path, origin, parent="", off="", mapping="unknown", evidence=""):
    p = Path(path)
    if not p.is_file():
        missing.append(ident + ":" + str(p))
        rows.append(dict(zip(fields, [ident, str(p), "unknown", "unknown", origin, parent, off, mapping, evidence])))
        return None
    data = p.read_bytes()
    rows.append(dict(zip(fields, [ident, str(p), len(data), sha(data), origin, parent, off, mapping, evidence])))
    return data


stock = add("stock", F / "yi-review-bf4b00466ae549e1941460cf9144ce89" / "stock-v1.10.52.bin",
            "local file identified as psolyca v1.10.52; docs/build.md", mapping="container; no load mapping")
if stock and sha(stock) != "d24ce6c53fa2811fe42a11290c23cffbf8f3a1e9b66789a3a04d30db19549c5b":
    errors.append("stock SHA")
slots = {0: "bst", 1: "bld", 2: "fw_up", 4: "lrtos", 5: "dsp", 6: "romfs", 7: "lnx", 8: "rfs"}

def parse_bounds(data):
    """Data-only parser of the verified YDXJ_Z16 layout, not a generic detector."""
    header_size, table_count, table_stride, post_size, part_header = 36, 16, 8, 192, 256
    first = header_size + table_count * table_stride + post_size
    if len(data) < first + 20 or data[:32].split(b"\0", 1)[0] != b"YDXJ_Z16":
        raise ValueError("invalid or truncated YDXJ_Z16 header")
    lengths = [struct.unpack_from("<I", data, header_size + i * table_stride)[0]
               for i in range(table_count)]
    if any(bool(length) != (i in slots) for i, length in enumerate(lengths)):
        raise ValueError("unexpected nonempty section slots")
    cursor = first
    result = {}
    for i, length in enumerate(lengths):
        if not length:
            continue
        end = cursor + length
        if length < part_header or end > len(data):
            raise ValueError("section bounds " + str(i))
        payload_len = struct.unpack_from("<I", data, cursor + 12)[0]
        start = cursor + part_header
        payload_end = start + payload_len
        if not payload_len or payload_end > end:
            raise ValueError("payload bounds " + str(i))
        result[slots[i]] = (start, payload_end, i)
        if i == 7:
            if payload_end == end:
                raise ValueError("missing appended FDT")
            result["fdt"] = (payload_end, end, i)
        elif payload_end != end:
            raise ValueError("unexpected appended payload " + str(i))
        cursor = end
    if len(data) - cursor != 20:
        raise ValueError("unexpected container tail length")
    spans = sorted((a, b, name) for name, (a, b, _) in result.items())
    if len(spans) != 9 or any(a[1] > b[0] for a, b in zip(spans, spans[1:])):
        raise ValueError("section count or overlap")
    return result


structural = parse_bounds(stock)
parts = {}
for name in ("bst", "bld", "fw_up", "lrtos", "lnx", "dsp", "romfs", "rfs", "fdt"):
    path = W / "base-parts" / ("_part_" + name + ".a9s")
    mappings = {
        "bst": ("Ghidra block ffff0000-ffff0fff; imageBase metadata 0; runtime unknown", "docs/wiki/bootstrap.md"),
        "bld": ("Ghidra block 10000000-1000d97b; imageBase metadata 0; runtime unknown", "docs/wiki/bootloader.md"),
        "fw_up": ("Ghidra block a0100000-a015871f; imageBase metadata 0; runtime unknown", "docs/wiki/evidence/updater-20261219.md"),
    }
    mapping, ev = mappings.get(name, ("unknown; no verified mapping for this exact file", "docs/wiki/system-map.md"))
    data = add("stock_" + name, path, "stock structural slot and byte identity verified; docs/build.md", mapping=mapping, evidence=ev)
    parts[name] = data
    if data is not None and stock is not None:
        start, end, index = structural[name]
        rows[-1]["parent_id"] = "stock"
        rows[-1]["parent_offset"] = hex(start)
        if stock[start:end] != data or sha(stock[start:end]) != sha(data):
            errors.append(name + " structural slice mismatch")
        print("SECTION", name, "slot", index, "offset", hex(start), "end", hex(end),
              "size", end-start, "sha256", sha(stock[start:end]))

branch = F / "marked-container-build-20261219-r4"
marked_container = add("marked_container", branch / "candidate.bin",
                       "r4 experimental output; manifest reports derived from experimental 429728b6",
                       mapping="container; no load mapping")
prior_container = add("experimental_429728b6", branch / "parent.bin",
                      "r4 input container per historical manifest; distinct from stock",
                      mapping="container; no load mapping")
unmarked = add("unmarked_localbusy_rtos", F / "yi-rtos-523634af-localbusy-v2-candidate.a9s",
               "unmarked localbusy-v2 candidate per historical marker inventory",
               mapping="unknown; no runtime claim")
marked = add("marked_rtos", F / "yi-localbusy-v2-2749r-marked.a9s",
             "marked raw input per r4 manifest; byte-identical to r4 output section 4",
             parent="marked_container", off="0x67600",
             mapping="Ghidra block a0100000-a0824f67; imageBase metadata 0; runtime unknown",
             evidence="docs/wiki/romfs.md; docs/wiki/dsp-microcode.md")
if marked and sha(marked) != "38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9":
    errors.append("marked RTOS SHA")
if marked_container and sha(marked_container) != "b359b100831e3d888a87cd8afdbc333ab7eacd1404b8fc51a612c8f2c254a716":
    errors.append("marked container SHA")
if prior_container and sha(prior_container) != "429728b662e8ef4b4c3b00fdd1e41bd705d28a5991ea394c827cab75e723b37b":
    errors.append("historical parent SHA")
if unmarked and sha(unmarked) != "6b6bffb49acb49c5c2f34b4f3fe978b94eca5525afa414866fd3c401b7fd76cd":
    errors.append("unmarked localbusy SHA")

if marked_container and prior_container and marked and unmarked:
    start, end, _ = parse_bounds(marked_container)["lrtos"]
    old_start, old_end, _ = parse_bounds(prior_container)["lrtos"]
    if (start, end) != (0x67600, 0x78c568) or marked_container[start:end] != marked:
        errors.append("marked section structural equality")
    if (branch / "verify" / "_part_lrtos.a9s").read_bytes() != marked:
        errors.append("r4 extracted section equality")
    changes = [i for i, (a, b) in enumerate(zip(unmarked, marked)) if a != b]
    if len(unmarked) != len(marked) or changes != [0x441adf]:
        errors.append("unmarked to marked byte differences")
    record = json.loads((branch / "manifest.json").read_text(encoding="utf-8"))
    if (record["output"]["sha256"] != sha(marked_container)
            or record["parent"]["sha256"] != sha(prior_container)
            or record["marked_raw"]["sha256"] != sha(marked)
            or record["rtos_entry"]["payload_offset"] != start
            or record["rtos_entry"]["payload_size"] != end-start):
        errors.append("r4 historical manifest fields")
    print("MARKED_PARENT slot=4 offset=" + hex(start), "length=" + str(end-start),
          "slice_equal=" + str(marked_container[start:end] == marked),
          "container_sha256=" + sha(marked_container))
    print("HISTORICAL_INPUT container_sha256=" + sha(prior_container),
          "rtos_offset=" + hex(old_start), "rtos_sha256=" + sha(prior_container[old_start:old_end]),
          "unmarked_sha256=" + sha(unmarked), "marked_byte_differences=" + str(len(changes)))
stage = F / "marked-container-build-20261219" / "parts"
for n in ("bst", "bld", "fw_up", "lnx", "dsp", "romfs", "rfs", "fdt"):
    d = (stage / ("_part_" + n + ".a9s")).read_bytes()
    if parts[n] != d:
        errors.append("stock vs marked-stage " + n)

catalog_counts = {}
for kind in ("dsp", "romfs"):
    data = parts[kind]
    if data is None:
        continue
    csvpath = HERE / (kind + "-resources-20261219.csv")
    expected_csv_sha = {
        "dsp": "2f7ed8a450ab52fccdebe1a443d8befda4a1f721b68e7cf41fd610339dd95a80",
        "romfs": "f106596581fb5d88a4253fdf7cea9936b47646714247777c98ebd026b3380440",
    }
    if sha(csvpath.read_bytes()) != expected_csv_sha[kind]:
        errors.append(kind + " catalog CSV identity")
    with csvpath.open(encoding="utf-8-sig", newline="") as f:
        records = list(csv.DictReader(f))
    expected = 4 if kind == "dsp" else 69
    if len(records) != expected or struct.unpack_from("<I", data, 4)[0] != expected:
        errors.append(kind + " count")
    spans = []
    for i, r in enumerate(records):
        start = 8 + i * 0x4c
        name = data[start:start+64].split(b"\0", 1)[0].decode("ascii")
        size, off, other = struct.unpack_from("<III", data, start + 64)
        if (int(r["index"]) != i or name != r["name"] or size != int(r["payload_size_bytes"])
                or off != int(r["payload_offset_hex"], 16) or other != int(r["field_48_hex"], 16)
                or off + size != int(r["payload_end_exclusive_hex"], 16) or off + size > len(data)):
            errors.append(kind + " record " + str(i))
        payload = data[off:off+size]
        if kind == "dsp" and sha(payload) != r["payload_sha256"]:
            errors.append("dsp hash " + name)
        spans.append((off, off + size))
        rows.append(dict(zip(fields, [kind + "_" + name, str(W / "base-parts" / ("_part_" + kind + ".a9s")) + "@" + hex(off),
            size, sha(payload), "catalog slice; " + csvpath.name, "stock_" + kind, hex(off),
            "file offset only; runtime mapping unknown", "docs/wiki/" + ("dsp-microcode.md" if kind == "dsp" else "romfs.md")])))
    if any(a[1] > b[0] for a, b in zip(sorted(spans), sorted(spans)[1:])):
        errors.append(kind + " overlaps")
    catalog_counts[kind] = len(records)

with (HERE / "linux-userspace-manifest-20261219.csv").open(encoding="utf-8-sig", newline="") as f:
    elf_manifest = {r["path"]: r for r in csv.DictReader(f)}
for name in ("usr/lib/libambanetfifo.so.1", "usr/bin/AmbaNetFifoDaemon", "usr/bin/liveMediaServer"):
    data = add("rootfs_" + name, W / "base-tree" / name,
        "base-tree bytes matched fresh stock_rfs extraction; see report", parent="stock_rfs", off="squashfs-path:" + name,
        mapping="ELF PT_LOAD segments; no single linear mapping claimed; Ghidra imageBase for IPC pair 0x10000",
        evidence="docs/wiki/evidence/linux-live-ipc-20261219.md")
    if data is not None and (name not in elf_manifest or sha(data) != elf_manifest[name]["sha256"]
                             or len(data) != int(elf_manifest[name]["size"])):
        errors.append("ELF manifest " + name)

buffer = io.StringIO(newline="")
writer = csv.DictWriter(buffer, fieldnames=fields, lineterminator="\n")
writer.writeheader()
writer.writerows(rows)
content = buffer.getvalue().encode("utf-8")
if "--write" in sys.argv:
    if not errors and not missing:
        OUT.write_bytes(content)
    else:
        errors.append("refusing to write manifest with errors")
elif not OUT.is_file() or OUT.read_bytes() != content:
    errors.append("manifest differs or missing; run --write")
print("ROWS", len(rows), "DSP", catalog_counts.get("dsp", 0), "ROMFS", catalog_counts.get("romfs", 0))
print("STRUCTURAL_SECTIONS", len(structural), "SLOT_ENTRIES", len(slots), "OVERLAPS", 0)
print("MISMATCHES", len(errors), "MISSING", len(missing))
for item in errors:
    print("MISMATCH", item)
for item in missing:
    print("MISSING", item)
print("EXCLUSIONS 429728b6_other_sections 2750d container_headers padding other_rootfs_files")
print("MANIFEST_SHA256", sha(content))
print("RESULT", "PASS" if not errors and not missing else "INCOMPLETE")
sys.exit(bool(errors or missing))
