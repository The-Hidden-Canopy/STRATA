"use strict";
const element = (id) => document.getElementById(id);

async function getJson(path) {
  const response = await fetch(path, { headers: { Accept: "application/json" } });
  if (!response.ok) throw new Error("Local project API request failed");
  return response.json();
}

function setList(id, records, describe, empty) {
  const list = element(id);
  list.replaceChildren();
  for (const record of records) {
    const item = document.createElement("li");
    item.textContent = describe(record);
    list.append(item);
  }
  if (!records.length) {
    const item = document.createElement("li");
    item.textContent = empty;
    list.append(item);
  }
}

function intervalLabel(interval) {
  return [interval?.start?.raw ?? "unknown", interval?.end?.raw ?? "unknown"].join(" to ");
}

function renderEvidence(evidence) {
  const list = element("evidence");
  list.replaceChildren();
  if (!evidence || !Array.isArray(evidence.records) || !Number.isSafeInteger(evidence.total)) {
    element("evidence-status").textContent = "Historical evidence references unavailable.";
    return;
  }
  setList("evidence", evidence.records, (record) => {
    const confidence = record.confidence === null ? "" : ` | Recorded confidence: ${record.confidence}`;
    const uncertainty = record.uncertainty_recorded ? "Uncertainty recorded" : "Uncertainty not recorded";
    const support = record.support.map((item) =>
      `observation ${item.observation_id} (${item.review_state}); source ${item.source_id} (${item.title})`).join(" / ");
    return `Assertion ${record.assertion_id} | entity ${record.entity_id} | ${record.decision} | ${intervalLabel(record.valid_time)} | ${uncertainty}${confidence} | Showing ${record.support.length} of ${record.support_total} support references: ${support || "No same-project support reference"}`;
  }, "No explicit branch assertion decisions match this historical time.");
  element("evidence-status").textContent = `Showing ${evidence.records.length} of ${evidence.total} historical assertion decision records`;
}

let requestNumber = 0;
async function showSlice() {
  const request = ++requestNumber;
  const time = element("time").value.trim();
  const branch = element("branch").value;
  element("states").replaceChildren();
  element("evidence").replaceChildren();
  element("evidence-status").textContent = "Select a historical time to inspect evidence.";
  if (!time || time.toLowerCase() === "unknown") {
    element("scene-status").textContent = "Enter a known historical time to inspect a slice.";
    return;
  }
  element("scene-status").textContent = "Loading time slice...";
  try {
    const query = new URLSearchParams({ time, branch, view: "summary" });
    const scene = await getJson("/api/v1/scene?" + query);
    if (request !== requestNumber) return;
    if (!Array.isArray(scene.records) || !Number.isSafeInteger(scene.total) || scene.time !== time || scene.branch !== branch) throw new Error("Invalid slice");
    setList("states", scene.records,
      ({ entity, state }) => `${entity.canonical_name} / ${entity.entity_type} | ${state.geometry_class} | ${intervalLabel(state.valid_time)} | state ${state.state_id}`,
      "No compiled state records for this time and branch.");
    element("scene-status").textContent = `Showing ${scene.records.length} of ${scene.total} compiled state records for ${scene.time} / ${scene.branch}`;
    renderEvidence(scene.evidence);
  } catch (_error) {
    if (request !== requestNumber) return;
    element("states").replaceChildren();
    renderEvidence(null);
    element("scene-status").textContent = "Time slice unavailable. Check the date expression or local project connection.";
  }
}

async function initProject() {
  element("query").addEventListener("submit", (event) => { event.preventDefault(); showSlice(); });
  try {
    const [metadata, entities, sources, branches] = await Promise.all([
      getJson("/api/v1/project?view=summary"), getJson("/api/v1/entities?view=summary"),
      getJson("/api/v1/sources?view=summary"), getJson("/api/v1/branches?view=summary"),
    ]);
    element("title").textContent = metadata.project.title;
    element("description").textContent = metadata.project.description || "";
    element("counts").textContent = `Showing ${entities.records.length} of ${entities.total} entities / ${sources.records.length} of ${sources.total} sources / ${branches.records.length} of ${branches.total} branches`;
    setList("entities", entities.records, (record) => `${record.canonical_name} / ${record.entity_type} | ${record.entity_id}`, "No project entities.");
    setList("sources", sources.records, (record) => `${record.title} / ${record.source_kind} | ${record.source_id}`, "No project sources.");
    const select = element("branch");
    for (const branch of branches.records) {
      const option = document.createElement("option");
      option.value = branch.name;
      option.textContent = branch.name;
      select.append(option);
    }
    select.value = metadata.default_branch;
    if (!select.value) throw new Error("Default branch missing");
    const defaultTime = metadata.project.default_time;
    element("time").value = defaultTime === "unknown" ? "" : (defaultTime || "");
    element("project").hidden = false;
    element("status").textContent = "Local project connected";
    await showSlice();
  } catch (_error) {
    element("project").hidden = true;
    element("status").textContent = "Local project unavailable. Reopen the project or choose the explicitly synthetic demo.";
  }
}
document.addEventListener("DOMContentLoaded", initProject);
