#!/usr/bin/env bash
# Quit Obsidian before installing. Only the two runtime files are replaced.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
vault="${OBSIDIAN_VAULT:-$HOME/Documents/Shreejal}"
dest="$vault/.obsidian/plugins/shreejal-publish"
backups="$HOME/.shreejal-publish-backups"
mode="${1:---install}"

if [[ ! -d "$vault/.obsidian" || -L "$dest" || -L "$vault/.obsidian/plugins" ]]; then
    echo "Expected an existing vault and unlinked plugin directory." >&2
    exit 1
fi
case "$mode" in
    --update)
        [[ "$(git branch --show-current)" == main && -z "$(git status --porcelain)" ]] ||
            { echo "Start on clean main." >&2; exit 1; }
        git pull --ff-only origin main
        exec bash obsidian-publish/install.sh --install
        ;;
    --install)
        [[ "$vault/Blogs" -ef source/blog && -z "$(git ls-files -- source/blog)" ]] ||
            { echo "Check Blogs link and untracked workspace." >&2; exit 1; }
        git check-ignore -q source/blog/probe.md
        if [[ ! -x .venv/bin/python ]]; then
            python3.14 -m venv .venv
        fi
        .venv/bin/python -m pip install -r requirements-blog.txt
        .venv/bin/python -m pip check
        .venv/bin/python publish.py --inventory >/dev/null
        src=obsidian-publish
        ;;
    --rollback)
        src="$(cat "$backups/latest")"
        [[ "$src" == "$backups"/version.* && -d "$src" ]] || exit 1
        ;;
    *) echo "Use --install, --update or --rollback." >&2; exit 2 ;;
esac

mkdir -p "$dest" "$backups"
for file in main.js manifest.json; do
    [[ -f "$src/$file" && ! -L "$src/$file" && ! -L "$dest/$file" ]] || exit 1
done
if [[ -f "$dest/main.js" && -f "$dest/manifest.json" ]]; then
    previous="$(mktemp -d "$backups/version.XXXXXXXX")"
    cp "$dest/main.js" "$dest/manifest.json" "$previous/"
    printf '%s\n' "$previous" > "$backups/latest"
    echo "Previous plugin saved in $previous"
fi
for file in main.js manifest.json; do
    tmp="$(mktemp "$dest/.install.XXXXXXXX")"
    cp "$src/$file" "$tmp"
    mv "$tmp" "$dest/$file"
done
grep '"version"' "$dest/manifest.json"
echo "Plugin installed. Settings preserved. Reopen Obsidian."
