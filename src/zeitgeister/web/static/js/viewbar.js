"use strict";

// Apply the filter and sort choices as soon as one changes.
document.querySelectorAll("form[data-autosubmit]").forEach((form) => {
  form.addEventListener("change", () => form.requestSubmit());
});
