"use strict";

// A floating Top/Bottom bar that fades in as the pointer nears the bottom of the window.
(() => {
  const bar = document.querySelector(".jumpbar");
  if (!bar) return;
  const ZONE = 0.3; // share of the window height, from the bottom, that fades the bar in
  const EDGE = 100; // pixels at the right edge that also fade it in

  function reveal(amount) {
    bar.style.opacity = amount.toFixed(2);
    bar.style.pointerEvents = amount > 0.05 ? "auto" : "none";
  }

  window.addEventListener(
    "mousemove",
    (event) => {
      const fromBottom = window.innerHeight - event.clientY;
      const fromRight = window.innerWidth - event.clientX;
      const amount = Math.max(
        1 - fromBottom / (window.innerHeight * ZONE),
        1 - fromRight / EDGE,
      );
      reveal(Math.min(1, Math.max(0, amount)));
    },
    { passive: true },
  );
  // Leaving through the bottom or right edge keeps the bar fully shown; any other exit hides it.
  document.addEventListener("mouseleave", (event) =>
    reveal(
      event.clientY >= window.innerHeight || event.clientX >= window.innerWidth ? 1 : 0,
    ),
  );

  bar.addEventListener("click", (event) => {
    const button = event.target.closest("[data-scroll]");
    if (!button) return;
    const target = document.getElementById("subgalleries");
    let top = button.dataset.scroll === "top" ? 0 : document.documentElement.scrollHeight;
    if (button.dataset.scroll === "bottom" && target) {
      // Jump to the Subgalleries section first; once there, on to the very bottom.
      const start = target.getBoundingClientRect().top + window.scrollY;
      if (window.scrollY < start - 1) top = start;
    }
    window.scrollTo({
      top,
      behavior: "instant",
    });
  });
})();
