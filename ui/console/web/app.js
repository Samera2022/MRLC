"use strict";
const $ = (id) => document.getElementById(id);
const sections = [
  ["conversation", "项目群聊", "messages-square"],
  ["roles", "项目角色", "users-round"],
  ["projects", "项目", "folder"], ["overview", "总览", "layout-dashboard"],
  ["tasks", "任务", "list-todo"], ["sessions", "会话", "messages-square"],
  ["scheduler", "调度", "layers"], ["issues", "待决策", "circle-help"],
  ["decisions", "决策记录", "book-check"], ["delegations", "Review", "git-pull-request"],
  ["frontier", "Frontier", "orbit"], ["candidates", "A2CM", "brain"],
  ["artifacts", "交付物", "package"], ["memory", "Memory", "database"],
  ["usage", "预算与用量", "chart-no-axes-combined"],
  ["evidence", "证据链", "git-commit-horizontal"],
  ["audit", "审计", "shield-check"], ["events", "Debug Trace", "activity"],
  ["operations", "运维", "wrench"], ["admin", "管理", "settings"],
];
// Level 1 (left rail): four always-visible pins, then collapsible groups that keep the
// project-scoped work apart from workspace-wide governance. Only one group is expanded at a
// time and the group owning the active section opens automatically.
const pinnedSections = ["conversation", "overview", "tasks", "issues"];
const navGroups = [
  ["项目工作", ["roles", "sessions", "scheduler", "artifacts"]],
  ["项目认知", ["memory", "candidates", "delegations", "frontier"]],
  ["工作区", ["projects", "evidence"]],
  ["运营与审计", ["usage", "audit", "events", "operations", "admin"]],
];
const sectionGroups = navGroups;
const projectSectionGroups = navGroups.filter(([name]) => name === "项目工作" || name === "项目认知");
const NAV_GROUPS_KEY = "mrlc.nav.groups";
const NAV_OPEN_KEY = "mrlc.nav.open";
const NAV_STATE_KEY = "mrlc.nav.state";
function navGroupOf(key) { const group = navGroups.find(item => item[1].includes(key)); return group ? group[0] : null; }
// Only a project-scoped section has a level-2 subnav guaranteeing reachability, so only
// its group is forced open. Locking a workspace group would pin the default "projects"
// section and make every other group appear unresponsive.
function requiredNavGroup() {
  if (!state.project) return null;
  const projectSections = projectSectionGroups.flatMap(([, keys]) => keys);
  return projectSections.includes(state.section) ? navGroupOf(state.section) : null;
}
// The explicit choice the user made in this session, if any. It outranks the required group:
// the project subnav keeps the active section reachable, so opening another group must not be
// silently reverted on the next render.
function effectiveNavGroup() {
  const stored = loadOpenGroup();
  if (stored !== null) return stored;
  return requiredNavGroup();
}
// Legacy: older builds stored a map of open groups. Only its shape is migrated so the two
// representations cannot drift; the canonical value is the single open group name.
function loadNavGroups() {
  try { const raw = localStorage.getItem(NAV_GROUPS_KEY); return raw ? JSON.parse(raw) : {}; } catch (error) { return {}; }
}
function loadOpenGroup() {
  try {
    const stored = localStorage.getItem(NAV_OPEN_KEY);
    if (stored !== null) return stored === "none" ? null : stored;
    const legacy = loadNavGroups();
    return Object.keys(legacy).find(name => legacy[name]) || null;
  } catch (error) { return null; }
}
function loadPinned() {
  try {
    const raw = localStorage.getItem(NAV_STATE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed.pinned) ? parsed.pinned.filter(key => pinnedSections.includes(key)) : null;
  } catch (error) { return null; }
}
function savePinned(pinned) {
  try { localStorage.setItem(NAV_STATE_KEY, JSON.stringify({pinned})); } catch (error) { /* storage unavailable */ }
}
function openNavGroup(name) {
  try { localStorage.setItem(NAV_OPEN_KEY, name ? name : "none"); } catch (error) { /* storage unavailable */ }
  renderNavigation();
}
function toggleNavGroup(name) {
  // A group owning a project-scoped active section is the default and cannot be left closed
  // unless the user opens something else; clicking it keeps the rail on that context.
  if (name === requiredNavGroup() && loadOpenGroup() === null) return;
  const current = effectiveNavGroup();
  openNavGroup(current === name ? null : name);
}
function pinnedNow() {
  return loadPinned() || pinnedSections;
}
function togglePinnedNav(key) {
  const pinned = pinnedNow();
  if (!pinned.includes(key)) { savePinned([...pinned, key]); } else { savePinned(pinned.filter(item => item !== key)); }
  renderNavigation();
}
const state = { me: null, snapshot: null, project: "", section: "projects", filter: "", online: false,
  navGroups: loadNavGroups(), navOpen: loadOpenGroup(),
  stream: null, epoch: 0, pending: null, editor: null, loading: false, lastFocus: null,
  resources: null, reference: null, cursor: 0, debug: false, selected: null, selectedRole: null };
const labels = { CREATED: "待规划", RUNNABLE: "就绪", RUNNING: "执行中", BLOCKED: "阻塞", COMPLETED: "执行完成",
  ACTIVE: "活动", PARKED: "已停泊", NONE: "资源状态未确认", UNKNOWN: "未知", WAIT_OWNER_REVIEW: "待审查", ACCEPTED: "已接受", OPEN: "待处理", RESOLVED: "已解决",
  CHILD_QUEUED: "Child 排队", CANCEL_REQUESTED: "已请求取消", CANCELLED: "已取消", CHILD_RUNNING: "Child 执行中", CANDIDATE: "待审查候选", DEFERRED: "已延期", PROMOTED: "已提升", REJECTED: "已拒绝" };
const schemas = {
  projects: [["name", "项目"], ["project_id", "项目 ID"]],
  tasks: [["title", "任务"], ["task_state", "Task State"], ["block_reason", "阻塞原因"], ["task_id", "Task ID"]],
  sessions: [["role_id", "角色"], ["lifecycle", "Session Lifecycle"], ["slot_state", "Slot State"], ["application_id", "产品线"]],
  scheduler: [["session_id", "Session"], ["task_state", "Task State"], ["slot_state", "Slot State"], ["priority", "优先级"]],
  issues: [["title", "问题"], ["status", "状态"], ["decision_owner", "决策者"], ["blocking", "影响"]],
  decisions: [["title", "决策"], ["authority", "决策者"], ["risk", "风险"], ["rationale", "原因"]],
  delegations: [["relation_id", "委派"], ["state", "Review 状态"], ["owner_session_id", "Owner"], ["return_contract", "返回合同"]],
  frontier: [["request_id", "调用"], ["mode", "模式"], ["review_state", "Review"], ["budget_used", "预算用量"]],
  delegate_runs: [["request_id", "委派执行"], ["state", "执行状态"], ["branch", "分支"], ["commit_sha", "提交"]],
  candidates: [["candidate_id", "候选"], ["status", "状态"], ["confidence", "置信度"]],
  artifacts: [["artifact_id", "交付物"], ["media_type", "类型"], ["content_hash", "校验"]],
  memory: [["memory_id", "记忆"], ["kind", "类型"], ["content", "内容"]],
  audit: [["action", "动作"], ["result", "授权结果"], ["actor_id", "操作者"], ["reason", "原因"]],
  events: [["event_type", "事件"], ["sequence", "Sequence"], ["actor_id", "操作者"], ["occurred_at", "时间"]],
  usage: [["invocation_id", "调用"], ["status", "状态"], ["mode", "模式"], ["usage_json", "用量"]],
  operations: [["job_id", "作业"], ["kind", "操作"], ["state", "状态"], ["result", "结果"]],
};
const editors = {
  send_message: {title:"发送项目消息", label:"消息内容", main:"content", fields:[]},
  create_project: {title:"新建项目", label:"项目名称", main:"name", fields:[]},
  create_task: {title:"新建任务", label:"任务标题", main:"title", fields:[]},
  create_session: {title:"新建会话", label:"角色 ID", main:"role_id", fields:[["application_id","产品线","select",["dev","a2cm"]]]},
  answer_issue: {title:"回答问题", label:"决策与原因", main:"rationale", fields:[]},
  change_priority: {title:"调整优先级", label:"调整原因", main:"rationale", fields:[["priority","优先级","number"]]},
  review_delegation: {title:"审查结果", label:"审查意见", main:"rationale", fields:[["decision","审查结论","select",["REWORK","ACCEPT"]]]},
  review_candidate: {title:"A2CM Promotion Review · Primary", label:"审查理由", main:"rationale",
                     fields:[["decision","审查结论","select",["DEFER","REJECT","PROMOTE"]],["policy_version","Policy 版本","text"],
                             ["counterevidence","反证（每行一条，可留空）","lines"],["uncertainty","不确定性（每行一条，可留空）","lines"]]},
  cancel_child: {title:"取消 Child 执行", label:"取消原因", main:"rationale", fields:[]},
  export_audit: {title:"导出审计", label:"导出原因", main:"rationale", fields:[]},
  export_evidence: {title:"导出证据", label:"导出原因", main:"rationale", fields:[]},
  create_backup: {title:"备份 Infra · R3", label:"授权原因", main:"rationale", fields:[["confirmation","复述目标：infra","text"]]},
  restore_drill: {title:"恢复到新实例 · R3", label:"授权原因", main:"rationale", fields:[["confirmation","复述备份作业 ID","text"]]},
  frontier_consult: {title:"Frontier CONSULT · 只读咨询", label:"咨询能力", main:"capability",
                     fields:[["parent_task_id","关联任务 ID","text"],["owner_session_id","Owner Session ID","text"],
                             ["budget","预算上限","number"]],
                      bounds:{min:1, max:1000, initial:200}},
  frontier_delegate: {title:"Frontier DELEGATE · R3 委派执行", label:"委派原因", main:"rationale",
                      fields:[["capability","能力","text"],["objective","任务目标","text"],
                              ["acceptance_commands","验收命令（每行一条）","lines"],
                              ["owner_session_id","Owner Session ID","text"],["budget","预算上限（tokens）","number"],
                              ["confirmation","复述父任务 ID","text"]],
                      bounds:{min:1, max:1000, initial:500}},
};
function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}
function icon(name) { const node = el("i"); node.dataset.lucide = name; return node; }
function icons() { if (window.lucide) window.lucide.createIcons(); }
async function api(path, body) {
  const response = await fetch(path, { credentials: "same-origin", cache: "no-store",
    method: body === undefined ? "GET" : "POST", headers: body === undefined ? {} : {
      "Content-Type": "application/json", "X-CSRF-Token": state.me?.csrf || "" },
    body: body === undefined ? undefined : JSON.stringify(body) });
  const data = await response.json();
  if (response.status === 401) { logoutLocal(); throw new Error("身份已过期，请重新登录"); }
  if (!response.ok) { const error = new Error(data.error || "请求失败"); error.status = response.status; throw error; }
  return data;
}
function notice(text) { $("notice").textContent = text; $("notice").hidden = !text; }
function connected(value) {
  state.online = value;
  $("connection").textContent = value ? "已同步" : "离线 · 只读";
  $("connection").className = "connection " + (value ? "online" : "offline");
  // The connection banner is aria-live: assistive technology must hear offline/online
  // transitions because every write path is disabled while offline.
  $("connection").setAttribute("aria-busy", "false");
  $("create").disabled = !value;
  $("submit-editor").disabled = !value || !!state.pending;
  $("send-message").disabled = !value || !!state.pending || !state.me?.authority.includes("conversation.send");
}
function route() {
  const params = new URLSearchParams(location.hash.slice(1));
  state.project = params.get("project") || "";
  state.section = sections.some(s => s[0] === params.get("view")) ? params.get("view") : "projects";
  state.filter = params.get("filter") || "";
  $("filter").value = state.filter;
  $("inspector").hidden = true;
  state.resources = null;
  state.reference = null;
  $("message-input").value = "";
  refresh(true);
}
function navigate(section, project = state.project) {
  const params = new URLSearchParams();
  if (project) params.set("project", project);
  params.set("view", section);
  location.hash = params.toString();
  $("sidebar").classList.remove("open");
}
function renderPalette(query = "") {
  const target = $("palette-results"); target.replaceChildren();
  const needle = query.trim().toLocaleLowerCase();
  for (const [key, label, symbol] of sections.filter(item => !needle || item[1].toLocaleLowerCase().includes(needle) || key.includes(needle))) {
    const button = el("button", label, "palette-item"); button.type = "button"; button.append(icon(symbol));
    button.onclick = () => { $("palette").close(); navigate(key); };
    target.append(button);
  }
}
async function refresh(reconnect = false) {
  if (!state.me) return;
  const epoch = ++state.epoch;
  if (reconnect && state.stream) { state.stream.close(); state.stream = null; }
  try {
    connected(false);
    const snapshot = await api("/api/snapshot" + (state.project ? "?project_id=" + encodeURIComponent(state.project) : ""));
    if (epoch !== state.epoch) return;
    state.snapshot = snapshot;
    state.cursor = snapshot.cursor;
    connected(true);
    $("sync-time").textContent = "同步于 " + new Date(snapshot.server_time).toLocaleTimeString();
    if (!state.pending) notice("");
    render();
    if (!state.stream) subscribe();
    loadResources();
  } catch (error) {
    if (epoch !== state.epoch) return;
    connected(false); notice("同步失败：" + error.message + "。保留的快照不可用于写入。");
    // Never show another project's stale data after navigation.
    if (state.snapshot?.project_id !== (state.project || null)) { state.snapshot = null; render(); }
  }
}
function subscribe() {
  state.stream = new EventSource("/api/stream" + (state.project ? "?project_id=" + encodeURIComponent(state.project) + "&after=" + state.cursor : ""));
  state.stream.addEventListener("domain", event => {
    const data = JSON.parse(event.data);
    if (data.sequence <= state.cursor) return;
    if (data.sequence !== state.cursor + 1) { refresh(true); return; }
    state.cursor = data.sequence;
    refresh();
  });
  state.stream.addEventListener("change", event => {
    const change = JSON.parse(event.data);
    if (change.revision !== state.snapshot?.revision) refresh();
  });
  state.stream.onerror = () => connected(false);
  state.stream.onopen = () => { if (!state.online) refresh(); };
}
// Level 2 navigation: inside a project, the project-scoped sections are always one tap away
// regardless of where level 1 happens to be pointing. This is what keeps a section from being
// lost in a collapsed group.
function navItemButton(key, label, symbol, extraClass = "") {
  const button = el("button", undefined, "nav-item" + (extraClass ? " " + extraClass : "") + (state.section === key ? " active" : ""));
  button.type = "button";
  if (state.section === key) button.setAttribute("aria-current", "page");
  button.append(icon(symbol), el("span", label));
  button.onclick = () => navigate(key);
  return button;
}
function renderNavigation() {
  const navigation = $("navigation");
  navigation.replaceChildren();
  const byKey = new Map(sections.map(section => [section[0], section]));
  const pinned = pinnedNow();
  for (const key of pinned) {
    const section = byKey.get(key);
    if (section) navigation.append(navItemButton(...section, "nav-pinned"));
  }
  const groups = navGroups;
  const openGroup = effectiveNavGroup();
  const activeGroup = requiredNavGroup();
  for (const [name, keys] of groups) {
    const group = el("div", undefined, "nav-group");
    const header = el("button", undefined, "nav-group-header");
    header.type = "button";
    const isOpen = openGroup === name;
    const locked = activeGroup === name;
    header.setAttribute("aria-expanded", isOpen ? "true" : "false");
    header.setAttribute("aria-disabled", locked ? "true" : "false");
    // Lets tests (and assistive tooling) find the group that owns a given section key.
    header.dataset.owns = " " + keys.join(" ") + " ";
    header.append(icon(isOpen ? "chevron-down" : "chevron-right"), el("span", name));
    if (keys.every(key => pinned.includes(key))) header.append(el("span", "已置顶", "nav-badge"));
    header.onclick = () => toggleNavGroup(name);
    group.append(header);
    const list = el("div", undefined, "nav-group-items");
    list.hidden = !isOpen;
    for (const key of keys) {
      const section = byKey.get(key); if (!section) continue;
      // The row is a <button>, so the pin must be a sibling, never a child: any control nested
      // inside another button leaks its label into the row's accessible name and produces
      // invalid HTML. A row wrapper keeps the visual grouping without nesting interactives.
      const row = el("div", undefined, "nav-group-row");
      const item = navItemButton(...section, "nav-group-item");
      const pin = el("button", undefined, "nav-pin");
      pin.type = "button";
      pin.setAttribute("aria-label", (pinned.includes(key) ? "取消置顶 " : "置顶 ") + section[1]);
      pin.title = pin.getAttribute("aria-label");
      pin.append(icon(pinned.includes(key) ? "pin-off" : "pin"));
      pin.onclick = event => { event.preventDefault(); event.stopPropagation(); togglePinnedNav(key); };
      row.append(item, pin);
      list.append(row);
    }
    group.append(list);
    navigation.append(group);
  }
  $("bottom-nav").replaceChildren();
  for (const key of ["conversation", "scheduler", "issues", "tasks", "more"]) {
    const section = sections.find(s => s[0] === key) || ["more", "更多", "menu"];
    const button = el("button", undefined, state.section === key ? "active" : "");
    button.append(icon(section[2]), el("span", section[1]));
    button.onclick = () => key === "more" ? $("sidebar").classList.toggle("open") : navigate(key);
    $("bottom-nav").append(button);
  }
  // renderNavigation() rebuilds the rail with fresh <i data-lucide> placeholders. Toggling a
  // group calls this directly (not through render()), so without re-running lucide here the
  // rebuilt icons would never become SVG and every icon in the rail would disappear.
  icons();
}
// Spec 2.3: each page keeps at most one primary action, and it belongs in the page heading
// next to the title — never drifting into the detail area. Only actions the backend actually
// supports and the identity is authorised for are shown.
function renderPrimaryAction(snapshot) {
  const button = $("create");
  const authority = state.me?.authority || [];
  const candidates = {
    projects: ["project.create", "新建项目", () => edit("create_project")],
    tasks: ["task.create", "新建任务", () => edit("create_task")],
    sessions: ["session.create", "新建会话", () => edit("create_session")],
    roles: ["role.configure", "新增自定义角色", () => openRoleEditor(null)],
  };
  const spec = state.project || ["projects", "admin", "operations"].includes(state.section) ? candidates[state.section] : null;
  if (!spec || !authority.includes(spec[0]) || !state.online) { button.hidden = true; button.onclick = null; return; }
  button.hidden = false;
  button.disabled = !state.online;
  button.title = "";
  const label = button.querySelector("span") || button.appendChild(el("span"));
  label.textContent = spec[1];
  button.onclick = spec[2];
}
function render() {
  renderNavigation();
  const snapshot = state.snapshot;
  $("page-title").textContent = sections.find(s => s[0] === state.section)[1];
  $("breadcrumb").textContent = snapshot?.project?.name || "WORKSPACE";
  const select = $("project-select"); select.replaceChildren(new Option("所有项目", ""));
  for (const project of snapshot?.projects || []) select.add(new Option(project.name, project.project_id));
  select.value = state.project;
  renderPrimaryAction(snapshot);
  // The composer is a persistent element moved into the chat column, not recreated per render.
  // Park it back on <body> before wiping #content so the swap cannot delete it (and its listeners).
  const composer = $("message-form");
  document.body.append(composer);
  $("content").replaceChildren();
  composer.hidden = state.section !== "conversation" || !state.project || !snapshot;
  $("clear-reference").hidden = !state.reference;
  $("message-context").textContent = state.reference ? "引用消息：" + state.reference :
    "按使用场景自动分派；也可使用 @角色ID 指定。只读咨询，不授予工具执行权限。";
  $("result-count").textContent = "";
  // The chat view owns its own scroll region and carries context in the page itself; the
  // generic list filter would only compete with it for space.
  $("toolbar").hidden = state.section === "conversation";
  document.querySelector("main").classList.toggle("work-viewport", state.section === "conversation" && !!state.project && !!snapshot);
  if (!snapshot) { empty("尚未取得快照", "检查连接后重新同步。", "wifi-off"); icons(); return; }
  if (state.section !== "projects" && !state.project && !["admin", "operations"].includes(state.section)) {
    empty("选择一个项目", "", "folder-open"); icons(); return;
  }
  if (state.section === "conversation") renderConversation(snapshot);
  else if (state.section === "roles") renderRoles(snapshot);
  else if (state.section === "scheduler") renderScheduler(snapshot);
  else if (state.section === "overview") renderOverview(snapshot);
  else if (state.section === "admin") renderAdmin();
  else if (state.section === "operations") renderOperations();
  else if (state.section === "evidence") renderEvidence();
  else {
    const capability = snapshot.capabilities?.[state.section];
    if (capability && !capability.available) empty("能力不可用", capability.reason, "unplug");
    else {
      let rows = state.section === "scheduler" ? Object.values(snapshot.scheduler?.sessions || {}) : snapshot[state.section] || [];
      if (state.section === "issues") rows = rows.filter(r => !["RESOLVED", "WONT_FIX", "DUPLICATE"].includes(r.status));
      rows = rows.filter(r => JSON.stringify(r).toLocaleLowerCase().includes(state.filter.toLocaleLowerCase()));
      $("result-count").textContent = rows.length + " 条";
      const card = el("article", undefined, "card");
      card.append(recordTable(rows, state.section));
      $("content").append(card);
      if (state.section === "frontier") renderFrontierActions(snapshot);
      if (capability?.truncated) {
        const more = el("button", "加载更多"); more.append(icon("chevron-down"));
        more.onclick = async () => {
          more.disabled = true;
          try {
            const section = state.section, project = state.project, epoch = state.epoch;
            const page = await api(`/api/rows?project_id=${encodeURIComponent(project)}&kind=${section}&after=${capability.cursor}`);
            if (epoch !== state.epoch) return;
            snapshot[section].push(...page.rows); capability.cursor = page.cursor; capability.truncated = page.has_more; render();
          } catch (error) { notice(error.message); more.disabled = false; }
        }; card.append(more);
      }
    }
  }
  icons();
}
function empty(title, text, symbol = "inbox") {
  const box = el("div", undefined, "empty"); box.append(icon(symbol), el("h2", title), el("p", text)); $("content").append(box);
}
function status(text) {
  const good = ["ACCEPTED", "RESOLVED", "ALLOWED", "ACTIVE", "COMPLETED", "PROMOTED", "SUCCEEDED", "AVAILABLE", "ONLINE"].includes(text);
  const bad = ["FAILED", "DENIED", "REJECTED", "CANCELLED", "OFFLINE", "UNAVAILABLE", "ERROR"].includes(text);
  const review = /REVIEW|REWORK/.test(text);
  const info = /RUNNING|READING|GENERATING|CHILD_RUNNING|STREAMING/.test(text);
  const wait = /WAIT|BLOCK|UNKNOWN|OPEN|CANDIDATE|DEFERRED|CHILD_|PENDING|QUEUED|STALE/.test(text);
  const tone = good ? "good" : bad ? "bad" : review ? "review" : info ? "info" : wait ? "wait" : "";
  return el("span", labels[text] ? labels[text] + " · " + text : text, "status " + tone);
}
function value(row, key) { return row[key] === null || row[key] === undefined ? "—" : String(row[key]); }
// One renderer for both surfaces: a scrollable table on desktop and a stack of record cards on
// mobile. Returns the nodes so a caller can drop it inside its own card instead of on #content.
function recordTable(rows, section) {
  if (!rows.length) return el("p", state.filter ? "没有匹配的记录。" : "暂无记录。", "muted");
  const fields = schemas[section];
  const wrapper = el("div", undefined, "table-wrap"); const table = el("table");
  const caption = el("caption", sections.find(s => s[0] === section)?.[1] || section); caption.hidden = true; table.append(caption);
  const head = el("thead"); const tr = el("tr");
  for (const [, label] of fields) { const th = el("th", label); th.scope = "col"; tr.append(th); } head.append(tr); table.append(head);
  const tbody = el("tbody"); const mobile = el("div", undefined, "mobile-list");
  for (const row of rows) {
    const tr = el("tr");
    fields.forEach(([key], index) => {
      const td = el("td");
      if (index === 0) { const b = el("button", value(row, key), "row-action"); b.onclick = () => detail(row, section, b); td.append(b); }
      else if (/state|lifecycle|status|result/.test(key)) td.append(status(value(row, key)));
      else td.textContent = value(row, key);
      tr.append(td);
    }); tbody.append(tr);
    const item = el("article", undefined, "mobile-record"); const button = el("button", value(row, fields[0][0]), "row-action record-title");
    button.onclick = () => detail(row, section, button); item.append(button);
    const meta = el("div", undefined, "record-meta");
    for (const [key, label] of fields.slice(1)) {
      const text = /state|status|lifecycle|result/.test(key) ? status(value(row, key)) : el("span", label + "：" + value(row, key), "record-info"); meta.append(text);
    } item.append(meta); mobile.append(item);
  }
  table.append(tbody); wrapper.append(table);
  const fragment = el("div", undefined, "record-block");
  fragment.append(wrapper, mobile);
  return fragment;
}
function renderRecords(rows, section) {
  $("content").append(recordTable(rows, section));
}
function detail(row, section, trigger) {
  if (section === "projects") { navigate("conversation", row.project_id); return; }
  state.lastFocus = trigger;
  state.selected = {row, section};
  $("detail").replaceChildren();
  const identity = ["task_id", "session_id", "issue_id", "decision_id", "relation_id", "request_id", "artifact_id", "memory_id", "event_id", "job_id", "invocation_id", "candidate_id"].find(key => row[key]);
  $("detail").append(el("h3", row.title || row.role_id || row.event_type || row[identity] || "对象详情"));
  if (identity) $("detail").append(el("p", row[identity], "muted"));
  const dl = el("dl");
  const fields = state.debug ? Object.entries(row) : Object.entries(row).filter(([key]) =>
    /^(title|name|role_id|task_state|state|lifecycle|slot_state|status|owner_session_id|executor_session_id|decision_owner|blocking|auto_decidable|reversible|block_reason|dependencies|parent_task|return_contract|advice|mode|review_state|budget_used|result|reason|rationale|risk|authority|content|kind|priority|evidence_refs|artifact_refs|created_at|occurred_at|branch|commit_sha|merge_sha|error|permission_mode|disclosure_json|return_package_json)$/.test(key));
  const names = {task_state:"Task State · 任务状态", lifecycle:"Session Lifecycle · 生命周期", slot_state:"Slot State · 资源状态",
    role_id:"负责角色", owner_session_id:"Owner", executor_session_id:"Executor", block_reason:"阻塞原因", dependencies:"依赖", parent_task:"父任务（委派来源）",
    blocking:"影响范围", auto_decidable:"可自动裁决", reversible:"可逆性", decision_owner:"决策负责人",
    return_contract:"验收合同", advice:"咨询建议", mode:"模式", review_state:"Review", budget_used:"预算用量", result:"结果", reason:"原因", rationale:"决策理由", risk:"风险", priority:"优先级", evidence_refs:"证据引用", artifact_refs:"产物引用", branch:"隔离分支", commit_sha:"Child 提交", merge_sha:"合并提交", error:"失败原因", permission_mode:"Child 权限模式", disclosure_json:"披露清单", return_package_json:"Return Package"};
  for (const [key, item] of fields) {
    const part = el("div", undefined, "detail-row");
    const description = el("dd");
    if (key === "dependencies" && Array.isArray(item)) {
      if (!item.length) description.textContent = "无依赖";
      for (const dependency of item) {
        const line = el("p", dependency.title + " · " + dependency.task_id + " ");
        line.append(status(dependency.task_state)); description.append(line);
      }
    } else if (["auto_decidable", "reversible"].includes(key)) description.textContent = item === null ? "未知" : item ? "是" : "否";
    else if (["task_state", "state", "slot_state", "lifecycle", "status"].includes(key)) description.append(status(String(item ?? "UNKNOWN")));
    else description.textContent = typeof item === "object" && item !== null ? JSON.stringify(item, null, 2) : String(item ?? "—");
    part.append(el("dt", names[key] || key), description); dl.append(part);
  }
  $("detail").append(dl);
  if (!state.debug) $("detail").append(el("p", "基础设施原始字段可通过顶部 Debug 开关查看；敏感信息始终脱敏。", "muted"));
  if (section === "issues" && !["RESOLVED", "WONT_FIX", "DUPLICATE"].includes(row.status)) {
    const b = el("button", "回答问题", "primary");
    b.disabled = !state.online || !state.me.authority.includes("bank.decide");
    b.onclick = () => edit("answer_issue", row); $("detail").append(b);
  }
  if (section === "scheduler") {
    const button = el("button", "调整优先级"); button.append(icon("arrow-up-down"));
    button.disabled = !state.online || !state.me.authority.includes("task.prioritize");
    button.onclick = () => edit("change_priority", row); $("detail").append(button);
  }
  if (section === "delegations" && row.state === "WAIT_OWNER_REVIEW") {
    const button = el("button", "审查结果", "primary"); button.append(icon("clipboard-check"));
    button.disabled = !state.online || !state.me.authority.includes("delegation.review") || !state.me.sessions.includes(row.owner_session_id);
    if (button.disabled) button.title = "需要绑定 Owner 会话的 Review 权限";
    button.onclick = () => edit("review_delegation", row); $("detail").append(button);
  }
  if (section === "candidates" && ["CANDIDATE", "DEFERRED"].includes(row.status)) {
    const button = el("button", "Primary 审查", "primary"); button.append(icon("clipboard-check"));
    const primary = primarySession(state.snapshot);
    button.disabled = !state.online || !state.me.authority.includes("belief.review") || !primary;
    if (button.disabled) button.title = !primary ? "需要绑定本项目 A2CM Primary 会话" : "需要权限：belief.review";
    button.onclick = () => edit("review_candidate", row); $("detail").append(button);
  }
  if (section === "delegate_runs" && ["QUEUED", "RUNNING"].includes(row.state)) {
    const button = el("button", "取消 Child"); button.append(icon("circle-stop"));
    const capability = state.snapshot.command_capabilities?.cancel_child || {};
    button.disabled = !state.online || !state.me.authority.includes("task.cancel")
      || !state.me.sessions.includes(row.owner_session_id) || capability.available === false;
    if (button.disabled) button.title = capability.available === false ? capability.reason : "需要绑定 Owner 会话的 task.cancel 权限";
    button.onclick = () => edit("cancel_child", row); $("detail").append(button);
  }
  if (section === "operations" && row.kind === "create_backup" && row.state === "SUCCEEDED") {
    const button = el("button", "恢复演练"); button.append(icon("archive-restore"));
    button.disabled = !state.online || !state.me.authority.includes("infra.restore");
    button.onclick = () => edit("restore_drill", row); $("detail").append(button);
  }
  $("inspector").hidden = false; $("close-detail").focus();
}
// The overview headline counts use the same tile component as the monitor metrics, so the two
// pages share one visual language for "a labelled number with a note".
function statCard(label, value, hint, options = {}) {
  return metricTile({label, value, sub: hint, icon: options.icon, tone: options.tone});
}
function pendingCard(snapshot, options = {}) {
  // "Needs you" is a first-class overview module, but when nothing is waiting it collapses to a
  // one-line acknowledgement instead of reserving a full-height empty column (spec 5.4/11.3).
  const pending = options.pending || snapshot.issues.filter(row => !["RESOLVED", "WONT_FIX", "DUPLICATE"].includes(row.status));
  const review = options.review || snapshot.delegations.filter(row => row.state === "WAIT_OWNER_REVIEW");
  const total = pending.length + review.length;
  if (!total) {
    const compact = el("article", undefined, "card pending-card pending-card--empty");
    compact.append(cardTitle("circle-check", "需要你处理"), el("p", "当前没有需要你处理的事项。", "muted"));
    return compact;
  }
  const card = el("article", undefined, "card pending-card");
  card.append(cardTitle("circle-help", "需要你处理"));
  const list = el("ul", undefined, "overview-list");
  for (const [section, title, rows] of [["issues", "待决策", pending], ["delegations", "待 Review", review]]) {
    const item = el("li");
    const button = el("button");
    button.append(el("span", title), el("span", String(rows.length), rows.length ? "status wait" : "status"));
    button.onclick = () => navigate(section);
    item.append(button); list.append(item);
  }
  card.append(list);
  card.append(el("p", "危险事项不自动批准；任务执行完成不等于最终验收通过。", "res-note"));
  return card;
}
function taskProgressCard(snapshot) {
  const card = el("article", undefined, "card");
  card.append(cardTitle("list-todo", "任务进展"));
  const groups = new Map();
  for (const task of snapshot.tasks) {
    const key = task.task_state || "UNKNOWN";
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(task);
  }
  if (!groups.size) {
    card.append(el("p", "尚无任务。", "muted"));
    return card;
  }
  for (const [key, tasks] of groups) {
    const head = el("div", undefined, "task-group__head");
    head.append(status(key), el("span", "· " + tasks.length));
    card.append(head, recordTable(tasks, "tasks"));
  }
  if (snapshot.capabilities?.tasks?.truncated) card.append(el("p", "仅展示已加载任务；前往任务页加载更多。", "res-note"));
  return card;
}
function activityCard(snapshot) {
  const card = el("article", undefined, "card");
  card.append(cardTitle("activity", "最近活动"));
  const timeline = el("ol", undefined, "activity-timeline");
  for (const event of snapshot.events.slice(-12).reverse()) {
    const item = el("li");
    // The whole row is one button. Previously a <button role="button"> sat inside a row button,
    // which is invalid HTML and merged the inner label into the outer accessible name, so tests
    // and assistive tech could not address the entry by its own name (same defect class as
    // ISS-0175 on the nav rows).
    const button = el("button", undefined, "activity-entry");
    button.append(
      el("span", event.event_type, "activity-entry__type"),
      el("span", (event.actor_id || "未知操作者") + " · " + (event.occurred_at || "时间未知"), "activity-entry__meta"));
    button.onclick = () => detail(event, "events", button);
    item.append(button);
    timeline.append(item);
  }
  if (!timeline.childElementCount) card.append(el("p", "暂无事件。", "muted"));
  card.append(timeline);
  return card;
}
function renderOverview(snapshot) {
  // Overview answers "where is the project and does anything need me?" in a few seconds:
  // headline counts, the two logical slots, current work vs. items awaiting the user, recent
  // events, then a one-line health strip. Deep backend telemetry belongs to the monitor page.
  const dash = el("div", undefined, "dashboard dashboard--overview");
  const scheduler = state.resources?.scheduler || snapshot.scheduler || {};
  const slots = logicalSlots(snapshot);
  const activeSlots = slots.filter(slot => slot.state === "active").length;
  const capacity = typeof scheduler.capacity === "number" ? scheduler.capacity : null;
  const pending = snapshot.issues.filter(row => !["RESOLVED", "WONT_FIX", "DUPLICATE"].includes(row.status));
  const review = snapshot.delegations.filter(row => row.state === "WAIT_OWNER_REVIEW");
  const running = snapshot.tasks.filter(task => task.task_state === "RUNNING");

  const band = el("div", undefined, "summary-band dashboard__wide");
  band.append(
    statCard("任务", snapshot.tasks.length, running.length + " 个执行中"),
    statCard("运行槽位", capacity === null ? "—" : activeSlots + "/" + capacity, capacity === null ? "容量未采集" : "逻辑调度槽"),
    statCard("待决策", pending.length, pending.length ? "需要你处理" : "当前无需处理"),
    statCard("待 Review", review.length, review.length ? "等待你的审查" : "当前无需处理"));
  dash.append(band);

  dash.append(overviewSlotsCard(slots, scheduler));

  // The right column holds what needs the user; when there is nothing to decide it collapses
  // to a compact notice instead of reserving a full-height empty column.
  const needs = pendingCard(snapshot, {pending, review});
  const work = taskProgressCard(snapshot);
  dash.append(work, needs);

  dash.append(activityCard(snapshot));
  dash.append(healthStrip(snapshot, scheduler));
  $("content").append(dash);
}
function overviewSlotsCard(slots, scheduler) {
  const card = el("article", undefined, "card dashboard__wide");
  const head = el("div", undefined, "st-card__head");
  const text = el("div", undefined, "st-card__headtext");
  text.append(cardTitle("layers", "逻辑槽位"),
    el("p", "MRLC 逻辑调度槽，可被任意角色占用、停泊或恢复；与 Strata 原生槽位、GPU 不是固定一对一。", "muted"));
  head.append(text);
  const link = el("button", "打开运行监控");
  link.append(icon("activity"));
  link.onclick = () => navigate("scheduler");
  head.append(link);
  card.append(head);
  if (!slots.length) card.append(el("p", scheduler.reason || "调度容量尚未采集；不能据此推断空闲。", "muted"));
  else card.append(slotSummaryList(slots, {compact: true}));
  return card;
}
function healthStrip(snapshot, scheduler) {
  const strata = state.resources?.strata;
  const gateway = state.resources?.gateway;
  const strip = el("article", undefined, "card dashboard__wide health-strip");
  strip.append(cardTitle("heart-pulse", "系统健康"));
  const pills = el("div", undefined, "res-meta res-meta--pills");
  const slotPill = status("逻辑 Slot " + (scheduler.status || "UNKNOWN"));
  slotPill.className = "status " + ({AVAILABLE: "good", DEGRADED: "wait"}[scheduler.status] || "");
  const strataPill = status("Strata 后端 " + (strata?.status || "UNKNOWN"));
  strataPill.className = "status " + ({ONLINE: "good", DEGRADED: "wait", STALE: "wait", OFFLINE: "bad", UNAVAILABLE: "bad"}[strata?.status] || "");
  const gatewayPill = status("模型网关 " + (gateway?.status || "UNKNOWN"));
  gatewayPill.className = "status " + ({ONLINE: "good", DEGRADED: "wait", STALE: "wait", OFFLINE: "bad"}[gateway?.status] || "info");
  pills.append(slotPill, strataPill, gatewayPill);
  strip.append(pills);
  const collected = strata?.collected_at ? new Date(strata.collected_at).toLocaleTimeString() : null;
  strip.append(el("p", "更多指标见运行监控；采集于 " + (collected || "未知") + "。后端在线不等于任务正在执行。", "res-note"));
  return strip;
}
async function loadResources() {
  const project = state.project;
  if (!project) return;
  try {
    const resources = await api("/api/resources?project_id=" + encodeURIComponent(project));
    if (project !== state.project) return;
    state.resources = resources;
    if (["conversation", "scheduler", "overview"].includes(state.section)) render();
  } catch (_) {
    if (project === state.project) state.resources = {strata: {status:"UNKNOWN", models:[], reason:"资源采集不可用"},
      gateway: {status:"UNKNOWN", models:[], reason:"网关采集不可用"}};
    if (project === state.project && ["conversation", "scheduler", "overview"].includes(state.section)) render();
  }
}
// --- resource dashboard ---------------------------------------------------------------
// The occupancy panel follows the Strata monitor idiom: one wide status card, a compact
// metric grid, then the detail/request cards. Every number comes from /api/resources; a
// field the backend did not report stays "未知" and is never rendered as zero or as idle.
function num(value, unit, digits) {
  if (value === null || value === undefined) return el("span", "未知");
  const text = typeof value === "number" ? value.toFixed(digits ?? (Number.isInteger(value) ? 0 : 1)) : String(value);
  const node = el("span", text);
  if (unit) node.append(el("small", " " + unit));
  return node;
}
function sparkline(values, options = {}) {
  const points = values.filter(value => typeof value === "number" && Number.isFinite(value));
  if (points.length < 2) return null;
  const width = 100, height = 30, pad = 2;
  const min = Math.min(...points), max = Math.max(...points);
  const span = max - min || 1;
  const step = (width - pad * 2) / (points.length - 1);
  const y = value => height - pad - ((value - min) / span) * (height - pad * 2);
  const coords = points.map((value, index) => [pad + index * step, y(value)]);
  const line = coords.map(([x, py], index) => (index ? "L" : "M") + x.toFixed(1) + " " + py.toFixed(1)).join(" ");
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", "metric__spark");
  svg.setAttribute("viewBox", "0 0 " + width + " " + height);
  svg.setAttribute("preserveAspectRatio", "none");
  svg.setAttribute("aria-hidden", "true");
  const area = document.createElementNS("http://www.w3.org/2000/svg", "path");
  area.setAttribute("d", line + " L" + coords[coords.length - 1][0].toFixed(1) + " " + height + " L" + pad + " " + height + " Z");
  area.setAttribute("fill", "currentColor");
  area.setAttribute("opacity", "0.14");
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("d", line);
  path.setAttribute("fill", "none");
  path.setAttribute("stroke", "currentColor");
  path.setAttribute("stroke-width", "1.6");
  path.setAttribute("stroke-linecap", "round");
  path.setAttribute("vector-effect", "non-scaling-stroke");
  svg.append(area, path);
  if (options.label) svg.setAttribute("role", "img"), svg.setAttribute("aria-label", options.label), svg.removeAttribute("aria-hidden");
  return svg;
}
function metricCard(spec) {
  const card = el("article", undefined, "metric");
  card.dataset.tone = spec.tone || "";
  const label = el("div", undefined, "metric__label");
  if (spec.icon) label.append(icon(spec.icon));
  label.append(el("span", spec.label));
  card.append(label);
  const value = el("div", undefined, "metric__value");
  value.append(spec.value instanceof Node ? spec.value : num(spec.value, spec.unit, spec.digits));
  card.append(value);
  if (spec.progress) {
    const bar = el("div", undefined, "progress");
    bar.dataset.tone = spec.tone || "";
    const fill = el("div", undefined, "progress__bar");
    fill.style.width = Math.max(0, Math.min(1, spec.progress)) * 100 + "%";
    bar.append(fill);
    card.append(bar);
  }
  if (spec.spark) { const chart = sparkline(spec.spark, {label: spec.sparkLabel}); if (chart) card.append(chart); }
  if (spec.sub) card.append(el("div", spec.sub, "metric__sub"));
  return card;
}
function factGrid(pairs) {
  const grid = el("div", undefined, "res-facts");
  for (const [label, value] of pairs) {
    const cell = el("div", undefined, "res-fact");
    cell.append(el("span", label), el("b", value === null || value === undefined || value === "" ? "未知" : String(value)));
    grid.append(cell);
  }
  return grid;
}
function metaLine(pairs) {
  const line = el("div", undefined, "res-meta");
  for (const [symbol, label, value] of pairs) {
    const item = el("span");
    item.append(icon(symbol), el("span", label + " " + (value === null || value === undefined || value === "" ? "未知" : value)));
    line.append(item);
  }
  return line;
}
// --- shared backend & hardware (Strata) ------------------------------------------------
// Everything below is a *shared* resource: the Strata process, its model cache and the host
// GPU/RAM. None of it belongs to one MRLC logical slot, so it is never divided per slot. Every
// number is a real reading; a field the backend did not report stays "未知" and a series with
// fewer than two real samples draws nothing instead of a fabricated curve.
const BYTE_UNITS = ["B", "KiB", "MiB", "GiB", "TiB"];
function bytes(value, digits = 1) {
  if (typeof value !== "number" || !Number.isFinite(value) || value < 0) return null;
  let scale = 0, size = value;
  while (size >= 1024 && scale < BYTE_UNITS.length - 1) { size /= 1024; scale += 1; }
  return (scale === 0 ? size : size.toFixed(digits)) + " " + BYTE_UNITS[scale];
}
function fmt(value, digits = 1, suffix) {
  if (typeof value !== "number" || !Number.isFinite(value)) return null;
  const text = Number.isInteger(value) && digits === 0 ? String(value) : value.toFixed(digits);
  return suffix ? text + " " + suffix : text;
}
function integer(value) {
  return typeof value === "number" && Number.isFinite(value) ? Math.round(value).toLocaleString() : null;
}
// A metric tile: label + icon, one large tabular number, a small unit, a note, and a real
// sparkline. Passing `null` renders "未知" (or the supplied fallback) — never a zero.
function metricTile(spec) {
  const tile = el("article", undefined, "tile");
  if (spec.tone) tile.dataset.tone = spec.tone;
  const label = el("div", undefined, "tile__label");
  if (spec.icon) label.append(icon(spec.icon));
  label.append(el("span", spec.label));
  tile.append(label);
  const value = el("div", undefined, "tile__value");
  const missing = spec.value === null || spec.value === undefined || spec.value === "";
  // A missing reading is a different *kind* of thing from a number: it is set at a smaller size
  // and in muted ink so it never reads as a huge headline value.
  if (missing) value.dataset.missing = "true";
  value.append(el("span", missing ? (spec.fallback || "未知") : String(spec.value)));
  if (spec.unit && !missing) value.append(el("small", spec.unit));
  tile.append(value);
  if (spec.progress != null && Number.isFinite(spec.progress)) {
    const bar = el("div", undefined, "bar");
    bar.dataset.tone = spec.tone || "";
    const fill = el("div", undefined, "bar__fill");
    fill.style.width = Math.max(0, Math.min(1, spec.progress)) * 100 + "%";
    bar.append(fill);
    tile.append(bar);
  }
  if (spec.series) { const chart = sparkline(spec.series, {label: spec.sparkLabel}); if (chart) tile.append(chart); }
  if (spec.sub) tile.append(el("div", spec.sub, "tile__sub"));
  return tile;
}
function pill(textValue, tone) {
  const node = el("span", textValue, "status " + (tone || ""));
  return node;
}
const RESOURCE_STATUS_TONE = {ONLINE: "good", AVAILABLE: "good", DEGRADED: "wait", STALE: "wait",
  OFFLINE: "bad", UNAVAILABLE: "bad", UNSUPPORTED: "info", UNKNOWN: "info"};
function resourcePills(scheduler, strata, native, gateway) {
  const box = el("div", undefined, "res-pills");
  box.append(pill("逻辑 Slot " + (scheduler.status || "UNKNOWN"), RESOURCE_STATUS_TONE[scheduler.status] || ""));
  box.append(pill("Strata 后端 " + (strata?.status || "UNKNOWN"), RESOURCE_STATUS_TONE[strata?.status] || ""));
  box.append(pill("原生槽位 " + (native.status || "UNKNOWN"), RESOURCE_STATUS_TONE[native.status] || "info"));
  box.append(pill("模型网关 " + (gateway?.status || "UNKNOWN"), RESOURCE_STATUS_TONE[gateway?.status] || "info"));
  return box;
}
function backendCard(strata, gateway, scheduler, engine, native) {
  const card = el("article", undefined, "card panel-wide");
  const head = el("div", undefined, "panel-head");
  const text = el("div", undefined, "panel-head__text");
  text.append(cardTitle("server", "共享后端与硬件"),
    el("p", "Strata 后端、模型缓存与 GPU / 系统内存为全局共享资源；这些数字不对应任何一个 MRLC 逻辑槽位。", "muted"));
  head.append(text, resourcePills(scheduler, strata, native, gateway));
  card.append(head);
  card.append(factGrid([
    ["引擎模型", engine.model || (strata?.models || [])[0]],
    ["引擎版本", engine.version],
    ["上下文上限", engine.context ? integer(engine.context) + " tokens" : null],
    ["KV / 并行", [engine.kv, engine.parallel ? engine.parallel + " 并行" : null].filter(Boolean).join(" · ") || null],
    ["批处理槽位", integer(engine.batch_slots)],
    ["推测解码", integer(engine.spec)],
    ["池工作线程", integer(engine.pool_workers)],
    ["原生槽位", native.capacity != null ? native.occupied + " / " + native.capacity : null],
  ]));
  card.append(metaLine([
    ["database", "MRLC 容量", scheduler.capacity],
    ["layers", "本项目占用", scheduler.project_active],
    ["globe", "全局占用", scheduler.global_active],
    ["list-ordered", "排队", scheduler.queue ? scheduler.queue.length : null],
  ]));
  const collected = strata?.collected_at ? new Date(strata.collected_at).toLocaleTimeString() : null;
  card.append(el("p", "采集来源：" + (strata?.source || "未知") + (collected ? " · 采集于 " + collected : "") +
    " · 数据陈旧时不会显示为空闲。", "res-note"));
  return card;
}
function hardwareGrid(strata) {
  // The tiles mirror the Strata monitor's metric row: speed, GPU load, VRAM, temperature,
  // power, PCIe, CPU, disk. Series come from the backend's own sampling history.
  const native = strata?.native_slots || {};
  const hardware = native.hardware || {};
  const history = native.history || {};
  const progress = native.progress || {};
  const grid = el("div", undefined, "tiles panel-wide");
  const pct = value => (typeof value === "number" ? value + " %" : null);
  grid.append(metricTile({
    label: "解码速度", icon: "gauge", tone: "ok",
    value: fmt(progress.tok_s_mean, 1),
    unit: "tok/s", fallback: "未提供",
    sub: "output tok/s · 后端最近窗口",
    series: history.tok_s, sparkLabel: "解码速度趋势",
  }));
  grid.append(metricTile({
    label: "GPU 占用", icon: "gauge", value: fmt(hardware.gpu_util, 0), unit: "%",
    progress: hardware.gpu_util != null ? hardware.gpu_util / 100 : null,
    sub: hardware.gpu_name ? String(hardware.gpu_name).replace(/^NVIDIA /, "") : "GPU 名称未上报",
    series: history.gpu_util, sparkLabel: "GPU 占用趋势",
  }));
  const memUsed = hardware.gpu_mem_used, memTotal = hardware.gpu_mem_total;
  grid.append(metricTile({
    label: "显存占用", icon: "layers", tone: "data",
    value: bytes(memUsed), unit: memTotal ? "/ " + bytes(memTotal, 0) : "",
    progress: memUsed != null && memTotal ? memUsed / memTotal : null,
    sub: memUsed != null && memTotal ? ((memUsed / memTotal) * 100).toFixed(0) + " %" : "未上报",
    series: history.gpu_mem_used, sparkLabel: "显存占用趋势",
  }));
  grid.append(metricTile({
    label: "GPU 温度", icon: "thermometer", tone: "wait", value: fmt(hardware.gpu_temp, 0), unit: "°C",
    sub: "共享 GPU", series: history.gpu_temp, sparkLabel: "GPU 温度趋势",
  }));
  grid.append(metricTile({
    label: "功耗", icon: "zap", value: fmt(hardware.gpu_power, 1), unit: "W",
    sub: hardware.gpu_power_limit ? "上限 " + fmt(hardware.gpu_power_limit, 0) + " W" : "上限未上报",
    progress: hardware.gpu_power != null && hardware.gpu_power_limit ? hardware.gpu_power / hardware.gpu_power_limit : null,
    series: history.gpu_power, sparkLabel: "功耗趋势",
  }));
  grid.append(metricTile({
    label: "PCIe 读取", icon: "arrow-right-left", tone: "data",
    value: fmt(hardware.gpu_pcie_rx_mb, 2), unit: "MB/s",
    sub: hardware.gpu_pcie_tx_mb != null ? "写入 " + fmt(hardware.gpu_pcie_tx_mb, 2) + " MB/s" : null,
    series: history.gpu_pcie_rx_mb, sparkLabel: "PCIe 读取趋势",
  }));
  grid.append(metricTile({
    label: "CPU", icon: "cpu", value: fmt(hardware.cpu, 1), unit: "%",
    progress: hardware.cpu != null ? hardware.cpu / 100 : null,
    sub: hardware.cores ? hardware.cores + " 核 / " + hardware.threads + " 线程" : null,
    series: history.cpu, sparkLabel: "CPU 占用趋势",
  }));
  const ramUsed = hardware.ram_used, ramTotal = hardware.ram_total;
  grid.append(metricTile({
    label: "系统内存", icon: "memory-stick",
    value: bytes(ramUsed), unit: ramTotal ? "/ " + bytes(ramTotal, 0) : "",
    progress: ramUsed != null && ramTotal ? ramUsed / ramTotal : null,
    sub: ramUsed != null && ramTotal ? ((ramUsed / ramTotal) * 100).toFixed(0) + " %" : "未上报",
    series: history.ram_used, sparkLabel: "内存占用趋势",
  }));
  // Read and write share one tile: they are the same resource measured on two directions, and a
  // ninth tile would leave an orphaned row on a four-column grid.
  grid.append(metricTile({
    label: "磁盘 I/O", icon: "hard-drive", tone: "data",
    value: fmt(hardware.disk_read_mb, 2), unit: "MB/s",
    sub: hardware.disk_write_mb != null ? "读取 · 写入 " + fmt(hardware.disk_write_mb, 2) + " MB/s" : "读取速率",
    series: history.disk_read_mb, sparkLabel: "磁盘读取趋势",
  }));
  return grid;
}
const REQUEST_COLUMNS = [
  ["时间", row => row.time ? new Date(row.time * 1000).toLocaleTimeString() : "未知", false],
  ["耗时", row => row.duration_s != null ? fmt(row.duration_s, 2, "s") : "未知", true],
  ["Input", row => integer(row.prompt_tokens) ?? "未知", true],
  ["Output", row => integer(row.output_tokens) ?? "未知", true],
  ["Decode tok/s", row => fmt(row.decode_tok_s, 1) ?? "未知", true],
  ["Prefill ms", row => fmt(row.prefill_ms, 1) ?? "未知", true],
  ["命中率", row => row.hit_rate != null ? Math.round(row.hit_rate * 100) + " %" : "未知", true],
  ["结束", row => row.finish || "未知", false],
];
function requestCard(strata) {
  const native = strata?.native_slots || {};
  const requests = native.requests || [];
  const totals = native.totals || {};
  const card = el("article", undefined, "card panel-wide");
  const head = el("div", undefined, "panel-head");
  head.append(cardTitle("list-ordered", "最近后端请求"));
  if (totals.requests != null || totals.output_tokens != null) {
    head.append(el("p", "累计 " + (integer(totals.requests) ?? "未知") + " 次请求 · 输出 " +
      (integer(totals.output_tokens) ?? "未知") + " tokens · 复用 " + (integer(totals.reused) ?? "未知") + " tokens", "muted"));
  }
  card.append(head);
  if (!requests.length) {
    card.append(el("p", "后端尚未报告请求历史。", "muted"));
    return card;
  }
  const wrap = el("div", undefined, "table-wrap table-limit");
  const table = el("table");
  const thead = el("thead"), htr = el("tr");
  for (const [label, , right] of REQUEST_COLUMNS) {
    const th = el("th", label); th.scope = "col"; if (right) th.className = "num"; htr.append(th);
  }
  thead.append(htr); table.append(thead);
  const tbody = el("tbody");
  let shown = 0;
  const draw = limit => {
    tbody.replaceChildren();
    for (const row of requests.slice(0, limit)) {
      const tr = el("tr");
      for (const [, read, right] of REQUEST_COLUMNS) {
        tr.append(el("td", String(read(row)), right ? "num" : ""));
      }
      tbody.append(tr);
    }
    shown = Math.min(limit, requests.length);
    more.hidden = shown >= requests.length;
    more.textContent = "显示更多（已显示 " + shown + " / " + requests.length + "）";
  };
  const more = el("button", undefined, "ghost");
  more.onclick = () => draw(shown + 20);
  draw(12);
  table.append(tbody); wrap.append(table); card.append(wrap, more);
  card.append(el("p", "列表来自 Strata /metrics 的真实请求历史，按后端记录顺序显示；缺失字段显示为未知。", "res-note"));
  return card;
}
function gatewayCard(strata, gateway, engine) {
  const card = el("article", undefined, "card");
  card.append(cardTitle("waypoints", "模型网关（CCR）"));
  card.append(factGrid([
    ["已发现模型", (gateway?.models || []).length ? (gateway.models || []).length + " 个" : null],
    ["网关状态", gateway?.gateway_status],
    ["端点", gateway?.endpoint ? String(gateway.endpoint).replace(/^https?:\/\//, "") : null],
    ["采集时间", gateway?.collected_at ? new Date(gateway.collected_at).toLocaleTimeString() : null],
  ]));
  if (gateway?.models?.length) {
    // A gateway can expose dozens of targets; they belong behind a disclosure, not as a wall of
    // badges competing with the live metrics.
    const details = el("details", undefined, "disclosure");
    const summary = el("summary");
    summary.append(el("span", "全部 " + gateway.models.length + " 个模型"), icon("chevron-down"));
    details.append(summary);
    const chips = el("div", undefined, "chips");
    const current = new Set([engine.model, ...(strata?.models || [])]);
    for (const name of gateway.models) {
      const chip = el("span", name, "chip chip--mono");
      chip.title = name;
      if (current.has(name)) chip.dataset.kind = "current";
      chips.append(chip);
    }
    details.append(chips);
    card.append(details);
  }
  card.append(el("p", (gateway?.reason || "网关按 router-managed 路由；模型与 Provider 由 CCR 接管。"), "res-note"));
  return card;
}
function resourcePanel(snapshot) {
  const panel = el("section", undefined, "panel panel--resources");
  panel.setAttribute("aria-label", "共享后端与硬件遥测");
  const scheduler = state.resources?.scheduler || snapshot.scheduler || {};
  const strata = state.resources?.strata;
  const gateway = state.resources?.gateway;
  const native = strata?.native_slots || {};
  const engine = native.engine || {};
  const stale = ["STALE", "OFFLINE", "UNAVAILABLE"].includes(strata?.status);
  panel.append(backendCard(strata, gateway, scheduler, engine, native));
  panel.append(hardwareGrid(strata));
  const row = el("div", undefined, "panel-row panel-wide");
  row.append(gatewayCard(strata, gateway, engine));
  row.append(inFlightCard(native.progress || {}, native));
  panel.append(row);
  panel.append(requestCard(strata));
  if (stale) panel.append(el("p", "遥测状态为 " + strata.status + "；下方数值为最后一次成功采集，不代表当前时刻。", "notice"));
  if (scheduler.reason) panel.append(el("p", scheduler.reason, "res-note"));
  return panel;
}
function inFlightCard(progress, native) {
  const card = el("article", undefined, "card");
  card.append(cardTitle("activity", "在途生成与队列"));
  const running = typeof progress.state === "string" && !["idle", "queued"].includes(progress.state);
  card.append(factGrid([
    ["后端状态", progress.state || native.metrics_state],
    ["阶段", progress.phase],
    ["本轮进度", progress.generated != null && progress.max_tokens != null
      ? integer(progress.generated) + " / " + integer(progress.max_tokens) : null],
    ["排队 / 等待", progress.queued != null || progress.waiting != null
      ? (integer(progress.queued) ?? "未知") + " / " + (integer(progress.waiting) ?? "未知") : null],
  ]));
  if (progress.generated != null && progress.max_tokens) {
    const bar = el("div", undefined, "bar");
    bar.dataset.tone = "ok";
    const fill = el("div", undefined, "bar__fill");
    fill.style.width = Math.max(0, Math.min(1, progress.generated / progress.max_tokens)) * 100 + "%";
    bar.append(fill);
    card.append(bar);
  }
  card.append(metaLine([
    ["gauge", "Prefill (input tok/s)", progress.prefill_tok_s_mean != null ? progress.prefill_tok_s_mean : null],
    ["activity", "Decode (output tok/s)", progress.tok_s_mean != null ? progress.tok_s_mean : null],
    ["clock", "已用时", progress.elapsed_s != null ? progress.elapsed_s + " s" : null],
  ]));
  card.append(el("p", running
    ? "后端正在处理一次请求；这些数值属于共享后端，不归属于某个逻辑槽位。"
    : "当前没有在途生成；后端状态 " + (progress.state || native.metrics_state || "未知") + "。", "res-note"));
  return card;
}
function cardTitle(symbol, text) {
  const title = el("div", undefined, "st-card__title");
  title.append(icon(symbol), el("span", text));
  return title;
}
function valOrUnknown(value) { return value === null || value === undefined ? "未知" : String(value); }
const stateLabels = {idle: "空闲", reading: "读取提示中", generating: "生成中", queued: "排队", waiting: "等待", error: "错误", failed: "失败"};
function stateText(value) { return stateLabels[value] || value; }

function renderScheduler(snapshot) {
  // The monitor page is layered exactly like the metric ownership: MRLC logical slots first
  // (who is working), then the shared backend/hardware resources (what the machine is doing).
  // A logical slot is never described as a GPU, and shared VRAM/KV is never split per slot.
  const scheduler = state.resources?.scheduler || snapshot.scheduler || {};
  const slots = logicalSlots(snapshot);
  const board = el("section", undefined, "slot-board");
  board.setAttribute("aria-label", "MRLC 逻辑槽位");
  if (!slots.length) {
    const card = el("article", undefined, "card");
    card.append(cardTitle("layers", "逻辑槽位"), el("p", scheduler.reason || "调度容量尚未采集；不能据此推断空闲。", "muted"));
    $("content").append(card);
  } else {
    const heading = el("h2", "逻辑槽位", "section-heading");
    $("content").append(heading);
    for (const slot of slots) board.append(slotMonitorCard(slot));
    $("content").append(board);
  }
  $("content").append(el("h2", "共享后端资源", "section-heading"));
  $("content").append(resourcePanel(snapshot));
  $("content").append(schedulerLeases(snapshot));
}
function slotMonitorCard(slot) {
  const card = slotSummaryCard(slot);
  card.classList.add("slot-monitor");
  const metrics = el("div", undefined, "slot-metrics");
  // Per-slot throughput is only shown when the backend attributes it to this slot. There is no
  // per-slot token source today, so it is reported as unavailable rather than copied from the
  // backend-wide average (which would silently invent an attribution).
  metrics.append(slotMetric("Decode", "未提供"), slotMetric("Prefill", "未提供"));
  card.append(metrics);
  return card;
}
function slotMetric(label, value) {
  const cell = el("div", undefined, "slot-metric");
  cell.append(el("span", label, "slot-card2__label"), el("b", value));
  return cell;
}
function schedulerLeases(snapshot) {
  const sessions = snapshot.scheduler?.sessions || {};
  const members = snapshot.members || [];
  const list = Object.values(sessions);
  if (!list.length) {
    const card = el("article", undefined, "card");
    card.append(cardTitle("scroll-text", "项目队列与 Lease"), el("p", "本项目尚无调度记录；这不表示后端空闲。", "muted"));
    return card;
  }
  const card = el("article", undefined, "card");
  card.append(cardTitle("scroll-text", "项目队列与 Lease"));
  const grid = el("div", undefined, "res-grid--wide");
  for (const session of list) {
    const member = members.find(item => item.session_id === session.session_id);
    const entry = el("div", undefined, "role-panel");
    entry.append(el("h3", member ? member.module + " · " + member.role_id : session.session_id));
    const facts = el("div", undefined, "res-facts");
    for (const [label, field] of [["Task State", "task_state"], ["Slot State", "slot_state"]]) {
      const cell = el("div", undefined, "res-fact");
      cell.append(el("span", label), status(session[field]));
      facts.append(cell);
    }
    const lifecycle = snapshot.sessions.find(item => item.session_id === session.session_id)?.lifecycle;
    const lease = el("div", undefined, "res-fact");
    lease.append(el("span", "Session Lifecycle"), status(lifecycle || "UNKNOWN"));
    facts.append(lease);
    entry.append(facts);
    entry.append(el("p", "Lease 开始：" + (session.lease_started ? new Date(session.lease_started * 1000).toLocaleString() : "未分配") +
      " · Fencing：" + session.fencing_token, "res-note"));
    const button = el("button", "查看会话与调度详情");
    button.onclick = () => detail(session, "scheduler", button);
    entry.append(button);
    grid.append(entry);
  }
  card.append(grid);
  return card;
}
// Pure ordering lives in timeline.js so it can be unit-tested from node.
const orderTimeline = window.orderTimeline || (messages => (messages || []).slice());
const isRoleMessage = window.isRoleMessage || (message => Boolean(message && (message.reply || message.role_id)));
const isSystemMessage = window.isSystemMessage || (message => Boolean(message && (message.actor_id === "system" || message.actor_type === "system")));

const ROLE_PHASES = { ROUTING: "分派中", ASSIGNED: "已分派", RUNNING: "执行中", REPLIED: "已完成", FAILED: "失败" };
// conversationRows collapses the raw message stream into chat rows.
//
// Persisted rows are per actor: a user row carries the request, a role row carries the role's
// reply and a system row carries assignment/delegation syncs. For a group-chat read, one turn
// should be one role row (its bubble) plus its system notices, with the user's own rows on
// their own. This builds that row model without inventing any state: everything comes from
// persisted `conversation_messages` / `conversation_turns` fields.
function conversationRows(snapshot) {
  const messages = snapshot.messages || [];
  const turns = snapshot.turns || [];
  const turnById = new Map(turns.map(turn => [turn.turn_id, turn]));
  const systemByTurn = new Map();
  const roleRows = [];
  const roleRowIds = new Set();
  for (const message of messages) {
    if (!isRoleMessage(message)) continue;
    roleRows.push(message);
    roleRowIds.add(message.message_id);
  }
  const roleByTurn = new Map();
  for (const message of roleRows) {
    const entry = { role_id: message.role_id, message, count: 1 };
    roleByTurn.set(message.turn_id || message.message_id, entry);
  }
  for (const message of messages) {
    if (isRoleMessage(message)) continue;
    if (isSystemMessage(message)) {
      const key = message.turn_id || "";
      if (!systemByTurn.has(key)) systemByTurn.set(key, []);
      systemByTurn.get(key).push(message);
    }
  }
  const rolesShown = new Set();
  const rows = [];
  for (const message of messages) {
    if (isSystemMessage(message)) {
      if (message.turn_id && roleByTurn.has(message.turn_id)) continue; // folded into its turn card
      rows.push(message); // standalone sync keeps its own row
      continue;
    }
    if (!isRoleMessage(message)) { rows.push(message); continue; }
    const key = message.turn_id || message.message_id;
    if (rolesShown.has(key)) continue;
    rolesShown.add(key);
    const entry = roleByTurn.get(key);
    const turn = message.turn_id ? turnById.get(message.turn_id) : null;
    rows.push({ ...message, role_card: {
      role_id: entry.role_id, reply: entry.message.reply,
      state: entry.message.state, phase: turn?.phase || null,
      task_id: entry.message.task_id, model: entry.message.model,
      route_reason: entry.message.route_reason, count: entry.count, record: entry.message }});
  }
  return rows;
}

function roleModule(snapshot, roleId) {
  return snapshot.members?.find(item => item.role_id === roleId)?.module || "负责角色";
}
function chatPreamble(symbol, label, extra, className, when) {
  const head = el("div", undefined, "chat-head " + (className || ""));
  const avatar = el("span", undefined, "chat-avatar " + (className || ""));
  avatar.append(icon(symbol));
  head.append(avatar, el("span", label, "chat-author"));
  if (extra) head.append(extra);
  if (when) head.append(el("time", when, "chat-time"));
  return head;
}
// A stable clock for the group-chat header. Rows come from persisted ISO timestamps; anything the
// store did not report stays blank rather than showing "Invalid Date".
function chatTime(value) {
  if (!value) return null;
  const at = new Date(value);
  return Number.isNaN(at.getTime()) ? null : at.toLocaleTimeString();
}
function messageRow(snapshot, message) {
  const card = message.role_card;
  const isSystem = !card && (message.actor_type === "system" || message.actor_id === "system" || message.role_id === "system");
  const isRole = Boolean(card) || (!isSystem && (Boolean(message.reply) || message.actor_type === "role" || Boolean(message.role_id)));
  const row = el("article", undefined, "chat-row " + (isSystem ? "system" : isRole ? "role" : "user") + "-row");
  if (isRole) row.dataset.turn = message.turn_id || "";
  if (isSystem) {
    // Assignment / delegation / review syncs are the thread's connective tissue. They stay on
    // their own row for auditability but read as a quiet centred line, not as a speaker bubble.
    const line = el("p", undefined, "system-line");
    line.append(icon("megaphone"), el("span", message.content, "message-text system-text"));
    row.append(line);
    if (message.error) row.append(el("p", message.error, "notice"));
    return row;
  }
  if (isRole) {
    const cardRole = card?.role_id || message.role_id;
    const cardModule = card?.module || roleModule(snapshot, cardRole);
    row.append(chatPreamble("bot", cardRole + " · " + cardModule,
      card?.phase ? status(card.phase) : message.phase ? status(message.phase) : null, "role",
      chatTime(card?.created_at || message.created_at)));
    const bubble = el("div", undefined, "chat-bubble role");
    bubble.append(el("p", card?.reply || message.reply || "（尚无回复）", "message-text"));
    row.append(bubble);
    const meta = el("div", undefined, "record-meta chat-meta");
    if (card?.task_id || message.task_id) meta.append(el("span", "任务 " + (card?.task_id || message.task_id), "muted"));
    if (card?.model || message.model) meta.append(el("span", "模型 " + (card?.model || message.model), "muted"));
    if (card?.route_reason || message.route_reason) meta.append(el("span", "路由 " + (card?.route_reason || message.route_reason), "muted"));
    if (card?.state || message.state) meta.append(status(card?.state || message.state));
    if (meta.childElementCount) row.append(meta);
    const inspect = el("button", card?.count ? "查看真实执行记录（" + card.count + " 条）" : "查看真实执行记录");
    inspect.onclick = () => {
      const record = card?.record || message;
      detail(record, "messages", inspect);
    };
    row.append(inspect);
    if (message.error) row.append(el("p", message.error, "notice"));
    return row;
  }
  row.append(chatPreamble("user", (message.actor_id || "用户") + " · 用户", null, "user",
      chatTime(message.created_at)),
    el("p", message.content, "message-text"));
  if (message.reply_to) row.append(el("p", "引用：" + message.reply_to, "muted"));
  const meta = el("div", undefined, "record-meta");
  const dispatched = message.target_role_id || "";
  if (dispatched) meta.append(el("span", "分派给 " + dispatched + (message.route_reason ? " · " + message.route_reason : ""), "muted"));
  else if (message.route_reason) meta.append(el("span", "路由 " + message.route_reason, "muted"));
  if (message.state) meta.append(status(message.state));
  if (meta.childElementCount) row.append(meta);
  const actions = el("div", undefined, "chat-actions");
  const quote = el("button", "引用回复"); quote.type = "button";
  quote.onclick = () => { state.reference = message.message_id; render(); $("message-input").focus(); };
  actions.append(quote);
  if (message.state === "FAILED") {
    const retry = el("button", "编辑后重新发送"); retry.disabled = !state.online || !!state.pending;
    retry.onclick = () => { $("message-input").value = message.content; state.reference = message.message_id; render(); $("message-input").focus(); };
    actions.append(retry);
  }
  row.append(actions);
  if (message.error) row.append(el("p", message.error, "notice"));
  return row;
}

// MRLC logical slots: scheduling capacity is a first-class object the operator reasons about.
// A logical slot is NOT a GPU, a CUDA process, a Strata native slot or a fixed role — the mapping
// between them is decided by the scheduler at dispatch time, so this view never invents it.
// A slot is either occupied by a real session from the read model or shown as free/unknown;
// occupancy is never inferred from "the backend is online".
function logicalSlots(snapshot) {
  const scheduler = state.resources?.scheduler || snapshot.scheduler || {};
  const capacity = typeof scheduler.capacity === "number" ? scheduler.capacity : null;
  const sessions = Object.values(scheduler.sessions || {});
  const byId = new Map(snapshot.sessions.map(session => [session.session_id, session]));
  const slots = [];
  let index = 0;
  // Deterministic assignment: active sessions fill slots in a stable order so a re-render does
  // not shuffle a running role between Slot 0 and Slot 1.
  const ordered = sessions.slice().sort((a, b) => String(a.session_id).localeCompare(String(b.session_id)));
  for (const entry of ordered) {
    const session = byId.get(entry.session_id);
    const state = session?.lifecycle === "PARKED" ? "parked"
      : ["ACTIVE", "DRAINING"].includes(entry.slot_state) ? "active"
      : entry.slot_state === "QUEUED" ? "queued" : "idle";
    slots.push({id: "Slot " + index, session, entry, state, task: taskFor(snapshot, session)});
    index += 1;
  }
  if (capacity !== null) {
    for (; index < capacity; index += 1) slots.push({id: "Slot " + index, session: null, entry: null, state: "idle", task: null});
  }
  return slots;
}
function taskFor(snapshot, session) {
  // Only a task the session is actually bound to. Picking "some running task" would fabricate
  // an ownership link the scheduler never recorded.
  if (!session || !session.task_id) return null;
  return snapshot.tasks.find(task => task.task_id === session.task_id) || null;
}
function slotStateLabel(state) {
  return {active: "执行中", queued: "排队", parked: "已停泊", idle: "空闲", error: "错误", unknown: "未知"}[state] || state;
}
function slotStateTone(state) {
  return {active: "good", queued: "wait", parked: "review", error: "bad"}[state] || "";
}
function slotSummaryList(slots, options = {}) {
  // One component, one semantic tag: the board is a list of slots everywhere it appears, so a
  // screen reader hears "n items" on the overview, the monitor page and the chat rail alike.
  const list = el("section", undefined, "slot-board slot-board--compact slot-board--" + Math.min(slots.length, 4));
  list.setAttribute("aria-label", options.label || "MRLC 逻辑槽位");
  if (options.compact) list.classList.add("slot-board--compact");
  if (slots.length > 2) list.classList.add("slot-board--3");
  for (const slot of slots) list.append(slotSummaryCard(slot, options));
  return list;
}
function slotSummaryCard(slot, options = {}) {
  // One card component, two densities: the monitor page uses the full card, the chat context
  // rail uses the compact one. Both read the same slot object, so they cannot disagree.
  const compact = options.compact === true;
  const card = el("article", undefined, "slot-card2" + (compact ? " slot-card2--compact" : ""));
  const head = el("div", undefined, "slot-card2__head");
  head.append(el("span", slot.id, "slot-card2__id"));
  head.append(status(slotStateLabel(slot.state)));
  card.append(head);
  const role = el("div");
  role.append(el("span", "当前角色", "slot-card2__label"));
  role.append(el("span", slot.session ? slot.session.role_id : (slot.entry ? "未确认" : "未占用"), "slot-card2__task"));
  card.append(role);
  const task = el("div");
  task.append(el("span", "当前任务", "slot-card2__label"));
  task.append(el("span", slot.task ? slot.task.title : "—", "slot-card2__task"));
  card.append(task);
  if (compact) return card;
  const open = el("div", undefined, "slot-card2__actions");
  const link = el("button", "打开运行监控");
  link.append(icon("activity"));
  link.onclick = () => navigate("scheduler");
  open.append(link);
  card.append(open);
  return card;
}

function renderConversation(snapshot) {
  // Project chat is a conversation workspace, not a monitoring page: the message list is the
  // primary scroller inside a fixed work viewport, the composer sits directly under it, and the
  // context rail carries only actionable business context (current work, active slots, what
  // needs the user). Deep Strata/CCR telemetry lives on the monitor page.
  const layout = el("div", undefined, "conversation-layout");
  const column = el("div", undefined, "chat-column");
  const timeline = el("section", undefined, "message-timeline");
  timeline.setAttribute("aria-label", "项目群聊时间线");
  timeline.tabIndex = 0;
  if (!snapshot.messages?.length) {
    const welcome = el("div", undefined, "empty chat-welcome");
    welcome.append(icon("messages-square"), el("h2", "与项目团队开始协作"),
      el("p", "描述需求、问题或反馈，Runtime 会按使用场景判断由哪个角色接手并在群里回复。"));
    timeline.append(welcome);
  }
  for (const message of orderTimeline(conversationRows(snapshot))) timeline.append(messageRow(snapshot, message));
  column.append(timeline);
  const composer = $("message-form");
  composer.hidden = false;
  column.append(composer);

  const side = el("aside", undefined, "conversation-resources");
  side.setAttribute("aria-label", "项目上下文");
  side.append(chatContext(snapshot));
  layout.append(column, side);
  $("content").append(layout);
  // Only pin to the newest message when the reader is already near the bottom; a user reading
  // history must not be yanked back down by an arriving message.
  const nearBottom = timeline.scrollHeight - timeline.scrollTop - timeline.clientHeight < 120;
  if (nearBottom || !snapshot.messages?.length) timeline.scrollTop = timeline.scrollHeight;
}
function chatContext(snapshot) {
  const card = el("article", undefined, "card chat-context");
  card.append(cardTitle("layers", "当前上下文"));
  const slots = logicalSlots(snapshot);
  if (slots.length) {
    card.append(slotSummaryList(slots, {compact: true}));
  } else {
    card.append(el("p", "调度状态未取得。", "muted chat-context__empty"));
  }
  const pending = snapshot.issues.filter(row => !["RESOLVED", "WONT_FIX", "DUPLICATE"].includes(row.status));
  const review = snapshot.delegations.filter(row => row.state === "WAIT_OWNER_REVIEW");
  const needs = el("div", undefined, "chat-context__needs");
  needs.append(el("span", "需要你处理", "section-label"));
  const list = el("ul", undefined, "overview-list");
  for (const [section, title, rows] of [["issues", "待决策", pending], ["delegations", "待 Review", review]]) {
    const item = el("li");
    const button = el("button");
    button.append(el("span", title), el("span", String(rows.length), rows.length ? "status wait" : "status"));
    button.onclick = () => navigate(section);
    item.append(button); list.append(item);
  }
  needs.append(list);
  card.append(needs);
  const members = el("div", undefined, "chat-context__members");
  members.append(el("span", "参与角色", "section-label"));
  if (snapshot.members?.length) {
    for (const member of snapshot.members) {
      members.append(el("p", member.module + " · @" + member.role_id, "muted"));
    }
  } else {
    members.append(el("p", "发送首条消息后，从服务端 Profile 建立受管理成员。", "muted"));
  }
  card.append(members);
  const link = el("button", "打开运行监控");
  link.append(icon("activity"));
  link.onclick = () => navigate("scheduler");
  card.append(link);
  return card;
}
const roleOrigins = {inherited:"继承 Profile", override:"项目覆盖", custom:"项目自定义"};
function roleDraft(entry) {
  return {role_id: entry.role_id,
    definition: {module: entry.module, responsibility: entry.responsibility,
      keywords: (entry.keywords || []).join(", "), coordinator: entry.coordinator === true,
      instructions: entry.instructions || ""},
    action: entry.origin === "inherited" ? "update" : "update"};
}
function renderRoles(snapshot) {
  // Roles scale from a handful to dozens: a compact master list on the left and one detail
  // panel on the right, with advanced fields folded. Editing/granting keeps the exact same
  // commands, permissions and audit path as before — only the presentation changed.
  const catalogue = snapshot.role_catalogue || [];
  const canConfigure = (state.me?.authority || []).includes("role.configure")
    || (state.me?.authority || []).includes("role.grant");
  const canGrant = (state.me?.authority || []).includes("role.grant");
  if (!catalogue.length) {
    empty("尚无项目角色", canConfigure ? "从 Profile 建立基线角色，或新增一个只作用于本项目的自定义角色。" : "当前身份没有 role.configure 权限。", "users-round");
    return;
  }
  const selectedId = state.selectedRole && catalogue.some(entry => entry.role_id === state.selectedRole)
    ? state.selectedRole : catalogue[0].role_id;
  state.selectedRole = selectedId;
  const split = el("div", undefined, "role-split dashboard__wide");
  const list = el("div", undefined, "role-list");
  list.setAttribute("role", "listbox");
  list.setAttribute("aria-label", "项目角色列表");
  for (const entry of catalogue) {
    const row = el("button", undefined, "role-row" + (entry.role_id === selectedId ? " active" : ""));
    row.type = "button";
    row.setAttribute("role", "option");
    row.setAttribute("aria-selected", String(entry.role_id === selectedId));
    const main = el("span", undefined, "role-row__main");
    main.append(el("span", entry.role_id, "role-row__name"),
      el("span", entry.responsibility || entry.module, "role-row__desc"));
    const tags = el("span", undefined, "role-row__tags");
    tags.append(el("span", roleOrigins[entry.origin] || entry.origin, "status"));
    if (entry.status === "DISABLED") tags.append(el("span", "已停用", "status wait"));
    row.append(main, tags);
    row.onclick = () => { state.selectedRole = entry.role_id; render(); };
    list.append(row);
  }
  split.append(list, roleDetail(catalogue.find(entry => entry.role_id === selectedId), {canConfigure, canGrant}));
  $("content").append(split);
  $("result-count").textContent = catalogue.length + " 个角色";
}
function roleDetail(entry, permissions) {
  const {canConfigure, canGrant} = permissions;
  const panel = el("section", undefined, "role-panel");
  const head = el("div", undefined, "role-panel__head");
  const title = el("div");
  title.append(el("h2", entry.role_id), el("p", entry.module, "muted"));
  head.append(title);
  const tags = el("div", undefined, "role-row__tags");
  tags.append(el("span", roleOrigins[entry.origin] || entry.origin, "status"));
  if (entry.status === "DISABLED") tags.append(el("span", "已停用", "status wait"));
  if (entry.coordinator) tags.append(el("span", "协调者", "status good"));
  head.append(tags);
  panel.append(head);
  panel.append(detailList([
    ["职责", entry.responsibility],
    ["授权", (entry.authorities || []).join("、") || "无"],
    ["最后修改", entry.updated_by ? entry.updated_by + " · " + new Date(entry.updated_at * 1000).toLocaleString() : "—"],
  ]));
  // Advanced/version metadata is folded: it is real, but not what the operator needs first.
  const advanced = el("details", undefined, "role-panel__advanced");
  advanced.append(el("summary", "高级信息"));
  advanced.append(detailList([
    ["来源版本", "Profile " + (entry.base_profile_version || "—")],
    ["触发关键词", (entry.keywords || []).join("、") || "无"],
    ["协调者", entry.coordinator ? "是" : "否"],
    ["附加指令", entry.instructions || "无"],
  ]));
  panel.append(advanced);
  if (!canConfigure) {
    panel.append(el("p", "当前身份没有 role.configure 权限，角色为只读。", "muted"));
    return panel;
  }
  const tools = el("div", undefined, "operation-actions");
  const editButton = el("button", "编辑角色"); editButton.append(icon("pencil"));
  editButton.disabled = !state.online; editButton.onclick = () => openRoleEditor(entry);
  tools.append(editButton);
  const toggle = el("button", entry.status === "DISABLED" ? "启用角色" : "停用角色");
  toggle.append(icon(entry.status === "DISABLED" ? "toggle-right" : "toggle-left"));
  toggle.disabled = !state.online;
  toggle.onclick = () => submitRoleCommand(entry, entry.status === "DISABLED" ? "update" : "disable",
    roleDraft(entry).definition, entry.status === "DISABLED" ? "重新启用角色" : "停用角色");
  tools.append(toggle);
  if (canGrant) {
    const grant = el("button", "授权配置角色"); grant.append(icon("shield-check"));
    grant.disabled = !state.online;
    grant.onclick = () => submitGrantCommand(entry, "角色可配置项目角色");
    tools.append(grant);
    const revoke = el("button", "撤销授权"); revoke.append(icon("shield-off"));
    revoke.disabled = !state.online || !(entry.authorities || []).length;
    revoke.onclick = () => submitGrantCommand(entry, "撤销角色配置授权", []);
    tools.append(revoke);
  }
  panel.append(tools);
  return panel;
}
function openRoleEditor(entry) {
  const draft = entry ? roleDraft(entry) : {role_id: "", definition: {module: "", responsibility: "",
    keywords: "", coordinator: false, instructions: ""}, action: "create"};
  const dialog = el("dialog", undefined, "role-editor");
  dialog.append(el("h2", entry ? "编辑角色 " + entry.role_id : "新增自定义角色"));
  const form = el("form");
  const fields = [["role_id", "角色 ID（小写，如 dev.qa）", draft.role_id, entry != null],
    ["module", "模块名称", draft.definition.module, false],
    ["responsibility", "职责说明（作为回复角色背景）", draft.definition.responsibility, false],
    ["keywords", "触发关键词（逗号分隔）", draft.definition.keywords, false],
    ["instructions", "附加指令（可选）", draft.definition.instructions, false],
    ["rationale", "变更原因（审计）", "", false]];
  const inputs = {};
  for (const [name, label, value, locked] of fields) {
    const input = name === "responsibility" || name === "instructions" ? el("textarea") : el("input");
    input.id = "role-field-" + name; input.value = value || ""; input.disabled = locked;
    if (name === "responsibility") input.rows = 3;
    inputs[name] = input;
    const caption = el("label", label); caption.htmlFor = input.id;
    form.append(caption, input);
  }
  const coordinator = el("input"); coordinator.type = "checkbox"; coordinator.checked = draft.definition.coordinator;
  const coordinatorLabel = el("label", "该角色为项目协调者"); coordinatorLabel.htmlFor = coordinator.id = "role-field-coordinator";
  form.append(coordinator, coordinatorLabel);
  const error = el("p", "", "muted"); error.id = "role-editor-error";
  const submit = el("button", entry ? "保存角色" : "创建角色"); submit.type = "submit";
  form.append(error, submit);
  form.onsubmit = event => {
    event.preventDefault();
    const definition = {module: inputs.module.value.trim(), responsibility: inputs.responsibility.value.trim(),
      keywords: inputs.keywords.value.split(",").map(item => item.trim()).filter(Boolean),
      coordinator: coordinator.checked, instructions: inputs.instructions.value.trim()};
    submitRoleCommand(entry, entry ? "update" : "create", definition, inputs.rationale.value.trim(),
      inputs.role_id.value.trim(), error, dialog);
  };
  dialog.append(form);
  document.body.append(dialog);
  dialog.showModal();
  dialog.addEventListener("close", () => dialog.remove());
}
async function submitGrantCommand(entry, rationale, authority = ["role.configure"]) {
  if (!state.online || state.pending) return;
  const project = state.project;
  if (!project) { notice("请先选择项目"); return; }
  const command = {operation_id: crypto.randomUUID(), expected_revision: state.snapshot.revision,
    project_id: project, kind: "grant_role",
    parameters: {role_id: entry.role_id, authority, rationale}};
  try {
    await api("/api/commands", command);
    notice(authority.length ? "已授权：" + entry.role_id : "已撤销授权：" + entry.role_id);
    await refresh();
  } catch (error) { notice(error.message); }
}
async function submitRoleCommand(entry, action, definition, rationale, roleId, errorNode, dialog) {
  if (!state.online || state.pending) return;
  const project = state.project;
  if (!project) { notice("请先选择项目"); return; }
  const command = {operation_id: crypto.randomUUID(), expected_revision: state.snapshot.revision,
    project_id: project, kind: "configure_role",
    parameters: {action, role_id: roleId || entry?.role_id, definition, rationale: rationale || "项目角色变更"}};
  state.pending = command;
  try {
    const receipt = await api("/api/commands", command);
    state.pending = null;
    if (dialog) dialog.close();
    notice("角色已更新：" + (receipt.result?.role_id || roleId));
    await refresh();
  } catch (error) {
    state.pending = null;
    if (error.status === 409) { if (errorNode) errorNode.textContent = "状态已变化，请同步后重试。"; await refresh(); }
    else if (errorNode) errorNode.textContent = error.message;
    else notice(error.message);
  }
}
function detailList(rows) {
  const dl = el("dl");
  for (const [key, text] of rows) {
    const div = el("div", undefined, "detail-row");
    div.append(el("dt", key), el("dd", text === null || text === undefined || text === "" ? "未知" : String(text)));
    dl.append(div);
  }
  return dl;
}
function renderAdmin() {
  const admin = state.snapshot?.admin || {};
  const worker = admin.worker || null;
  const policy = admin.policy || {};
  const identity = el("article", undefined, "card");
  identity.append(cardTitle("shield-check", "当前身份"));
  identity.append(detailList([["身份", state.me.actor_id], ["项目范围", (state.me.projects || []).join(", ")],
    ["权限", (state.me.authority || []).join(", ")], ["Schema", "ui.v1"]]));
  $("content").append(identity);

  const policyCard = el("article", undefined, "card");
  policyCard.append(cardTitle("sliders-horizontal", "Profile / Policy"));
  policyCard.append(detailList([
    ["Frontier 预算上限", policy.frontier_budget_limit == null ? "未配置" : policy.frontier_budget_limit.toLocaleString() + " tokens"],
    ["DELEGATE 开关", policy.frontier_allow_delegation === true ? "已开启" : "已关闭"],
    ["委派最大深度", policy.frontier_max_depth == null ? "未知" : String(policy.frontier_max_depth)]]));
  $("content").append(policyCard);

  const workerCard = el("article", undefined, "card");
  workerCard.append(cardTitle("cpu", "Worker 能力"));
  if (!worker) workerCard.append(el("p", "当前没有已注册的 Child Worker（委派执行器未运行）。", "muted"));
  else workerCard.append(detailList([["Worker", worker.kind], ["模型绑定", worker.model_binding], ["权限模式", worker.permission_mode]]));
  $("content").append(workerCard);

  const caps = state.snapshot?.command_capabilities || {};
  const capsCard = el("article", undefined, "card");
  capsCard.append(cardTitle("list-checks", "能力清单"));
  const chips = el("div", undefined, "res-models");
  for (const [name, item] of Object.entries(caps)) {
    const chip = el("span", undefined, "model-chip");
    chip.dataset.kind = item.available === false ? "" : "current";
    chip.append(el("span", undefined, "status " + (item.available === false ? "bad" : "good")), el("span", name));
    chip.title = item.available === false ? (item.reason || "不可用") : (item.risk || "可用");
    chips.append(chip);
  }
  if (!chips.childElementCount) capsCard.append(el("p", "尚未取得能力清单。", "muted"));
  else capsCard.append(chips);
  $("content").append(capsCard);
}
function renderFrontierActions(snapshot) {
  const capability = snapshot.command_capabilities?.frontier_consult || {};
  const actions = el("div", undefined, "operation-actions");
  const delegateCapability = snapshot.command_capabilities?.frontier_delegate || {};
  const delegateAllowed = state.me.authority.includes("frontier.delegate");
  const parent = snapshot.tasks?.find(task => !task.title.startsWith("[DELEGATE]"));
  const delegate = el("button", "发起 DELEGATE 委派"); delegate.append(icon("git-branch"));
  delegate.disabled = !state.online || !delegateAllowed || delegateCapability.available === false || !parent;
  delegate.title = !delegateAllowed ? "需要权限：frontier.delegate"
    : delegateCapability.available === false ? (delegateCapability.reason || "Frontier 委派未开启")
    : !parent ? "需要先创建父任务"
    : "R3：创建 Child Session、隔离 Worktree/Branch 与 Return Contract；仅在 Parent Review 接受后合并。";
  // The hard budget is set before the call; the gateway meter refuses calls past it.
  delegate.onclick = () => edit("frontier_delegate", {title: parent.title, target: parent.task_id,
    budget: delegateCapability.budget_limit,
    owner_session_id: state.me.sessions?.[0] || ""});
  const button = el("button", "发起 CONSULT 咨询"); button.append(icon("orbit"));
  const allowed = state.me.authority.includes("frontier.consult");
  button.disabled = !state.online || !allowed || capability.available === false;
  button.title = !allowed ? "需要权限：frontier.consult"
    : capability.available === false ? (capability.reason || "Frontier advisor 未绑定")
    : "经 CCR 网关向 Frontier 请求只读建议；不创建 Child，不合并主线。";
  button.onclick = () => edit("frontier_consult", {
    parent_task_id: snapshot.tasks?.[0]?.task_id || "tsk_console",
    owner_session_id: state.me.sessions?.[0] || ""});
  actions.append(button, delegate);
  if (capability.available === false) actions.append(el("p", "CONSULT：" + capability.reason, "muted"));
  if (delegateCapability.available === false) actions.append(el("p", "DELEGATE：" + delegateCapability.reason, "muted"));
  else if (delegateCapability.permission_mode) actions.append(el("p", "DELEGATE Child 权限模式：" + delegateCapability.permission_mode, "muted"));
  $("content").append(actions);
  if (snapshot.delegate_runs?.length) {
    $("content").append(el("h2", "委派执行（Child / Worktree）", "section-heading"));
    renderRecords(snapshot.delegate_runs, "delegate_runs");
  }
}
const evidenceStages = {requirement:"需求", task:"任务", delegation:"委派", invocation:"模型调用", artifact:"产物 / Patch",
  tests:"Parent 验收", review:"Owner Review", commit:"合入提交"};
const evidenceStatus = {PRESENT:"已记录", PENDING:"尚未到达", MISSING:"记录缺失", FAILED:"验收失败", NOT_REACHED:"未到达（运行已结束）",
  NOT_APPLICABLE:"不适用", COMPLETE:"链路完整", IN_PROGRESS:"进行中", BROKEN:"链路断裂"};
async function renderEvidence() {
  const project = state.project, epoch = state.epoch;
  const intro = el("article", undefined, "card");
  intro.append(cardTitle("git-commit-horizontal", "证据链"));
  intro.append(el("p", "每个节点都来自已有 Infra 记录；缺少记录时显示“记录缺失”，不会根据后续阶段推断。", "muted"));
  $("content").append(intro);
  let graph;
  try { graph = await api("/api/evidence?project_id=" + encodeURIComponent(project)); }
  catch (error) { if (epoch === state.epoch && project === state.project) empty("证据链不可用", error.message, "unplug"); icons(); return; }
  if (epoch !== state.epoch || project !== state.project || state.section !== "evidence") return;
  if (!graph.chains.length) { empty("暂无证据链", "Frontier DELEGATE 结果会在这里按阶段展示。", "git-commit-horizontal"); icons(); return; }
  $("result-count").textContent = graph.chains.length + " 条";
  for (const chain of graph.chains) {
    const section = el("article", undefined, "card evidence-chain");
    const heading = cardTitle("git-branch", "委派 " + chain.request_id);
    heading.append(evidenceBadge(chain.chain_state));
    section.append(heading, el("p", "执行状态：" + (labels[chain.run_state] || chain.run_state) + " · " + chain.run_state, "muted"));
    const list = el("ol", undefined, "evidence-steps");
    for (const node of chain.nodes) {
      const item = el("li");
      const title = el("h3", evidenceStages[node.stage] || node.stage); title.append(" ", evidenceBadge(node.status));
      item.append(title);
      if (node.summary) item.append(el("p", node.summary));
      if (node.ref || node.source) item.append(el("p", [node.ref, node.source && "来源 " + node.source].filter(Boolean).join(" · "), "muted mono"));
      list.append(item);
    }
    section.append(list); $("content").append(section);
  }
  icons();
}
function evidenceBadge(code) {
  const tone = ["PRESENT", "COMPLETE"].includes(code) ? "good" : ["MISSING", "FAILED", "BROKEN"].includes(code) ? "bad"
    : ["PENDING", "IN_PROGRESS"].includes(code) ? "wait" : "";
  return el("span", (evidenceStatus[code] || code) + " · " + code, "status " + tone);
}
function renderOperations() {
  if (!state.project) { empty("选择一个项目", "", "folder-open"); return; }
  const actions = el("div", undefined, "operation-actions");
  for (const [kind, label, symbol] of [["create_backup","备份 Infra","database-backup"],
      ["export_audit","导出审计","download"], ["export_evidence","导出证据","file-down"]]) {
    const button = el("button", label); button.append(icon(symbol));
    const authority = {create_backup:"infra.backup",export_audit:"audit.export",export_evidence:"evidence.export"}[kind];
    button.disabled = !state.online || !state.me.authority.includes(authority);
    if (button.disabled) button.title = "需要权限：" + authority;
    button.onclick = () => edit(kind, {target:"infra"}); actions.append(button);
  }
  $("content").append(actions);
  const card = el("article", undefined, "card");
  card.append(cardTitle("wrench", "运维作业"));
  card.append(recordTable(state.snapshot.operations || [], "operations"));
  $("content").append(card);
}
function primarySession(snapshot) {
  const bound = new Set(state.me?.sessions || []);
  return (snapshot?.sessions || []).find(s => s.application_id === "a2cm" && s.role_id === "a2cm.primary"
    && s.lifecycle === "ACTIVE" && bound.has(s.session_id))?.session_id || null;
}
async function edit(kind, row) {
  if (!state.online || state.pending) return;
  let snapshot = state.snapshot;
  if (kind === "create_project" && state.project) {
    try { snapshot = await api("/api/snapshot"); }
    catch (error) { notice(error.message); return; }
  }
  state.editor = { kind, row, revision: snapshot.revision, project: kind === "create_project" ? null : state.project || null };
  if (["create_backup", "restore_drill", "frontier_delegate"].includes(kind)) {
    try {
      state.editor.grant = await api("/api/authorizations", {kind, project_id:state.project,
        target:kind === "restore_drill" ? row.job_id : kind === "frontier_delegate" ? row.target : "infra",
        expected_revision:snapshot.revision});
    } catch (error) { notice(error.message); return; }
  }
  const config = editors[kind];
  $("editor-title").textContent = config.title;
  $("editor-label").textContent = config.label;
  $("editor-fields").replaceChildren();
  for (const [name, label, type, options] of config.fields) {
    const field = el(type === "select" ? "select" : type === "lines" ? "textarea" : "input"); field.id = "field-" + name;
    const caption = el("label", label); caption.htmlFor = field.id;
    field.required = type !== "lines";
    if (type === "select") for (const option of options) field.add(new Option(option, option));
    else if (type === "lines") field.rows = 2;
    else {
      field.type = type;
      if (type === "number") {
        const bounds = config.bounds || {min: -100, max: 100};
        field.min = bounds.min; field.max = bounds.max; field.step = 1;
        field.value = row?.[name] ?? bounds.initial ?? 0;
      } else if (["frontier_consult", "frontier_delegate"].includes(kind) && row?.[name]) field.value = row[name];
    }
    $("editor-fields").append(caption, field);
  }
  $("editor-context").textContent = row?.title || (state.snapshot.project?.name ?? "工作空间");
  if (state.editor.grant && kind === "frontier_delegate") $("editor-context").textContent = "R3 · " + state.editor.grant.scope + "。" + state.editor.grant.effect + "。父任务：" + state.editor.grant.target;
  else if (state.editor.grant) $("editor-context").textContent = "R3 · 整个 Infra 数据库，包含全部项目及私有领域数据。仅创建本地备份/新实例，不覆盖运行中的数据库。目标：" + state.editor.grant.target;
  $("editor-input").value = ""; $("editor-error").textContent = "";
  $("editor").showModal(); $("editor-input").focus();
}
async function submitEditor(event) {
  event.preventDefault();
  if (!state.online || state.pending) return;
  const editor = state.editor;
  const text = $("editor-input").value.trim();
  if (!text) return;
  const config = editors[editor.kind], parameters = {[config.main]:text};
  for (const [name,,type] of config.fields) parameters[name] = type === "number" ? Number($("field-" + name).value)
    : type === "lines" ? $("field-" + name).value.split("\n").map(item => item.trim()).filter(Boolean) : $("field-" + name).value;
  if (editor.kind === "review_candidate") {
    parameters.candidate_id = editor.row.candidate_id; parameters.primary_session_id = primarySession(state.snapshot);
  }
  if (editor.kind === "answer_issue") parameters.issue_id = editor.row.issue_id;
  if (editor.kind === "change_priority") parameters.session_id = editor.row.session_id;
  if (editor.kind === "review_delegation") parameters.relation_id = editor.row.relation_id;
  if (editor.kind === "cancel_child") parameters.request_id = editor.row.request_id;
  if (editor.kind === "send_message") parameters.reply_to = state.reference;
  if (editor.grant) {
    if (parameters.confirmation !== editor.grant.confirmation) {
      $("editor-error").textContent = "目标复述不一致，操作未执行。"; return;
    }
    parameters.target = editor.grant.target; parameters.authorization_ref = editor.grant.authorization_ref;
  }
  const command = {operation_id: crypto.randomUUID(), expected_revision: editor.revision, project_id: editor.project,
    kind: editor.kind, parameters};
  state.pending = command; $("submit-editor").disabled = true;
  try {
    const receipt = await api("/api/commands", command);
    completeReceipt(receipt);
  } catch (error) {
    if (error.status) {
      state.pending = null;
      $("editor-error").textContent = error.status === 409 ? "状态已变化，草稿已保留。同步后请再次审查并提交。" : error.message;
      await refresh();
      state.editor.revision = state.snapshot?.revision;
    } else {
      $("editor-error").textContent = "提交结果未知，正在按原操作编号对账。";
      await reconcile();
    }
  } finally { $("submit-editor").disabled = !state.online || !!state.pending; }
}
function completeReceipt(receipt) {
  const kind = state.pending?.kind; state.pending = null;
  if (kind?.startsWith("export_")) {
    const url = URL.createObjectURL(new Blob([JSON.stringify(receipt.result, null, 2)], {type:"application/json"}));
    const link = el("a"); link.href = url; link.download = kind + ".json"; link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  $("editor").close();
  if (kind === "send_message") { $("message-input").value = ""; state.reference = null; }
  if (kind === "create_project") navigate("conversation", receipt.project_id);
  else refresh();
}
async function reconcile() {
  if (!state.pending) return;
  try { completeReceipt(await api("/api/operations/" + encodeURIComponent(state.pending.operation_id))); }
  catch (error) {
    if (error.status === 404) {
      // A receipt may still be committing. Keep the original ID and reconcile on the next sync.
      notice("操作尚未查到，保留原操作编号等待对账：" + state.pending.operation_id);
    } else notice("结果未知，暂时禁止再次提交。同步后继续对账。");
  }
}
function logoutLocal() {
  state.me = null; state.snapshot = null; ++state.epoch;
  if (state.stream) state.stream.close(); state.stream = null;
  $("workspace").hidden = true; $("login").hidden = false;
  $("editor").close(); $("token").value = "";
}
async function boot() {
  try { state.me = await api("/api/me"); $("actor").textContent = state.me.actor_id;
    $("login").hidden = true; $("workspace").hidden = false; route(); }
  catch (_) { logoutLocal(); } icons();
}
$("login-form").onsubmit = async event => { event.preventDefault(); $("login-error").textContent = "";
  try { await api("/api/login", {token: $("token").value}); $("token").value = ""; await boot(); }
  catch (error) { $("login-error").textContent = error.message; } };
$("logout").onclick = async () => { try { await api("/api/logout", {}); logoutLocal(); } catch (error) { notice(error.message); } };
$("refresh").onclick = async () => { await refresh(true); await reconcile(); };
$("debug-toggle").onclick = () => {
  state.debug = !state.debug;
  $("debug-toggle").setAttribute("aria-pressed", String(state.debug));
  $("debug-notice").hidden = !state.debug;
  if (state.selected && !$("inspector").hidden) detail(state.selected.row, state.selected.section, state.lastFocus);
};
$("menu").onclick = () => $("sidebar").classList.toggle("open");
$("project-select").onchange = event => navigate(event.target.value ? "conversation" : "projects", event.target.value);
$("message-form").onsubmit = async event => {
  event.preventDefault();
  if (!state.online || state.pending || !state.me.authority.includes("conversation.send")) return;
  const content = $("message-input").value.trim();
  if (!content) return;
  const command = {operation_id: crypto.randomUUID(), expected_revision: state.snapshot.revision,
    project_id: state.project, kind:"send_message", parameters:{content, reply_to:state.reference}};
  state.pending = command; connected(state.online);
  try { completeReceipt(await api("/api/commands", command)); }
  catch (error) {
    if (error.status) {
      state.pending = null;
      await refresh();
      notice(error.status === 409 ? "状态已变化，消息草稿已保留。审查后重新发送。" : error.message);
    } else { notice("发送结果未知，保留原操作编号等待对账。"); await reconcile(); }
  }
  connected(state.online);
};
$("clear-reference").onclick = () => { state.reference = null; render(); };
$("palette-input").oninput = event => renderPalette(event.target.value);
$("filter").oninput = event => { state.filter = event.target.value; const p = new URLSearchParams(location.hash.slice(1)); p.set("filter", state.filter); history.replaceState(null, "", "#" + p); render(); };
$("create").onclick = () => edit(state.section === "projects" ? "create_project" : state.section === "sessions" ? "create_session" : "create_task");
$("close-detail").onclick = () => { $("inspector").hidden = true; if (state.lastFocus?.isConnected) state.lastFocus.focus(); };
$("cancel-editor").onclick = $("cancel-action").onclick = () => $("editor").close();
$("editor-form").onsubmit = submitEditor;
window.addEventListener("hashchange", route);
window.addEventListener("online", async () => { await refresh(true); await reconcile(); });
window.addEventListener("offline", () => connected(false));
document.addEventListener("visibilitychange", () => { if (document.hidden) { if (state.stream) state.stream.close(); state.stream = null; connected(false); } else refresh(true); });
window.addEventListener("keydown", event => { if (event.key === "Escape" && !$("editor").open) { $("sidebar").classList.remove("open"); $("inspector").hidden = true; } });
window.addEventListener("keydown", event => {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
    event.preventDefault(); renderPalette(); $("palette").showModal(); $("palette-input").focus();
  }
});
// Network recovery does not always produce a browser online event (for example,
// a reverse proxy restarting while the network interface remains connected).
setInterval(async () => {
  if (state.me && !state.online && !document.hidden) {
    await refresh(true);
    if (state.online) await reconcile();
  }
}, 3000);
setInterval(() => { if (state.me && !document.hidden && state.online) loadResources(); }, 10000);
boot();
