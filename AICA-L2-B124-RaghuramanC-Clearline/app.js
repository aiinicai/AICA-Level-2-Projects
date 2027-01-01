"use strict";

const $ = (id) => document.getElementById(id);
const filters = ["search", "program", "status", "owner", "timing", "client", "category"];
const priorities = ["High", "Medium", "Low"];
const programs = ["SEZ", "STPI", "FTWZ"];
let workspace;
let view = "overview";
let metric = "";
let editing;
let accountPerson;
let deleting;
let editingClient;
let authMode = "login";
let pilot = false;
let toastTimer;
let report;
let appliedReportFilters;
let auditData;
let resetTarget;
let profileEditing = false;
let roleEditing = false;
const roleChoices = [["employee","User"],["manager","Power user"],["administrator","Administrator"]];
function roleLabel(role) { return roleChoices.find(([value]) => value === role)?.[1] || "User"; }
function canEditTask(action) { return workspace.user.role !== "employee" || (Boolean(workspace.user.person) && action.status !== "Closed" && action.owner === workspace.user.person); }
const reportTypes = [
  ["client", "Client-wise"], ["staff", "User-wise"],
  ["priority", "Criticality-wise"], ["status", "Task status-wise"]
];
function taskId(action) { return action.task_id || `ACT-${String(action.id).padStart(3, "0")}`; }

function escapeHtml(value) {
  const chars = {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"};
  return String(value ?? "").replace(/[&<>"']/g, (char) => chars[char]);
}

function dateLabel(value, options = {month:"short", day:"numeric", year:"numeric"}) {
  return new Intl.DateTimeFormat(undefined, {...options, timeZone:"UTC"}).format(new Date(value));
}

function options(choices, selected) {
  return choices.map(([value, label]) =>
    `<option value="${escapeHtml(value)}"${String(value) === String(selected) ? " selected" : ""}>${escapeHtml(label)}</option>`
  ).join("");
}

function ownerOptions(label, current, all = false) {
  return options([["", label], ...(all ? workspace.assignablePeople : workspace.people).map(({id, name}) => [id, name])], current ?? "");
}

function clientOptions(label, current, all = false) {
  return options([["", label], ...(all ? workspace.assignableClients : workspace.clients).map(({id, name}) => [id, name])], current ?? "");
}

function clientName(id) {
  return workspace.clients.find((client) => client.id === id)?.name ?? "";
}

function person(id) {
  const member = workspace.people.find((entry) => entry.id === id);
  if (!member) return "Unassigned";
  const initials = member.name.split(/\s+/).slice(0, 2).map((word) => Array.from(word)[0]).join("");
  return `<span class="person"><span class="avatar v${id % 4}" aria-hidden="true">${escapeHtml(initials)}</span>${escapeHtml(member.name)}</span>`;
}

function badge(label, status = false) {
  return `<span class="badge ${status ? "status " : ""}${label.toLowerCase().replace(" ", "-")}">${label}</span>`;
}

function deadline(action) {
  return `<span class="${isOverdue(action) ? "overdue-text" : ""}">${dateLabel(action.due)}${isOverdue(action) ? " · Overdue" : ""}</span>`;
}

function isOverdue(action) {
  return action.status !== "Closed" && action.due < workspace.today;
}

function isDueSoon(action) {
  const end = new Date(workspace.today);
  end.setUTCDate(end.getUTCDate() + 7);
  return action.status !== "Closed" && action.due >= workspace.today && action.due <= end.toISOString().slice(0, 10);
}

const measures = [
  ["open", "In progress", "◫", "Across applicable programs", (a) => a.status !== "Closed"],
  ["overdue", "Overdue", "!", "Past the due date", isOverdue],
  ["week", "Due in 7 days", "◷", "Including today", isDueSoon],
  ["done", "Closed", "✓", "Marked closed", (a) => a.status === "Closed"],
];

function summary() {
  $("summary").innerHTML = measures.map(([key, label, icon, text, match]) =>
    `<button class="metric" type="button" data-metric="${key}" aria-pressed="${metric === key}">
       <span class="metric-head">${label}<span class="metric-icon ${key}" aria-hidden="true">${icon}</span></span>
       <strong>${workspace.actions.filter(match).length}</strong><small>${text}</small>
     </button>`
  ).join("");
}

function updateView(next) {
  view = next;
  metric = "";
  if (next === "audit") { auditData = undefined; loadAudit(); }
  if (next === "reports") {
    report = undefined;
    appliedReportFilters = undefined;
  }
  filters.forEach((id) => { $(id).value = ""; });
  render();

}

function render() {
  const team = view === "team";
  const clients = view === "clients";
  const settings = view === "settings";
  const reports = view === "reports";
  const audit = view === "audit";
  const directory = team || clients || settings || audit;
  const administrator = workspace.user.role === "administrator";
  const board = view === "board";
  const names = {overview: "Overview", actions: "All actions", mine: "My tasks", board: "Board", team: "Team",
    clients: "Clients", settings: "Settings", reports: "Open item reports", audit: "Audit history"};
  $("breadcrumb").textContent = names[view] || view;
  $("page-title").textContent = view === "overview" ? "Compliance overview" : names[view];
  $("subtitle").textContent = team ? "See who owns the work and where deadlines are at risk." :
    reports ? "Review in-progress tasks, grouped by client, user, criticality or status." :
    audit ? "Local sign-in, sign-up and record change history (latest 500 each)." :
    clients ? "Maintain client records and see the work linked to each client." :
    settings ? "Manage the workspace and administrator accounts." :
    board ? "Track tasks in progress and completed tasks." :
    administrator ? "Track SEZ, STPI and FTWZ actions, deadlines and ownership in one place." :
    workspace.user.role === "manager" ? "View, edit and allocate tasks across the team." :
    "View all tasks. Edit, reassign or close only your own in-progress tasks.";
  $("create").textContent = team ? "＋ Add team member" : clients ? "＋ Add client" :
    settings ? "Edit workspace name" : "＋ New action";
  $("create").hidden = reports || audit || (!administrator && directory);
  $("workspace-name").textContent = workspace.workspaceName;
  $("mode").textContent = workspace.demo ? "Demo workspace" : workspace.user.username;
  $("current-user").textContent = workspace.user.name || workspace.user.username;
  $("current-user").title = workspace.user.username;
  $("current-role").textContent = roleLabel(workspace.user.role);
  $("edit-profile").hidden = workspace.demo || !administrator || !workspace.user.is_setup_admin;
  $("logout").hidden = workspace.demo;
  $("change-password").hidden = workspace.demo;
  $("today").textContent = dateLabel(workspace.today, {weekday:"short", month:"short", day:"numeric"});
  document.querySelectorAll("[data-view]").forEach((button) => {
    const active = button.dataset.view === view;
    button.hidden = (!administrator && ["team", "clients", "settings", "audit"].includes(button.dataset.view)) || (button.dataset.view === "mine" && !workspace.user.person);
    button.classList.toggle("active", active);
    if (active) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  });
  $("summary").hidden = view !== "overview";
  $("summary").classList.remove("staff-summary");
  if (view === "overview") summary();
  $("filters").hidden = directory || reports;
  $("report-form").hidden = !reports;
  $("toggle-view").hidden = directory || reports || view === "mine";
  $("toggle-view").textContent = board ? "List view" : "Board view";
  $("panel-title").textContent = team ? "Team workload" : clients ? "Client directory" :
    settings ? "Workspace settings" : audit ? "Authentication and change log" : reports ? "Open items report" : board ? "Status board" : "Action register";
  const selectedOwner = $("owner").value;
  $("owner").hidden = view === "mine";
  $("owner").innerHTML = ownerOptions("All owners", selectedOwner) + '<option value="none">Unassigned</option>';
  $("owner").value = selectedOwner || "";
  $("client").innerHTML = clientOptions("All clients", $("client").value);
  for (const [id, label, values] of [
    ["status", "All statuses", workspace.statuses], ["category", "All categories", workspace.categories]
  ]) {
    $(id).innerHTML = options([["", label], ...values.map((value) => [value, value])], $(id).value);
  }
  if (team) renderTeam();
  else if (clients) renderClients();
  else if (settings) renderSettings();
  else if (reports) renderReports();
  else if (audit) renderAudit();
  else renderActions();
}

function renderActions() {
  const [search, program, status, owner, timing, client, category] = filters.map((id) => $(id).value);
  const query = search.toLowerCase().trim();
  const measure = measures.find(([key]) => key === metric);
  const actions = workspace.actions.filter((action) => {
    const assigned = workspace.people.find((member) => member.id === action.owner);
    const terms = [action.title, action.notes, assigned?.name, clientName(action.client), action.category,
      taskId(action), ...action.history.map((note) => note.body)].join(" ");
    return (!query || terms.toLowerCase().includes(query)) &&
      (!program || action.program === program) &&
      (!status || action.status === status) &&
      (view === "mine" ? action.owner === workspace.user.person : (!owner || (owner === "none" ? !action.owner : String(action.owner) === owner))) &&
      (!client || String(action.client) === client) &&
      (!category || action.category === category) &&
      (!timing || (timing === "overdue" ? isOverdue(action) : isDueSoon(action))) &&
      (!measure || measure[4](action));
  });
  $("result-count").textContent = `${actions.length} ${actions.length === 1 ? "action" : "actions"}${measure ? ` · ${measure[1]}` : ""}`;
  if (view === "board") $("results").innerHTML = boardMarkup(actions);
  else $("results").innerHTML = actions.length ? table(
    ["Task ID", "Action", "Category", "Program", "Owner", "Due date", "Criticality", "Status"],
    actions.map((action) => `<tr>
      <td class="task-id">${escapeHtml(taskId(action))}</td><td><button class="action-link" data-action="${action.id}" title="${canEditTask(action) ? "Edit task" : "View task (read-only)"}">${escapeHtml(action.title)}${action.client ? `<span class="ref">${escapeHtml(clientName(action.client))}</span>` : ""}</button></td>
      <td>${escapeHtml(action.category || "—")}</td><td>${badge(action.program)}</td><td>${person(action.owner)}</td><td>${deadline(action)}</td>
      <td class="${action.priority.toLowerCase()}">${action.priority}</td><td>${badge(action.status, true)}</td>
    </tr>`).join("")
  ) : '<p class="empty">No actions match this view.</p>';
}

function table(headings, rows) {
  return `<div class="table-wrap"><table><thead><tr>${headings.map((label) => `<th scope="col">${label}</th>`).join("")}</tr></thead><tbody>${rows}</tbody></table></div>`;
}

function boardMarkup(actions) {
  return `<div class="board">${workspace.statuses.map((status) => {
    const column = actions.filter((action) => action.status === status);
    return `<section class="column"><div class="column-head">${badge(status, true)}<span>${column.length}</span></div>
      ${column.map((action) => `<button class="card" data-action="${action.id}">${badge(action.program)}
        <span class="ref">${escapeHtml(taskId(action))}</span><strong>${escapeHtml(action.title)}</strong><small>${action.category ? `${escapeHtml(action.category)} · ` : ""}${person(action.owner)} · ${deadline(action)}</small></button>`).join("")}</section>`;
  }).join("")}</div>`;
}

function renderTeam() {
  $("result-count").textContent = `${workspace.people.length} team members`;
  const live = !workspace.demo;
  const columns = ["Team member", "Work email", "Level", "In progress", "Overdue", "Closed", live ? "Account" : "Manage"];
  $("results").innerHTML = workspace.people.length ? table(columns,
    workspace.people.map(({id, username, email, role, account_status, reset_requested, reset_issued, is_setup_admin}) => {
      const actions = workspace.actions.filter((action) => action.owner === id);
      return `<tr><td><button class="action-link" data-member="${id}">${person(id)}</button></td>
        <td>${escapeHtml(email || "Email required")}</td>
        <td>${roleLabel(role)}</td>
        <td>${actions.filter((a) => a.status !== "Closed").length}</td>
        <td>${actions.filter(isOverdue).length}</td><td>${actions.filter((a) => a.status === "Closed").length}</td>
        <td>${live && id !== workspace.user.person && !is_setup_admin ? `<button class="secondary" data-account="${id}">${account_status === "Active" || account_status === "Invited" ? "Reissue invitation" : "Authorise sign-up"}</button>` : ""}
        ${live && id !== workspace.user.person && account_status === "Active" && !is_setup_admin ? `<button class="secondary" data-role="${id}">Change role</button>` : ""}
        ${live && id !== workspace.user.person && account_status === "Active" ? `<button class="secondary ${reset_requested ? "reset-pending" : ""}" data-reset-email="${escapeHtml(email)}">${reset_requested ? "Reset requested" : reset_issued ? "Reissue reset code" : "Issue reset code"}</button>` : ""}
        ${id !== workspace.user.person ? deleteButton("person", id) : ""}
        ${live ? `<span class="ref">${escapeHtml(account_status || "Not registered")}${reset_issued ? " · Reset code issued" : ""}</span>` : ""}</td></tr>`;
    }).join("")
  ) : '<p class="empty">Add team members to assign work and see their workload here.</p>';
}

function deleteButton(kind, id) {
  return `<button class="secondary danger" data-delete="${kind}" data-id="${id}">Delete</button>`;
}

function renderClients() {
  const administrator = workspace.user.role === "administrator";
  $("result-count").textContent = `${workspace.clients.length} clients`;
  $("results").innerHTML = workspace.clients.length ? table(
    ["Client", "Type", "Location", "Open actions", "Manage"],
    workspace.clients.map(({id, name, type, location}) => `<tr><td><button class="action-link" data-client="${id}">${escapeHtml(name)}</button></td>
      <td>${escapeHtml(type || "—")}</td><td>${escapeHtml(location || "—")}</td>
      <td>${workspace.actions.filter((action) => action.client === id && action.status !== "Closed").length}</td>
      ${administrator ? `<td><button class="secondary" data-edit-client="${id}">Edit</button> ${deleteButton("client", id)}</td>` : "<td></td>"}</tr>`).join("")
  ) : '<p class="empty">Add a client to link tasks to their account.</p>';
}

function renderSettings() {
  $("result-count").textContent = workspace.workspaceName;
  $("results").innerHTML = workspace.setupAccounts.length ? table(["Setup account", "Work email", "Level", "Manage"],
    workspace.setupAccounts.map(({id, username, name, reset_requested}) => `<tr><td>${escapeHtml(name || username)}</td><td>${escapeHtml(username)}</td>
      <td>Administrator</td><td><button class="secondary ${reset_requested ? "reset-pending" : ""}" data-reset-email="${escapeHtml(username)}">${reset_requested ? "Reset requested" : "Issue reset code"}</button> ${deleteButton("account", id)}</td></tr>`).join("")
  ) : '<p class="empty">Your administrator account is active.</p>';
}

function reportChoices(name, label, choices) {
  return `<label>${label}<select name="${name}">${options([["", "Any"], ...choices], "")}</select></label>`;
}

function buildReportFields() {
  const previous = new FormData($("report-form"));
  const byValue = (values) => values.map((value) => [value, value]);
  $("report-fields").innerHTML = [
    `<label class="report-type">Report type<select name="group" required>${options(reportTypes, previous.get("group") || "client")}</select></label>`,
    reportChoices("program", "Program", byValue(programs)),
    reportChoices("category", "Category", [...byValue(workspace.categories), ["none", "Uncategorized"]]),
    reportChoices("status", "Status", byValue(workspace.statuses.filter(status => status !== "Closed"))),
    reportChoices("priority", "Criticality", byValue(priorities)),
    reportChoices("client", "Client", [...workspace.clients.map(({id, name}) => [id, name]), ["none", "No client"]]),
    reportChoices("type", "Client type", byValue(workspace.clientTypes)),
    reportChoices("location", "Client location",
      byValue([...new Set(workspace.clients.map(({location}) => location).filter(Boolean))].sort((a, b) => a.localeCompare(b)))),
    reportChoices("owner", "Owner", [...workspace.people.map(({id, name}) => [id, name]), ["none", "Unassigned"]]),
    reportChoices("deadline", "Deadline", [["overdue", "Overdue"], ["week", "Due in 7 days"]]),
    '<label>Due from<input name="from" type="date"></label>',
    '<label>Due through<input name="through" type="date"></label>',
    '<label>Search tasks and notes<input name="query" type="search" placeholder="Any keyword"></label>',
  ].join("");
  for (const [name, value] of previous) {
    const field = $("report-form").elements.namedItem(name);
    if (field) field.value = value;
  }
}

const reportHeadings = ["Task ID", "Action", "Program", "Category", "Client", "Client type",
  "Client location", "Owner", "Due date", "Criticality", "Status"];

function reportRows(criteria) {
  const clients = new Map(workspace.clients.map((client) => [client.id, client]));
  const people = new Map(workspace.people.map(({id, name}) => [id, name]));
  const query = (criteria.query || "").trim().toLowerCase();
  return workspace.actions.flatMap((action) => {
    const client = clients.get(action.client);
    const owner = people.get(action.owner) ?? "";
    if (action.status === "Closed") return [];
    const id = taskId(action);
    const match = (field, value) => !criteria[field] || criteria[field] === (value ? String(value) : "none");
    const matches = match("program", action.program) && match("category", action.category) &&
      match("status", action.status) && match("priority", action.priority) &&
      match("client", action.client) && match("type", client?.type) &&
      match("location", client?.location) && match("owner", action.owner) &&
      (!criteria.from || action.due >= criteria.from) &&
      (!criteria.through || action.due <= criteria.through) &&
      (criteria.deadline !== "overdue" || isOverdue(action)) &&
      (criteria.deadline !== "week" || isDueSoon(action));
    if (!matches) return [];
    const values = [id, action.title, action.program, action.category, client?.name ?? "", client?.type ?? "",
      client?.location ?? "", owner, action.due, action.priority, action.status];
    const history = action.history.map(({author, created_at, body}) => `${created_at} | ${author} | ${body}`);
    if (action.notes) history.unshift(`Previous note (timestamp unavailable) | ${action.notes}`);
    if (query && ![...values, ...history].join(" ").toLowerCase().includes(query)) return [];
    return [{actionId: action.id, values, notes: history.join("\n"), overdue: isOverdue(action),
      group: criteria.group === "staff" ? (owner || "Unassigned") : criteria.group === "priority" ? action.priority :
        criteria.group === "status" ? action.status : (client?.name || "No client")}];
  });
}

function groupedReport() {
  const grouped = new Map();
  for (const row of report || []) {
    if (!grouped.has(row.group)) grouped.set(row.group, []);
    grouped.get(row.group).push(row);
  }
  const order = appliedReportFilters?.group === "priority" ? priorities :
    appliedReportFilters?.group === "status" ? ["In Progress"] : [];
  return [...grouped].sort(([a], [b]) => order.length ? order.indexOf(a) - order.indexOf(b) : a.localeCompare(b));
}

function renderReports() {
  buildReportFields();
  $("export-report").disabled = !report?.length;
  $("result-count").textContent = report ? `${report.length} pending tasks · ${report.filter(r => r.overdue).length} overdue` : "";
  if (!report?.length) {
    $("results").innerHTML = `<p class="empty">${report ? "No open items match this report." :
      "Choose one of four open-items reports and select Generate report. Closed tasks are excluded."}</p>`;
    return;
  }
  const groups = groupedReport();
  $("results").innerHTML = `<div class="report-summary">${groups.map(([name, rows]) =>
    `<div class="group-kpi"><small>${escapeHtml(name)}</small><strong>${rows.length}</strong><span>${rows.filter(r => r.overdue).length} overdue</span></div>`).join("")}</div>` +
    groups.map(([name, rows]) => `<section class="report-group"><h3>${escapeHtml(name)} <span>${rows.length} pending · ${rows.filter(r => r.overdue).length} overdue</span></h3>` +
      table(reportHeadings, rows.map(({actionId, values, overdue}) =>
        `<tr>${values.map((value, index) => index === 1 ?
          `<td><button class="action-link" data-action="${actionId}">${escapeHtml(value)}</button></td>` :
          `<td${index === 8 && overdue ? ' class="overdue-text"' : ""}>${escapeHtml(value || "—")}</td>`).join("")}</tr>`).join("")) + "</section>").join("");
}

async function loadAudit() {
  try {
    const response = await fetch("/api/audit");
    if (!response.ok) throw new Error("Audit history is unavailable.");
    auditData = await response.json();
    if (view === "audit" && workspace) renderAudit();
  } catch (e) {
    if (view === "audit") $("results").textContent = e.message;
  }
}
function auditDetails(raw) {
  if (!raw) return "—";
  try {
    const record = JSON.parse(raw);
    if (record && Object.prototype.hasOwnProperty.call(record, "role")) {
      const label = roleChoices.find(([value]) => value === record.role)?.[1];
      if (label) record.role = label;
      return JSON.stringify(record);
    }
  } catch {}
  return raw;
}
function renderAudit() {
  $("result-count").textContent = "Latest 500 per log";
  if (!auditData) { $("results").textContent = "Loading audit history…"; return; }
  const auth = auditData.auth;
  const changes = auditData.changes;
  $("results").innerHTML = '<h3 class="audit-heading">Authentication history</h3>' +
    (auth.length ? table(["Timestamp (UTC)", "Email / login", "Event", "Result"], auth.map(a =>
      `<tr><td>${escapeHtml(a.created_at)}</td><td>${escapeHtml(a.email || "Unknown")}</td><td>${escapeHtml(a.event)}</td><td>${escapeHtml(a.outcome)}</td></tr>`).join("")) : '<p class="empty">No authentication events yet.</p>') +
    '<h3 class="audit-heading">Record changes</h3>' +
    (changes.length ? table(["Timestamp (UTC)", "By", "Operation", "Record", "ID", "Details"], changes.map(a =>
      `<tr><td>${escapeHtml(a.created_at)}</td><td title="${escapeHtml(a.actor)}">${escapeHtml(a.actor_name || a.actor)}</td><td>${escapeHtml(a.operation)}</td><td>${escapeHtml(a.record_type === "employee" ? "User" : a.record_type)}</td><td>${a.record_id ?? "—"}</td><td><details><summary>View changes</summary><pre>${escapeHtml(auditDetails(a.before_json))}\n→\n${escapeHtml(auditDetails(a.after_json))}</pre></details></td></tr>`).join("")) : '<p class="empty">No record changes yet.</p>');
}

function csvCell(value) {
  const text = String(value);
  const safe = /^(?:[\s\uFEFF]*[=+@-]|[\t\r\n])/.test(text) ? "'" + text : text;
  return '"' + safe.replaceAll('"', '""') + '"';
}

function exportReport() {
  if (!report?.length) return;
  const rows = [["Group", ...reportHeadings, "Overdue", "Note history"],
    ...groupedReport().flatMap(([group, rows]) => rows.map(({values, notes, overdue}) => [group, ...values, overdue ? "Yes" : "No", notes]))];
  const csv = "\uFEFF" + rows.map((row) => row.map(csvCell).join(",")).join("\r\n");
  const url = URL.createObjectURL(new Blob([csv], {type:"text/csv;charset=utf-8"}));
  const download = document.createElement("a");
  download.href = url;
  download.download = `clearline-open-items-${appliedReportFilters?.group === "staff" ? "user" : (appliedReportFilters?.group || "client")}-${workspace.today}.csv`;
  download.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function selectField(name, label, values, selected) {
  return `<label>${label}<select name="${name}" required>${options(values.map((value) => [value, value]), selected)}</select></label>`;
}

function markRequiredFields(container) {
  for (const control of container.querySelectorAll("input[required], select[required], textarea[required]")) {
    const label = control.closest("label");
    if (!label || label.querySelector(".required-mark")) continue;
    const caption = document.createElement("span");
    const marker = document.createElement("span");
    marker.className = "required-mark";
    marker.setAttribute("aria-hidden", "true");
    marker.textContent = " *";
    while (label.firstChild && label.firstChild !== control) caption.append(label.firstChild);
    caption.append(marker);
    label.prepend(caption);
  }
}

function notesFields(action) {
  const entries = action?.history ?? [];
  const noteTime = new Intl.DateTimeFormat(undefined, {dateStyle:"medium", timeStyle:"medium"});
  return `${action ? `<section class="wide note-history" aria-label="Note history"><strong>Note history</strong>
    ${action.notes ? `<article><small>Previous note · timestamp unavailable</small><p>${escapeHtml(action.notes)}</p></article>` : ""}
    ${entries.map(({author, created_at, body}) => `<article><small>${escapeHtml(author)} ·
      <time datetime="${escapeHtml(created_at)}" title="${escapeHtml(created_at)}">${noteTime.format(new Date(created_at))}</time></small><p>${escapeHtml(body)}</p></article>`).join("")}
    ${!action.notes && !entries.length ? '<p class="account-help">No notes yet.</p>' : ""}</section>` : ""}
    <label class="wide">${action ? "Add note" : "Initial note"}<textarea name="note" rows="3" maxlength="4000"${action ? "" : " required"}></textarea></label>`;
}

function timelineMarkup(events) {
  const labels = {create:"Task created",update:"Task updated",unlink_owner:"Owner removed",
    unlink_client:"Client removed",status_migration:"Status migrated",delete:"Task deleted"};
  if (!events.length) return '<p class="account-help">No recorded changes yet. Events before audit tracking was introduced cannot be reconstructed.</p>';
  const formatter = new Intl.DateTimeFormat(undefined,{dateStyle:"medium",timeStyle:"medium"});
  return events.map(event => `<article class="timeline-event">
    <div class="timeline-header"><strong>${escapeHtml(labels[event.operation] || event.operation)}</strong>
      <time datetime="${escapeHtml(event.created_at)}" title="${escapeHtml(event.created_at)}">${escapeHtml(formatter.format(new Date(event.created_at)))}</time></div>
    <span class="timeline-actor" title="${escapeHtml(event.actor)}">By ${escapeHtml(event.actor_name || event.actor)}</span>
    ${event.changes.length ? `<dl>${event.changes.map(change=>`<div><dt>${escapeHtml(change.field)}</dt><dd>${change.from ? `<span class="previous-value">${escapeHtml(change.from)}</span><span aria-hidden="true"> → </span>` : ""}<strong>${escapeHtml(change.to)}</strong></dd></div>`).join("")}</dl>` : '<p class="account-help">Record saved; no tracked field changed.</p>'}
    </article>`).join("");
}

async function loadTaskHistory(id) {
  const panel = $("task-history-entries");
  if (!panel) return;
  try {
    const response=await fetch(`/api/task-history?id=${encodeURIComponent(id)}`);
    const data=await response.json();
    if (!response.ok) throw new Error(data.error || "Task history unavailable.");
    if (panel.isConnected && $("editor").open && editing?.id===id) panel.innerHTML=timelineMarkup(data.events);
  } catch (error) {
    if (panel.isConnected) panel.textContent=error.message;
  }
}

function openEditor(action, clientRecord) {
  resetTarget = undefined;
  profileEditing = false;
  roleEditing = false;
  accountPerson = undefined;
  deleting = undefined;
  editingClient = clientRecord;
  editing = action;
  const team = view === "team";
  const client = view === "clients";
  const settings = view === "settings";
  const employee = workspace.user.role === "employee";
  const readOnly = Boolean(action && !canEditTask(action));
  $("editor-title").textContent = team ? "Add team member" : client ? (clientRecord ? "Edit client" : "Add client") :
    settings ? "Edit workspace name" : action ? `${readOnly ? "View" : "Edit"} ${taskId(action)}` : "New action";
  $("save").textContent = team ? "Add member" : client ? "Save client" : settings ? "Save settings" : "Save action";
  $("delete-action").hidden = !action || workspace.user.role !== "administrator";
  $("save").hidden = readOnly;
  $("save").classList.remove("danger-fill");
  $("form-error").textContent = "";
  $("editor-fields").innerHTML = team ?
    `<div class="form-grid"><label class="wide">Full name<input name="name" maxlength="80" required autofocus></label>
      <label class="wide">Work email (login ID)<input name="email" type="email" maxlength="120" required autocomplete="email"></label>
      ${workspace.demo ? "" : `<label class="wide">Access level<select name="role" required>${options(roleChoices,"employee")}</select></label>`}
      </div><p class="account-help">The work email is mandatory and must be unique. A one-time invitation will be generated for the new user.</p>` :
    client ? `<div class="form-grid"><label class="wide">Client name<input name="name" maxlength="120" required autofocus value="${escapeHtml(clientRecord?.name)}"></label>
      <label>Type<select name="type" required>${options([["", "Select type"], ...workspace.clientTypes.map((type) => [type, type])], clientRecord?.type ?? "")}</select></label>
      <label>Location<input name="location" maxlength="120" required value="${escapeHtml(clientRecord?.location)}"></label></div>` :
    settings ? `<div class="form-grid"><label class="wide">Workspace name<input name="workspace name" maxlength="80" required autofocus value="${escapeHtml(workspace.workspaceName)}"></label></div>` :
    `<div class="form-grid">
      ${action ? `<div class="wide task-id">${escapeHtml(taskId(action))}</div>` : ""}
      <label class="wide">Action title<input name="title" maxlength="180" required autofocus value="${escapeHtml(action?.title)}"></label>
      ${selectField("program", "Program", programs, action?.program ?? programs[0])}
      <label>Owner<select name="owner"${!action || employee ? " required" : ""}>${ownerOptions(action && !employee ? "Unassigned" : "Select owner", action ? action.owner : workspace.user.person, true)}</select></label>
      <label>Due date<input type="date" name="due" required value="${action?.due ?? workspace.today}"></label>
      ${selectField("priority", "Criticality", priorities, action?.priority ?? "Medium")}
      ${selectField("status", "Status", workspace.user.role !== "administrator" && !action ? ["In Progress"] : workspace.statuses, action?.status ?? "In Progress")}
      <label>Client<select name="client"${action ? "" : " required"}>${clientOptions(action ? "No client" : "Select client", action?.client, true)}</select></label>
      <label class="wide">Category<select name="category" required>${options([["", "Select category"], ...workspace.categories.map((category) => [category, category])], action?.category ?? "")}</select></label>
      ${notesFields(action)}
      ${action ? '<section class="wide task-timeline" aria-label="Task audit trail"><h3>Task audit trail</h3><p class="account-help">Chronological changes, newest first. Timestamps shown in your local time.</p><div id="task-history-entries" aria-live="polite">Loading history…</div></section>' : ""}
    </div>`;
  if (readOnly) {
    const fields = $("editor-fields");
    fields.insertAdjacentHTML("afterbegin", '<p class="account-help">Read-only task. Only its assigned user while in progress, a Power user, or an Administrator can edit it.</p>');
    fields.querySelectorAll("input,select,textarea").forEach(control => {
      control.disabled = true;
      control.removeAttribute("autofocus");
    });
    fields.querySelector('[name="note"]')?.closest("label")?.remove();
  } else markRequiredFields($("editor-fields"));
  $("editor").showModal();
  if (action) loadTaskHistory(action.id);
}

function openAccount(id) {
  resetTarget = undefined;
  profileEditing = false;
  deleting = undefined;
  accountPerson = workspace.people.find((member) => member.id === id);
  $("editor-title").textContent = accountPerson.username ? "Reissue registration invitation" : "Authorise user sign-up";
  $("editor-fields").innerHTML = `<div class="form-grid"><label class="wide">Work email
    <input name="username" type="email" maxlength="120" value="${escapeHtml(accountPerson.email || "")}" required autofocus></label>
    <label class="wide">Access level<select name="role" required>
      ${options(roleChoices, accountPerson.role)}</select></label></div>
    <p class="account-help">${escapeHtml(accountPerson.name)} must use this email and the one-time invitation code to sign up. The code expires after 7 days.${accountPerson.username ? " Reissuing revokes the existing session and login until registration is completed." : ""}</p>`;
  $("save").textContent = "Generate invitation code";
  $("save").hidden = false;
  $("save").classList.remove("danger-fill");
  $("delete-action").hidden = true;
  $("form-error").textContent = "";
  markRequiredFields($("editor-fields"));
  $("editor").showModal();
}

function openRole(id) {
  resetTarget=undefined; profileEditing=false; deleting=undefined; roleEditing=true;
  accountPerson=workspace.people.find(member => member.id === id);
  $("editor-title").textContent="Change access level";
  $("editor-fields").innerHTML=`<p>${escapeHtml(accountPerson.name)} · ${escapeHtml(accountPerson.email)}</p>
    <div class="form-grid"><label class="wide">Access level<select name="role" required>${options(roleChoices, accountPerson.role)}</select></label></div>
    <p class="account-help">The user will sign in again with their existing password. The change is recorded in the audit log.</p>`;
  $("save").textContent="Save access level"; $("save").hidden=false;
  $("save").classList.remove("danger-fill"); $("delete-action").hidden=true; $("form-error").textContent="";
  markRequiredFields($("editor-fields")); $("editor").showModal();
}

function openResetAccount(email) {
  resetTarget=email; accountPerson=undefined; deleting=undefined; profileEditing=false;
  $("editor-title").textContent="Issue password reset code";
  $("editor-fields").innerHTML=`<p>Confirm the identity of the account holder before issuing a reset code for <strong>${escapeHtml(email)}</strong>.</p><p class="account-help">Share the one-time code privately. It expires in 30 minutes. The user selects Forgot password → I have a reset code.</p>`;
  $("save").textContent="Generate reset code"; $("save").hidden=false;
  $("save").classList.remove("danger-fill"); $("delete-action").hidden=true; $("form-error").textContent="";
  $("editor").showModal();
}

function openProfile() {
  profileEditing=true; resetTarget=undefined; deleting=undefined; accountPerson=undefined;
  $("editor-title").textContent="Your display name";
  $("editor-fields").innerHTML=`<div class="form-grid"><label class="wide">Full name<input name="name" maxlength="80" required value="${escapeHtml(workspace.user.name || "")}"></label></div><p class="account-help">Your login email remains unchanged.</p>`;
  $("save").textContent="Save name"; $("save").hidden=false;
  $("save").classList.remove("danger-fill"); $("delete-action").hidden=true; $("form-error").textContent="";
  markRequiredFields($("editor-fields")); $("editor").showModal();
}

function confirmDelete(kind, id) {
  resetTarget=undefined; profileEditing=false;
  const details = {
    action: ["action", editing?.title, "This action will be permanently deleted."],
    client: ["client", clientName(id), "Linked tasks will stay in the register with their client cleared."],
    person: ["user", workspace.people.find((member) => member.id === id)?.name,
      "Their login will be removed and their tasks will become unassigned."],
    account: ["login", workspace.setupAccounts.find((account) => account.id === id)?.username,
      "This login and its active sessions will be removed."]
  };
  const [label, name, description] = details[kind];
  deleting = {kind, id, revision: kind === "action" ? editing.revision : undefined};
  accountPerson = undefined;
  $("editor-title").textContent = `Delete ${label}?`;
  $("editor-fields").innerHTML = `<p class="account-help"><strong>${escapeHtml(name)}</strong></p><p>${description}</p>`;
  $("form-error").textContent = "";
  $("delete-action").hidden = true;
  $("save").textContent = `Delete ${label}`;
  $("save").hidden = false;
  $("save").classList.add("danger-fill");
  if (!$("editor").open) $("editor").showModal();
  document.querySelector(".cancel").focus();
}

function authScreen(mode, message = "", email = "", positive = false) {
  authMode = mode;
  const login = mode === "login";
  const signup = mode === "signup";
  const forgot = mode === "forgot";
  const reset = mode === "reset";
  const required = mode === "temporary";
  const quickSignIn = login && pilot;
  if ($("editor").open) $("editor").close();
  document.querySelector(".layout").hidden = true;
  $("auth-page").hidden = false;
  $("auth-title").textContent = login ? "Sign in" : signup ? "Create your account" :
    forgot ? "Forgot password" : reset ? "Set a new password" : "Change password";
  $("auth-description").textContent = quickSignIn ? "Choose a role or use an authorised invitation." :
    login ? "Open your secure local compliance workspace." : signup ?
    "Use the work email and one-time invitation code provided by your administrator." :
    forgot ? "Enter your registered work email. Your administrator can issue a recovery code after verifying your identity." :
    reset ? "Enter your work email, the one-time code from your administrator and a new password." :
    required ? "Choose a new password to activate your account." : "Choose a password with at least 15 characters.";
  const emailField=`<label class="wide">Work email<input name="username" type="email" autocomplete="username" maxlength="120" value="${escapeHtml(email)}" required></label>`;
  const newPasswordFields='<label class="wide">New password (15+ characters)<input name="password" type="password" autocomplete="new-password" minlength="15" maxlength="128" required></label><label class="wide">Confirm password<input name="confirm" type="password" autocomplete="new-password" minlength="15" maxlength="128" required></label>';
  $("auth-fields").innerHTML = login ? emailField + '<label class="wide">Password<input name="password" type="password" autocomplete="current-password" maxlength="128" required></label>' :
    signup ? emailField + '<label class="wide">Invitation code<input name="code" autocomplete="off" maxlength="128" required></label>'+newPasswordFields :
    forgot ? emailField :
    reset ? emailField+'<label class="wide">One-time reset code<input name="code" autocomplete="off" maxlength="128" required></label>'+newPasswordFields :
    `<label class="wide">${required ? "Temporary" : "Current"} password<input name="current password" type="password" autocomplete="current-password" maxlength="128" required></label><label class="wide">New password<input name="password" type="password" autocomplete="new-password" minlength="15" maxlength="128" required></label>`;
  markRequiredFields($("auth-fields"));
  $("auth-error").textContent = message;
  $("auth-error").classList.toggle("auth-notice", positive);
  $("pilot-signin").hidden = !quickSignIn;
  $("auth-fields").hidden = false;
  $("auth-footer").hidden = false;
  $("auth-cancel").hidden = login || signup || forgot || reset;
  $("auth-cancel").textContent = required ? "Sign out" : "Cancel";
  $("auth-submit").textContent = login ? "Sign in" : signup ? "Sign up" : forgot ? "Request reset code" : "Save password";
  $("auth-switch").hidden = !(login || signup || forgot || reset);
  $("auth-switch").textContent = login ? "Have an invitation? Sign up" : "Back to sign in";
  $("auth-forgot").hidden = !login;
  $("auth-reset").hidden = !forgot;
  $("auth-fields").querySelector("input").focus();
}

async function post(route, data) {
  const response = await fetch(`/api/${route}`, {
    method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(data)
  });
  const result = await response.json();
  if (!response.ok) {
    if (response.status === 401 && !["login","signup","forgot-password","reset-password"].includes(route)) {
      updateSignedOut(result.error);
    }
    throw new Error(result.error || "Could not save changes.");
  }
  return result;
}

async function load() {
  const response = await fetch("/api/workspace");
  if (response.status === 401) {
    const result = await response.json();
    pilot = Boolean(result.pilot);
    updateSignedOut();
    return;
  }
  if (!response.ok) throw new Error("The workspace could not be loaded. Refresh to try again.");
  workspace = await response.json();
  if (workspace.user.temporary) {
    authScreen("temporary");
    return;
  }
  if (workspace.user.role !== "administrator" && ["team","clients","settings","audit"].includes(view)) view = "overview";
  $("auth-page").hidden = true;
  document.querySelector(".layout").hidden = false;
  if (view === "reports" && appliedReportFilters) report = reportRows(appliedReportFilters);
  render();
}

async function save(event) {
  event.preventDefault();
  const team = view === "team";
  const client = view === "clients";
  const settings = view === "settings";
  if ($("save").hidden || (editing && !canEditTask(editing))) return;
  const data = Object.fromEntries(new FormData(event.currentTarget));
  if (resetTarget) {
    data.username = resetTarget;
  } else if (profileEditing) {
    // The name field is the only editable profile value.
  } else if (accountPerson) {
    data.person = accountPerson.id;
  } else if (client && editingClient) {
    data.id = editingClient.id;
  } else if (!team && !client && !settings && !deleting) {
    data.id = editing?.id ?? null;
    data.revision = editing?.revision;
    if ("owner" in data) data.owner = data.owner ? Number(data.owner) : null;
    if ("client" in data) data.client = data.client ? Number(data.client) : null;
  }
  $("save").disabled = true;
  $("form-error").textContent = "";
  try {
    const route = resetTarget ? "issue-reset" : profileEditing ? "profile" : deleting ? "delete" : roleEditing ? "role" : accountPerson ? "accounts" : team ? "people" :
      client ? "clients" : settings ? "settings" : "actions";
    const result = await post(route, deleting ?? data);
    if (resetTarget) {
      $("editor-title").textContent="Password reset code ready";
      $("editor-fields").innerHTML=`<div class="form-grid"><label class="wide">One-time reset code<input class="temp-password" readonly value="${escapeHtml(result.resetCode)}"></label></div><p class="account-help">Share privately with ${escapeHtml(resetTarget)}. Code expires in 30 minutes. It is shown once. The user enters it on the password reset screen.</p>`;
      $("save").hidden=true; $("editor-fields").querySelector("input").select();
      await load(); return;
    }
    if (result.invitationCode) {
      const personName = accountPerson?.name || data.name;
      const personEmail = data.username || data.email;
      $("editor-title").textContent = "Invitation code ready";
      $("editor-fields").innerHTML = `<div class="form-grid"><label class="wide">One-time invitation code
        <input class="temp-password" readonly value="${escapeHtml(result.invitationCode)}"></label></div>
        <p class="account-help">Share the code privately with ${escapeHtml(personName)} (${escapeHtml(personEmail)}). They must select Sign up. The code is shown once and expires in 7 days.</p>`;
      $("save").hidden = true;
      $("editor-fields").querySelector("input").select();
      await load();
      return;
    }
    $("editor").close();
    $("toast").textContent = route === "profile" ? "Display name updated." : route === "role" ? "Access level updated." : route === "delete" ? "Record deleted." : team ? "Team member added." :
      client ? "Client saved." : settings ? "Settings saved." : `${result.task_id || "Action"} saved.`;
    try {
      await load();
    } catch {
      $("toast").textContent = "Saved. Refresh the page to see your changes.";
    }
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { $("toast").textContent = ""; }, 4500);
  } catch (error) {
    $("form-error").textContent = error.message;
  } finally {
    $("save").disabled = false;
  }
}

document.querySelectorAll("[data-view]").forEach((button) => button.addEventListener("click", () => {
  if (workspace) updateView(button.dataset.view);
}));
filters.forEach((id) => $(id).addEventListener(id === "search" ? "input" : "change", () => {
  if (workspace) renderActions();
}));
$("summary").addEventListener("click", (event) => {
  const button = event.target.closest("[data-metric]");
  if (!button) return;
  metric = metric === button.dataset.metric ? "" : button.dataset.metric;
  $("summary").querySelectorAll("[data-metric]").forEach((item) => {
    item.setAttribute("aria-pressed", String(item.dataset.metric === metric));
  });
  renderActions();
});
$("results").addEventListener("click", (event) => {
  const action = event.target.closest("[data-action]");
  const member = event.target.closest("[data-member]");
  const account = event.target.closest("[data-account]");
  const role = event.target.closest("[data-role]");
  const reset = event.target.closest("[data-reset-email]");
  const client = event.target.closest("[data-client]");
  const editClient = event.target.closest("[data-edit-client]");
  const remove = event.target.closest("[data-delete]");
  if (account) openAccount(Number(account.dataset.account));
  if (role) openRole(Number(role.dataset.role));
  if (reset) openResetAccount(reset.dataset.resetEmail);
  if (remove) confirmDelete(remove.dataset.delete, Number(remove.dataset.id));
  if (editClient) openEditor(undefined, workspace.clients.find(({id}) => id === Number(editClient.dataset.editClient)));
  if (action) openEditor(workspace.actions.find(({id}) => id === Number(action.dataset.action)));
  if (member) {
    updateView("actions");
    $("owner").value = member.dataset.member;
    renderActions();
  }
  if (client) {
    updateView("actions");
    $("client").value = client.dataset.client;
    renderActions();
  }
});
$("create").addEventListener("click", () => { if (workspace) openEditor(); });
$("toggle-view").addEventListener("click", () => {
  if (!workspace) return;
  view = view === "board" ? "actions" : "board";
  metric = "";
  render();
});
document.querySelectorAll(".close, .cancel").forEach((button) => {
  button.addEventListener("click", () => $("editor").close());
});
$("editor-form").addEventListener("submit", save);
$("pilot-signin").addEventListener("click", async (event) => {
  const button = event.target.closest("[data-pilot]");
  if (!button) return;
  const buttons = $("pilot-signin").querySelectorAll("button");
  buttons.forEach((item) => { item.disabled = true; });
  try {
    await post("pilot-login", {username: button.dataset.pilot});
    await load();
  } catch (error) {
    $("auth-error").textContent = error.message;
  } finally {
    buttons.forEach((item) => { item.disabled = false; });
  }
});
$("delete-action").addEventListener("click", () => confirmDelete("action", editing.id));
$("editor").addEventListener("close", () => {
  $("editor-fields").textContent = "";
  accountPerson = undefined; resetTarget=undefined; profileEditing=false; roleEditing=false; editing=undefined;
});
$("auth-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const login = authMode === "login";
  const signup = authMode === "signup";
  const forgot = authMode === "forgot";
  const reset = authMode === "reset";
  $("auth-submit").disabled = true;
  $("auth-error").textContent = "";
  $("auth-error").classList.remove("auth-notice");
  try {
    const data=Object.fromEntries(new FormData(event.currentTarget));
    await post(login ? "login" : signup ? "signup" : forgot ? "forgot-password" : reset ? "reset-password" : "password",data);
    if (login) await load();
    else if (forgot) authScreen("reset","If the email is registered, the request is recorded. Contact your administrator for a code.",data.username,true);
    else updateSignedOut(signup ? "Account created. Sign in with your email and password." : "Password saved. Sign in with your new password.",true);
  } catch (error) {
    $("auth-error").textContent = error.message;
  } finally {
    $("auth-submit").disabled = false;
  }
});
async function logout() {
  try {
    await post("logout", {});
    updateSignedOut();
  } catch (error) {
    if (workspace) $("toast").textContent = error.message;
  }
}
function updateSignedOut(message,positive=false) {
  workspace = undefined;
  view = "overview";
  metric = "";
  report = undefined;
  appliedReportFilters = undefined;
  auditData = undefined;
  $("report-fields").textContent = "";
  $("report-error").textContent = "";
  filters.forEach((id) => { $(id).value = ""; });
  $("results").textContent = "";
  $("summary").textContent = "";
  $("auth-fields").textContent = "";
  authScreen("login", message,"",positive);
}
$("logout").addEventListener("click", logout);
$("auth-switch").addEventListener("click", () => authScreen(authMode === "login" ? "signup" : "login"));
$("auth-forgot").addEventListener("click", () => authScreen("forgot","",$("auth-fields").querySelector('[name="username"]')?.value || ""));
$("auth-reset").addEventListener("click", () => authScreen("reset","",$("auth-fields").querySelector('[name="username"]')?.value || ""));
$("edit-profile").addEventListener("click",openProfile);
$("report-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const criteria = Object.fromEntries(new FormData(event.currentTarget));
  if (criteria.from && criteria.through && criteria.from > criteria.through) {
    $("report-error").textContent = "Due through must be on or after Due from.";
    return;
  }
  $("report-error").textContent = "";
  try {
    await load();
    if (view !== "reports" || !workspace || workspace.user.temporary) return;
    const current = Object.fromEntries(new FormData($("report-form")));
    if (Object.keys(criteria).some((key) => criteria[key] !== current[key])) {
      $("report-error").textContent = "The available filters changed. Check your selections and generate the report again.";
      return;
    }
    appliedReportFilters = criteria;
    report = reportRows(criteria);
    renderReports();
  } catch (error) {
    $("report-error").textContent = error.message;
  }
});
$("report-form").addEventListener("input", () => {
  $("report-error").textContent = "";
  if (report) {
    report = undefined;
    appliedReportFilters = undefined;
    $("export-report").disabled = true;
    $("result-count").textContent = "";
    $("results").innerHTML = '<p class="empty">Filters changed. Generate the report to see the new results.</p>';
  }
});
$("reset-report").addEventListener("click", () => {
  $("report-form").reset();
  $("report-error").textContent = "";
  report = undefined;
  appliedReportFilters = undefined;
  renderReports();
});
$("export-report").addEventListener("click", exportReport);
$("change-password").addEventListener("click", () => authScreen("password"));
$("auth-cancel").addEventListener("click", () => {
  if (authMode === "temporary") logout();
  else {
    $("auth-page").hidden = true;
    $("auth-fields").textContent = "";
    document.querySelector(".layout").hidden = false;
  }
});
load().catch((error) => { authScreen("login", error.message); });
