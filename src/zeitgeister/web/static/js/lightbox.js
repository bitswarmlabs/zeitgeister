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
    <button type="button" class="control previous" aria-label="Previous">&lsaquo;</button>
    <button type="button" class="control next" aria-label="Next">&rsaquo;</button>`;
  document.body.append(dialog);

  const figure = dialog.querySelector("figure");
  const holder = dialog.querySelector(".holder");
  const page = dialog.querySelector(".page");
  const previous = dialog.querySelector(".previous");
  const next = dialog.querySelector(".next");
  let looping = true; // on by default each time the lightbox opens
  let index = 0;
  let opener = { x: 0, y: 0 };

  const ICONS = {
    loop: '<path d="M17 2l4 4-4 4"/><path d="M3 11V9a3 3 0 0 1 3-3h15"/><path d="M7 22l-4-4 4-4"/><path d="M21 13v2a3 3 0 0 1-3 3H3"/>',
    play: '<path d="M7 4l13 8-13 8z"/>',
    pause: '<path d="M7 4v16M17 4v16"/>',
    sound: '<path d="M4 9h4l5-4v14l-5-4H4z"/><path d="M16.5 8.5a5 5 0 0 1 0 7"/>',
    muted: '<path d="M4 9h4l5-4v14l-5-4H4z"/><path d="M17 9l5 6M22 9l-5 6"/>',
    full: '<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>',
  };
  const icon = (name) =>
    `<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name]}</svg>`;

  function clock(seconds) {
    if (!Number.isFinite(seconds)) return "0:00";
    const whole = Math.floor(seconds);
    return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
  }

  // A video gets our own control bar (loop, play/pause, seek, sound, full screen) instead of the
  // browser's, which has no room for a loop button.
  function player(video) {
    const wrapper = document.createElement("div");
    wrapper.className = "stage player";
    const bar = document.createElement("div");
    bar.className = "vcontrols";
    bar.innerHTML = `
      <button type="button" class="v-loop" aria-label="Loop playback" title="Loop playback"></button>
      <button type="button" class="v-play" aria-label="Pause" title="Play/pause"></button>
      <span class="v-time">0:00</span>
      <input type="range" class="v-seek" min="0" max="1000" value="0" step="1" aria-label="Seek">
      <span class="v-length">0:00</span>
      <button type="button" class="v-mute" aria-label="Mute" title="Mute"></button>
      <button type="button" class="v-full" aria-label="Full screen" title="Full screen"></button>`;
    wrapper.append(video, bar);
    const $ = (selector) => bar.querySelector(selector);
    const loopButton = $(".v-loop");
    const playButton = $(".v-play");
    const muteButton = $(".v-mute");
    const seek = $(".v-seek");

    const showLoop = () => {
      video.loop = looping;
      loopButton.setAttribute("aria-pressed", String(looping));
      loopButton.innerHTML = icon("loop");
    };
    const showPlay = () => {
      playButton.innerHTML = icon(video.paused ? "play" : "pause");
      playButton.setAttribute("aria-label", video.paused ? "Play" : "Pause");
      wrapper.classList.toggle("paused", video.paused);
    };
    const showMute = () => {
      muteButton.innerHTML = icon(video.muted ? "muted" : "sound");
      muteButton.setAttribute("aria-label", video.muted ? "Unmute" : "Mute");
    };
    const toggle = () => (video.paused ? video.play().catch(() => {}) : video.pause());
    showLoop();
    showPlay();
    showMute();
    $(".v-full").innerHTML = icon("full");

    loopButton.addEventListener("click", () => {
      looping = !looping;
      showLoop();
    });
    playButton.addEventListener("click", toggle);
    video.addEventListener("click", toggle);
    muteButton.addEventListener("click", () => (video.muted = !video.muted));
    $(".v-full").addEventListener("click", () => {
      if (document.fullscreenElement === wrapper) document.exitFullscreen();
      else wrapper.requestFullscreen?.().catch(() => {});
    });
    seek.addEventListener("input", () => {
      if (Number.isFinite(video.duration)) video.currentTime = (seek.value / 1000) * video.duration;
    });
    video.addEventListener("play", showPlay);
    video.addEventListener("pause", showPlay);
    video.addEventListener("volumechange", showMute);
    video.addEventListener("loadedmetadata", () => ($(".v-length").textContent = clock(video.duration)));
    video.addEventListener("timeupdate", () => {
      $(".v-time").textContent = clock(video.currentTime);
      if (Number.isFinite(video.duration) && !seek.matches(":active")) {
        seek.value = String((video.currentTime / video.duration) * 1000);
      }
    });
    return wrapper;
  }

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
    const stage = isVideo ? player(media) : media;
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

  grid.addEventListener("click", (event) => {
    const link = event.target.closest(".tile > a[data-full]");
    if (!link || event.button !== 0) return;
    // The file name goes to the full-size page; the image itself opens the lightbox.
    if (event.target.closest(".label")) return;
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    opener = { x: scrollX, y: scrollY };
    looping = true;
    show(links.indexOf(link));
    dialog.showModal();
  });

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
    links[index].focus({ preventScroll: true });
    scrollTo({ left: opener.x, top: opener.y, behavior: "instant" });
  });
})();
