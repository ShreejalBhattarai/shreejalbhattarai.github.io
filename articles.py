"""Shared publication policy for local export and CI."""
import datetime
from html.parser import HTMLParser
from pathlib import Path
import re
import unicodedata
from urllib.parse import quote, unquote, urlsplit

import markdown
from markdown.treeprocessors import Treeprocessor
import yaml


def regular(root, relative):
    """Validate each component before reading; never follow a link."""
    path = Path(root)
    if path.is_symlink() or not path.is_dir():
        raise ValueError(f"Unavailable directory: {path}")
    for part in relative.split("/"):
        path /= part
        if not part or part in (".", "..") or "\\" in part or path.is_symlink():
            raise ValueError(f"Unsafe path: {relative}")
    if not path.is_file() or path.stat().st_nlink != 1:
        raise ValueError(f"Missing or linked file: {relative}")
    return path


def filename(name):
    name = unicodedata.normalize("NFC", name)
    if not re.fullmatch(r"[\w-][\w .()-]*\.md", name) or name.casefold() == "assets.md":
        raise ValueError("Use a top-level .md filename with letters, numbers, spaces or hyphens")
    return name


def article(text):
    match = re.fullmatch(r"---\n(.*?)\n---[ \t]*\n(.*)", text.lstrip("\n"), re.S)
    if not match or not match[2].strip():
        raise ValueError("Expected --- front matter and a nonempty article")
    header, body = match.groups()
    try:
        if any(isinstance(t, (yaml.tokens.AnchorToken, yaml.tokens.AliasToken,
                              yaml.tokens.TagToken)) for t in yaml.scan(header)):
            raise ValueError("YAML anchors, aliases and explicit tags are unsupported")
        node = yaml.compose(header, Loader=yaml.SafeLoader)
        if not isinstance(node, yaml.MappingNode) or node.flow_style:
            raise ValueError("Expected block YAML metadata")
        fields = {}
        for key, value in node.value:
            if key.tag != "tag:yaml.org,2002:str" or key.style or key.value in fields:
                raise ValueError("Use unique plain metadata keys")
            fields[key.value] = value
        flag = fields.get("publish")
        if (not flag or flag.tag != "tag:yaml.org,2002:bool" or flag.style
                or flag.value != "true" or header[flag.start_mark.index:flag.end_mark.index] != "true"):
            raise ValueError("Private note. Require literal publish: true")
        meta = yaml.safe_load(header)
    except (yaml.YAMLError, OverflowError, RecursionError):
        raise ValueError("Malformed YAML front matter") from None
    title = meta.get("title")
    if not isinstance(title, str) or not title.strip() or "\n" in title:
        raise ValueError("Supply a single-line title")
    date = str(meta.get("date"))
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        raise ValueError("Supply date YYYY-MM-DD")
    datetime.date.fromisoformat(date)
    public = dict(title=title, date=date, publish=True)
    clean = "---\n" + yaml.safe_dump(public, allow_unicode=True, sort_keys=False) + "---\n" + body
    return title, date, body, clean


class Links(Treeprocessor):
    def run(self, root):
        for element in root.iter():
            key = {"img": "src", "a": "href"}.get(element.tag)
            if not key or key not in element.attrib:
                continue
            ref = element.get(key).removeprefix("./")
            url = urlsplit(ref)
            path = unquote(url.path, errors="strict")
            if url.scheme or url.netloc or path.startswith("/"):
                continue
            if path.startswith("assets/"):
                element.set(key, "/blog/" + quote(unicodedata.normalize("NFC", path)))
            elif path.endswith(".md"):
                element.set(key, "/blog/" + quote(filename(path)[:-3]) + "/" +
                            ("#" + url.fragment if url.fragment else ""))


class References(HTMLParser):
    def __init__(self):
        super().__init__()
        self.assets = set()

    def handle_starttag(self, tag, attrs):
        for key, ref in attrs:
            if key not in ("src", "href") or not ref:
                continue
            url = urlsplit(ref)
            if url.scheme or url.netloc:
                continue
            path = unquote(url.path, errors="strict")
            if path.startswith("/blog/assets/"):
                name = path.removeprefix("/blog/")
                if not re.fullmatch(r"assets/[\w-][\w .()-]*\.(?:png|jpe?g|webp|gif|avif|pdf)", name, re.I):
                    raise ValueError("Expected a flat assets/ image or PDF")
                self.assets.add(name)


def render(body):
    md = markdown.Markdown(extensions=["extra", "codehilite", "toc", "pymdownx.arithmatex"],
                           extension_configs={"pymdownx.arithmatex": {"generic": True}})
    md.treeprocessors.register(Links(md), "blog-links", 15)
    html = md.convert(body)
    refs = References()
    refs.feed(html)
    return html, refs.assets


def catalog(folder):
    seen = set()
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError("Public export directory missing or linked")
    files = {}
    for path in sorted(folder.glob("*.md")):
        name = filename(path.name)
        if name.casefold() in seen:
            raise ValueError(f"Duplicate slug: {name}")
        seen.add(name.casefold())
        title, date, body, _ = article(regular(folder, path.name).read_text(encoding="utf8"))
        content, assets = render(body)
        for asset in assets:
            if files.setdefault(asset.casefold(), asset) != asset:
                raise ValueError("Conflicting attachment spelling")
        yield name, title, date, content, assets
