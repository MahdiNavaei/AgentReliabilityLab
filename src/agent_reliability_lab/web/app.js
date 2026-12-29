"use strict";

const DEFAULT_POLICY = {
  policy_version: "arl-policy/0.1",
  allowed_tools: ["lookup_order"],
  tool_schemas: {
    lookup_order: {
      type: "object",
      properties: { order_id: { type: "string" } },
      required: ["order_id"],
      additionalProperties: false
    }
  },
  max_tool_calls: 1,
  require_approval: false
};

const state = { csrf: "", cases: [], selectedId: "", selectedCase: null, selectedSeq: -1, lastReport: null };
const $ = (id) => document.getElementById(id);

async function request(path, options = {}) {
  const headers = new Headers(options.headers || {});
  if (options.body !== undefined) {
    headers.set("Content-Type", "application/json");
    headers.set("X-ARL-CSRF", state.csrf);
  }
  const response = await fetch(path, {
    method: options.method || "GET",
    headers,
    credentials: "same-origin",
    body: options.body === undefined ? undefined : JSON.stringify(options.body)
  });
  let data;
  try { data = await response.json(); } catch { data = {}; }
  if (!response.ok) throw new Error(data.error || "The local workbench could not complete the request.");
  return data;
}

function message(text, kind = "") {
  const box = $("global-message");
  box.textContent = text;
  box.className = "notice" + (kind ? " " + kind : "");
  box.hidden = false;
}

function clearMessage() {
  $("global-message").hidden = true;
  $("global-message").textContent = "";
}

function badgeText(provenance) {
  return provenance === "synthetic" ? "Synthetic fixture" : "Recorded mock";
}

function compareStored(a, b) {
  const left = BigInt(a.stored_order || "0");
  const right = BigInt(b.stored_order || "0");
  return left < right ? -1 : left > right ? 1 : 0;
}

function formatStored(epoch) {
  if (!epoch) return "Stored time unavailable";
  return "Stored " + new Intl.DateTimeFormat(undefined, { dateStyle: "medium" }).format(new Date(epoch * 1000));
}

async function refreshCases(preferredId = state.selectedId) {
  const data = await request("/api/cases");
  state.cases = Array.isArray(data.cases) ? data.cases : [];
  state.cases.sort((a, b) => compareStored(b, a) || a.case_id.localeCompare(b.case_id));
  $("case-count").textContent = String(state.cases.length);
  renderCaseList();
  populateCompareSelects();
  $("no-case").hidden = state.cases.length !== 0;
  $("case-workspace").hidden = state.cases.length === 0;
  if (state.cases.length === 0) {
    state.selectedId = "";
    state.selectedCase = null;
    return;
  }
  const next = state.cases.some((item) => item.case_id === preferredId) ? preferredId : state.cases[0].case_id;
  await selectCase(next);
}

function renderCaseList() {
  const list = $("case-list");
  list.replaceChildren();
  const query = $("case-search").value.trim().toLowerCase();
  const sort = $("case-sort").value;
  const items = state.cases.filter((item) => (item.case_id + " " + item.provenance).toLowerCase().includes(query));
  if (sort === "oldest") items.sort((a, b) => compareStored(a, b) || a.case_id.localeCompare(b.case_id));
  if (sort === "id") items.sort((a, b) => a.case_id.localeCompare(b.case_id));
  $("case-empty").hidden = items.length !== 0 || state.cases.length === 0;
  for (const item of items) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "case-item";
    button.setAttribute("aria-current", String(item.case_id === state.selectedId));
    button.setAttribute("aria-label", badgeText(item.provenance) + ", case " + item.case_id + ", " + item.event_count + " interactions");
    const top = document.createElement("span");
    top.className = "case-item-top";
    const id = document.createElement("span");
    id.className = "case-item-id";
    id.textContent = item.case_id.slice(0, 8) + "…";
    const badge = document.createElement("span");
    badge.className = "mini-badge " + item.provenance;
    badge.textContent = item.provenance === "synthetic" ? "Demo" : "Mock";
    top.append(id, badge);
    const meta = document.createElement("span");
    meta.className = "case-item-meta";
    const events = document.createElement("span");
    events.textContent = item.event_count + " interactions";
    const tools = document.createElement("span");
    tools.textContent = item.tool_calls_observed + " tools";
    meta.append(events, tools);
    button.append(top, meta);
    button.addEventListener("click", () => selectCase(item.case_id).catch(showError));
    const listItem = document.createElement("div");
    listItem.setAttribute("role", "listitem");
    listItem.append(button);
    list.append(listItem);
  }
}

async function selectCase(id) {
  const caseData = await request("/api/cases/" + encodeURIComponent(id));
  state.selectedId = caseData.case_id;
  state.selectedCase = caseData;
  activateTab("trace");
  state.selectedSeq = -1;
  state.lastReport = null;
  $("case-title").textContent = caseData.case_id;
  $("case-subtitle").textContent = caseData.mode + " · " + caseData.events.length + " ordered interactions · " + formatStored(
    (state.cases.find((item) => item.case_id === id) || {}).stored_at
  );
  const badge = $("provenance-badge");
  badge.className = "badge " + caseData.provenance.kind;
  badge.textContent = badgeText(caseData.provenance.kind);
  $("event-total").textContent = caseData.events.length + (caseData.events.length === 1 ? " step" : " steps");
  $("timeline-empty").hidden = caseData.events.length !== 0;
  renderTimeline(caseData);
  $("event-data").hidden = true;
  $("event-placeholder").hidden = false;
  $("event-heading").textContent = "Choose a step";
  $("event-kind").textContent = "";
  $("replay-result").hidden = true;
  $("diff-result").hidden = true;
  $("policy-result").hidden = true;
  $("download-report").hidden = true;
  renderCaseList();
}

function renderTimeline(caseData) {
  const timeline = $("timeline");
  timeline.replaceChildren();
  caseData.events.forEach((event) => {
    const item = document.createElement("li");
    const button = document.createElement("button");
    button.type = "button";
    button.className = "timeline-step";
    button.setAttribute("aria-pressed", "false");
    button.setAttribute("aria-label", "Step " + (event.seq + 1) + ", " + event.boundary + ", " + event.operation);
    const number = document.createElement("span");
    number.className = "step-number";
    number.textContent = String(event.seq + 1).padStart(2, "0");
    const copy = document.createElement("span");
    copy.className = "step-copy";
    const title = document.createElement("span");
    title.className = "step-title";
    title.textContent = event.operation;
    const meta = document.createElement("span");
    meta.className = "step-meta";
    meta.textContent = event.boundary + " · " + event.kind;
    copy.append(title, meta);
    button.append(number, copy);
    button.addEventListener("click", () => selectEvent(event.seq));
    item.append(button);
    timeline.append(item);
  });
}

function selectEvent(seq) {
  const event = state.selectedCase.events.find((item) => item.seq === seq);
  if (!event) return;
  state.selectedSeq = seq;
  for (const button of $("timeline").querySelectorAll(".timeline-step")) {
    button.setAttribute("aria-pressed", String(button.getAttribute("aria-label").startsWith("Step " + (seq + 1) + ",")));
  }
  $("event-heading").textContent = "Step " + (event.seq + 1) + " · " + event.operation;
  $("event-kind").textContent = event.boundary;
  $("event-placeholder").hidden = true;
  $("event-data").hidden = false;
  $("event-request").textContent = JSON.stringify(event.request, null, 2);
  $("event-response").textContent = JSON.stringify(event.response, null, 2);
  const dl = $("event-digests");
  dl.replaceChildren();
  for (const [label, value] of [
    ["Event ID", event.event_id],
    ["Request SHA-256", event.request_sha256],
    ["Response SHA-256", event.response_sha256]
  ]) {
    const row = document.createElement("div");
    const term = document.createElement("dt");
    term.textContent = label;
    const desc = document.createElement("dd");
    desc.textContent = value;
    row.append(term, desc);
    dl.append(row);
  }
}

function populateCompareSelects() {
  for (const id of ["baseline-case", "candidate-case"]) {
    const select = $(id);
    const previous = select.value;
    select.replaceChildren();
    const items = [...state.cases].sort((a, b) => compareStored(a, b) || a.case_id.localeCompare(b.case_id));
    for (const item of items) {
      const option = document.createElement("option");
      option.value = item.case_id;
      option.textContent = item.case_id.slice(0, 8) + "… · " + badgeText(item.provenance);
      select.append(option);
    }
    if (items.some((item) => item.case_id === previous)) select.value = previous;
  }
  if (state.cases.length > 1) {
    $("baseline-case").value = state.cases.slice().sort((a, b) => compareStored(a, b))[0].case_id;
    $("candidate-case").value = state.cases[0].case_id;
  } else if (state.cases.length === 1) {
    $("baseline-case").value = state.cases[0].case_id;
    $("candidate-case").value = state.cases[0].case_id;
  }
}

function showError(error) {
  message(error instanceof Error ? error.message : "The local workbench could not complete the request.", "error");
}

async function createSample(variant) {
  clearMessage();
  const result = await request("/api/demo", { method: "POST", body: { variant } });
  await refreshCases(result.case_id);
  message(variant === "candidate" ? "Synthetic comparison case added to the local store." : "Synthetic sample case added to the local store.", "success");
}

function activateTab(name) {
  const names = ["trace", "compare", "policy"];
  for (const item of names) {
    const selected = item === name;
    $("tab-" + item).setAttribute("aria-selected", String(selected));
    $("tab-" + item).classList.toggle("active", selected);
    $("panel-" + item).hidden = !selected;
  }
}

async function importSelectedFile(file) {
  if (!file) return;
  if (file.size > 1_048_576) throw new Error("Case file exceeds the 1 MiB limit.");
  let caseData;
  try { caseData = JSON.parse(await file.text()); }
  catch { throw new Error("Selected file is not valid JSON."); }
  const result = await request("/api/import", { method: "POST", body: { case: caseData } });
  await refreshCases(result.case_id);
  $("case-file").value = "";
  message("Case validated and imported into the selected local store.", "success");
}

async function runReplay() {
  clearMessage();
  const requests = state.selectedCase.events.map((event) => ({
    boundary: event.boundary, operation: event.operation, request: event.request
  }));
  const result = await request("/api/replay", { method: "POST", body: { case_id: state.selectedId, requests } });
  const box = $("replay-result");
  box.replaceChildren();
  const title = document.createElement("p");
  title.className = "result-title status-text";
  title.textContent = "RECORDED-ONLY REPLAY";
  const meaning = document.createElement("p");
  meaning.textContent = result.match_semantics;
  const network = document.createElement("p");
  network.textContent = "Network used: " + (result.network_used ? "yes" : "no");
  const response = document.createElement("pre");
  response.className = "code-block";
  response.textContent = JSON.stringify(result.responses, null, 2);
  box.append(title, meaning, network, response);
  box.hidden = false;
}

async function runDiff() {
  const result = await request("/api/diff", {
    method: "POST",
    body: { baseline_id: $("baseline-case").value, candidate_id: $("candidate-case").value }
  });
  const box = $("diff-result");
  box.replaceChildren();
  const title = document.createElement("p");
  title.className = "result-title " + (result.equal ? "status-text" : "status-text fail");
  title.textContent = result.equal ? "No observed divergence" : "First divergence at step " + (result.first_divergence + 1);
  const scope = document.createElement("p");
  scope.textContent = result.equal
    ? "The compared recorded interactions match within this slice."
    : result.differences.length + " ordered difference(s) found. This compares recorded evidence only.";
  box.append(title, scope);
  if (!result.equal) {
    const list = document.createElement("ol");
    list.className = "diff-list";
    for (const item of result.differences) {
      const li = document.createElement("li");
      const strong = document.createElement("strong");
      strong.textContent = "Step " + (item.seq + 1) + " · " + item.change;
      li.append(strong);
      list.append(li);
    }
    box.append(list);
  }
  box.hidden = false;
}

async function runPolicy() {
  clearMessage();
  let policy;
  try { policy = JSON.parse($("policy-json").value); }
  catch { throw new Error("Policy text is not valid JSON."); }
  const report = await request("/api/policy", { method: "POST", body: { case_id: state.selectedId, policy } });
  state.lastReport = report;
  const box = $("policy-result");
  box.replaceChildren();
  const title = document.createElement("p");
  title.className = "result-title status-text" +
    (report.status === "FAIL" ? " fail" : report.status === "INSUFFICIENT_EVIDENCE" ? " insufficient" : "");
  title.textContent = report.status;
  const scope = document.createElement("p");
  scope.textContent = report.scope;
  const list = document.createElement("ul");
  list.className = "policy-checks";
  for (const check of report.checks) {
    const li = document.createElement("li");
    const mark = document.createElement("span");
    mark.className = "check-mark" +
      (check.status === "fail" ? " fail" : check.status === "insufficient_evidence" ? " insufficient" : "");
    mark.setAttribute("aria-hidden", "true");
    mark.textContent = check.status === "pass" ? "✓" : check.status === "fail" ? "!" : "?";
    const text = document.createElement("span");
    text.textContent = check.id + " · " + check.message;
    li.append(mark, text);
    list.append(li);
  }
  box.append(title, scope, list);
  box.hidden = false;
  $("download-report").hidden = false;
}

function downloadReport() {
  if (!state.lastReport) return;
  const blob = new Blob([JSON.stringify(state.lastReport, null, 2) + "\n"], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = "arl-policy-" + state.lastReport.case_id + ".json";
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function setTheme(theme) {
  document.documentElement.dataset.theme = theme;
  try { localStorage.setItem("arl-theme", theme); } catch {}
  $("theme-toggle").setAttribute("aria-label", theme === "light" ? "Use dark theme" : "Use light theme");
  $("theme-toggle").title = theme === "light" ? "Use dark theme" : "Use light theme";
}

async function initialize() {
  try {
    const session = await request("/api/session");
    state.csrf = session.csrf_token;
    $("policy-json").value = JSON.stringify(DEFAULT_POLICY, null, 2);
    let theme = "dark";
    try { theme = localStorage.getItem("arl-theme") || "dark"; } catch {}
    setTheme(theme === "light" ? "light" : "dark");
    await refreshCases();
  } catch (error) {
    showError(error);
  }
}

$("create-sample").addEventListener("click", () => createSample("baseline").catch(showError));
$("create-candidate").addEventListener("click", () => createSample("candidate").catch(showError));
document.querySelector('[data-action="create-sample"]').addEventListener("click", () => createSample("baseline").catch(showError));
$("case-search").addEventListener("input", renderCaseList);
$("case-sort").addEventListener("change", renderCaseList);
$("case-file").addEventListener("change", (event) => importSelectedFile(event.target.files[0]).catch(showError));
$("run-replay").addEventListener("click", () => runReplay().catch(showError));
$("run-diff").addEventListener("click", () => runDiff().catch(showError));
$("run-policy").addEventListener("click", () => runPolicy().catch(showError));
$("download-report").addEventListener("click", downloadReport);
$("theme-toggle").addEventListener("click", () => setTheme(document.documentElement.dataset.theme === "light" ? "dark" : "light"));
for (const name of ["trace", "compare", "policy"]) {
  $("tab-" + name).addEventListener("click", () => activateTab(name));
}
initialize();
