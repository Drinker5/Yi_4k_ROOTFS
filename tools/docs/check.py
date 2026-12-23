#!/usr/bin/env python3
"""Check repository Markdown links in a worktree or an immutable Git snapshot."""
import argparse
import collections
import html
import posixpath
import re
import subprocess
import sys
import unicodedata
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[2]
EXCLUDED = {".git", "checkpoints", "node_modules", "vendor", "third_party", "third-party"}
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
HEADING = re.compile(r"^ {0,3}(#{1,6})\s+(.+?)\s*#*\s*$")
LINK = re.compile(r"!?\[(?:\\.|[^\]\\])*\]\(\s*(<[^>\n]*>|(?:\\.|[^()\s]|\([^()\n]*\))*)(?:\s+['\"(].*?['\")])?\s*\)")
REFERENCE = re.compile(r"!?\[([^\]\n]+)\]\[([^\]\n]*)\]")
DEFINITION = re.compile(r"^ {0,3}\[([^\]]+)\]:\s*(<[^>]+>|\S+)")
INLINE = re.compile(r"`+[^`\n]*`+")


def excluded(path):
    return any(part.lower() in EXCLUDED for part in path.split("/"))


def git(*args, input=None):
    return subprocess.run(["git", "-C", str(ROOT), *args], input=input,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True).stdout


def snapshot(mode, ref=None, overlay=()):
    if mode == "worktree":
        paths = git("ls-files", "-z", "--cached", "--others", "--exclude-standard").decode("utf-8").split("\0")
        data = {}
        for name in paths:
            if name and not excluded(name):
                path = ROOT / name
                if path.is_file():
                    data[name] = path.read_bytes() if name.lower().endswith(".md") else b""
        return data
    if mode == "index":
        entries = git("ls-files", "-s", "-z").split(b"\0")
        records = []
        for entry in entries:
            if entry:
                # Stage zero is the snapshot; unresolved merges cannot be checked.
                metadata, name = entry.split(b"\t", 1)
                fields = metadata.split()
                if fields[2] != b"0":
                    raise ValueError("unmerged index entries; resolve them before checking")
                records.append((name.decode("utf-8"), fields[1].decode()))
    else:
        records = []
        for entry in git("ls-tree", "-r", "-z", ref).split(b"\0"):
            if entry:
                metadata, name = entry.split(b"\t", 1)
                fields = metadata.split()
                if fields[1] == b"blob":
                    records.append((name.decode("utf-8"), fields[2].decode()))
    records = [(p, oid) for p, oid in records if not excluded(p)]
    data = {p: b"" for p, _ in records}
    records = [(p, oid) for p, oid in records if p.lower().endswith(".md")]
    proc = subprocess.Popen(["git", "-C", str(ROOT), "cat-file", "--batch"],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    output, err = proc.communicate("".join(oid + "\n" for _, oid in records).encode())
    if proc.returncode:
        raise ValueError(err.decode(errors="replace"))
    offset = 0
    for path, _ in records:
        end = output.index(b"\n", offset)
        size = int(output[offset:end].split()[-1])
        offset = end + 1
        data[path] = output[offset:offset + size]
        offset += size + 1
    for raw in overlay:
        name = raw.replace("\\", "/")
        normalized = posixpath.normpath(name)
        if (name.startswith("/") or normalized in (".", "..") or normalized.startswith("../")
                or ":" in normalized or excluded(normalized)):
            raise ValueError(f"invalid overlay path: {raw}")
        file = ROOT / normalized
        if file.is_file():
            data[normalized] = file.read_bytes() if normalized.lower().endswith(".md") else b""
        elif normalized in data and not file.exists():
            del data[normalized]
        else:
            raise ValueError(f"overlay path is not a file in worktree or base: {raw}")
    return data


def slug(text):
    # A linked heading contributes its visible label, never its destination.
    text = LINK.sub(lambda m: m[0].split("](", 1)[0].lstrip("!["), text)
    text = REFERENCE.sub(r"\1", text)
    text = html.unescape(re.sub(r"<[^>]*>", "", text)).strip().lower()
    text = re.sub(r"[*~`]", "", text)
    text = "".join(c for c in text if c in " -_" or not unicodedata.category(c).startswith(("P", "S", "C")))
    return text.replace(" ", "-")


def parse(text):
    """Return headings and links, excluding fenced and inline code."""
    headings, links, definitions = [], [], {}
    lines = text.splitlines()
    visible = []
    fence = None
    for number, line in enumerate(lines, 1):
        match = FENCE.match(line)
        if match:
            marker = match.group(1)
            if fence is None:
                fence = marker
            elif marker[0] == fence[0] and len(marker) >= len(fence) and not line[match.end():].strip():
                fence = None
            visible.append("")
            continue
        if fence or line.startswith(("    ", "\t")):
            visible.append("")
            continue
        clean = INLINE.sub("", line)
        visible.append(clean)
        heading = HEADING.match(line)
        if heading:
            headings.append(heading.group(2))
        elif number > 1 and re.match(r"^ {0,3}(?:=+|-+)\s*$", clean) and visible[-2].strip():
            headings.append(visible[-2].strip())
        definition = DEFINITION.match(clean)
        if definition:
            definitions[definition.group(1).lower()] = definition.group(2).strip("<>")
    used = set()
    # Older reports still link to literal aliases kept after heading renames.
    anchors = {name for line in visible for name in
               re.findall(r"""<a\s+(?:id|name)=["']([^"']+)["']\s*>""", line, re.I)}
    for heading in headings:
        base = slug(heading)
        candidate, count = base, 0
        while candidate in used:
            count += 1
            candidate = f"{base}-{count}"
        used.add(candidate)
        anchors.add(candidate)
    # A soft line break inside a label is common in the Russian reports.
    # Only join an unfinished label, never cross a blank line or a code block.
    for i, line in enumerate(visible[:-1]):
        if (line.rfind("[") > line.rfind("]") and visible[i + 1].strip()
                and re.match(r"^[^\[\]]*\]\(", visible[i + 1])):
            visible[i] += " " + visible[i + 1].lstrip()
            visible[i + 1] = ""
    for number, line in enumerate(visible, 1):
        if DEFINITION.match(line):
            continue
        for match in LINK.finditer(line):
            links.append((number, match.group(1).strip("<>")))
        for match in REFERENCE.finditer(line):
            key = (match.group(2) or match.group(1)).lower()
            if key in definitions:
                links.append((number, definitions[key]))
    return anchors, links


def check(data):
    docs = {p: b.decode("utf-8-sig", errors="replace") for p, b in data.items() if p.lower().endswith(".md")}
    parsed = {p: parse(text) for p, text in docs.items()}
    incoming = collections.Counter()
    errors, warnings = [], []
    for path, text in sorted(docs.items()):
        anchors, links = parsed[path]
        for line, target in links:
            target = html.unescape(re.sub(r"\\([() ])", r"\1", target))
            url = urlsplit(target)
            if url.scheme or url.netloc or target.startswith("//"):
                continue
            dest = unquote(url.path)
            resolved = posixpath.normpath(posixpath.join(posixpath.dirname(path), dest)) if dest else path
            if dest.startswith("/") or resolved == ".." or resolved.startswith("../"):
                warnings.append((path, line, "external", target))
                continue
            if resolved not in data:
                candidates = [posixpath.join(resolved, n) for n in ("README.md", "index.md")]
                resolved = next((p for p in candidates if p in data), resolved)
            if resolved not in data and any(p.startswith(resolved.rstrip("/") + "/") for p in data):
                continue
            if resolved not in data:
                kind = "missing-document" if resolved.lower().endswith(".md") else "missing-file"
                errors.append((path, line, kind, target))
                continue
            if resolved in docs and resolved != path:
                incoming[resolved] += 1
            fragment = unquote(url.fragment)
            line_ref = re.fullmatch(r"L(\d+)(?:-L(\d+))?", fragment)
            valid_lines = (line_ref and 1 <= int(line_ref.group(1))
                           <= int(line_ref.group(2) or line_ref.group(1))
                           <= len(data[resolved].splitlines()))
            if fragment and resolved in parsed and fragment not in parsed[resolved][0] and not valid_lines:
                errors.append((path, line, "missing-anchor", target))
        if len(text.splitlines()) > 200 or len(data[path]) > 24 * 1024:
            warnings.append((path, 1, "size", f"{len(text.splitlines())} lines, {len(data[path])} bytes"))
        if (re.search(r"(?im)^#{1,6}\s*(?:status|статус|сейчас|текущая очередь)\b", text)
                and re.search(r"\b(?:20\d\d[-.]\d\d[-.]\d\d|\d\d\.\d\d\.20\d\d)\b", text)):
            warnings.append((path, 1, "possibly-stale-status", "dated status; review manually"))
        if len(text.splitlines()) > 30 and not links and not re.search(r"https?://", text):
            warnings.append((path, 1, "no-sources", "no Markdown links or URLs; review manually"))
    for path in sorted(docs):
        if not incoming[path] and posixpath.basename(path).lower() != "readme.md":
            warnings.append((path, 1, "orphan", "no incoming Markdown links"))
    by_name = collections.defaultdict(list)
    by_content = collections.defaultdict(list)
    for path, text in docs.items():
        if text.strip():
            by_content[" ".join(text.split())].append(path)
        by_name[posixpath.basename(path).lower()].append(path)
    for paths in by_content.values():
        if len(paths) > 1:
            warnings.append((paths[0], 1, "duplicate-content", ", ".join(sorted(paths[1:]))))
    for paths in by_name.values():
        if len(paths) > 1 and posixpath.basename(paths[0]).lower() != "readme.md":
            for path in sorted(paths):
                warnings.append((path, 1, "possible-duplicate", ", ".join(sorted(p for p in paths if p != path))))
    return errors, warnings


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--ref", help="Git commit/tree to inspect")
    group.add_argument("--index", action="store_true", help="inspect staged contents")
    parser.add_argument("--overlay", nargs="+", metavar="PATH", help="overlay exact worktree files/deletions on --ref or --index")
    args = parser.parse_args(argv)
    if args.overlay and not (args.ref or args.index):
        parser.error("--overlay requires --ref or --index")
    try:
        data = snapshot("ref" if args.ref else "index" if args.index else "worktree", args.ref, args.overlay or ())
        errors, warnings = check(data)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"check failed: {exc}", file=sys.stderr)
        return 2
    for level, items in (("ERROR", errors), ("WARN", warnings)):
        for path, line, kind, detail in sorted(items):
            print(f"{level} {path}:{line}: {kind}: {detail}")
    print(f"Summary: {len(errors)} errors, {len(warnings)} warnings")
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
