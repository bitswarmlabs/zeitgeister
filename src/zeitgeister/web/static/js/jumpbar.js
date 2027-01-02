"use strict";

// A floating Top/Bottom bar that fades in when the pointer is at the right or bottom edge of the window.
(() => {
  const bar = document.querySelector(".jumpbar");
  if (!bar) return;
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
  const EDGE = 100; // pixels of the right and bottom edges that wake the bar

  window.addEventListener(
    "mousemove",
    (event) => {
      const near =
        event.clientX > window.innerWidth - EDGE ||
        event.clientY > window.innerHeight - EDGE;
      bar.classList.toggle("near", near);
    },
    { passive: true },
  );
  document.addEventListener("mouseleave", () => bar.classList.remove("near"));

  bar.addEventListener("click", (event) => {
    const button = event.target.closest("[data-scroll]");
    if (!button) return;
    window.scrollTo({
      top: button.dataset.scroll === "top" ? 0 : document.documentElement.scrollHeight,
      behavior: reduced.matches ? "auto" : "smooth",
    });
  });
})();
