// Hero typewriter (cycles name + roles)
const words = [
  "Shreejal Bhattarai",
  "an ECE student at Txstate",
  "a quantum device researcher",
  "an art enthusiast",
  "an aspiring leader",
];
let wordIndex = 0;
let charIndex = 0;
let isDeleting = false;
const typingSpeed = 100;
const deletingSpeed = 60;
const delayBetweenWords = 1500;
let typedText = null;

function type() {
  if (!typedText) return;
  const currentWord = words[wordIndex];

  if (isDeleting) {
    typedText.textContent = currentWord.substring(0, charIndex--);
  } else {
    typedText.textContent = currentWord.substring(0, charIndex++);
  }

  if (!isDeleting && charIndex === currentWord.length) {
    typedText.textContent = currentWord;
    isDeleting = true;
    setTimeout(type, delayBetweenWords);
  } else if (isDeleting && charIndex === 0) {
    isDeleting = false;
    wordIndex = (wordIndex + 1) % words.length;
    setTimeout(type, 300);
    return;
  } else {
    setTimeout(type, isDeleting ? deletingSpeed : typingSpeed);
  }
}

// Hero background slideshow. Stays on the first view if reduced motion is on.
// On wide screens a left portrait brings its right-hand partner with it (style.css),
// so right-hand slides are skipped and every photo appears once per cycle.
const WIDE_HERO = "(min-width: 769px) and (orientation: landscape)";

function initHeroSlides() {
  const slides = Array.from(document.querySelectorAll(".hero-slide"));
  const btn = document.getElementById("hero-pause");
  if (slides.length < 2 || !btn) return;

  const wide = window.matchMedia(WIDE_HERO);
  const interval = 6000;
  let index = 0;
  let timer = null;

  const isPartner = (i) => wide.matches && slides[i].classList.contains("is-right");

  // Load an image before it is shown, so the fade never reveals a blank slide.
  function loadOne(slide) {
    if (!slide.dataset.bg) return Promise.resolve();
    const img = new Image();
    img.src = slide.dataset.bg;
    return img.decode().then(() => {
      slide.style.backgroundImage = `url("${img.src}")`;
      delete slide.dataset.bg;
    });
  }

  function load(i) {
    const view = [slides[i]];
    if (wide.matches && slides[i].classList.contains("is-left")) view.push(slides[i + 1]);
    return Promise.all(view.map(loadOne));
  }

  function show(target) {
    slides[index].classList.remove("is-active");
    slides[target].classList.add("is-active");
    index = target;
  }

  function next() {
    let target = (index + 1) % slides.length;
    if (isPartner(target)) target = (target + 1) % slides.length;
    load(target)
      .then(() => {
        if (timer && !isPartner(target)) show(target);
      })
      .catch(() => { });
  }

  // Fix the current view after a resize or rotation, and load the first pair.
  function syncLayout() {
    if (isPartner(index)) show(index - 1);
    load(index).catch(() => { });
  }

  function setPlaying(on) {
    clearInterval(timer);
    timer = on ? setInterval(next, interval) : null;
    btn.setAttribute("aria-label", on ? "Pause background slideshow" : "Play background slideshow");
    btn.querySelector("i").className = on ? "fas fa-pause" : "fas fa-play";
  }

  syncLayout();
  if (wide.addEventListener) wide.addEventListener("change", syncLayout);
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

  btn.hidden = false;
  btn.addEventListener("click", () => setPlaying(!timer));
  setPlaying(true);
}

function initNavToggle() {
  const toggle = document.querySelector(".nav-toggle");
  const menu = document.getElementById("site-nav-menu");
  if (!toggle || !menu) return;

  toggle.addEventListener("click", () => {
    const open = menu.classList.toggle("is-open");
    toggle.setAttribute("aria-expanded", open ? "true" : "false");
  });
}

const THEME_KEY = "portfolioTheme";

function currentTheme() {
  return document.documentElement.getAttribute("data-theme") === "dark"
    ? "dark"
    : "light";
}

function applyTheme(theme) {
  if (theme === "dark") {
    document.documentElement.setAttribute("data-theme", "dark");
  } else {
    document.documentElement.removeAttribute("data-theme");
  }
  const btn = document.getElementById("theme-toggle");
  if (btn) {
    const next = theme === "dark" ? "light" : "dark";
    btn.setAttribute("aria-label", `Switch to ${next} theme`);
    btn.setAttribute("title", `Switch to ${next} theme`);
  }
}

function initThemeToggle() {
  const btn = document.getElementById("theme-toggle");
  applyTheme(currentTheme());
  if (!btn) return;
  btn.addEventListener("click", () => {
    const next = currentTheme() === "dark" ? "light" : "dark";
    try {
      localStorage.setItem(THEME_KEY, next);
    } catch (e) { }
    applyTheme(next);
  });

  if (window.matchMedia) {
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const onChange = (e) => {
      try {
        if (localStorage.getItem(THEME_KEY)) return;
      } catch (err) { }
      applyTheme(e.matches ? "dark" : "light");
    };
    if (mq.addEventListener) mq.addEventListener("change", onChange);
    else if (mq.addListener) mq.addListener(onChange);
  }
}

document.addEventListener("DOMContentLoaded", () => {
  typedText = document.getElementById("typed-text");
  if (typedText) type();
  initHeroSlides();
  initNavToggle();
  initThemeToggle();
});
