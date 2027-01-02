"use strict";

// Open a thumbnail's full-size media in a modal with previous/next navigation.
(() => {
  const grid = document.querySelector(".grid.media");
  if (!grid || !window.HTMLDialogElement) return;

  const links = [...grid.querySelectorAll(".tile > a[data-full]")];
  let emptied = false;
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
    <button type="button" class="control previous" aria-label="Previous">&lsaquo;</button>
    <button type="button" class="control next" aria-label="Next">&rsaquo;</button>`;
  document.body.append(dialog);

  const figure = dialog.querySelector("figure");
  const holder = dialog.querySelector(".holder");
  const page = dialog.querySelector(".page");
  const previous = dialog.querySelector(".previous");
  const next = dialog.querySelector(".next");
  const state = { looping: true }; // on by default each time the lightbox opens
  let index = 0;
  let opener = { x: 0, y: 0 };

  function show(position) {
    index = position;
    const link = links[index];
    const isVideo = link.dataset.kind === "video";
    const media = document.createElement(isVideo ? "video" : "img");
    media.src = link.dataset.full;
    if (isVideo) {
      media.autoplay = true;
      media.playsInline = true;
    } else {
      media.className = "stage";
      media.alt = link.querySelector(".label")?.textContent ?? "";
    }
    const stage = isVideo ? window.zeitgeisterPlayer(media, state) : media;
    // Crossfade: the old media stays until the new one has loaded, then they swap.
    const outgoing = [...holder.children];
    holder.append(stage);
    const ready = () =>
      requestAnimationFrame(() => {
        if (!stage.isConnected) return;
        stage.classList.add("ready");
        if (media.play) {
          // Played from a click, so sound is normally allowed; if not, start muted rather than not at all.
          media.play().catch(() => {
            media.muted = true;
            media.play().catch(() => {});
          });
        }
        outgoing.forEach((old) => {
          old.classList.remove("ready");
          old.querySelector?.("video")?.pause();
          setTimeout(() => old.remove(), 250);
        });
      });
    media.addEventListener("load", ready, { once: true });
    media.addEventListener("loadeddata", ready, { once: true });
    media.addEventListener("error", ready, { once: true });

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

  // Deleting from the source stays in the lightbox: on to the next item, else back to the previous one,
  // and the lightbox closes once nothing is left.
  dialog.addEventListener("submit", async (event) => {
    const form = event.target;
    if (event.defaultPrevented || !/\/_delete\//.test(form.action ?? "")) return;
    event.preventDefault();
    try {
      const response = await fetch(form.action, {
        method: "POST",
        headers: { Accept: "application/json" },
        body: new URLSearchParams(new FormData(form)),
      });
      if (!response.ok) throw new Error(response.statusText);
    } catch {
      window.alert("The file could not be deleted.");
      return;
    }
    const [gone] = links.splice(index, 1);
    gone.closest("li").remove();
    if (!links.length) {
      emptied = true;
      dialog.close();
      return;
    }
    show(Math.min(index, links.length - 1));
  });

  grid.addEventListener("click", (event) => {
    const link = event.target.closest(".tile > a[data-full]");
    if (!link || event.button !== 0) return;
    // The file name goes to the full-size page; the image itself opens the lightbox.
    if (event.target.closest(".label")) return;
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    opener = { x: scrollX, y: scrollY };
    state.looping = true;
    show(links.indexOf(link));
    dialog.showModal();
  });

  // The menu shows while the pointer is over the top or right quarter of the current image.
  dialog.addEventListener("pointermove", (event) => {
    const box = holder.querySelector(".stage.ready:last-child")?.getBoundingClientRect();
    const inside =
      box &&
      event.clientX >= box.left &&
      event.clientX <= box.right &&
      event.clientY >= box.top &&
      event.clientY <= box.bottom;
    dialog.classList.toggle(
      "near-edge",
      Boolean(inside) &&
        (event.clientY < box.top + box.height * 0.25 || event.clientX > box.left + box.width * 0.75),
    );
  });
  dialog.addEventListener("pointerleave", () => dialog.classList.remove("near-edge"));

  previous.addEventListener("click", () => step(-1));
  next.addEventListener("click", () => step(1));
  dialog.querySelector(".close").addEventListener("click", () => dialog.close());
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) dialog.close();
  });
  dialog.addEventListener("keydown", (event) => {
    if (event.key === " " && !event.target.closest("button, input, a")) {
      holder.querySelector(".stage.ready video")?.click();
      event.preventDefault();
      return;
    }
    if (event.target.closest("video")) return;
    if (event.key === "ArrowLeft") step(-1);
    else if (event.key === "ArrowRight") step(1);
    else return;
    event.preventDefault();
  });
  dialog.addEventListener("close", () => {
    holder.replaceChildren();
    if (emptied) {
      location.reload();
      return;
    }
    links[index].focus({ preventScroll: true });
    scrollTo({ left: opener.x, top: opener.y, behavior: "instant" });
  });
})();
