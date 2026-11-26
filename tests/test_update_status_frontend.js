const test = require("node:test");
const assert = require("node:assert/strict");
const { version, visibleStatus } = require("../strata/frontend/update-status.js");

const now = Date.parse("2026-11-26T12:00:00Z");
const good = {
  schema: "strata-update-status.v1", status: "available", product: "strata",
  channel: "stable", platform: "windows-x64", installed_version: "0.9.0",
  available_version: "0.10.0", verified_at: "2026-11-26T11:00:00Z",
  valid_until: "2026-11-27T11:00:00Z",
};
test("new verified local projection renders only comparable numeric upgrade", () => {
  assert.deepEqual(version("0.9.0"), [0, 9, 0, 0]);
  assert.equal(visibleStatus(good, now).available, "0.10.0");
  for (const value of ["0.01.0", "0.1", "0.1.0-preview", "4294967296.0.0"])
    assert.equal(version(value), null);
  assert.equal(visibleStatus({...good, available_version: "0.9.0.0"}, now), null);
  assert.equal(visibleStatus({...good, available_version: "0.8.0"}, now), null);
});
test("unknown, wrong scope, stale, future, malformed and expired state hides", () => {
  for (const fields of [
    {status: "unknown"}, {status: "no_update"}, {product: "cartographer"},
    {channel: "preview"}, {platform: "unknown"},
    {verified_at: "2026-11-25T11:59:00Z"},
    {verified_at: "2026-11-26T12:01:00Z"},
    {valid_until: "2026-11-26T11:59:00Z"},
    {valid_until: "2026-11-27T12:00:00Z"}, {valid_until: "nope"},
  ]) assert.equal(visibleStatus({...good, ...fields}, now), null);
});
