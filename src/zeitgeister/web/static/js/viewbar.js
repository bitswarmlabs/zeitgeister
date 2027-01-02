"use strict";

// The toolbar floats at the top and fades in the closer the pointer gets, across the top 30% of the window.
(() => {
  const bar = document.querySelector(".viewbar");
  if (!bar) return;
  const ZONE = 0.3;

  function reveal(amount) {
    if (bar.classList.contains("holding")) amount = 1; // the Look panel is open
    bar.style.opacity = amount.toFixed(2);
    bar.style.pointerEvents = amount > 0.05 ? "auto" : "none";
  }

  window.addEventListener(
    "mousemove",
    (event) => {
      const depth = 1 - event.clientY / (window.innerHeight * ZONE);
      reveal(Math.min(1, Math.max(0, depth)));
    },
    { passive: true },
  );
  // Leaving through the top edge keeps the bar fully shown; any other exit hides it.
  document.addEventListener("mouseleave", (event) => reveal(event.clientY <= 0 ? 1 : 0));
})();
