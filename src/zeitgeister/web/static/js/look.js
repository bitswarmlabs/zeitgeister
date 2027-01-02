"use strict";

// Themes and colour filters, applied in the browser only. Changes preview live; Save keeps them either for
// this browser session (sessionStorage) or, for a gallery, permanently in the database.
(() => {
  const KEY = "zeitgeister.look.session";
  const DEFAULTS = {
    theme: "",
    preset: "none",
    gray: 0,
    sepia: 0,
    temperature: 0,
    brightness: 1,
    contrast: 1,
    saturate: 1,
    hue: 0,
    invert: 0,
    overlayColor: "#000000",
    overlayBlend: "multiply",
    overlayStrength: 0,
  };
  const PRESETS = {
    none: {},
    grayscale: { gray: 1 },
    noir: { gray: 1, contrast: 1.3, brightness: 0.95 },
    sepia: { sepia: 1 },
    warm: { temperature: 0.6 },
    cool: { temperature: -0.6 },
    vivid: { saturate: 1.5, contrast: 1.1 },
    faded: { saturate: 0.6, contrast: 0.85, brightness: 1.1 },
    night: { brightness: 0.8, temperature: 0.5, overlayColor: "#330000", overlayBlend: "multiply", overlayStrength: 0.35 },
    negative: { invert: 1 },
  };
  const PRESET_LABELS = { none: "None", custom: "Custom" };
  const VARS = {
    gray: ["--look-gray", (v) => v],
    sepia: ["--look-sepia", (v) => v],
    invert: ["--look-invert", (v) => v],
    brightness: ["--look-brightness", (v) => v],
    contrast: ["--look-contrast", (v) => v],
    saturate: ["--look-saturate", (v) => v],
    hue: ["--look-hue", (v) => `${v}deg`],
    overlayColor: ["--look-overlay-color", (v) => v],
    overlayBlend: ["--look-overlay-blend", (v) => v],
    overlayStrength: ["--look-overlay-strength", (v) => v],
  };

  const root = document.documentElement;
  let config = { themes: {}, saved: null, saveUrl: null };
  try {
    config = { ...config, ...JSON.parse(document.getElementById("look-config").textContent) };
  } catch (error) {
    // Without a config the defaults apply.
  }
  const themes = config.themes;

  // A session choice wins over the gallery's permanent one, which wins over the defaults.
  function load() {
    try {
      const session = sessionStorage.getItem(KEY);
      if (session) return { ...DEFAULTS, ...JSON.parse(session) };
    } catch (error) {
      // Unreadable session data is ignored.
    }
    return { ...DEFAULTS, ...(config.saved || {}) };
  }

  let state = load();

  function isDefault() {
    return Object.keys(DEFAULTS).every((key) => state[key] === DEFAULTS[key]);
  }

  async function save(permanent) {
    if (permanent) {
      const response = await fetch(config.saveUrl, {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({ look: isDefault() ? null : state }),
      });
      if (!response.ok) throw new Error((await response.json()).error || response.statusText);
      config.saved = isDefault() ? null : { ...state };
      sessionStorage.removeItem(KEY);
    } else {
      sessionStorage.setItem(KEY, JSON.stringify(state));
    }
  }

  function applyTheme() {
    let link = document.getElementById("look-theme");
    if (!state.theme || !themes[state.theme]) {
      if (link) link.remove();
      delete root.dataset.theme;
      return;
    }
    if (!link) {
      link = document.createElement("link");
      link.id = "look-theme";
      link.rel = "stylesheet";
      document.head.appendChild(link);
    }
    if (link.getAttribute("href") !== themes[state.theme]) link.setAttribute("href", themes[state.theme]);
    root.dataset.theme = state.theme;
  }

  // White balance scales red up and blue down (warm) or the reverse (cool).
  function applyWhiteBalance() {
    const matrix = document.querySelector("#zg-wb feColorMatrix");
    if (!matrix) return;
    const t = Number(state.temperature);
    const red = 1 + 0.25 * t;
    const blue = 1 - 0.25 * t;
    matrix.setAttribute("values", `${red} 0 0 0 0  0 1 0 0 0  0 0 ${blue} 0 0  0 0 0 1 0`);
  }

  function apply() {
    applyTheme();
    for (const [key, [name, format]] of Object.entries(VARS)) {
      root.style.setProperty(name, format(state[key]));
    }
    applyWhiteBalance();
  }

  apply();
  document.addEventListener("DOMContentLoaded", applyWhiteBalance);

  function setup() {
    const panel = document.getElementById("look-panel");
    const toggle = document.querySelector(".look-toggle");
    if (!panel || !toggle) return;
    const bar = panel.closest(".dockbar");
    const themeSelect = panel.querySelector('[data-look="theme"]');
    const presetSelect = panel.querySelector('[data-look="preset"]');
    const inputs = panel.querySelectorAll("[data-look-value]");
    const permanent = panel.querySelector('[data-look="permanent"]');
    const message = panel.querySelector(".look-message");
    permanent.checked = Boolean(config.saved);
    if (!config.saveUrl) permanent.closest("label").hidden = true;

    const addOption = (select, value, label) => select.add(new Option(label, value));
    addOption(themeSelect, "", "Default (follow system)");
    for (const name of Object.keys(themes)) addOption(themeSelect, name, name);
    for (const name of Object.keys(PRESETS)) {
      addOption(presetSelect, name, PRESET_LABELS[name] || name[0].toUpperCase() + name.slice(1));
    }
    addOption(presetSelect, "custom", PRESET_LABELS.custom);

    function sync() {
      themeSelect.value = state.theme;
      presetSelect.value = state.preset;
      for (const input of inputs) input.value = state[input.dataset.lookValue];
    }

    function change(values) {
      state = { ...state, ...values };
      apply();
      message.textContent = "";
    }

    themeSelect.addEventListener("change", () => change({ theme: themeSelect.value }));
    presetSelect.addEventListener("change", () => {
      if (presetSelect.value === "custom") return;
      change({ ...filterDefaults(), ...PRESETS[presetSelect.value], preset: presetSelect.value });
      sync();
    });
    for (const input of inputs) {
      input.addEventListener("input", () => {
        const value = input.type === "range" ? Number(input.value) : input.value;
        change({ [input.dataset.lookValue]: value, preset: "custom" });
        presetSelect.value = "custom";
      });
    }
    // Back to the last saved look (session choice, else the gallery's, else the defaults).
    panel.querySelector('[data-look="cancel"]').addEventListener("click", () => {
      change(load());
      permanent.checked = Boolean(config.saved);
      sync();
      setOpen(false);
    });
    async function saveAndClose() {
      const forever = permanent.checked && Boolean(config.saveUrl);
      try {
        await save(forever);
        message.textContent = "";
        setOpen(false);
      } catch (error) {
        message.textContent = `Could not save: ${error.message}`;
      }
    }

    panel.querySelector('[data-look="save"]').addEventListener("click", saveAndClose);
    // Reset puts every look setting back to its default and saves that the same way.
    panel.querySelector('[data-look="reset"]').addEventListener("click", () => {
      change({ ...DEFAULTS });
      sync();
      saveAndClose();
    });

    function setOpen(open) {
      panel.hidden = !open;
      toggle.setAttribute("aria-expanded", String(open));
      // dockbar.js keeps the bar fully shown while this is set.
      if (bar) bar.classList.toggle("holding", open);
    }
    toggle.addEventListener("click", () => setOpen(panel.hidden));
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && !panel.hidden) setOpen(false);
    });
    sync();
  }

  function filterDefaults() {
    const { theme, ...rest } = DEFAULTS;
    return rest;
  }

  document.addEventListener("DOMContentLoaded", setup);
})();
