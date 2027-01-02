"use strict";

// The lower-left bar fades in as the pointer nears the bottom of the window or its left edge.
(() => {
  const bar = document.querySelector(".dockbar");
  if (!bar) return;
  const ZONE = 0.3; // share of the window height, from the bottom, that fades the bar in
  const EDGE = 100; // pixels at the left edge that also fade it in

  function reveal(amount) {
    if (bar.classList.contains("holding")) amount = 1; // the Look panel is open
    bar.style.opacity = amount.toFixed(2);
    bar.style.pointerEvents = amount > 0.05 ? "auto" : "none";
  }

  window.addEventListener(
    "mousemove",
    (event) => {
      const fromBottom = window.innerHeight - event.clientY;
      const amount = Math.max(
        1 - fromBottom / (window.innerHeight * ZONE),
        1 - event.clientX / EDGE,
      );
      reveal(Math.min(1, Math.max(0, amount)));
    },
    { passive: true },
  );
  document.addEventListener("mouseleave", (event) =>
    reveal(event.clientY >= window.innerHeight || event.clientX <= 0 ? 1 : 0),
  );
  // Closing the panel hands control back to the pointer position.
  new MutationObserver(() => reveal(0)).observe(bar, {
    attributes: true,
    attributeFilter: ["class"],
  });
})();
