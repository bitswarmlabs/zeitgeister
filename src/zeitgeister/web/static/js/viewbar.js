"use strict";

// The toolbar floats at the top and fades in while the pointer is in the top quarter of the window.
(() => {
  const bar = document.querySelector(".viewbar");
  if (!bar) return;
  const ZONE = 0.25;

  window.addEventListener(
    "mousemove",
    (event) => bar.classList.toggle("near", event.clientY < window.innerHeight * ZONE),
    { passive: true },
  );
  document.addEventListener("mouseleave", () => bar.classList.remove("near"));
})();
