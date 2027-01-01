"""Offline tests. All Git mutations occur under TemporaryDirectory."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from articles import article, catalog, filename, render
from publish import ROOT, export, git, lock, publish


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
        self.work.rename(self.root / "offline")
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
