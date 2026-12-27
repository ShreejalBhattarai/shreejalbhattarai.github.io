(() => {
  const root = document.documentElement;
  const system = matchMedia('(prefers-color-scheme: dark)');
  let preference;
  try { preference = localStorage.getItem('portfolioTheme'); } catch {}
  function apply() {
    root.dataset.theme = preference || (system.matches ? 'dark' : 'light');
    document.getElementById('theme')?.setAttribute('aria-pressed', String(root.dataset.theme === 'dark'));
  }
  apply();
  system.addEventListener('change', apply);
  document.addEventListener('DOMContentLoaded', () => {
    const toggle = document.getElementById('theme');
    toggle.hidden = false;
    apply();
    toggle.onclick = () => {
      preference = root.dataset.theme === 'dark' ? 'light' : 'dark';
      apply();
      try { localStorage.setItem('portfolioTheme', preference); } catch {}
    };

    const dialog = document.querySelector('dialog');
    if (!dialog.showModal) return;
    const viewport = dialog.querySelector('div');
    viewport.tabIndex = 0;
    dialog.querySelector('button').onclick = () => dialog.close();
    dialog.onclick = event => {
      if (event.target === dialog) dialog.close();
    };
    document.querySelectorAll('.zoom').forEach(link => {
      link.onclick = event => {
        if (event.ctrlKey || event.metaKey || event.shiftKey) return;
        event.preventDefault();
        const image = new Image();
        image.alt = link.querySelector('img').alt;
        image.src = link.href;
        viewport.replaceChildren(image);
        dialog.showModal();
        viewport.scrollTo(0, 0);
      };
    });
  });
})();
