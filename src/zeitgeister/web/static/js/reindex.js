"use strict";

// The reload button rescans the gallery's directory, then reloads the page to show the new counts.
(() => {
  const button = document.querySelector("button.reload");
  if (!button) return;
  const status = document.querySelector(".static-status");

  button.addEventListener("click", async () => {
    button.disabled = true;
    button.classList.add("busy");
    if (status) status.textContent = "Reindexing…";
    try {
      const response = await fetch(button.dataset.url, {
        method: "POST",
        headers: { Accept: "application/json" },
      });
      if (!response.ok) throw new Error((await response.json()).error || response.statusText);
      location.reload();
    } catch (error) {
      if (status) status.textContent = `Could not reindex: ${error.message}`;
      button.classList.remove("busy");
      button.disabled = false;
    }
  });
})();
