"""Optional Playwright checks. Run from site/ with the preview server running."""
from pathlib import Path
from playwright.sync_api import sync_playwright

base = 'http://127.0.0.1:8000'
shots = Path('../portfolio-screenshots')
shots.mkdir(exist_ok=True)
paths = ['/' + str(p).removesuffix('index.html') for p in Path('.').glob('**/index.html')]
paths.append('/404.html')
errors = []
with sync_playwright() as pw:
    browser = pw.chromium.launch()
    for theme in ('light', 'dark'):
        # Exercise both OS preferences. The first visit must always use light mode.
        system = 'dark' if theme == 'light' else 'light'
        tab = browser.new_page(color_scheme=system, reduced_motion='reduce')
        tab.on('pageerror', lambda error: errors.append(str(error)))
        tab.on('console', lambda msg: errors.append(msg.text) if msg.type == 'error' else None)
        tab.on('response', lambda response: errors.append(response.url) if response.status >= 400 else None)
        tab.goto(base)
        assert tab.locator('html').get_attribute('data-theme') == 'light'
        if theme == 'dark':
            tab.locator('#theme').click()
        for width in [375, 768, 1024, 1440, 1920]:
            tab.set_viewport_size({'width':width, 'height':900})
            for path in paths:
                tab.goto(base + path)
                assert tab.locator('html').get_attribute('data-theme') == theme
                assert tab.locator('#theme').get_attribute('aria-pressed') == str(theme == 'dark').lower()
                if path == '/education/':
                    visible = tab.locator('.university img:visible')
                    assert visible.count() == 1
                    assert visible.get_attribute('src').endswith('-dark.png') == (theme == 'dark')
                tab.evaluate("""async () => {
                  await document.fonts.ready;
                  await Promise.all([...document.images].map(img => {
                    img.loading = 'eager';
                    return img.decode();
                  }));
                }""")
                name = path.strip('/').replace('/', '-') or 'home'
                tab.screenshot(path=shots/f'{name}-{theme}-{width}.png', full_page=True)
                if not tab.evaluate('document.documentElement.scrollWidth <= innerWidth'):
                    errors.append(f'Overflow {theme} {width} {path}')
                zoom = tab.locator('.zoom').first
                if zoom.count():
                    zoom.focus()
                    tab.keyboard.press('Enter')
                    tab.wait_for_selector('dialog[open] img')
                    tab.keyboard.press('Escape')
                    assert zoom.evaluate('el => el === document.activeElement')
        tab.locator('#theme').click()
        tab.reload()
        assert tab.locator('html').get_attribute('data-theme') != theme
        tab.close()
    browser.close()
assert not errors, errors
print('Browser checks passed. Review screenshots in', shots)
