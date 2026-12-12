// Life page photo album.
// To add a photo: put the image in photos/ and add an entry to photos/album.json.
(function () {
  const ALBUM_URL = "photos/album.json";

  function render(root, items) {
    root.innerHTML = "";

    if (!items.length) {
      const empty = document.createElement("p");
      empty.className = "album-empty";
      empty.textContent = "No photos in the album yet.";
      root.appendChild(empty);
      return;
    }

    items.forEach((item) => {
      if (!item || !item.src) return;

      const card = document.createElement("div");
      card.className = "photos";

      const img = document.createElement("img");
      img.src = item.src;
      img.alt = item.alt || item.caption || "Album photo";
      img.loading = "lazy";
      img.decoding = "async";

      const cap = document.createElement("p");
      cap.className = "album-caption";
      cap.textContent = item.caption || "";

      card.append(img, cap);
      root.appendChild(card);
    });
  }

  document.addEventListener("DOMContentLoaded", async () => {
    const root = document.getElementById("life-album");
    if (!root) return;

    try {
      const res = await fetch(ALBUM_URL);
      if (!res.ok) throw new Error("Could not load " + ALBUM_URL);
      const data = await res.json();
      render(root, Array.isArray(data.items) ? data.items : []);
    } catch (err) {
      root.innerHTML =
        '<p class="album-empty">Could not load the photo album. Serve this site over HTTP(S) so photos/album.json can be fetched.</p>';
      console.error(err);
    }
  });
})();
