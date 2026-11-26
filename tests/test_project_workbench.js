"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");

class Element {
  constructor() { this.children = []; this.value = ""; this.hidden = true; }
  replaceChildren() { this.children = []; }
  append(child) { this.children.push(child); }
  addEventListener() {}
}

(async () => {
  const elements = new Map();
  const get = (id) => {
    if (!elements.has(id)) elements.set(id, new Element());
    return elements.get(id);
  };
  let fail = false;
  let empty = false;
  let requested = "";
  let init;
  const payloads = {
    "/api/v1/project?view=summary": {project: {title: "<Library>", default_time: "1920"}, default_branch: "main"},
    "/api/v1/entities?view=summary": {total: 1, records: [{entity_id: "e", canonical_name: "Library", entity_type: "building"}]},
    "/api/v1/sources?view=summary": {total: 1, records: [{source_id: "s", title: "Catalog", source_kind: "document"}]},
    "/api/v1/branches?view=summary": {total: 2, records: [{name: "main"}, {name: "alternate / test"}]},
  };
  const context = vm.createContext({
    URLSearchParams,
    document: {getElementById: get, createElement: () => new Element(), addEventListener: (_, fn) => {init = fn;}},
    fetch: async (url) => {
      requested = url;
      const query = new URLSearchParams(url.split("?")[1]);
      return {ok: !fail, json: async () => payloads[url] || {
        time: query.get("time"), branch: query.get("branch"),
        evidence: {total: empty ? 0 : 1, records: empty ? [] : [{assertion_id: "a", entity_id: "e", decision: "accepted", valid_time: {start: {raw: "circa 1900"}, end: {raw: "1950"}}, uncertainty_recorded: true, confidence: 0.8, support_total: 1, support: [{observation_id: "o", source_id: "s", review_state: "reviewed", title: "Catalog"}]}]},
        total: empty ? 0 : 1, records: empty ? [] : [{entity: payloads["/api/v1/entities?view=summary"].records[0], state: {state_id: "state1", geometry_class: "documented", valid_time: {start: {raw: "circa 1900"}, end: {raw: "1950"}}}}],
      }};
    },
  });
  vm.runInContext(fs.readFileSync(path.join(__dirname, "../strata/frontend/project.js"), "utf8"), context);
  await init();
  assert.equal(get("title").textContent, "<Library>");
  assert.equal(get("project").hidden, false);
  assert.match(get("states").children[0].textContent, /circa 1900 to 1950/);
  assert.match(get("sources").children[0].textContent, /Catalog/);
  assert.match(get("evidence").children[0].textContent, /observation o \(reviewed\); source s \(Catalog\)/);
  get("branch").value = "alternate / test";
  empty = true;
  await vm.runInContext("showSlice()", context);
  assert.match(requested, /branch=alternate\+%2F\+test/);
  assert.match(get("states").children[0].textContent, /No compiled/);
  assert.match(get("evidence").children[0].textContent, /No explicit/);
  fail = true;
  await vm.runInContext("showSlice()", context);
  assert.equal(get("states").children.length, 0);
  assert.match(get("scene-status").textContent, /unavailable/);
  assert.match(get("evidence-status").textContent, /unavailable/);
  await init();
  assert.equal(get("project").hidden, true);
  assert.match(get("status").textContent, /unavailable/);
  console.log("project workbench synthetic fixture passed");
})().catch((error) => { console.error(error); process.exitCode = 1; });
