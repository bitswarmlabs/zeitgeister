"use strict";

// Show the toolbar while scrolling down and hide it when scrolling up.
(() => {
  const toolbar = document.querySelector(".toolbar");
  if (!toolbar) return;
  toolbar.hidden = false;

  let last = window.scrollY;
  window.addEventListener(
    "scroll",
    () => {
      const position = window.scrollY;
      if (position !== last) {
        toolbar.classList.toggle("visible", position > last);
        last = position;
      }
    },
    { passive: true },
  );

  // A page too short to scroll would otherwise never show the toolbar.
  new ResizeObserver(() => {
    if (document.documentElement.scrollHeight <= window.innerHeight) {
      toolbar.classList.add("visible");
    }
  }).observe(document.body);

  const dialog = document.querySelector("#filter");
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
  toolbar.addEventListener("click", (event) => {
    if (event.target.closest("[data-open-filter]") && dialog) {
      dialog.querySelector("form").reset(); // drop edits that were cancelled
      dialog.showModal();
      return;
    }
    const button = event.target.closest("[data-scroll]");
    if (!button) return;
    window.scrollTo({
      top: button.dataset.scroll === "top" ? 0 : document.body.scrollHeight,
      behavior: reduced.matches ? "auto" : "smooth",
    });
  });
})();
