"use strict";

// The server refreshes galleries in the background; reload once it reports changes.
(() => {
  const url = document.currentScript.dataset.url;
  const KEY = "zeitgeister-refreshed";

  async function poll() {
    try {
      const state = await (await fetch(url, { cache: "no-store" })).json();
      if (state.changed) {
        const last = Number(sessionStorage.getItem(KEY) || 0);
        if (Date.now() - last > 30000) {
          sessionStorage.setItem(KEY, String(Date.now()));
          location.reload();
        }
        return;
      }
      if (state.running) setTimeout(poll, 1500);
    } catch {
      /* the page stays as it is */
    }
  }
  setTimeout(poll, 1000);
})();
