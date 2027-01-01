"""Offline integrity checks for the generated site."""
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree
import re
from urllib.parse import unquote, urljoin, urlsplit


class Check(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack = []
        self.ids = set()
        self.refs = []
        self.headings = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag not in 'area base br col embed hr img input link meta param source track wbr'.split():
            self.stack.append(tag)
        if tag == 'img':
            assert 'alt' in a and a.get('src') and a['src'].startswith('/'), a
        if tag == 'h1':
            self.headings += 1
        if 'id' in a:
            assert a['id'] not in self.ids
            self.ids.add(a['id'])
        for key in ['src','href']:
            if key in a:
                self.refs.append(a[key])
        if 'srcset' in a:
            self.refs.extend(item.split()[0] for item in a['srcset'].split(','))

    def handle_startendtag(self, tag, attrs):
        depth = len(self.stack)
        self.handle_starttag(tag, attrs)
        del self.stack[depth:]

    def handle_endtag(self, tag):
        assert self.stack and self.stack[-1] == tag, (path, tag, self.stack, self.getpos())
        self.stack.pop()


pages = set(Path('.').glob('**/index.html')) | {Path('404.html')}
urls = {unquote(node.text.removeprefix('https://shreejalbhattarai.github.io/'))+'index.html' for node in ElementTree.parse('sitemap.xml').iterfind('.//{*}loc')}
assert urls == {str(p) for p in pages if p.name != '404.html'}
refs = set()
for path in pages:
    html = path.read_text(encoding='utf8')
    check = Check()
    check.feed(html)
    assert not check.stack and check.headings >= 1, path
    assert ('<dialog ' in html) == ('class="zoom"' in html), path
    for row_class, body in re.findall(r'<section class="(row[^"]*)">(.*?)</section>', html, re.S):
        assert ('illustrated' in row_class) == ('<img ' in body), path
    for ref in check.refs:
        if ref.startswith('#'):
            assert ref[1:] in check.ids
        elif ref.startswith(("https://", "http://", "mailto:")):
            continue
        else:
            link = urlsplit(urljoin("/" + str(path), ref))
            assert not link.netloc and not link.scheme, ref
            target = unquote(link.path).lstrip("/")
            assert ".." not in Path(target).parts, ref
            refs.add(target + ("index.html" if link.path.endswith("/") else ""))
refs.update(re.findall(r'url\("/([^"]+)"\)', Path('style.css').read_text()))
for ref in refs:
    assert Path(ref).is_file(),ref
for old,new in [('work','experience'),('projects','projects'),('education','education')]:
    assert f'url=/{new}/' in Path(old+'.html').read_text()
print(f'{len(pages)} pages, {len(refs)} local targets, sitemap and 3 redirects passed')
