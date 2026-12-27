# Shreejal Bhattarai

GitHub Pages serves the committed files from the branch root with Jekyll disabled.
No build step on GitHub, analytics or external scripts. Use the domain root.

## Edit and preview

From this directory with Python 3.10 or later

```sh
python3 build.py
python3 check.py
python3 -m http.server 8000 --bind 127.0.0.1
```

Open http://localhost:8000/ in Windows. Stop with Ctrl+C.

Edit the templates in source/ and the shared style.css and main.js.
In source/projects.json, projects with `"selected": true` appear on the
homepage and at the top of Projects. All other entries appear under Other
projects. Omit `images` on entries without photos for a text-only row.
Edit the Experience sections and their entries in source/roles.json.
Copy a project entry, change its slug and add source/SLUG.html to generate
a detail page. Use {0}, {1}, etc. in that template for figures in JSON order.
Keep original images in photos/projects, enter dimensions in source/sizes.json
and optionally add a 680px wide WebP in thumbs/ using the same filename.
Use trusted HTML in the templates and content files. Rebuild and commit
both source and generated files. Remove obsolete generated folders manually
if changing slugs, and redirect the old paths.

## Images and appearance

The default theme is light. The toggle stores the visitor's explicit choice.
The homepage uses the original Qualcomm presentation photo, framed with CSS.
The [Texas State university logos](https://brand.txst.edu/visual-identity/our-university-logo-system/usage.html)
are stored locally. The two-color artwork comes from the QS3 lightning talk
and the gold-and-white artwork comes from the poster in the
[public QS3 materials](https://github.com/ShreejalBhattarai/QCoDeS-framework-collection-for-characterization-using-kiethley-SMU-).

## Optional browser QA

With the server running, open a second terminal here.

```sh
python3 -m venv /tmp/portfolio-qa
/tmp/portfolio-qa/bin/python -m pip install playwright
/tmp/portfolio-qa/bin/python -m playwright install chromium
/tmp/portfolio-qa/bin/python browser_test.py
```

Review ../portfolio-screenshots at all five widths in both themes.
Check navigation and tab order manually, run Lighthouse and confirm external
links before publishing. Legacy work.html, projects.html and education.html
redirect to the new routes.

## Publish after approval

Push portfolio-redesign, open a pull request targeting main, review and merge.
Set Settings → Pages → Deploy from a branch → main → / (root).
Check the Pages workflow, then verify the canonical domain, PDFs, redirects
and a nonexistent URL for the custom 404.
