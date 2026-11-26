"use strict";
document.addEventListener("DOMContentLoaded", () => {
  const select = document.getElementById("theme-select");
  const valid = new Set(["system", "light", "dark"]);
  let theme = "system";
  try {
    const saved = localStorage.getItem("strata.theme");
    if (valid.has(saved)) theme = saved;
  } catch (_) {}
  function apply(value) {
    if (!valid.has(value)) value = "system";
    document.documentElement.dataset.theme = value;
    select.value = value;
    try { localStorage.setItem("strata.theme", value); } catch (_) {}
  }
  apply(theme);
  select.addEventListener("change", () => apply(select.value));
  if (window.StrataUpdatePill) window.StrataUpdatePill.start();
});
