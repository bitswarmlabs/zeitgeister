// The lock button: locking renders the static site and freezes filter, sort, flags
// and cover; unlocking lets changes rebuild it again.
(() => {
  const button = document.querySelector("button.lock");
  if (!button) return;
  const status = document.querySelector(".static-status");
  const LABELS = { pending: "Rebuild pending…", building: "Rebuilding…", failed: "Rebuild failed" };
  const post = (locked) =>
    fetch(button.dataset.lockUrl, {
      method: "POST",
      headers: { Accept: "application/json" },
      body: new URLSearchParams({ locked: locked ? "1" : "0" }),
    });

  async function poll() {
    try {
      const response = await fetch(button.dataset.stateUrl, { cache: "no-store" });
      const state = await response.json();
      status.textContent = LABELS[state.status] ?? "";
      if (state.status === "pending" || state.status === "building") setTimeout(poll, 1500);
    } catch {
      status.textContent = "";
    }
  }

  button.addEventListener("click", async () => {
    const locking = button.dataset.lock !== "locked";
    button.disabled = true;
    status.textContent = locking ? "Rendering…" : "";
    try {
      const response = await post(locking);
      if (!response.ok) throw new Error((await response.json()).error);
      location.reload();
    } catch (error) {
      status.textContent = `Could not ${locking ? "lock" : "unlock"}: ${error.message}`;
      button.disabled = false;
    }
  });

  if (button.dataset.lock !== "locked") poll();
})();
