"use strict";

// The size slider: thumbnail size from 80% to 185%, or how wide originals may get.
// The choice lasts for the session, separately for each gallery and view.
(() => {
  const slider = document.querySelector(".size-slider");
  if (!slider) return;
  const { gallery, view } = slider.dataset;
  const key = `zeitgeister.size.${gallery}.${view}`;
  const fallback = Number(slider.value);
  const TILE_SCALE = [0.8, 0.9, 1, 1.425, 1.85];

  function apply(position) {
    const style = document.documentElement.style;
    if (view === "originals") {
      // Position 5 is the full width; position 1 is 50% of it.
      style.setProperty("--originals-max", `${50 + (position - 1) * 12.5}%`);
    } else {
      // Position 3 is the default size; position 1 is 20% smaller and 5 is 85% larger.
      style.setProperty("--tile", `${14 * TILE_SCALE[position - 1]}rem`);
    }
  }

  let saved = fallback;
  try {
    const stored = Number(sessionStorage.getItem(key));
    if (stored >= 1 && stored <= 5) saved = stored;
  } catch {
    // Storage unavailable; the default size applies.
  }
  slider.value = saved;
  apply(saved);

  slider.addEventListener("input", () => {
    const position = Number(slider.value);
    apply(position);
    try {
      sessionStorage.setItem(key, String(position));
    } catch {
      // The size still applies for this page.
    }
  });
})();
