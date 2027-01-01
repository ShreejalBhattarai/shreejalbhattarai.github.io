"""Generate and validate in a new directory before promoting the result."""
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile

from articles import regular

ROOT = Path(__file__).resolve().parent


def build():
    if not __debug__:
        raise RuntimeError("Validation requires Python assertions")
    destination = ROOT / "_site"
    if destination.is_symlink():
        raise ValueError("Refusing linked _site")
    with tempfile.TemporaryDirectory(dir=ROOT, prefix=".building-") as tmp:
        output = Path(tmp) / "public"
        output.mkdir()
        for asset in (ROOT / "public-files.txt").read_text().splitlines():
            source = regular(ROOT, asset)
            target = output / asset
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
        previous = Path.cwd()
        try:
            os.chdir(output)
            runpy.run_path(str(ROOT / "build.py"), run_name="portfolio_generator")
            subprocess.run([sys.executable, str(ROOT / "check.py")], check=True)
        finally:
            os.chdir(previous)
        if destination.exists():
            backup = Path(tempfile.mkdtemp(dir=ROOT, prefix=".previous-"))
            destination.rename(backup / "_site")
            print("Previous output preserved in", backup)
        output.rename(destination)
        print("Validated", destination)


if __name__ == "__main__":
    build()
