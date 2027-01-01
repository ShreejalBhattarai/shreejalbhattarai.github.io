

"""Generate the GitHub Pages tree with Python 3.10+."""
from html import escape
from pathlib import Path
import json
import markdown
import frontmatter
import shutil
import re

source = Path('source')
origin = 'https://shreejalbhattarai.github.io'
nav = ['Research', 'Projects', 'Experience', 'Education']
urls = []


def read(name):
    return (source / name).read_text(encoding='utf8')


def write(path, content):
    out = Path(path)
    out.parent.mkdir(exist_ok=True, parents=True)
    out.write_text(content, encoding='utf8')


def page(path, name, description, body, cover='/photos/hero/qualcomm-audience.webp'):
    url = origin + path
    canonical = '<meta name="robots" content="noindex">'
    if path != '/404.html':
        urls.append(url)
        canonical = f'<link rel="canonical" href="{url}">'
    menu = ''
    for label in nav:
        route = '/' + label.lower() + '/'
        active = ' aria-current="page"' if path == route else (
            ' aria-current="location"' if path.startswith(route) else '')
        menu += f'<a href="{route}"{active}>{label}</a>'
    title = name + ' — Shreejal Bhattarai' if name else 'Shreejal Bhattarai — Electrical Engineering'
    lightbox = ''
    if 'class="zoom"' in body:
        lightbox = '<dialog aria-label="Enlarged image"><button autofocus>Close ×</button><div></div></dialog>'
    html = read('page.html').format(title=escape(title), description=escape(description),
        url=url, origin=origin, cover=cover, canonical=canonical, menu=menu, body=body, lightbox=lightbox)
    write(path[1:] + ('index.html' if path.endswith('/') else ''), html)


def image(file, alt, compact=False):
    folder = 'hero' if file in hero else 'projects'
    url = f'/photos/{folder}/{file}'
    thumb = '/thumbs/' + file
    width, height = sizes.get(file, (None,None))
    attrs = ''
    if width and Path(thumb[1:]).exists():
        attrs = f' srcset="{thumb} 1x, {url} 2x"' if compact else f' srcset="{thumb} 680w, {url} {width}w" sizes="(max-width: 760px) 90vw, 740px"'
        url = thumb if compact else url
    if width:
        attrs += f' width="{width}" height="{height}"'
    return f'<img loading="lazy" src="{url}"{attrs} alt="{escape(alt)}">'


def figure(file, alt):
    folder = 'hero' if file in hero else 'projects'
    caption = '' if folder == 'hero' else f'<figcaption>{alt}</figcaption>'
    return f'<figure><a class="zoom" href="/photos/{folder}/{file}" aria-label="Enlarge image: {escape(alt)}">{image(file, alt, folder=="hero")}</a>{caption}</figure>'


hero = {
    'rice-qs3.webp': 'Shreejal at QS3 at Rice University',
    'cleanroom.webp': 'Shreejal in cleanroom protective equipment',
    'wafer-probe.webp': 'Probe tips positioned above a wafer',
    'hot-chips.webp': 'Shreejal at Hot Chips 2026',
}
sizes = json.loads(read('sizes.json'))
photos = {key:figure(f, alt) for key,(f,alt) in zip(['rice','cleanroom','probe','chips'],hero.items())}


def project_row(p):
    slug, title, meta, summary = (p[k] for k in ('slug','title','meta','summary'))
    path = f'/projects/{slug}/'
    links = ''
    for link in p['links']:
        label = next((v for k,v in [('youtu.be','Demo video'),('openflexure.org','OpenFlexure'),
            ('.pdf','QS3 poster (PDF)')] if k in link), 'GitHub')
        links += f'<a href="{link}">{label} ↗</a>'
    images = p.get('images', {})
    text = f'<small>{meta}</small>'
    article = source / (slug + '.html')
    if article.exists():
        details = read(article.name).format(*(figure(f,a) for f,a in images.items()), **photos)
        cover = '/photos/projects/' + next(iter(images)) if images else '/photos/hero/wafer-probe.webp'
        page(path,title,summary,f'''<article><a href="/projects/">← All projects</a>
<h1>{title}</h1>{text}<p class="lead">{summary}</p><div class="links">{links}</div>
{details}<p><a href="/projects/">← All projects</a></p></article>''',cover)
        title = f'<a href="{path}">{title} <span aria-hidden="true">↗</span></a>'
        links = ''
    media = ''
    if images:
        file = next(iter(images))
        media = f'<a class="preview {slug}" aria-label="View {escape(p["title"])}" href="{path}">{image(file,"",True)}</a>' if article.exists() else figure(file, images[file])
    row_class = 'row illustrated' if media else 'row'
    return f'''<section class="{row_class}">
{media}<div>{text}<h3>{title}</h3><p>{summary}</p>{links}</div>
</section>'''


selected = []
other = []
for project in json.loads(read('projects.json')):
    group = selected if project.get('selected') else other
    group.append(project_row(project))
featured = '\n'.join(selected)
remaining = '\n'.join(other)
page('/', '', 'Electrical engineering at Texas State University. Digital IC design, quantum nanoelectronics and scientific instrumentation.',
     read('home.html').format(selected=featured))
page('/projects/', 'Projects', 'Circuit layouts, laboratory instruments, embedded systems and machine learning projects.',
     f'''<h1>Projects</h1>
<h2 class="project-group" id="selected-projects">Selected work</h2>
{featured}
<h2 class="project-group" id="other-projects">Other projects</h2>
{remaining}''')
page('/research/', 'Research', 'Quantum device characterization, fabrication, optical microscopy and medical imaging at Texas State.',
     read('research.html').format(**photos))
page('/education/', 'Education', 'Texas State Honors College coursework, scholarships, awards and conferences.',
     read('education.html').format(**photos))

roles = json.loads(read('roles.json'))
body = '<h1>Experience</h1><p class="lead">Texas State University · San Marcos, Texas</p>'
for label, entries in roles.items():
    body += f'<section><h2>{label}</h2>'
    for role in entries:
        notes = ''.join(f'<li>{note}</li>' for note in role['notes'])
        body += f'''<div class="role">
<h3>{role['title']}</h3><small>{role['date']}</small>
{'<ul>'+notes+'</ul>' if notes else ''}</div>'''
    body += '</section>'
page('/experience/', 'Experience', 'Engineering, undergraduate research, physics instruction, mentoring and IEEE leadership.', body + '<p>My outreach also includes the Julia Robinson Mathematics Festival, CIMA K–12 mentorship and Senior Design Day.</p>' + read('skills.html'))
page('/404.html','Page not found','This page could not be found.',
     '<h1>Page not found</h1><p>Try the <a href="/">homepage</a> or browse <a href="/projects/">all projects</a>.</p>')
for old,new in [('work','experience'),('projects','projects'),('education','education')]:
    write(old+'.html',f'''<!doctype html><html lang="en"><meta charset="utf-8">
<title>{new.title()} — Shreejal Bhattarai</title><link rel="canonical" href="{origin}/{new}/">
<meta http-equiv="refresh" content="0;url=/{new}/"><a href="/{new}/">{new.title()}</a></html>''')
# Blog generation
posts = []

# Copy blog images
assets = source / "blog" / "assets"

if assets.exists():
    shutil.copytree(
        assets,
        Path("blog/assets"),
        dirs_exist_ok=True
    )

for file in (source / "blog").glob("*.md"):

    post = frontmatter.load(file)

    if post.get("publish") is not True:
        continue

    title = post.get("title", file.stem)
    date = str(post.get("date", ""))
    slug = file.stem
    path = f"/blog/{slug}/"

    content = markdown.markdown(
        post.content,
        extensions=[
            "extra",
            "fenced_code",
            "codehilite",
            "tables",
            "toc",
            "pymdownx.arithmatex",
        ],
        extension_configs={
            "pymdownx.arithmatex": {
                "generic": True
            }
        },
    )
    content = content.replace(
        'src="assets/',
        'src="/blog/assets/'
    )

    article = f"""
    <article>
        <a href="/blog/">← All posts</a>
        <h1>{escape(title)}</h1>
        <small>{escape(date)}</small>
        {content}
    </article>

    <script defer
        src="https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-chtml.js">
    </script>
    """

    page(path, title, title, article)

    posts.append((date, title, path))


# Blog index
posts.sort(reverse=True)

blog_html = "<h1>Blog</h1>"

for date, title, path in posts:
    blog_html += f"""
    <p>
        <small>{escape(date)}</small><br>
        <a href="{escape(path)}">{escape(title)}</a>
    </p>
    """

page(
    "/blog/",
    "Blog",
    "Writing by Shreejal Bhattarai.",
    blog_html,
)
write('robots.txt',f'User-agent: *\nAllow: /\nSitemap: {origin}/sitemap.xml\n')
write('sitemap.xml','<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'+
      ''.join(f'<url><loc>{u}</loc></url>\n' for u in urls)+'</urlset>\n')
