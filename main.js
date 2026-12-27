(() => {
  const root = document.documentElement;
  root.dataset.theme = 'light';
  try {
    if (localStorage.getItem('portfolioTheme') === 'dark') root.dataset.theme = 'dark';
  } catch {}

  document.addEventListener('DOMContentLoaded', () => {
    const toggle = document.getElementById('theme');
    toggle.hidden = false;
    toggle.setAttribute('aria-pressed', String(root.dataset.theme === 'dark'));
    toggle.onclick = () => {
      const dark = root.dataset.theme !== 'dark';
      root.dataset.theme = dark ? 'dark' : 'light';
      toggle.setAttribute('aria-pressed', String(dark));
      try { localStorage.setItem('portfolioTheme', root.dataset.theme); } catch {}
    };

    const dialog = document.querySelector('dialog');
    if (!dialog?.showModal) return;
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
