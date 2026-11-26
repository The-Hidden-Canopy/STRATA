/* Consume only the local workbench's typed status projection.
   External URL is fixed in the app markup; no auto-download/install. */
(function (root) {
  "use strict";
  const SCHEMA = "strata-update-status.v1";
  const MAX_AGE_MS = 24 * 60 * 60 * 1000;
  const platforms = new Set(["windows-x64", "windows-arm64", "linux-x64", "linux-arm64", "macos-x64", "macos-arm64"]);

  function version(value) {
    if (typeof value !== "string" || !/^(?:0|[1-9][0-9]{0,9})(?:\.(?:0|[1-9][0-9]{0,9})){2,3}$/.test(value)) return null;
    const parts = value.split(".").map(Number);
    if (parts.some(p => !Number.isSafeInteger(p) || p > 0xffffffff)) return null;
    return parts.length === 3 ? [...parts, 0] : parts;
  }

  function newer(latest, current) {
    for (let i = 0; i < 4; i++) {
      if (latest[i] !== current[i]) return latest[i] > current[i];
    }
    return false;
  }

  function visibleStatus(status, now) {
    if (!status || status.schema !== SCHEMA || status.status !== "available"
        || status.product !== "strata" || status.channel !== "stable" || !platforms.has(status.platform)) return null;
    const current = version(status.installed_version), available = version(status.available_version);
    if (!current || !available || !newer(available, current) || !Number.isFinite(now)) return null;
    if (typeof status.verified_at !== "string" || typeof status.valid_until !== "string") return null;
    const verified = Date.parse(status.verified_at), expires = Date.parse(status.valid_until);
    if (!Number.isFinite(verified) || !Number.isFinite(expires) || verified > now ||
        now - verified > MAX_AGE_MS || expires <= now || expires > verified + MAX_AGE_MS) return null;
    return { installed: status.installed_version, available: status.available_version, expires };
  }

  function start() {
    const pill = document.getElementById("update-pill");
    if (!pill) return;
    let request = 0, current = null, expiryTimer = null;
    function hide() {
      if (expiryTimer !== null) root.clearTimeout(expiryTimer);
      expiryTimer = null;
      current = null;
      pill.hidden = true;
      pill.removeAttribute("title");
      pill.setAttribute("aria-label", "Update availability");
    }
    async function refresh() {
      const serial = ++request;
      hide();
      try {
        // Local loopback workbench API only; no external catalog requests.
        const response = await fetch("/api/v1/update-status", {
          cache: "no-store", headers: { Accept: "application/json" },
        });
        if (!response.ok) return;
        const status = visibleStatus(await response.json(), Date.now());
        if (serial !== request || !status) return;
        current = status;
        const title = `Verified update: ${status.installed} → ${status.available}. Opens download availability; does not install.`;
        pill.title = title;
        pill.setAttribute("aria-label", title);
        pill.hidden = false;
        expiryTimer = root.setTimeout(hide, Math.max(0, status.expires - Date.now()));
      } catch (_error) {
        if (serial === request) hide();
      }
    }
    pill.addEventListener("click", event => {
      if (!current || current.expires <= Date.now()) {
        event.preventDefault();
        hide();
      }
    });
    root.addEventListener("focus", refresh);
    root.setInterval(refresh, 60 * 1000);
    void refresh();
  }

  if (typeof module !== "undefined" && module.exports) module.exports = { version, visibleStatus };
  else root.StrataUpdatePill = { start };
})(typeof window !== "undefined" ? window : globalThis);
