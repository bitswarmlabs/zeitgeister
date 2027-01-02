"use strict";

// Open a thumbnail's full-size media in a modal with previous/next navigation.
(() => {
  const grid = document.querySelector(".grid.media");
  if (!grid || !window.HTMLDialogElement) return;

  const links = [...grid.querySelectorAll(".tile > a[data-full]")];
  if (!links.length) return;

  const dialog = document.createElement("dialog");
  dialog.className = "lightbox";
  dialog.setAttribute("aria-label", "Media viewer");
  dialog.innerHTML = `
    <figure>
      <div class="holder"></div>
      <figcaption><a class="page"></a></figcaption>
    </figure>
    <button type="button" class="control close" aria-label="Close">&times;</button>
    <button type="button" class="control loop" aria-label="Loop playback" title="Loop playback" aria-pressed="true" hidden>
      <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M17 2l4 4-4 4"/><path d="M3 11V9a3 3 0 0 1 3-3h15"/><path d="M7 22l-4-4 4-4"/><path d="M21 13v2a3 3 0 0 1-3 3H3"/></svg>
    </button>
    <button type="button" class="control previous" aria-label="Previous">&lsaquo;</button>
    <button type="button" class="control next" aria-label="Next">&rsaquo;</button>`;
  document.body.append(dialog);

  const figure = dialog.querySelector("figure");
  const holder = dialog.querySelector(".holder");
  const page = dialog.querySelector(".page");
  const previous = dialog.querySelector(".previous");
  const next = dialog.querySelector(".next");
  const loop = dialog.querySelector(".loop");
  let looping = true; // on by default each time the lightbox opens
  let index = 0;
  let opener = { x: 0, y: 0 };

  function show(position) {
    index = position;
    const link = links[index];
    const media = document.createElement(
      link.dataset.kind === "video" ? "video" : "img",
    );
    media.className = "stage";
    media.src = link.dataset.full;
    if (media.tagName === "VIDEO") {
      media.controls = true;
      media.loop = looping;
      media.autoplay = true;
      media.playsInline = true;
    }
    else media.alt = link.querySelector(".label")?.textContent ?? "";
    // Crossfade: the old media stays until the new one has loaded, then they swap.
    const outgoing = [...holder.children];
    holder.append(media);
    const ready = () =>
      requestAnimationFrame(() => {
        if (!media.isConnected) return;
        media.classList.add("ready");
        if (media.play) {
          // Played from a click, so sound is normally allowed; if not, start muted rather than not at all.
          media.play().catch(() => {
            media.muted = true;
            media.play().catch(() => {});
          });
        }
        outgoing.forEach((old) => {
          old.classList.remove("ready");
          if (old.pause) old.pause();
          setTimeout(() => old.remove(), 250);
        });
      });
    media.addEventListener("load", ready, { once: true });
    media.addEventListener("loadeddata", ready, { once: true });
    media.addEventListener("error", ready, { once: true });

    loop.hidden = media.tagName !== "VIDEO";

    page.href = link.href;
    page.textContent = link.querySelector(".label")?.textContent ?? "";

    figure.querySelector(".item-menu")?.remove();
    const menu = link.parentElement.querySelector(".item-menu");
    if (menu) {
      const copy = menu.cloneNode(true);
      copy.querySelector("details").open = false;
      figure.append(copy);
    }
    previous.disabled = index === 0;
    next.disabled = index === links.length - 1;
  }

  function step(delta) {
    const target = index + delta;
    if (target >= 0 && target < links.length) show(target);
  }

  grid.addEventListener("click", (event) => {
    const link = event.target.closest(".tile > a[data-full]");
    if (!link || event.button !== 0) return;
    // The file name goes to the full-size page; the image itself opens the lightbox.
    if (event.target.closest(".label")) return;
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    opener = { x: scrollX, y: scrollY };
    looping = true;
    loop.setAttribute("aria-pressed", "true");
    show(links.indexOf(link));
    dialog.showModal();
  });

  loop.addEventListener("click", () => {
    looping = !looping;
    loop.setAttribute("aria-pressed", String(looping));
    holder.querySelectorAll("video").forEach((video) => (video.loop = looping));
  });
  previous.addEventListener("click", () => step(-1));
  next.addEventListener("click", () => step(1));
  dialog.querySelector(".close").addEventListener("click", () => dialog.close());
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) dialog.close();
  });
  dialog.addEventListener("keydown", (event) => {
    if (event.target.closest("video")) return;
    if (event.key === "ArrowLeft") step(-1);
    else if (event.key === "ArrowRight") step(1);
    else return;
    event.preventDefault();
  });
  dialog.addEventListener("close", () => {
    holder.replaceChildren();
    links[index].focus({ preventScroll: true });
    scrollTo({ left: opener.x, top: opener.y, behavior: "instant" });
  });
})();
