"use strict";

// Originals videos play, muted and looping, while they are on screen and pause when they leave it.
(() => {
  const videos = document.querySelectorAll(".originals video");
  if (!videos.length || !("IntersectionObserver" in window)) return;
  const observer = new IntersectionObserver(
    (entries) => {
      for (const { target, isIntersecting } of entries) {
        if (isIntersecting) target.play().catch(() => {});
        else target.pause();
      }
    },
    { threshold: 0.5 },
  );
  videos.forEach((video) => {
    video.muted = true; // autoplay is only allowed while muted
    observer.observe(video);
  });
})();
