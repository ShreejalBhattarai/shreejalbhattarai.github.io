"""Publish one explicitly named note. Requires a clean, synchronized main."""
import argparse
import hashlib
from contextlib import contextmanager
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from articles import article, catalog, filename, regular, render

ROOT = Path(__file__).resolve().parent
REPO = "ShreejalBhattarai/shreejalbhattarai.github.io"
REMOTES = {prefix + REPO + suffix for prefix in
           ("https://github.com/", "git@github.com:", "ssh://git@github.com/")
           for suffix in ("", ".git")}


def git(root, *args):
    result = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True,
                            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"}, timeout=120)
    if result.returncode:
        detail = result.stderr.lower()
        reason = ("check Git credentials" if any(word in detail for word in
                  ("auth", "username", "permission denied", "403")) else
                  "check network, permissions and branch synchronization")
        raise RuntimeError(f"git {args[0]} failed, {reason}")
    return result.stdout.strip()


@contextmanager
def lock(root):
    path = Path(git(root, "rev-parse", "--absolute-git-dir")) / "blog-publish.lock"
    try:
        path.mkdir()
    except FileExistsError:
        raise RuntimeError("Publisher busy or stale .git/blog-publish.lock") from None
    try:
        yield
    finally:
        path.rmdir()


def preflight(root):
    if git(root, "branch", "--show-current") != "main":
        raise ValueError("Switch to main")
    if git(root, "ls-files", "source/blog"):
        raise ValueError("Private workspace is tracked. Stop and migrate")
    if git(root, "status", "--porcelain", "--untracked-files=all"):
        raise ValueError("Review outstanding Git changes before publishing")
    for opts in ([], ["--push"]):
        if git(root, "remote", "get-url", "--all", *opts, "origin") not in REMOTES:
            raise ValueError("Unexpected origin URL")
    tip = git(root, "rev-parse", "HEAD")
    if git(root, "ls-remote", "origin", "refs/heads/main").split("\t")[0] != tip:
        raise ValueError("Local and remote main differ. Review history and sync first")
    return tip


def export(work, public, raw, remove, digest=None):
    name = filename(raw)
    target = public / name
    before = {key: assets for key, _, _, _, assets in catalog(public)}
    if any(key.casefold() == name.casefold() and key != name for key in before):
        raise ValueError("Conflicting public filename")
    others = set().union(*(assets for key, assets in before.items() if key != name))
    old = before.get(name, set())
    assets = set()
    if remove:
        if name not in before:
            raise ValueError("No such public article")
        target.unlink()
    else:
        note = regular(work, raw)
        text = note.read_text(encoding="utf8")
        if digest and hashlib.sha256(text.encode()).hexdigest() != digest:
            raise ValueError("Saved note differs. Check Blogs link and save again")
        _, _, body, clean = article(text)
        _, assets = render(body)
        target.write_text(clean, encoding="utf8")
        for asset in assets:
            src = regular(work, asset)
            dest = public / asset
            if dest.parent.is_symlink() or dest.is_symlink():
                raise ValueError("Linked public asset")
            dest.parent.mkdir(exist_ok=True)
            if dest.exists() and (asset in others or asset not in old):
                if dest.read_bytes() != src.read_bytes():
                    raise ValueError("Choose a unique filename for changed shared attachment")
            else:
                shutil.copyfile(src, dest)
    for orphan in old - assets - others:
        regular(public, orphan).unlink()
    return sorted({name} | old | assets)


def publish(raw, remove=False, root=ROOT, digest=None):
    filename(raw)
    with lock(root), tempfile.TemporaryDirectory() as temp:
        tip = preflight(root)
        if (root / "source").is_symlink():
            raise ValueError("Linked source folder")
        candidate = Path(temp) / "candidate"
        git(root, "clone", "--no-local", "--quiet", str(root), str(candidate))
        public = candidate / "published-blog"
        paths = export(root / "source/blog", public, raw, remove, digest)
        subprocess.run([sys.executable, "build_site.py"], cwd=candidate, check=True)
        git(candidate, "add", "--", *["published-blog/" + p for p in paths])
        if not git(candidate, "diff", "--cached", "--name-only"):
            return "No public changes. No push."
        action = "Unpublish" if remove else "Publish"
        git(candidate, "-c", "user.name=" + git(root, "config", "user.name"),
            "-c", "user.email=" + git(root, "config", "user.email"),
            "commit", "-m", f"{action} {raw}")
        commit = git(candidate, "rev-parse", "HEAD")
        git(root, "fetch", "--no-tags", str(candidate), commit)
        if preflight(root) != tip:
            raise ValueError("Branch changed during build")
        git(root, "merge", "--ff-only", "--no-overwrite-ignore", commit)
        try:
            git(root, "push", "origin", commit + ":refs/heads/main")
        except (RuntimeError, subprocess.TimeoutExpired) as error:
            raise RuntimeError(f"Local commit {commit[:10]}. Push unconfirmed. Check remote before retry. {error}") from None
        return f"Pushed {commit[:10]}. Check Actions for deployment."


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("note")
    parser.add_argument("--unpublish", action="store_true")
    parser.add_argument("--digest")
    args = parser.parse_args()
    try:
        print(publish(args.note, args.unpublish, digest=args.digest))
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError) as error:
        sys.exit(f"Publishing stopped. {error}")
