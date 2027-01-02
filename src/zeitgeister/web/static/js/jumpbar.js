"use strict";

// A floating Top/Bottom bar that fades in when the pointer is near it.
(() => {
  const bar = document.querySelector(".jumpbar");
  if (!bar) return;
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
  const REACH = 120; // pixels around the bar that wake it

  window.addEventListener(
    "mousemove",
    (event) => {
      const box = bar.getBoundingClientRect();
      const near =
        event.clientX > box.left - REACH &&
        event.clientX < box.right + REACH &&
        event.clientY > box.top - REACH &&
        event.clientY < box.bottom + REACH;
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
