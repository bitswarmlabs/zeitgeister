"use strict";

// Arrow keys move between files and Escape returns to the gallery.
document.addEventListener("keydown", (event) => {
  if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
  // A focused video uses the arrow keys for seeking, and a dialog uses Escape.
  if (
    event.target.closest("input, textarea, select, video, dialog, [contenteditable]")
  ) {
    return;
  }
  const selector = {
    ArrowLeft: "a[rel=prev]",
    ArrowRight: "a[rel=next]",
    Escape: "a.back",
  }[event.key];
  const link = selector && document.querySelector(selector);
  if (link) {
    event.preventDefault();
    link.click();
  }
});
