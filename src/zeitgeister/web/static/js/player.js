"use strict";

// The video player used by the lightbox, the Originals view and the image page.
(() => {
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
// browser's, which has no room for a loop button. `state.looping` is shared by the caller.
function build(video, state) {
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
    video.loop = state.looping;
    loopButton.setAttribute("aria-pressed", String(state.looping));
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
    state.looping = !state.looping;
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

  window.zeitgeisterPlayer = build;

  // Videos marked data-player are wrapped in place; each has its own loop setting, on by default.
  document.querySelectorAll("video[data-player]").forEach((video) => {
    const marker = document.createComment("");
    video.replaceWith(marker);
    video.controls = false;
    marker.replaceWith(build(video, { looping: true }));
  });
})();
