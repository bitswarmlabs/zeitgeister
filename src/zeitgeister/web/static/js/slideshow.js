"use strict";

// The Ken Burns engine is Vegas (vegas.iife.min.js); the controls are
// Shoelace components. This file connects them to the playlist and marks.
(() => {
  const body = document.body;
  const stage = document.querySelector(".stage");
  const controls = document.querySelector(".controls");
  const emptyNotice = document.querySelector(".empty");
  const hint = document.querySelector(".fullscreen-hint");
  const status = document.querySelector(".status");
  // A static site has no rating or flag controls and a playlist in the page.
  const rating = controls.querySelector("sl-rating");
  const inline = document.querySelector("#playlist");
  const button = (action) => controls.querySelector(`[data-action="${action}"]`);
  const GLYPHS = {
    "play-fill": "▶",
    "pause-fill": "⏸",
  };

  // Shoelace buttons take a name and label; the plain ones a glyph and aria-label.
  function setIcon(element, name, label) {
    if (element.localName === "sl-icon-button") {
      element.name = name;
      element.label = label;
      return;
    }
    element.textContent = GLYPHS[name];
    element.setAttribute("aria-label", label);
  }
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  const IDLE_MS = 2000;

  let settings = null;
  let slides = [];
  let seed = 0;
  let show = null; // the Vegas instance

  const current = () => slides[show ? show.current() : 0];

  function say(message) {
    status.textContent = message;
    clearTimeout(say.timer);
    say.timer = setTimeout(() => (status.textContent = ""), 2500);
  }

  // Playlist

  function mulberry32(seed) {
    let a = seed | 0;
    return () => {
      a = (a + 0x6d2b79f5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  // The page holds the playlist in display order; shuffling happens here, with
  // the same rule as the server: seeded, then turned to begin at the start.
  function inlinePlaylist({ start, shuffle, seed: wanted }) {
    const base = JSON.parse(inline.textContent);
    const settings = { ...base.settings };
    if (shuffle !== null && shuffle !== undefined) settings.shuffle = shuffle;
    const seed = Number(wanted ?? Math.floor(Math.random() * 2 ** 31));
    let slides = base.slides.slice();
    if (settings.shuffle) {
      const random = mulberry32(seed);
      for (let i = slides.length - 1; i > 0; i--) {
        const j = Math.floor(random() * (i + 1));
        [slides[i], slides[j]] = [slides[j], slides[i]];
      }
    }
    let index = Math.max(0, slides.findIndex((slide) => slide.path === start));
    if (settings.shuffle) {
      slides = slides.slice(index).concat(slides.slice(0, index));
      index = 0;
    }
    return { settings, slides, start_index: index, seed };
  }

  async function loadPlaylist(wanted) {
    if (inline) return inlinePlaylist(wanted);
    return fetchPlaylist(wanted);
  }

  async function fetchPlaylist({ start, shuffle, seed: wanted }) {
    const url = new URL(body.dataset.playlist, location.href);
    if (start) url.searchParams.set("start", start);
    if (shuffle !== null && shuffle !== undefined) {
      url.searchParams.set("shuffle", shuffle ? "1" : "0");
    }
    if (wanted !== null && wanted !== undefined) url.searchParams.set("seed", wanted);
    const response = await fetch(url, { headers: { Accept: "application/json" } });
    if (!response.ok) throw new Error(response.statusText);
    return response.json();
  }

  // Vegas slides. The motion is a zoom from `max_zoom` down to 1 while
  // panning; the pan is kept within (zoom - 1) / 2 so no edge shows.
  function vegasSlide(slide) {
    const millis = settings.seconds_per_slide * 1000;
    const common = {
      delay: millis,
      transitionDuration: settings.transition_seconds * 1000,
      animationDuration: millis + settings.transition_seconds * 1000,
    };
    if (slide.type === "video") {
      return { ...common, src: slide.url, video: { src: [slide.url], muted: true, loop: true } };
    }
    return { ...common, src: slide.url, animation: reducedMotion.matches ? null : "random" };
  }

  function configureMotion() {
    const zoom = settings.max_zoom;
    const pan = Math.min(2 * settings.pan_speed * settings.seconds_per_slide, ((zoom - 1) / 2) * 100);
    stage.style.setProperty("--vegas-kenburns-scale", zoom);
    stage.style.setProperty("--vegas-kenburns-translate", `${pan}%`);
  }

  function preloadNext() {
    if (slides.length < 2) return;
    const next = slides[(show.current() + 1) % slides.length];
    if (next.type === "image") new Image().src = next.url;
  }

  function begin(data) {
    settings = data.settings;
    slides = data.slides;
    seed = data.seed;
    if (show) show.destroy();
    show = null;
    button("shuffle").toggleAttribute("data-on", settings.shuffle);
    emptyNotice.hidden = slides.length > 0;
    if (!slides.length) return;

    configureMotion();
    show = vegas(stage, {
      slide: data.start_index,
      loop: settings.loop,
      autoplay: true,
      shuffle: false, // the server already shuffled, so reloads keep the order
      timer: false,
      transition: "fade",
      cover: true,
      slides: slides.map(vegasSlide),
      init: () => refresh(),
      walk: () => {
        refresh();
        preloadNext();
      },
      end: () => setPlaying(false),
    });
    setPlaying(true);
  }

  // Current slide state

  function refresh() {
    const slide = current();
    if (rating) {
      rating.value = slide.rating;
      button("flag").toggleAttribute("data-on", slide.flagged);
      button("flag").name = slide.flagged ? "flag-fill" : "flag";
    }
    remember(slide);
  }

  // Remember the position and shuffle order so a reload resumes here.
  function remember(slide) {
    const url = new URL(location.href);
    url.searchParams.delete("start");
    url.searchParams.set("shuffle", settings.shuffle ? "1" : "0");
    url.searchParams.set("seed", seed);
    url.hash = encodeURIComponent(slide.path);
    history.replaceState(null, "", url);
  }

  function setPlaying(playing) {
    if (!show) return;
    if (playing) show.play();
    else show.pause();
    body.classList.toggle("paused", !playing);
    stage.querySelectorAll("video").forEach((video) => {
      if (playing) video.play().catch(() => {});
      else video.pause();
    });
    const toggle = button("play");
    setIcon(toggle, playing ? "pause-fill" : "play-fill", playing ? "Pause" : "Play");
  }

  function go(step) {
    if (!show) return;
    if (step > 0) show.next();
    else show.previous();
    if (!show.playing()) refresh();
  }

  // Ratings and flags

  async function save(url, data) {
    const slide = current();
    try {
      const response = await fetch(url, {
        method: "POST",
        headers: { Accept: "application/json" },
        body: new URLSearchParams(data),
      });
      if (!response.ok) throw new Error(response.statusText);
      const mark = await response.json();
      slides.forEach((other) => {
        if (other.sha256 === slide.sha256) Object.assign(other, mark);
      });
    } catch {
      say("Could not save");
    }
    refresh();
  }

  function rate(number) {
    if (show && rating) save(current().rate_url, { rating: number });
  }

  function flag() {
    if (show && rating) save(current().flag_url, { flagged: current().flagged ? 0 : 1 });
  }

  async function toggleShuffle() {
    if (!show) return;
    try {
      const data = await loadPlaylist({
        start: current().path,
        shuffle: !settings.shuffle,
        seed: Math.floor(Math.random() * 2 ** 31),
      });
      begin(data);
      say(settings.shuffle ? "Shuffle on" : "Shuffle off");
    } catch {
      say("Could not reload the playlist");
    }
  }

  // Full screen, exit and the floating controls

  function toggleFullscreen() {
    if (document.fullscreenElement) document.exitFullscreen();
    else document.documentElement.requestFullscreen().catch(() => {});
  }

  function exit() {
    if (window.parent !== window) {
      // Shown in an overlay: the gallery closes it and keeps its place.
      window.parent.postMessage({ zeitgeister: "close-slideshow" }, location.origin);
      return;
    }
    let target = body.dataset.back;
    try {
      const referrer = document.referrer && new URL(document.referrer);
      if (referrer && referrer.origin === location.origin) target = referrer.href;
    } catch {
      // keep the gallery
    }
    location.href = target;
  }

  function wake() {
    body.classList.add("awake");
    clearTimeout(wake.timer);
    wake.timer = setTimeout(sleep, IDLE_MS);
  }

  function sleep() {
    if (controls.matches(":hover")) {
      wake.timer = setTimeout(sleep, IDLE_MS);
      return;
    }
    body.classList.remove("awake");
  }

  async function keepScreenOn() {
    try {
      await navigator.wakeLock?.request("screen");
    } catch {
      // not available or refused
    }
  }

  const actions = {
    previous: () => go(-1),
    next: () => go(1),
    play: () => setPlaying(body.classList.contains("paused")),
    shuffle: toggleShuffle,
    clear: () => rate(0),
    flag,
    fullscreen: toggleFullscreen,
    exit,
  };

  controls.addEventListener("click", (event) => {
    const target = event.target.closest("[data-action]");
    if (target) actions[target.dataset.action]?.();
  });
  rating?.addEventListener("sl-change", () => rate(rating.value));

  hint.addEventListener("click", toggleFullscreen);
  document.addEventListener("fullscreenchange", () => {
    hint.hidden = Boolean(document.fullscreenElement);
  });

  for (const type of ["mousemove", "mousedown", "touchstart"]) {
    document.addEventListener(type, wake, { passive: true });
  }

  document.addEventListener("keydown", (event) => {
    if (event.altKey || event.ctrlKey || event.metaKey) return;
    wake();
    const keys = {
      ArrowLeft: () => go(-1),
      ArrowRight: () => go(1),
      " ": actions.play,
      f: toggleFullscreen,
      s: toggleShuffle,
      Escape: exit,
    };
    const action = /^[0-5]$/.test(event.key)
      ? () => rate(Number(event.key))
      : keys[event.key.length === 1 ? event.key.toLowerCase() : event.key];
    if (!action) return;
    event.preventDefault();
    action();
  });

  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") keepScreenOn();
  });

  async function start() {
    const params = new URLSearchParams(location.search);
    const shuffle = params.get("shuffle");
    let first = params.get("start");
    if (location.hash.length > 1) {
      try {
        first = decodeURIComponent(location.hash.slice(1));
      } catch {
        // keep the start parameter
      }
    }
    // Shoelace elements need to be upgraded before their properties are set.
    if (!inline) {
      await Promise.all(
        ["sl-rating", "sl-icon-button"].map((name) => customElements.whenDefined(name)),
      );
    }
    try {
      begin(
        await loadPlaylist({
          start: first,
          shuffle: shuffle === null ? null : shuffle === "1",
          seed: params.get("seed"),
        }),
      );
    } catch {
      emptyNotice.hidden = false;
    }
    wake();
    keepScreenOn();
    if (!document.fullscreenElement) {
      document.documentElement.requestFullscreen().catch(() => {
        hint.classList.remove("fading");
        hint.hidden = false;
        setTimeout(() => hint.classList.add("fading"), 2000);
      });
    }
  }

  start();
})();
