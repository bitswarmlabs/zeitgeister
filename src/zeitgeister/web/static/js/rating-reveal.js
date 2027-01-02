"use strict";

// Show an image's rating widget only while the pointer is over its top half.
(() => {
  let open = null;

  function close() {
    if (open) open.classList.remove("rating-open");
    open = null;
  }

  document.addEventListener("mousemove", (event) => {
    const frame = event.target.closest?.(".originals .frame");
    if (!frame) return close();
    const box = frame.getBoundingClientRect();
    const inTopHalf = event.clientY < box.top + box.height / 2;
    if (!inTopHalf) return close();
    if (open !== frame) close();
    frame.classList.add("rating-open");
    open = frame;
  });

  document.addEventListener("mouseleave", close);
})();
