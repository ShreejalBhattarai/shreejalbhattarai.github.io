"""Offline tests. All Git mutations occur under TemporaryDirectory."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from articles import article, catalog, filename, render
from publish import ROOT, export, git, inventory, lock, publish, restore


def note(body="Hello", flag="publish: true"):
    return f"---\ntitle: É & <IC>\ndate: 2027-01-01\nprivate: secret\n{flag}\n---\n{body}\n"


class Policy(unittest.TestCase):
    def test_private(self):
        for flag in ("", "publish:", "publish: [", "publish: true\npublish: true",
                     "publish: &x true", 'publish: "true"', 'publish: "false"',
                     "publish: false", "publish: 1", "publish: True", "publish: TRUE",
                     "publish: yes", "publish: on", "publish: null", "publish: !!bool true"):
            with self.subTest(flag=flag), self.assertRaises(ValueError):
                article(note(flag=flag))

    def test_invalid(self):
        for text in ("hello", note(""), note().replace("01-01", "02-30"),
                     note().replace("2027-01-01", "tomorrow")):
            with self.assertRaises(ValueError):
                article(text)

    def test_clean(self):
        self.assertNotIn("secret", article(note())[3])

    def test_render(self):
        html, assets = render(r"""## Test

$a_b$ and **bold** and *italic*

$$
\begin{bmatrix}1 & 2 \\ 3 & 4\end{bmatrix}
$$

~~~python
print("![hidden](assets/private.png)")
~~~

a | b
---|---
1 | 2

- [local](My%20IC.md)
- [site](https://example.org)
- ![é](assets/é%20IC.png)
- [data](assets/test.pdf)
""")
        self.assertEqual(assets, {"assets/é IC.png", "assets/test.pdf"})
        for token in ("<h2", "<em>", "<strong>", "<ul>", "<table>", "codehilite",
                      r"\(a_b\)", r"\[", r"2 \\ 3", "/blog/My%20IC/", "https://example.org",
                      "/blog/assets/%C3%A9%20IC.png"):
            self.assertIn(token, html)

    def test_paths(self):
        for path in ("../secret.md", "/a.md", "assets.md", "Personal/b.md", ".x.md"):
            with self.assertRaises(ValueError):
                filename(path)
        for path in ("../x.jpg", "%2e%2e/x.jpg", "secret.md", ".hidden.jpg"):
            with self.assertRaises(ValueError):
                render(f"![](assets/{path})")


class Workspace(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "repo"
        self.work = self.root / "source/blog"
        self.public = self.root / "published-blog"
        (self.work / "assets").mkdir(parents=True)
        self.public.mkdir()
        self.file = self.work / "My IC.md"
        self.file.write_text(note("![](assets/a.png)"))
        self.image = self.work / "assets/a.png"
        self.image.write_bytes(b"image")
        (self.work / "assets/private.jpg").write_bytes(b"private")
        (self.work / "draft.md").write_text(note(flag="publish: false"))

    def export_one(self):
        export(self.work, self.public, self.file.name, False)

    def test_duplicate(self):
        self.export_one()
        with self.assertRaises(ValueError):
            export(self.work, self.public, "my ic.md", False)

    def test_missing(self):
        self.image.unlink()
        with self.assertRaises(ValueError):
            self.export_one()

    def test_links(self):
        self.image.unlink()
        self.image.symlink_to(self.work / "draft.md")
        with self.assertRaises(ValueError):
            self.export_one()
        self.file.unlink()
        self.file.symlink_to(self.work / "draft.md")
        with self.assertRaises(ValueError):
            self.export_one()

    def test_parent_link(self):
        (self.work / "assets").rename(self.work / "other")
        (self.work / "assets").symlink_to(self.work / "other")
        with self.assertRaises(ValueError):
            self.export_one()

    def test_absent_workspace(self):
        self.export_one()
        self.work.rename(self.root.parent / "offline")
        with self.assertRaises(ValueError):
            self.export_one()
        self.assertTrue((self.public / self.file.name).exists())

    def test_shared(self):
        self.export_one()
        other = self.work / "second.md"
        shutil.copyfile(self.file, other)
        export(self.work, self.public, other.name, False)
        export(self.work, self.public, other.name, True)
        self.assertTrue((self.public / "assets/a.png").exists())
        self.assertFalse((self.public / "assets/private.jpg").exists())
        export(self.work, self.public, self.file.name, True)
        self.assertFalse(list(self.public.rglob("*.png")))
        self.export_one()
        self.assertEqual(len(list(catalog(self.public))), 1)

    def init_git(self):
        for name in ("articles.py", "build.py", "build_site.py", "check.py", ".gitignore",
                     "public-files.txt", "style.css", "main.js"):
            shutil.copyfile(ROOT / name, self.root / name)
        for name in (ROOT / "public-files.txt").read_text().splitlines():
            target = self.root / name
            target.parent.mkdir(exist_ok=True, parents=True)
            if not target.exists():
                target.touch()
        for template in (ROOT / "source").glob("*.*"):
            if template.suffix in (".json", ".html"):
                shutil.copyfile(template, self.root / "source" / template.name)
        (self.public / "existing.md").write_text(note().replace("2027", "2026"))
        self.remote = self.root.parent / "remote.git"
        git(self.root, "init", "-b", "main")
        git(self.root, "config", "user.name", "Test Fixture")
        git(self.root, "config", "user.email", "fixture@example.invalid")
        git(self.root, "add", "--", ".gitignore", "articles.py", "build.py", "check.py",
            "build_site.py", "public-files.txt", "style.css", "main.js", "source",
            "published-blog", "photos", "Fonts", "thumbs", "*.pdf")
        self.assertEqual(git(self.root, "ls-files", "source/blog"), "")
        git(self.root, "commit", "-m", "fixture")
        git(self.root, "clone", "--bare", str(self.root), str(self.remote))
        git(self.root, "remote", "add", "origin", str(self.remote))
        allowed = patch("publish.REMOTES", {str(self.remote)})
        allowed.start()
        self.addCleanup(allowed.stop)

    def send(self, **options):
        return publish(self.file.name, root=self.root, **options)

    def test_roundtrip(self):
        self.init_git()
        self.assertIn("Pushed", self.send())
        self.assertIn("No public changes", self.send())
        subprocess.run([sys.executable, "build_site.py"], cwd=self.root, check=True)
        site = self.root / "_site"
        page = (site / "blog/My IC/index.html").read_text()
        self.assertIn("É &amp; &lt;IC&gt;", page)
        index = (site / "blog/index.html").read_text()
        self.assertLess(index.index("2027"), index.index("2026-01"))
        self.assertFalse(list(site.rglob("*.md")))
        self.assertFalse(list(site.rglob("private.jpg")))
        self.assertNotIn("secret", git(self.remote, "show", "main:published-blog/My IC.md"))
        self.assertIn("Pushed", self.send(remove=True))
        subprocess.run([sys.executable, "build_site.py"], cwd=self.root, check=True)
        self.assertFalse((site / "blog/My IC").exists())
        self.assertIn("Pushed", self.send())

    def test_dirty(self):
        self.init_git()
        (self.root / "main.js").write_text("modified")
        with self.assertRaisesRegex(ValueError, "outstanding"):
            self.send()
        git(self.root, "add", "--", "main.js")
        with self.assertRaisesRegex(ValueError, "outstanding"):
            self.send()
        self.assertEqual(git(self.root, "diff", "--cached", "--name-only"), "main.js")

    def test_lock_and_digest(self):
        self.init_git()
        with lock(self.root), self.assertRaisesRegex(RuntimeError, "busy"):
            self.send()
        with self.assertRaisesRegex(ValueError, "differs"):
            self.send(digest="wrong")

    def test_ahead_and_offline(self):
        self.init_git()
        peer = self.root.parent / "peer"
        git(self.root, "clone", str(self.remote), str(peer))
        git(peer, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
            "commit", "--allow-empty", "-m", "ahead")
        git(peer, "push", "origin", "main")
        with self.assertRaisesRegex(ValueError, "differ"):
            self.send()
        self.remote.rename(self.remote.with_suffix(".offline"))
        with self.assertRaisesRegex(RuntimeError, "network"):
            self.send()

    def test_rejected_push(self):
        self.init_git()
        hook = self.remote / "hooks/pre-receive"
        hook.write_text("#!/bin/sh\necho 'Authentication failed' >&2\nexit 1\n")
        hook.chmod(0o700)
        with self.assertRaisesRegex(RuntimeError, "Push unconfirmed.*credentials"):
            self.send()
        self.assertEqual(git(self.root, "rev-parse", "HEAD^"), git(self.remote, "rev-parse", "main"))

    def test_broken_link(self):
        self.init_git()
        self.file.write_text(note("[broken](/absent/)"))
        with self.assertRaises(subprocess.CalledProcessError):
            self.send()
        self.assertFalse((self.public / self.file.name).exists())

    def editor(self, target=None, remove=False):
        base = git(self.root, "rev-parse", "HEAD")
        digest = hashlib.sha256(self.file.read_bytes()).hexdigest()
        return self.send(target_name=target, remove=remove, base=base, digest=digest)

    def test_editor_lifecycle(self):
        self.init_git()
        self.assertIn("Deployment pending", self.editor())
        old = git(self.remote, "rev-parse", "main")
        self.assertIn("No public changes", self.editor())
        self.assertEqual(old, git(self.remote, "rev-parse", "main"))
        self.file.write_text(note("Changed body"))
        self.assertIn("Pushed", self.editor())
        self.assertIn("Changed body", git(self.remote, "show", "main:published-blog/My IC.md"))
        self.assertFalse((self.public / "assets/a.png").exists())
        self.assertIn("Pushed", self.editor(remove=True))
        self.assertTrue(self.file.exists() and self.image.exists())
        self.assertIn("Pushed", self.editor())

    def test_renamed_unicode(self):
        self.init_git()
        self.editor()
        old = self.file.name
        self.file = self.file.rename(self.work / "Logic α 日本.md")
        self.file.write_text(note("Updated after rename"))
        self.editor(old)
        self.assertFalse((self.public / self.file.name).exists())
        self.assertIn("Updated after rename", (self.public / old).read_text())
        self.assertNotIn(self.file.name, git(self.remote, "log", "-1", "--format=%s"))
        report = inventory(self.root, {old: self.file.name})
        self.assertEqual(next(r for r in report["rows"] if r["name"] == old)["status"],
                         "Matches published copy")
        self.editor(old, remove=True)
        self.assertFalse((self.public / old).exists())

    def test_public_inventory_and_restore(self):
        self.init_git()
        self.editor()
        name = self.file.name
        self.image.write_bytes(b"new image")
        self.assertIn("Modified since publication", str(inventory(self.root, {})))
        self.file.unlink()
        report = inventory(self.root, {})
        self.assertTrue(any(r["name"] == name and r["status"] == "Missing local copy"
                            for r in report["rows"]))
        with self.assertRaisesRegex(ValueError, "differs"):
            restore(self.root, name, name, report["base"])
        self.assertEqual(self.image.read_bytes(), b"new image")
        self.image.unlink()
        restore(self.root, name, name, report["base"])
        self.assertEqual(self.image.read_bytes(), b"image")
        self.assertEqual(self.file.read_bytes(), (self.public / name).read_bytes())
        self.file.write_text("private changes")
        with self.assertRaisesRegex(ValueError, "already exists"):
            restore(self.root, name, name, report["base"])
        self.assertEqual(self.file.read_text(), "private changes")

    def test_missing_source_never_withdraws(self):
        self.init_git()
        self.editor()
        self.work.rename(self.root.parent / "offline")
        with self.assertRaisesRegex(ValueError, "unavailable"):
            self.send(remove=True)
        self.assertTrue((self.public / self.file.name).exists())

    def test_confirmed_missing_note_removal(self):
        self.init_git()
        self.editor()
        self.file.unlink()
        base = inventory(self.root, {})["base"]
        self.send(remove=True, base=base)
        self.assertFalse((self.public / self.file.name).exists())
        self.assertTrue(self.image.exists())

    def test_changed_snapshot(self):
        self.init_git()
        old = inventory(self.root, {})["base"]
        self.editor()
        with self.assertRaisesRegex(ValueError, "Catalog changed"):
            self.send(remove=True, base=old)
        with self.assertRaisesRegex(ValueError, "changed"):
            self.send(remove=True, base=git(self.root, "rev-parse", "HEAD"), digest="stale")
        self.assertTrue(self.file.exists() and (self.public / self.file.name).exists())

    def test_editor_push_rejection_and_retry(self):
        self.init_git()
        self.editor()
        tip = git(self.root, "rev-parse", "HEAD")
        hook = self.remote / "hooks/pre-receive"
        hook.write_text("#!/bin/sh\necho 'Authentication failed' >&2\nexit 1\n")
        hook.chmod(0o700)
        with self.assertRaisesRegex(RuntimeError, "Push unconfirmed.*credentials"):
            self.editor(remove=True)
        self.assertEqual(tip, git(self.root, "rev-parse", "HEAD"))
        self.assertTrue(self.file.exists() and (self.public / self.file.name).exists())
        hook.unlink()
        self.editor(remove=True)

    def test_interrupted_before_push(self):
        self.init_git()
        tip = git(self.root, "rev-parse", "HEAD")
        def interrupt(root, *args):
            if args[0] == "push":
                raise KeyboardInterrupt
            return git(root, *args)

        with patch("publish.git", side_effect=interrupt), self.assertRaises(KeyboardInterrupt):
            self.editor()
        self.assertEqual(tip, git(self.remote, "rev-parse", "main"))
        self.assertTrue(self.file.exists())
        self.editor()

    def test_restore_rejects_links_and_escapes(self):
        self.init_git()
        self.editor()
        name = self.file.name
        base = git(self.root, "rev-parse", "HEAD")
        self.file.unlink()
        self.image.unlink()
        self.image.symlink_to(self.work / "draft.md")
        for raw in (name, "../other.md"):
            with self.assertRaises(ValueError):
                restore(self.root, raw, name, base)
        self.assertFalse(self.file.exists())

    def test_link_on_another_host_cannot_select_private_file(self):
        _, assets = render("[other site](https://example.org/blog/assets/private.jpg)")
        self.assertEqual(assets, set())

    def test_editor_invalid_and_missing_asset(self):
        self.init_git()
        self.image.unlink()
        with self.assertRaisesRegex(ValueError, "Missing"):
            self.editor()
        self.file.write_text(note(flag="publish: false"))
        with self.assertRaisesRegex(ValueError, "Private"):
            self.editor()
        self.file.write_text(note("[broken](/absent/)"))
        with self.assertRaisesRegex(ValueError, "absent"):
            self.editor()
        self.assertFalse((self.public / self.file.name).exists())

    def test_crashed_process_releases_lock(self):
        self.init_git()
        code = ("import os,sys; from pathlib import Path; from publish import lock; "
                "held=lock(Path(sys.argv[1])); held.__enter__(); os._exit(7)")
        child = subprocess.run([sys.executable, "-c", code, str(self.root)], cwd=ROOT)
        self.assertEqual(child.returncode, 7)
        with lock(self.root):
            self.assertTrue(self.file.exists())
