import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("docs_check", Path(__file__).with_name("check.py"))
checker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checker)


class ParseTests(unittest.TestCase):
    def test_wrapped_label(self):
        anchors, links = checker.parse("[Проверка consumer\nхвостового mapping](missing.md)\n[нет\n\nссылки](bad)")
        self.assertEqual(links, [(1, "missing.md")])

    def test_existing_alias(self):
        anchors, _ = checker.parse('<a id="старый"></a>\n`<a id="пример">`')
        self.assertEqual(anchors, {"старый"})

    def test_linked_headings_use_label(self):
        anchors, links = checker.parse("## [Тест `U`](one.md#abc)\n## [Тест U](two.md)")
        self.assertEqual(anchors, {"тест-u", "тест-u-1"})
        self.assertEqual(links, [(1, "one.md#abc"), (2, "two.md")])

    def test_review_warnings(self):
        text = b"# Status\n20.12.2026"
        errors, warnings = checker.check({"a.md": text, "b.md": text + b"\n"})
        self.assertFalse(errors)
        self.assertTrue({"duplicate-content", "possibly-stale-status"} <= {w[2] for w in warnings})

    def test_unicode_duplicate_headings_and_code(self):
        anchors, links = checker.parse("# Привет, Мир!\n# Привет, Мир!\n```\n# no\n[x](bad)\n```\n`[x](bad)`\n[x](ok.md#привет-мир-1)")
        self.assertEqual(anchors, {"привет-мир", "привет-мир-1"})
        self.assertEqual(links, [(8, "ok.md#привет-мир-1")])

    def test_collision_setext_and_references(self):
        anchors, links = checker.parse("# x\n# x-1\n# x\nTitle\n=====\n[link][ref]\n[ref]: ../ok.md#title")
        self.assertEqual(anchors, {"x", "x-1", "x-2", "title"})
        self.assertEqual(links, [(6, "../ok.md#title")])

    def test_code_heading_and_github_line_link(self):
        anchors, _ = checker.parse("# Call `my_func` now\n")
        self.assertIn("call-my_func-now", anchors)
        self.assertEqual(checker.check({"a.md": b"[line](b.md#L1-L2)\n",
                                        "b.md": b"one\ntwo\n"})[0], [])

    def test_files_directories_percent_and_anchor(self):
        data = {"docs/a.md": b"[ok](../b.md#hello-world)\n[img](pic%20one.png)\n[dir](sub/)\n",
                "b.md": b"# Hello world\n", "docs/pic one.png": b"",
                "docs/sub/README.md": b"# sub"}
        self.assertEqual(checker.check(data)[0], [])
        data["docs/a.md"] += b"[bad](../b.md#no)\n[bad](missing.md)"
        errors, _ = checker.check(data)
        self.assertEqual([(e[1], e[2]) for e in errors], [(4, "missing-anchor"), (5, "missing-document")])

    def test_external_and_exclusions(self):
        errors, warnings = checker.check({"a.md": b"[web](https://example.com)\n[local](/outside/file)\n"})
        self.assertEqual(errors, [])
        self.assertEqual(warnings[0][2], "external")
        self.assertTrue(checker.excluded("x/checkpoints/a.md"))
        self.assertFalse(checker.excluded("x/checkpoints2/a.md"))


class SnapshotTests(unittest.TestCase):
    def test_snapshots_and_overlay(self):
        with tempfile.TemporaryDirectory(dir="Z:/opencode") as tmp:
            old = checker.ROOT
            checker.ROOT = Path(tmp)
            try:
                def git(*args):
                    subprocess.run(["git", "-C", tmp, *args], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                git("init")
                git("config", "user.email", "test@example.invalid")
                git("config", "user.name", "Test")
                file = Path(tmp) / "a.md"
                file.write_bytes(b"# base\n")
                git("add", "a.md")
                git("commit", "-m", "base")
                file.write_bytes(b"# staged\n")
                git("add", "a.md")
                file.write_bytes(b"# working\n")
                self.assertEqual(checker.snapshot("ref", "HEAD")["a.md"], b"# base\n")
                self.assertEqual(checker.snapshot("index")["a.md"], b"# staged\n")
                self.assertEqual(checker.snapshot("worktree")["a.md"], b"# working\n")
                self.assertEqual(checker.snapshot("ref", "HEAD", ["a.md"])["a.md"], b"# working\n")
                file.unlink()
                self.assertNotIn("a.md", checker.snapshot("ref", "HEAD", ["a.md"]))
                with self.assertRaises(ValueError):
                    checker.snapshot("ref", "HEAD", ["../outside"])
            finally:
                checker.ROOT = old


if __name__ == "__main__":
    unittest.main()
