"use strict";

// Save stars and flags in place; without this the forms submit and redirect.
(() => {
  function update(container, mark) {
    // The lightbox shows a copy of a tile's menu; keep both in step.
    const key = container.dataset.key;
    const copies = key
      ? [...document.querySelectorAll(".marks[data-key]")].filter(
          (other) => other.dataset.key === key,
        )
      : [container];
    copies.forEach((copy) => apply(copy, mark));
  }

  function apply(container, mark) {
    container.dataset.flagged = String(mark.flagged);
    container.querySelectorAll('[name="rating"]').forEach((button, index) => {
      const number = index + 1;
      button.value = number === mark.rating ? 0 : number;
      button.classList.toggle("on", number <= mark.rating);
      button.textContent = number <= mark.rating ? "★" : "☆";
      button.setAttribute("aria-pressed", String(number === mark.rating));
    });
    const flag = container.querySelector(".flag");
    flag.value = mark.flagged ? 0 : 1;
    flag.setAttribute("aria-pressed", String(mark.flagged));
    if (flag.dataset.labels) {
      flag.textContent = flag.dataset.labels.split("|")[mark.flagged ? 1 : 0];
    }
  }

  // Changes that redraw the page keep the reader's place instead of jumping to the top.
  const KEEP_KEY = "zeitgeister.scroll";
  const KEEP_MS = 10000;
  const REDRAWING = /\/_(?:view|delete|hide|cover|uncover)\//;

  function keepPlace(ttl = KEEP_MS) {
    sessionStorage.setItem(
      KEEP_KEY,
      JSON.stringify({ path: location.pathname, y: scrollY, at: Date.now(), ttl }),
    );
  }

  // On the Originals view the slideshow starts at the image filling most of the viewport.
  function mostVisibleOriginal() {
    let best = null;
    let area = 0;
    for (const item of document.querySelectorAll("ol.originals > li[data-path]")) {
      const box = item.getBoundingClientRect();
      const visible = Math.min(box.bottom, innerHeight) - Math.max(box.top, 0);
      if (visible > area) {
        area = visible;
        best = item.dataset.path;
      }
    }
    return best;
  }

  // The slideshow plays in an overlay over the gallery, which stays loaded underneath.
  function openSlideshow(url) {
    const overlay = document.createElement("div");
    overlay.className = "slideshow-overlay";
    const frame = document.createElement("iframe");
    frame.title = "Slideshow";
    frame.allow = "fullscreen";
    frame.allowFullscreen = true;
    frame.src = url;
    overlay.append(frame);
    document.body.append(overlay);
    document.body.classList.add("showing-slideshow");
    frame.addEventListener("load", () => frame.contentWindow.focus());
    const close = (event) => {
      if (event.source !== frame.contentWindow || event.data?.zeitgeister !== "close-slideshow") return;
      window.removeEventListener("message", close);
      if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
      overlay.remove();
      document.body.classList.remove("showing-slideshow");
    };
    window.addEventListener("message", close);
  }

  // A slideshow can run for a long time; remember the place until the reader comes back.
  document.addEventListener("click", (event) => {
    const link = event.target.closest("a.start-slideshow, a[href*='slideshow']");
    if (!link) return;
    keepPlace(24 * 3600000);
    const path = mostVisibleOriginal();
    if (path && link.classList.contains("start-slideshow")) {
      const url = new URL(link.href, location.href);
      url.searchParams.set("start", path);
      link.href = url.href;
    }
    const plain =
      event.button === 0 && !(event.ctrlKey || event.metaKey || event.shiftKey || event.altKey);
    if (plain && link.classList.contains("start-slideshow")) {
      event.preventDefault();
      openSlideshow(link.href);
    }
  });

  try {
    const saved = JSON.parse(sessionStorage.getItem(KEEP_KEY) ?? "null");
    sessionStorage.removeItem(KEEP_KEY);
    if (saved && saved.path === location.pathname && Date.now() - saved.at < (saved.ttl ?? KEEP_MS)) {
      const restore = () => scrollTo({ top: saved.y, behavior: "instant" });
      restore();
      window.addEventListener("load", restore, { once: true });
    }
  } catch {
    // Nothing usable stored; start at the top as usual.
  }

  document.addEventListener("submit", (event) => {
    if (!event.defaultPrevented && REDRAWING.test(event.target.action ?? "")) keepPlace();
  });

  // Close an open item menu when clicking elsewhere.
  document.addEventListener("click", (event) => {
    // Choosing an item closes its menu; the timeout lets the click finish first.
    const chosen = event.target.closest(".item-menu .menu button");
    if (chosen) {
      const details = chosen.closest("details");
      setTimeout(() => (details.open = false));
    }
    document.querySelectorAll(".item-menu details[open]").forEach((menu) => {
      if (!menu.contains(event.target)) menu.open = false;
    });
  });

  // Forms marked data-confirm need an OK before they are sent.
  document.addEventListener(
    "submit",
    (event) => {
      const message = event.target.closest("form[data-confirm]")?.dataset.confirm;
      if (message && !window.confirm(message)) {
        event.preventDefault();
        event.stopImmediatePropagation();
      }
    },
    true,
  );

  const UNDO_MS = 5000;
  const FADE_MS = 600;

  async function setHidden(form, hidden) {
    const response = await fetch(form.action, {
      method: "POST",
      headers: { Accept: "application/json" },
      body: new URLSearchParams({ hidden: hidden ? 1 : 0 }),
    });
    if (!response.ok) throw new Error(response.statusText);
  }

  // Hiding previews in place with an Undo button; without an answer the item fades out
  // and the page is redrawn without it.
  function offerUndo(form) {
    const key = form.closest(".marks").dataset.key;
    const item = [...document.querySelectorAll("li .marks[data-key]")]
      .find((marks) => marks.dataset.key === key && !marks.closest("dialog"))
      ?.closest("li");
    if (!item || item.classList.contains("hiding")) return;
    form.closest("dialog")?.close();
    const host = item.querySelector(".frame") ?? item;
    const overlay = document.createElement("div");
    overlay.className = "undo-hide";
    const undo = document.createElement("button");
    undo.type = "button";
    undo.textContent = "Undo";
    overlay.append(undo);
    host.append(overlay);
    item.classList.add("hiding");

    const timer = setTimeout(() => {
      item.classList.add("fading");
      setTimeout(() => {
        keepPlace();
        location.reload();
      }, FADE_MS);
    }, UNDO_MS);
    undo.addEventListener("click", async () => {
      clearTimeout(timer);
      undo.disabled = true;
      try {
        await setHidden(form, false);
      } finally {
        overlay.remove();
        item.classList.remove("hiding", "fading");
      }
    });
  }

  document.addEventListener(
    "submit",
    async (event) => {
      const form = event.target.closest("form[data-hide]");
      if (!form || event.submitter?.value !== "1") return;
      event.preventDefault();
      event.stopImmediatePropagation();
      try {
        await setHidden(form, true);
        offerUndo(form);
      } catch {
        keepPlace();
        HTMLFormElement.prototype.submit.call(form);
      }
    },
    true,
  );

  async function sendMark(form, name, value) {
    const body = new URLSearchParams(new FormData(form));
    body.set(name, value);
    const response = await fetch(form.action, {
      method: "POST",
      headers: { Accept: "application/json" },
      body,
    });
    if (!response.ok) throw new Error(response.statusText);
    return response.json();
  }

  document.addEventListener("submit", async (event) => {
    const form = event.target.closest("form[data-mark]");
    const button = event.submitter;
    if (!form || !button) return;
    event.preventDefault();

    const { name, value } = button;
    try {
      update(form.closest(".marks"), await sendMark(form, name, value));
    } catch {
      const field = document.createElement("input");
      Object.assign(field, { type: "hidden", name, value });
      form.append(field);
      form.submit();
    }
  });

  // Keyboard shortcuts: 0-5 rate, F flag, H hide, Q/A scroll. On Originals they act on the image
  // nearest the middle of the window and Q/A step between images; on Thumbnails they act on the
  // hovered tile and Q/A page up and down.
  const thumbnails = document.querySelector("ol.grid.media");
  const list = document.querySelector("ol.originals") ?? thumbnails;
  if (list) {
    const items = () => [...list.children].filter((item) => item.matches("li"));
    const middle = (item) => {
      const box = item.getBoundingClientRect();
      return (box.top + box.bottom) / 2;
    };
    // While a smooth scroll is under way, keep counting from where it is headed.
    let aimed = { index: -1, until: 0 };

    function nearest(all) {
      if (Date.now() < aimed.until && aimed.index >= 0) return aimed.index;
      const centre = innerHeight / 2;
      let best = 0;
      all.forEach((item, index) => {
        if (Math.abs(middle(item) - centre) < Math.abs(middle(all[best]) - centre)) best = index;
      });
      return best;
    }

    const openLightbox = () => document.querySelector("dialog.lightbox[open]");

    function subject() {
      const lightbox = openLightbox();
      if (lightbox) {
        // The lightbox shows a copy of a tile's menu; the tile with the same key is the subject.
        const key = lightbox.querySelector(".item-menu")?.dataset.key;
        return [...list.children].find((item) => item.querySelector(".item-menu")?.dataset.key === key);
      }
      if (thumbnails) return thumbnails.querySelector(":scope > li:hover");
      const all = items();
      return all[nearest(all)];
    }

    function step(delta) {
      if (thumbnails) {
        scrollBy({ top: delta * innerHeight * 0.9, behavior: "smooth" });
        return;
      }
      const all = items();
      if (!all.length) return;
      const index = Math.min(all.length - 1, Math.max(0, nearest(all) + delta));
      aimed = { index, until: Date.now() + 700 };
      const top = scrollY + middle(all[index]) - innerHeight / 2;
      scrollTo({ top, behavior: "smooth" });
    }

    // In the lightbox a change is confirmed in the top right: the stars, and a flag if flagged.
    let hudTimer = 0;
    function showFeedback(mark) {
      const lightbox = openLightbox();
      if (!lightbox) return;
      let hud = lightbox.querySelector(".mark-hud");
      if (!hud) {
        hud = document.createElement("div");
        hud.className = "mark-hud";
        hud.setAttribute("role", "status");
        lightbox.append(hud);
      }
      const stars = "★".repeat(mark.rating) + "☆".repeat(5 - mark.rating);
      hud.innerHTML = `<span class="hud-stars" aria-label="${mark.rating} of 5 stars">${stars}</span>${
        mark.flagged
          ? '<svg class="hud-flag" viewBox="0 0 24 24" aria-label="Flagged"><path d="M5 21V4M5 4h12l-2.5 4.5L17 13H5"/></svg>'
          : ""
      }`;
      hud.classList.add("shown");
      clearTimeout(hudTimer);
      hudTimer = setTimeout(() => hud.classList.remove("shown"), 2000);
    }

    async function markCurrent(form, name, value) {
      const item = subject();
      if (!item || !form) return;
      try {
        const mark = await sendMark(form, name, value);
        item.querySelectorAll(".marks").forEach((copy) => apply(copy, mark));
        update(item.querySelector(".item-menu"), mark);
        showFeedback(mark);
      } catch {
        // Not saved (for example a locked gallery); the marks stay as they were.
      }
    }

    function rateCurrent(number) {
      markCurrent(subject()?.querySelector(".item-menu form.stars"), "rating", number);
    }

    function flagCurrent() {
      const button = subject()?.querySelector(".item-menu .flag");
      if (button && !button.disabled) markCurrent(button.form, button.name, button.value);
    }

    document.addEventListener("keydown", (event) => {
      if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey || event.repeat) return;
      if (document.querySelector(".slideshow-overlay")) return;
      const lightbox = openLightbox();
      // The lightbox has buttons and a seek slider that keep focus; only typing fields are off limits there.
      const typing = lightbox
        ? "textarea, select, input:not([type=range]), [contenteditable]"
        : "input, textarea, select, button, summary, a, [contenteditable]";
      if (event.target.closest(typing)) return;
      if (!lightbox && document.querySelector("dialog[open]")) return;
      const key = event.key.toLowerCase();
      if (/^[0-5]$/.test(key)) rateCurrent(Number(key));
      else if (key === "f") flagCurrent();
      else if (lightbox) return; // no hiding, scrolling or paging from the lightbox
      else if (key === "h") subject()?.querySelector(".item-menu form[data-hide] button")?.click();
      else if (key === "q") step(-1);
      else if (key === "a") step(1);
      else return;
      event.preventDefault();
    });
  }
})();
