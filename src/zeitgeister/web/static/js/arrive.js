"use strict";

// Opening the Originals tab at an image's anchor: keep the page blank until it is scrolled so the
// image's vertical centre is in the middle of the window, then fade in. Loaded in <head>, so the
// first paint is already held back.
(() => {
  let id = "";
  try {
    id = decodeURIComponent(location.hash.slice(1));
  } catch {
    return;
  }
  if (!id) return;

  const root = document.documentElement;
  root.classList.add("arriving");
  let revealed = false;

  function reveal() {
    if (revealed) return;
    revealed = true;
    root.classList.remove("arriving");
    root.classList.add("arrived");
  }

  function centre() {
    const item = document.getElementById(id);
    if (!item) return null;
    const box = (item.querySelector(".frame") ?? item).getBoundingClientRect();
    scrollTo({ top: scrollY + box.top + box.height / 2 - innerHeight / 2, behavior: "instant" });
    return item;
  }

  // Whatever happens, don't leave the page blank.
  setTimeout(reveal, 2500);

  // Position as soon as the markup is there, and again once the load is done: the browser does its own
  // scroll to the anchor along the way, and images without a stated size move things as they arrive.
  document.addEventListener("DOMContentLoaded", centre);
  window.addEventListener(
    "load",
    () => {
      centre();
      requestAnimationFrame(() => {
        centre();
        reveal();
      });
    },
    { once: true },
  );
})();
