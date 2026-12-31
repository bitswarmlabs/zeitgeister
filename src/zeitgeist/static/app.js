"use strict";
const $ = (id) => document.getElementById(id);
const TARGET_ROW_HEIGHT = 260;

const state = { images: [], root: null, seconds: 8, cfg: null };

async function api(path, opts) {
  const res = await fetch(path, opts);
  if (!res.ok) throw new Error((await res.json().catch(() => ({}))).error || res.statusText);
  return res.json();
}

function post(id, body) {
  return api(`/api/images/${id}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

/* ---------- loading ---------- */

function fillSelect(sel, options, current) {
  sel.replaceChildren(...options.map(([v, label]) => new Option(label, v)));
  sel.value = options.some(([v]) => v === current) ? current : options[0][0];
}

function fillDirs() {
  const root = state.cfg.roots.find((r) => r.name === $("root").value);
  fillSelect($("dir"), [["", "(all folders)"], ...root.directories.map((d) => [d, d])], $("dir").value);
}

async function loadConfig() {
  state.cfg = await api("/api/config");
  state.seconds = state.cfg.seconds_per_image;
  fillSelect($("root"), state.cfg.roots.map((r) => [r.name, r.name]), $("root").value);
  fillDirs();
}

async function loadImages() {
  const q = new URLSearchParams({
    root: $("root").value,
    dir: $("dir").value,
    sort: $("sort").value,
    order: $("order").value,
    favorites: $("favorites").checked ? "1" : "0",
    min_rating: $("min-rating").value,
  });
  state.images = (await api(`/api/images?${q}`)).images;
  $("count").textContent = `${state.images.length} images`;
  $("empty").hidden = state.images.length > 0;
  layout();
}

/* ---------- justified layout: every row spans exactly 100% width ---------- */

function layout() {
  const gallery = $("gallery");
  const width = gallery.clientWidth;
  gallery.replaceChildren();
  let row = [];
  let ratioSum = 0;
  const flush = (last) => {
    if (!row.length) return;
    let h = width / ratioSum;
    // A sparse final row would be absurdly tall; leave it at natural size instead.
    const stretch = !last || h <= TARGET_ROW_HEIGHT * 1.6;
    if (!stretch) h = TARGET_ROW_HEIGHT;
    const el = document.createElement("div");
    el.className = "row";
    el.style.height = `${h}px`;
    row.forEach((img) => el.append(makeTile(img, h * (img.width / img.height))));
    gallery.append(el);
    row = [];
    ratioSum = 0;
  };
  for (const img of state.images) {
    row.push(img);
    ratioSum += img.width / img.height;
    if (width / ratioSum <= TARGET_ROW_HEIGHT) flush(false);
  }
  flush(true);
}

function makeTile(img, w) {
  const tile = document.createElement("div");
  tile.className = "tile";
  tile.style.width = `${w}px`;
  tile.dataset.id = img.id;
  const pic = document.createElement("img");
  pic.loading = "lazy";
  pic.alt = img.relpath;
  pic.title = img.relpath;
  pic.src = `/thumb/${img.id}?w=${w > 800 ? 1600 : w > 400 ? 800 : 400}`;
  tile.append(pic);

  const ctl = document.createElement("div");
  ctl.className = "ctl";
  const heart = document.createElement("span");
  heart.className = "heart";
  heart.title = "Favorite";
  ctl.append(heart);
  const stars = [1, 2, 3, 4, 5].map((n) => {
    const s = document.createElement("span");
    s.className = "star";
    s.textContent = "★";
    s.title = `${n} star${n > 1 ? "s" : ""}`;
    s.onclick = (e) => {
      e.stopPropagation();
      setMeta(img, { rating: img.rating === n ? 0 : n });
    };
    ctl.append(s);
    return s;
  });
  heart.onclick = (e) => {
    e.stopPropagation();
    setMeta(img, { favorite: !img.favorite });
  };
  tile.append(ctl);
  tile._refresh = () => {
    heart.textContent = img.favorite ? "♥" : "♡";
    heart.classList.toggle("on", !!img.favorite);
    stars.forEach((s, i) => s.classList.toggle("on", i < img.rating));
    tile.classList.toggle("flagged", !!img.favorite || img.rating > 0);
  };
  tile._refresh();
  tile.onclick = () => startShow(state.images.indexOf(img));
  return tile;
}

async function setMeta(img, patch) {
  const res = await post(img.id, patch);
  img.favorite = res.favorite;
  img.rating = res.rating;
  const tile = document.querySelector(`.tile[data-id="${img.id}"]`);
  if (tile) tile._refresh();
  if (showActive) updateInfo();
}

/* ---------- Ken Burns slideshow ---------- */

let showActive = false;
let idx = 0;
let paused = false;
let timer = null;
let idleTimer = null;
let front = "layer-a";

const infoText = (img) =>
  `${img.relpath}  ${img.favorite ? "♥" : "♡"}  ${"★".repeat(img.rating)}${"☆".repeat(5 - img.rating)}`;

function updateInfo() {
  $("show-info").textContent = infoText(state.images[idx]);
}

function kenBurns(el, ms) {
  const rnd = (a, b) => a + Math.random() * (b - a);
  const zoomIn = Math.random() < 0.5;
  const [s0, s1] = zoomIn ? [1, rnd(1.12, 1.25)] : [rnd(1.12, 1.25), 1];
  const pan = () => `${rnd(-4, 4)}%, ${rnd(-4, 4)}%`;
  el.getAnimations().forEach((a) => a.cancel());
  el.animate(
    [
      { transform: `scale(${s0}) translate(${pan()})` },
      { transform: `scale(${s1}) translate(${pan()})` },
    ],
    { duration: ms, easing: "ease-in-out", fill: "forwards" },
  );
}

function showImage(i) {
  if (!state.images.length) return;
  idx = (i + state.images.length) % state.images.length;
  const img = state.images[idx];
  const ms = state.seconds * 1000 + 1200;
  const next = front === "layer-a" ? "layer-b" : "layer-a";
  const incoming = $(next);
  const outgoing = $(front);
  const url = `/thumb/${img.id}?w=1600`;
  const pre = new Image();
  pre.onload = pre.onerror = () => {
    if (!showActive) return;
    incoming.style.backgroundImage = `url("${url}")`;
    kenBurns(incoming, ms);
    incoming.classList.add("visible");
    outgoing.classList.remove("visible");
    front = next;
  };
  pre.src = url;
  updateInfo();
  schedule();
}

function schedule() {
  clearTimeout(timer);
  if (!paused) timer = setTimeout(() => showImage(idx + 1), state.seconds * 1000);
}

function wake() {
  $("show").classList.remove("idle");
  clearTimeout(idleTimer);
  idleTimer = setTimeout(() => $("show").classList.add("idle"), 3000);
}

function startShow(i = 0) {
  if (!state.images.length) return;
  showActive = true;
  paused = false;
  $("show").hidden = false;
  document.body.style.overflow = "hidden";
  document.documentElement.requestFullscreen?.().catch(() => {});
  wake();
  showImage(i);
}

function stopShow() {
  showActive = false;
  clearTimeout(timer);
  clearTimeout(idleTimer);
  $("show").hidden = true;
  document.body.style.overflow = "";
  for (const id of ["layer-a", "layer-b"]) {
    $(id).classList.remove("visible");
    $(id).getAnimations().forEach((a) => a.cancel());
  }
  if (document.fullscreenElement) document.exitFullscreen();
}

document.addEventListener("keydown", (e) => {
  if (!showActive) return;
  const img = state.images[idx];
  if (e.key === "ArrowUp") showImage(idx - 1);
  else if (e.key === "ArrowDown") showImage(idx + 1);
  else if (e.key === "Escape") stopShow();
  else if (e.key === " ") {
    paused = !paused;
    schedule();
  } else if (/^[0-5]$/.test(e.key)) setMeta(img, { rating: Number(e.key) });
  else if (e.key.toLowerCase() === "f") setMeta(img, { favorite: !img.favorite });
  else return;
  e.preventDefault();
  wake();
});
$("show").addEventListener("mousemove", wake);
document.addEventListener("fullscreenchange", () => {
  if (!document.fullscreenElement && showActive) stopShow();
});

/* ---------- wiring ---------- */

$("root").onchange = () => { fillDirs(); loadImages(); };
for (const id of ["dir", "sort", "order", "favorites", "min-rating"]) $(id).onchange = loadImages;
$("play").onclick = () => startShow(0);
$("rescan").onclick = async () => {
  $("rescan").disabled = true;
  try {
    await api("/api/rescan", { method: "POST" });
    await loadConfig();
    await loadImages();
  } finally {
    $("rescan").disabled = false;
  }
};

let resizeTimer;
let lastWidth = 0;
window.addEventListener("resize", () => {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => {
    if ($("gallery").clientWidth !== lastWidth) {
      lastWidth = $("gallery").clientWidth;
      layout();
    }
  }, 120);
});

loadConfig().then(loadImages).then(() => { lastWidth = $("gallery").clientWidth; });
