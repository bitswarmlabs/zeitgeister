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

  // Close an open item menu when clicking elsewhere.
  document.addEventListener("click", (event) => {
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

  document.addEventListener("submit", async (event) => {
    const form = event.target.closest("form[data-mark]");
    const button = event.submitter;
    if (!form || !button) return;
    event.preventDefault();

    const { name, value } = button;
    const body = new URLSearchParams(new FormData(form));
    body.set(name, value);
    try {
      const response = await fetch(form.action, {
        method: "POST",
        headers: { Accept: "application/json" },
        body,
      });
      if (!response.ok) throw new Error(response.statusText);
      update(form.closest(".marks"), await response.json());
    } catch {
      const field = document.createElement("input");
      Object.assign(field, { type: "hidden", name, value });
      form.append(field);
      form.submit();
    }
  });
})();
