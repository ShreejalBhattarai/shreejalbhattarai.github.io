"""Publish one explicitly named note. Requires a clean, synchronized main."""
import argparse
import fcntl
import hashlib
import json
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
    directory = Path(git(root, "rev-parse", "--absolute-git-dir"))
    if (directory / "blog-publish.lock").exists():
        raise RuntimeError("Legacy publisher busy or stale .git/blog-publish.lock")
    # Keep one stable inode. The OS releases the lock even after process death.
    with (directory / "blog-publish.lck").open("a") as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("Publisher busy. Wait and retry.") from None
        yield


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


def export(work, public, raw, remove, digest=None, target_name=None):
    filename(raw)
    name = filename(target_name or raw)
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


def publish(raw, remove=False, root=ROOT, digest=None, target_name=None, base=None):
    filename(raw)
    name = filename(target_name or raw)
    with lock(root), tempfile.TemporaryDirectory() as temp:
        tip = preflight(root)
        work = workspace(root)
        if base and tip != base:
            raise ValueError("Catalog changed. Reopen the manager.")
        if remove and digest:
            verify(work, raw, digest)
        candidate = Path(temp) / "candidate"
        git(root, "clone", "--no-local", "--quiet", str(root), str(candidate))
        public = candidate / "published-blog"
        paths = export(work, public, raw, remove, digest, name)
        build = subprocess.run([sys.executable, "build_site.py"], cwd=candidate,
                               text=True, capture_output=True)
        if build.returncode and base:
            reason = next((line for line in build.stderr.splitlines()
                           if line.startswith(("AssertionError", "ValueError", "FileNotFoundError"))),
                          "Check links, required public files and Python dependencies.")
            raise ValueError(f"Site validation failed. {reason}")
        build.check_returncode()
        git(candidate, "add", "--", *["published-blog/" + p for p in paths])
        if not git(candidate, "diff", "--cached", "--name-only"):
            return "No public changes. No push."
        updating = (root / "published-blog" / name).exists()
        action = "Unpublish" if remove else "Update" if updating else "Publish"
        git(candidate, "-c", "user.name=" + git(root, "config", "user.name"),
            "-c", "user.email=" + git(root, "config", "user.email"),
            "commit", "-m", f"{action} {name}")
        commit = git(candidate, "rev-parse", "HEAD")
        git(root, "fetch", "--no-tags", str(candidate), commit)
        if preflight(root) != tip:
            raise ValueError("Branch changed during build")
        if base:
            # In the editor, keep the catalog intact on a rejected push.
            if digest:
                verify(work, raw, digest)
            try:
                git(root, "push", "origin", commit + ":refs/heads/main")
            except (RuntimeError, subprocess.TimeoutExpired) as error:
                raise RuntimeError(f"Push unconfirmed. Local note retained. {error}") from None
            try:
                git(root, "merge", "--ff-only", "--no-overwrite-ignore", commit)
            except (RuntimeError, subprocess.TimeoutExpired):
                raise RuntimeError("Pushed but local sync failed. Review main. Note retained.") from None
            return f"Pushed {commit[:10]}. Deployment pending verification."
        git(root, "merge", "--ff-only", "--no-overwrite-ignore", commit)
        try:
            git(root, "push", "origin", commit + ":refs/heads/main")
        except (RuntimeError, subprocess.TimeoutExpired) as error:
            raise RuntimeError(f"Local commit {commit[:10]}. Push unconfirmed. Check remote before retry. {error}") from None
        return f"Pushed {commit[:10]}. Check Actions for deployment."


def workspace(root):
    work = root / "source/blog"
    if work.parent.is_symlink() or work.is_symlink() or not work.is_dir():
        raise ValueError("Writing folder unavailable or linked. Check the vault mount.")
    return work


def verify(work, raw, digest):
    text = regular(work, filename(raw)).read_text(encoding="utf8")
    if hashlib.sha256(text.encode()).hexdigest() != digest:
        raise ValueError("Saved note changed or wrong vault link. Reopen it and retry.")


def snapshot(root):
    if git(root, "ls-files", "source/blog") or not git(root, "check-ignore", "source/blog/probe.md"):
        raise ValueError("Writing folder must be ignored and untracked.")
    if git(root, "status", "--porcelain", "--untracked-files=all", "--", "published-blog"):
        raise ValueError("Review uncommitted changes to published-blog first.")
    return git(root, "rev-parse", "HEAD")


def inventory(root, aliases, raw=None, digest=None):
    """Compare only counterparts of public articles, without contacting GitHub."""
    with lock(root):
        base = snapshot(root)
        work = workspace(root)
        if raw:
            verify(work, raw, digest)
        public = root / "published-blog"
        rows = []
        for name, title, _, _, assets in catalog(public):
            local = filename(aliases.get(name, name))
            status = "Modified since publication"
            path = work / local
            if not path.exists() and not path.is_symlink():
                status = "Missing local copy"
            else:
                try:
                    clean = article(regular(work, local).read_text(encoding="utf8"))[3]
                    if clean == regular(public, name).read_text(encoding="utf8") and all(
                        regular(work, a).read_bytes() == regular(public, a).read_bytes()
                        for a in assets
                    ):
                        status = "Matches published copy"
                except (OSError, ValueError):
                    status = "Modified or invalid local copy"
            rows.append(dict(name=name, title=title, local=local, status=status))
        if snapshot(root) != base:
            raise ValueError("Catalog changed while reading. Retry.")
        return dict(base=base, rows=rows)


def restore(root, raw, target_name, base):
    """Copy public files into an ignored workspace. Existing bytes always win."""
    with lock(root):
        if snapshot(root) != base:
            raise ValueError("Catalog changed. Reopen the manager.")
        work = workspace(root)
        public = root / "published-blog"
        name = filename(target_name)
        note = filename(raw)
        assets = {key: refs for key, _, _, _, refs in catalog(public)}.get(name)
        if assets is None:
            raise ValueError("No such published article")
        if (work / note).exists() or (work / note).is_symlink():
            raise ValueError("Local note already exists. Nothing overwritten.")
        pending = []
        for asset in sorted(assets):
            source = regular(public, asset)
            dest = work / asset
            if dest.parent.is_symlink() or dest.is_symlink():
                raise ValueError("Linked attachment path")
            if dest.exists():
                if regular(work, asset).read_bytes() != source.read_bytes():
                    raise ValueError(f"Local attachment differs. Preserved {asset}")
            else:
                pending.append((source, dest))
        # The note appears last. A retry can reuse identical restored assets.
        pending.append((regular(public, name), work / note))
        for source, dest in pending:
            dest.parent.mkdir(exist_ok=True)
            with source.open("rb") as src, dest.open("xb") as out:
                shutil.copyfileobj(src, out)
        return "Restored public Markdown and missing attachments. Private metadata is unavailable."


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("note", nargs="?")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--unpublish", action="store_true")
    mode.add_argument("--inventory", action="store_true")
    mode.add_argument("--restore", action="store_true")
    parser.add_argument("--aliases", default="{}")
    parser.add_argument("--base")
    parser.add_argument("--target")
    parser.add_argument("--digest")
    args = parser.parse_args()
    try:
        if args.inventory:
            aliases = json.loads(args.aliases)
            if not isinstance(aliases, dict) or not all(isinstance(v, str) for v in aliases.values()):
                raise ValueError("Invalid private filename associations")
            print(json.dumps(inventory(ROOT, aliases, args.note, args.digest)))
        elif not args.note:
            parser.error("supply a note filename")
        elif args.restore:
            print(restore(ROOT, args.note, args.target or args.note, args.base))
        else:
            print(publish(args.note, args.unpublish, digest=args.digest,
                          target_name=args.target, base=args.base))
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError) as error:
        sys.exit(f"Publishing stopped. {error}")
