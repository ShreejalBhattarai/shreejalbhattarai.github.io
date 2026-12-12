// Projects page: thumbnail switching and click-to-enlarge images.
(function () {
  function initGalleries() {
    document.querySelectorAll(".project-media").forEach((media) => {
      const mainImg = media.querySelector(".project-media-main img");
      const caption = media.querySelector(".project-figure figcaption");
      const thumbs = media.querySelectorAll(".project-thumb");
      if (!mainImg) return;

      thumbs.forEach((thumb) => {
        thumb.addEventListener("click", () => {
          mainImg.src = thumb.dataset.src;
          mainImg.alt = thumb.dataset.alt || "";
          if (thumb.dataset.width) mainImg.width = Number(thumb.dataset.width);
          if (thumb.dataset.height) mainImg.height = Number(thumb.dataset.height);
          if (caption) caption.textContent = thumb.dataset.caption || "";
          thumbs.forEach((t) => {
            const on = t === thumb;
            t.classList.toggle("is-active", on);
            t.setAttribute("aria-pressed", on ? "true" : "false");
          });
        });
      });
    });
  }

  function initLightbox() {
    const dialog = document.getElementById("project-lightbox");
    if (!dialog || typeof dialog.showModal !== "function") return;
    const img = dialog.querySelector("img");
    const caption = dialog.querySelector("figcaption");

    document.querySelectorAll(".project-media-main").forEach((btn) => {
      btn.addEventListener("click", () => {
        const source = btn.querySelector("img");
        const figure = btn.closest("figure");
        const cap = figure ? figure.querySelector("figcaption") : null;
        img.src = source.src;
        img.alt = source.alt;
        caption.textContent = cap ? cap.textContent : "";
        dialog.showModal();
      });
    });

    dialog.querySelector(".lightbox-close").addEventListener("click", () => dialog.close());
    // Clicking the dark backdrop (outside the image) closes it too.
    dialog.addEventListener("click", (e) => {
      if (e.target === dialog) dialog.close();
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    initGalleries();
    initLightbox();
  });
})();
