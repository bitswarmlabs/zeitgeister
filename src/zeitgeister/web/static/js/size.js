"use strict";

// The size slider: thumbnail size in 5% steps, or how wide originals may get.
// The choice lasts for the session, separately for each gallery and view.
(() => {
  const slider = document.querySelector(".size-slider");
  if (!slider) return;
  const { gallery, view } = slider.dataset;
  const key = `zeitgeister.size.${gallery}.${view}`;
  const fallback = Number(slider.value);

  function apply(position) {
    const style = document.documentElement.style;
    if (view === "originals") {
      // Position 5 is the full width; position 1 is 50% of it.
      style.setProperty("--originals-max", `${50 + (position - 1) * 12.5}%`);
    } else {
      // Position 3 is the default size; each step is 5% either way.
      style.setProperty("--tile", `${14 * (1 + (position - 3) * 0.05)}rem`);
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
