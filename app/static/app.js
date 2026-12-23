const $ = (s) => document.querySelector(s);
// Signed out (cookie expired or password changed): go to the sign-in page.
const _fetch = window.fetch.bind(window);
window.fetch = async (...a) => {
  let r; try { r = await _fetch(...a); } catch (e) { netWarn(true); throw e; }
  netWarn([502, 503, 504].includes(r.status));
  if (r.status === 401) location.href = "/login"; return r;
};
// The page refreshes itself; when it can't, say so instead of quietly showing old numbers.
let _netOk = Date.now(), _netBad = false;
function netWarn(bad) {
  const el = $("#netWarn"); if (!el) return;
  if (!bad) { _netOk = Date.now(); if (_netBad) { _netBad = false; el.hidden = true; } return; }
  if (!_netBad) { _netBad = true; el.innerHTML = `<b>Not updating.</b> LeadSearch can't be reached, so what you see is from ${new Date(_netOk).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}. It keeps trying.`; el.hidden = false; }
}
window.addEventListener("offline", () => netWarn(true));
window.addEventListener("online", () => loadStats().catch(() => {}));
let pollTimer = null, _rescreening = false, _aes = [], _pipeHold = true;   // Pipe locked until the server says otherwise
function esc(s) { return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }
// Only touch the DOM when the markup actually changed — the dashboard polls every
// 2s while running, and blind re-renders make the page flicker and jump.
function setHTML(el, html) { if (!el || el._html === html) return false; el._html = html; el.innerHTML = html; return true; }
const _isoDay = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
function cssVar(n) { return getComputedStyle(document.documentElement).getPropertyValue(n).trim(); }
async function readResponse(r) {
  const t = await r.text(); let d; try { d = JSON.parse(t); } catch { d = { detail: t.trimStart().startsWith("<") || [502, 503, 504].includes(r.status) ? "The server is restarting or busy. Wait a minute and refresh the page: anything already written is saved." : (t.slice(0, 300) || `HTTP ${r.status}`) }; }
  if (!r.ok) throw new Error(d.detail || `HTTP ${r.status}`); return d;
}

// ── Theme ─────────────────────────────────────────────────────────────────
function setTheme(t) { document.documentElement.dataset.theme = t; try { localStorage.setItem("ls-theme", t); } catch {} $("#themeToggle").textContent = t === "dark" ? "☀" : "☾"; }
(function initTheme() { let t = "dark"; try { t = localStorage.getItem("ls-theme") || "dark"; } catch {} document.documentElement.dataset.theme = t; })();
$("#themeToggle").addEventListener("click", () => {
  setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark");
  Object.values(_charts).forEach((c) => c.destroy()); for (const k in _charts) delete _charts[k];
  loadAnalytics();
});

// ── Router ──────────────────────────────────────────────────────────────────
const PAGES = { dashboard: "Dashboard", leads: "Leads", review: "Needs review", duplicates: "Duplicates", pipedrive: "Pipedrive", licheck: "LinkedIn check", gtm: "GTM Sheet", written: "Written on Pipedrive", leadstatus: "Lead Status", services: "Services" };
// "#leads/rejected" opens the Leads page filtered to that status (dashboard tiles link here).
// "#leads/accepted?ae=Rahul&from=…&to=…" lists the leads behind one AE Workload bar.
let _statusFilter = "all", _aeF = null;
function setPage(hash) {
  const [path, query] = String(hash || "").split("?");
  let [p, sub] = path.split("/");
  if (!PAGES[p]) p = "dashboard";
  if (p === "leads") {
    const q = new URLSearchParams(query || ""), ae = q.get("ae");
    const aeF = ae ? { ae, from: q.get("from") || "", to: q.get("to") || "" } : null;
    const s = sub || "all";
    if (s !== _statusFilter || JSON.stringify(aeF) !== JSON.stringify(_aeF)) { _statusFilter = s; _aeF = aeF; if (typeof loadLeads === "function") loadLeads(); }
  }
  document.querySelectorAll(".page").forEach((s) => (s.hidden = s.dataset.page !== p));
  $("#pageTitle").textContent = PAGES[p]; $("#pageTitle").hidden = p === "dashboard";   // the dashboard has its greeting
  document.querySelectorAll(".nav-item").forEach((n) => n.classList.toggle("active", n.dataset.page === p));
  if (p === "gtm") setTimeout(() => { if (typeof gtmLoad === "function") gtmLoad(); }, 0);   // counts the numbers when you open the page (read-only)
  if (p === "pipedrive") setTimeout(() => { if (typeof pdPreview === "function" && !_pdLoading) pdPreview("auto"); }, 0);   // after the script has fully loaded   // the list is already there when you open the page
}
window.addEventListener("hashchange", () => setPage(location.hash.slice(1)));

// ── Greeting ────────────────────────────────────────────────────────────────
// US federal holidays: wished from two days before until the end of the day itself, by the viewer's own date.
function holidayWish(now = new Date()) {
  const nth = (y, m, wd, n) => { const d = new Date(y, m, 1); d.setDate(1 + ((wd - d.getDay() + 7) % 7) + (n - 1) * 7); return d; };   // wd: 0 = Sunday
  const lastMon = (y, m) => { const d = new Date(y, m + 1, 0); d.setDate(d.getDate() - ((d.getDay() + 6) % 7)); return d; };
  const days = (y) => [
    [new Date(y, 0, 1), "Happy New Year"],
    [nth(y, 0, 1, 3), "Wishing you a meaningful Martin Luther King Jr. Day"],
    [nth(y, 1, 1, 3), "Happy Presidents' Day"],
    [lastMon(y, 4), "Wishing you a peaceful Memorial Day"],
    [new Date(y, 5, 19), "Happy Juneteenth"],
    [new Date(y, 6, 4), "Happy Independence Day"],
    [nth(y, 8, 1, 1), "Happy Labor Day"],
    [nth(y, 9, 1, 2), "Happy Columbus Day"],
    [new Date(y, 10, 11), "Wishing you a meaningful Veterans Day"],
    [nth(y, 10, 4, 4), "Happy Thanksgiving"],
    [new Date(y, 11, 25), "Merry Christmas"],
  ];
  const y = now.getFullYear(), day = (d) => Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()) / 864e5;   // UTC: no clock changes
  const hit = [...days(y), ...days(y + 1)].find(([d]) => day(d) - day(now) >= 0 && day(d) - day(now) <= 2);
  return hit ? `${hit[1]}, Beyond Border` : "";
}
function greet() { const h = new Date().getHours(); const g = h < 12 ? "morning" : h < 18 ? "afternoon" : "evening"; const el = $("#greeting"), t = holidayWish() || `Good ${g},`; if (el && el.textContent !== t) el.textContent = t; }
greet(); setInterval(greet, 60000);   // a page left open changes over by itself

// ── Upload / actions ──────────────────────────────────────────────────────
const fileInput = $("#fileInput"), filedrop = $("#filedrop");
filedrop.addEventListener("dragover", (e) => { e.preventDefault(); filedrop.classList.add("drag"); });
filedrop.addEventListener("dragleave", () => filedrop.classList.remove("drag"));
filedrop.addEventListener("drop", (e) => { e.preventDefault(); filedrop.classList.remove("drag"); if (e.dataTransfer.files.length) uploadFile(e.dataTransfer.files[0]); });
fileInput.addEventListener("change", () => { if (fileInput.files.length) uploadFile(fileInput.files[0]); });
const _FD_IDLE = { icon: "⬆", text: "Drop a leads CSV or <b>browse</b>", hint: "or use ↓ Pull to read from Google Sheets" };
function setDrop(state, icon, text, hint) {
  filedrop.classList.remove("busy", "done", "fail"); if (state) filedrop.classList.add(state);
  $("#fdIcon").innerHTML = icon; $("#fdText").innerHTML = text; $("#fdHint").innerHTML = hint;
}
let _uploading = false, _dropReset = null;
async function uploadFile(file) {
  if (_uploading) return;
  _uploading = true; clearTimeout(_dropReset);
  // The drop box is on the Pipeline page, so it shows the progress itself.
  setDrop("busy", '<span class="fd-spinner"></span>', `Uploading <b>${esc(file.name)}</b> — reading the columns and adding leads…`, "This takes a few seconds. Please keep this page open.");
  const m = $("#uploadMsg"); m.className = "msg"; m.textContent = `Uploading ${file.name}…`;
  const fd = new FormData(); fd.append("file", file);
  try {
    const d = await readResponse(await fetch("/api/upload", { method: "POST", body: fd }));
    const blocks = (d.blocks || []).length > 1 ? ` · ${d.blocks.length} different column layouts detected and mapped separately` : "";
    setDrop("done", "✓", `Added <b>${d.inserted}</b> lead${d.inserted === 1 ? "" : "s"} from ${esc(file.name)}${blocks}`, `<a href="#leads" class="fd-link">View leads →</a> · then click ▶ Run pipeline`);
    m.className = "msg ok"; m.textContent = `Added ${d.inserted} leads${blocks}. Click “Run pipeline”.`;
    refresh();
  } catch (e) {
    setDrop("fail", "⚠", `Upload failed: ${esc(e.message)}`, "Fix the file and drop it again.");
    m.className = "msg err"; m.textContent = e.message;
  } finally {
    _uploading = false; fileInput.value = "";
    _dropReset = setTimeout(() => setDrop("", _FD_IDLE.icon, _FD_IDLE.text, _FD_IDLE.hint), 12000);
  }
}
$("#runBtn").addEventListener("click", async () => { const b = $("#runBtn"); b.disabled = true; try { const d = await readResponse(await fetch("/api/run", { method: "POST" })); $("#uploadMsg").className = "msg ok"; $("#uploadMsg").textContent = `Processing ${d.queued} queued leads…`; startPolling(); } catch (e) { $("#uploadMsg").className = "msg err"; $("#uploadMsg").textContent = e.message; } finally { setTimeout(() => (b.disabled = false), 1500); } });
$("#resetBtn")?.addEventListener("click", async () => { if (!confirm("Delete all leads and results?")) return; await fetch("/api/reset", { method: "POST" }); refresh(); });
$("#pullBtn").addEventListener("click", async () => { const m = $("#uploadMsg"); m.className = "msg"; m.textContent = "Pulling leads…"; try { const d = await readResponse(await fetch("/api/sheets/pull", { method: "POST" })); const bd = d.tabs ? " (" + Object.entries(d.tabs).map(([t, n]) => `${t}: ${n}`).join(", ") + ")" : ""; m.className = "msg ok"; m.textContent = `Pulled ${d.inserted} leads${bd}.`; refresh(); } catch (e) { m.className = "msg err"; m.textContent = e.message; } });
$("#pushBtn").addEventListener("click", async () => {
  const m = $("#uploadMsg");
  if (_autoPushing) { m.className = "msg"; m.textContent = "Automation is already pushing leads to the sheet automatically — no need to click Push. Pause “Push” in the automation bar to push manually."; return; }
  m.className = "msg"; m.textContent = "Pushing…";
  try {
    const d = await readResponse(await fetch("/api/sheets/push", { method: "POST" }));
    m.className = "msg ok"; const parts = []; if (d.added) parts.push(`added ${d.added}`); if (d.updated) parts.push(`updated ${d.updated}`);
    m.textContent = (parts.length ? `Sheet synced — ${parts.join(", ")}` : "Sheet already up to date") + ` · ${d.unchanged || 0} unchanged` + (d.in_review ? ` · ${d.in_review} in review not pushed (accept or reject them first)` : "") + "." + ((d.incomplete || []).length ? ` Held back, incomplete: ${d.incomplete.join("; ")}.` : "") + (d.report && d.report.changed ? ` GTM report: ${d.report.changed} cell(s) recounted.` : "") + (d.marked_in_progress ? ` ${d.marked_in_progress} lead(s) marked In Progress in the lead sheet.` : "") + (d.source_issue ? ` ${d.source_issue}` : "") + (d.report_issue ? ` GTM report issue: ${d.report_issue}` : "");
  } catch (e) { m.className = "msg err"; m.textContent = e.message; }
});
$("#baselineBtn")?.addEventListener("click", async () => { if (!confirm("Mark ALL current source rows as seen (skip them)?")) return; const m = $("#uploadMsg"); m.className = "msg"; m.textContent = "Baselining…"; try { const d = await readResponse(await fetch("/api/sheets/baseline", { method: "POST" })); m.className = "msg ok"; m.textContent = `Baselined ${d.baselined} rows.`; } catch (e) { m.className = "msg err"; m.textContent = e.message; } });

// ── Pipeline animation ──────────────────────────────────────────────────────
const STAGE_NODE = { extracting: 2, querying: 3, searching: 4, matching: 5, "scraping profile": 6, screening: 7, done: 8, provided: 8, no_linkedin: 8 };
function updatePipeline(st) {
  const pipe = $("#pipeline"); if (!pipe) return;
  const running = st.running && st.current; pipe.classList.toggle("running", !!running);
  let active = 0;
  if (running) { active = STAGE_NODE[st.current.stage] || 1; $("#pipelineNow").textContent = `${st.current.stage || "working"} · ${st.current.name || ""}`.trim(); }
  else { const s = st.stats || {}; const done = (s.accepted || 0) + (s.review || 0) + (s.rejected || 0); active = done > 0 ? 8 : 0; $("#pipelineNow").textContent = done > 0 ? `Idle · ${done} processed` : "Idle"; }
  document.querySelectorAll("#snake .node").forEach((n) => { const i = +n.dataset.i; n.classList.toggle("done", running ? i < active : i <= active); n.classList.toggle("active", running && i === active); });
  const frac = active <= 1 ? 0 : ((active - 1) / 7) * 100;
  $("#trackDone").setAttribute("stroke-dasharray", `${(!running && active === 8) ? 100 : frac} 100`);
}

// ── Render helpers ──────────────────────────────────────────────────────────
function badge(status, stage) { const label = status === "processing" && stage ? stage : status; const spin = status === "processing" ? '<span class="spin">◠</span>' : ""; return `<span class="badge ${status}">${spin}${esc(label)}</span>`; }
const SOURCE_LABELS = { linkedin: "LinkedIn profile", "linkedin (provided)": "LinkedIn (provided)", scholar: "Google Scholar / ResearchGate", github: "GitHub", company: "Company page", imdb: "IMDb", social: "Social profile", news: "News / article", pdf: "PDF document", "other link": "Other link", personal_or_other: "Personal site / other" };
function prettyUrl(u) { u = String(u || "").replace(/^https?:\/\//, "").replace(/^www\./, "").replace(/\/$/, ""); return u.length > 40 ? u.slice(0, 40) + "…" : u; }
function topMatch(lead) { const c = (lead.candidates || [])[0], ch = lead.chosen; const src = ch && ch.url ? ch : c; if (!src) return '<span class="sub">—</span>'; const label = SOURCE_LABELS[src.source_type] || src.source_type || "—"; return `<div class="tm-label">${esc(label)}</div><a class="tm-url" href="${src.url}" target="_blank" rel="noopener">${esc(prettyUrl(src.url))}</a>`; }
function tierChip(s) { if (!s || !s.tier) return '<span class="sub">—</span>'; const t = esc(s.tier); return `<span class="tier ${t}">${t}</span>`; }
function rowActions(l) { let b = ""; if (l.status === "review") b += `<button class="mini ok" data-accept="${l.id}">Accept</button><button class="mini no" data-reject="${l.id}">Reject</button>`; else if (l.status === "accepted") b += `<button class="mini no" data-reject="${l.id}">Reject</button>`; else if (l.status === "rejected") b += `<button class="mini" data-restore="${l.id}">Restore</button>`; b += `<button class="link-btn" data-open="${l.id}">Details ▸</button><button class="icon-del" data-delete="${l.id}" title="Delete lead" aria-label="Delete lead"><svg width="15" height="15" viewBox="0 0 24 24"><path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/></svg></button>`; return `<div class="row-actions">${b}</div>`; }
// AE column: a dropdown right in the table (merged-away duplicates just show text).
let _ownerById = {};
function aeCell(l) {
  // A merged-away duplicate shows (and changes) the merged lead's AE: same person, one AE.
  const owner = l.status === "duplicate" && l.merged_into ? (_ownerById[l.merged_into] || "") : l.owner;
  if (!_aes.length) return owner ? `<span class="ae">${esc(owner)}</span>` : '<span class="sub">—</span>';
  const title = l.status === "duplicate" ? `Same person as #${l.merged_into} — sets #${l.merged_into}'s AE` : "Change AE — updates the Pipedrive sheet and GTM report";
  return `<select class="ae-select" data-ae="${l.id}" title="${title}">${owner ? "" : '<option value="" selected>—</option>'}${_aes.map((a) => `<option ${a === owner ? "selected" : ""}>${esc(a)}</option>`).join("")}</select>`;
}
async function changeAE(id, owner, sel) {
  sel.disabled = true;
  try {
    const d = await readResponse(await fetch(`/api/leads/${id}/owner`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ owner }) }));
    sel.classList.add("saved"); sel.title = d.synced ? "Saved — updating the Pipedrive sheet and GTM report now" : "Saved";
    setTimeout(refresh, 600);
  } catch (e) { alert(e.message); refresh(); }
  finally { sel.disabled = false; }
}
function wireRowButtons(root) {
  root.querySelectorAll("[data-ae]").forEach((s) => { s.addEventListener("click", (e) => e.stopPropagation()); s.addEventListener("change", (e) => { e.stopPropagation(); if (s.value) changeAE(s.dataset.ae, s.value, s); }); });
  root.querySelectorAll("[data-open]").forEach((b) => b.addEventListener("click", (e) => { e.stopPropagation(); openDrawer(b.dataset.open); }));
  root.querySelectorAll("[data-accept]").forEach((b) => b.addEventListener("click", (e) => { e.stopPropagation(); acceptTop(b.dataset.accept); }));
  root.querySelectorAll("[data-reject]").forEach((b) => b.addEventListener("click", (e) => { e.stopPropagation(); rejectLead(b.dataset.reject); }));
  root.querySelectorAll("[data-restore]").forEach((b) => b.addEventListener("click", (e) => { e.stopPropagation(); restoreLead(b.dataset.restore); }));
  root.querySelectorAll("[data-delete]").forEach((b) => b.addEventListener("click", (e) => { e.stopPropagation(); deleteLead(b.dataset.delete); }));
}
async function deleteLead(id) {
  if (!confirm(`Delete lead #${id}? This can't be undone.`)) return false;
  try { await readResponse(await fetch(`/api/leads/${id}`, { method: "DELETE" })); } catch (e) { alert(e.message); return false; }
  refresh(); return true;
}
// Accept keeps the lead's own chosen profile (or none, when nothing was found
// online) — picking a different candidate is done in Details.
async function acceptTop(id) { try { await readResponse(await fetch(`/api/leads/${id}/accept`, { method: "POST" })); } catch (e) { alert(e.message); } refresh(); }
let _toastTimer = null;
function toast(text, { err = false, undo = null } = {}) {
  const t = $("#toast"), u = $("#toastUndo"); clearTimeout(_toastTimer);
  $("#toastText").textContent = text; t.classList.toggle("err", err); u.hidden = !undo;
  u.onclick = () => { t.hidden = true; undo && undo(); };
  t.hidden = false; _toastTimer = setTimeout(() => (t.hidden = true), 10000);
}
async function rejectLead(id) {
  try { await readResponse(await fetch(`/api/leads/${id}/reject`, { method: "POST" })); toast(`Lead #${id} rejected.`, { undo: () => restoreLead(id) }); }
  catch (e) { toast(`Lead #${id} was NOT rejected: ${e.message}`, { err: true }); refresh(); return false; }
  refresh(); return true;
}
async function restoreLead(id) {
  try { const d = await readResponse(await fetch(`/api/leads/${id}/restore`, { method: "POST" })); toast(`Lead #${id} is back in ${d.status === "accepted" ? "Accepted" : "Review"}.`); }
  catch (e) { toast(`Lead #${id} was not restored: ${e.message}`, { err: true }); refresh(); return false; }
  refresh(); return true;
}

// ── Views ───────────────────────────────────────────────────────────────────
// ── Leads: filter by channel ─────────────────────────────────────────────
const _CHAN_LABEL = { all: "All", Meta: "Meta", Website: "Website", WhatsApp: "WhatsApp (bot)" };
const _CHAN_ORDER = ["Meta", "Website", "WhatsApp"];
// Date filter shared by the Leads, Pipedrive and Written pages: a preset or an exact date.
function dayMatches(day, f) {
  if (f.when === "all") return true;
  if (f.when === "date") return !f.date || day === f.date;
  return pdWhen(day).includes(f.when);
}
function wireDateFilter(sel, input, f, onChange) {
  $(sel).addEventListener("change", (e) => {
    f.when = e.target.value;
    if (f.when === "date") { try { $(input).showPicker(); } catch {} }
    else { f.date = ""; $(input).value = ""; }
    onChange();
  });
  $(input).addEventListener("change", (e) => {
    f.date = e.target.value; f.when = f.date ? "date" : "all"; $(sel).value = f.when;
    onChange();
  });
}
const _tsDay = (t) => t ? _isoDay(new Date(t * 1000)) : "";
const _leadF = { when: "all", date: "" };
// Rejected leads are dated by when they were rejected; the others by when they came in.
const _leadDay = (l) => _tsDay(l.status === "rejected" ? (l.rejected_at || l.updated_at) : l.created_at);
let _chanFilter = "all";
try { _chanFilter = localStorage.getItem("ls-chan") || "all"; } catch {}
function renderChannelFilter(leads) {
  const counts = {};
  leads.forEach((l) => { const c = l.channel || "Not provided"; counts[c] = (counts[c] || 0) + 1; });
  // Meta / Website / WhatsApp always shown; any other channel only if it has leads.
  const chans = [..._CHAN_ORDER, ...Object.keys(counts).filter((c) => !_CHAN_ORDER.includes(c)).sort()];
  if (_chanFilter !== "all" && !chans.includes(_chanFilter)) _chanFilter = "all";
  const chip = (key, label, n) => `<button class="chan-chip${_chanFilter === key ? " active" : ""}" data-chan="${esc(key)}" role="tab" aria-selected="${_chanFilter === key}">${esc(label)} <span class="n">${n}</span></button>`;
  setHTML($("#chanFilter"), chip("all", "All", leads.length) + chans.map((c) => chip(c, _CHAN_LABEL[c] || c, counts[c] || 0)).join(""));
}
$("#chanFilter").addEventListener("click", (e) => {
  const b = e.target.closest("[data-chan]"); if (!b) return;
  _chanFilter = b.dataset.chan;
  try { localStorage.setItem("ls-chan", _chanFilter); } catch {}
  loadLeads();
});

const _fmtDay = (d) => new Date(d + "T00:00").toLocaleDateString([], { day: "numeric", month: "short" });
function renderStatusBar() {
  const el = $("#statusBar"); if (!el) return;
  if (_aeF) {
    const when = !_aeF.from ? `up to ${_fmtDay(_aeF.to)}` : _aeF.from === _aeF.to ? `on ${_fmtDay(_aeF.from)}` : `${_fmtDay(_aeF.from)} – ${_fmtDay(_aeF.to)}`;
    el.hidden = false;
    setHTML(el, `Showing: accepted leads assigned to <b>${esc(_aeF.ae)}</b> ${when} <a href="#leads/accepted" class="sb-clear" title="Show all accepted leads">✕ clear AE filter</a>`);
    return;
  }
  el.hidden = _statusFilter === "all";
  setHTML(el, _statusFilter === "all" ? "" : `Showing: <b>${esc(_statusFilter)}</b> leads <a href="#leads" class="sb-clear" title="Show all statuses">✕ show all</a>`);
}

// AE view (from an AE Workload bar): that AE's accepted leads assigned in the
// bar's period — the same rule the chart counts by, so the numbers match.
const _LEAD_HEAD = `<tr><th>#</th><th>Name</th><th>Channel</th><th>Status</th><th>Top match</th><th>AE</th><th></th></tr>`;
const _AE_HEAD = `<tr><th>#</th><th>Name</th><th>Email</th><th>Phone</th><th>LinkedIn</th><th>Channel</th><th>Visa</th><th>Assigned</th><th>Pipedrive deal</th><th></th></tr>`;
function _aeMatches(l) {
  if (l.status !== "accepted" || l.owner !== _aeF.ae || !l.assigned_at || l.id <= _sinceId) return false;
  const d = _tsDay(l.assigned_at); return (!_aeF.from || d >= _aeF.from) && (!_aeF.to || d <= _aeF.to);
}
function _linkedinOf(l) { const u = (l.chosen || {}).url || ""; return u.includes("linkedin.com") ? u : (l.linkedin || ""); }
function renderAeRows(shown, domain) {
  const tb = $("#leadRows");
  $("#leadShown").textContent = `${shown.length} lead${shown.length === 1 ? "" : "s"} · by date assigned`;
  if (!shown.length) { setHTML(tb, `<tr><td colspan="10" class="empty">No accepted leads assigned to ${esc(_aeF.ae)} in this period${_chanFilter === "all" ? "" : " on this channel"}.</td></tr>`); return; }
  const link = (u, t) => u ? `<a href="${esc(u)}" target="_blank" rel="noopener">${esc(t)}</a>` : '<span class="sub">—</span>';
  const rows = [...shown].sort((a, b) => b.assigned_at - a.assigned_at).map((l) => { const li = _linkedinOf(l); return `<tr>
    <td class="sub">${l.id}</td>
    <td class="name-cell">${esc(l.name || "—")}</td>
    <td>${l.email ? link("mailto:" + l.email, l.email) : '<span class="sub">—</span>'}</td>
    <td>${l.phone ? esc(l.phone) : '<span class="sub">—</span>'}</td>
    <td>${link(li, li ? prettyUrl(li) : "")}</td>
    <td>${l.channel ? `<span class="chip">${esc(l.channel)}</span>` : '<span class="sub">—</span>'}</td>
    <td>${l.visa ? esc(l.visa) : '<span class="sub">—</span>'}</td>
    <td class="sub">${new Date(l.assigned_at * 1000).toLocaleDateString([], { day: "numeric", month: "short" })}</td>
    <td>${l.deal_id && domain ? link(`https://${domain}.pipedrive.com/deal/${l.deal_id}`, `Deal #${l.deal_id} ↗`) : '<span class="sub" title="Not written to Pipedrive yet">not in Pipedrive yet</span>'}</td>
    <td><button class="link-btn" data-open="${l.id}">Details ▸</button></td></tr>`; }).join("");
  if (setHTML(tb, rows)) wireRowButtons(tb);
}

async function loadLeads() {
  const { leads, pd_domain } = await (await fetch("/api/leads?status=all")).json();
  // A reviewer-triggered re-screen runs outside the queue; keep polling until it lands.
  _rescreening = leads.some((l) => l.screening && l.screening.note === "Screening this LinkedIn profile…");
  if (_rescreening) startPolling();
  const tb = $("#leadRows");
  if (!leads.length) { setHTML(tb, `<tr><td colspan="7" class="empty">No leads yet. New ones come in from the lead sheet by themselves.</td></tr>`); return; }
  _ownerById = Object.fromEntries(leads.map((x) => [x.id, x.owner]));
  const _dupTargets = new Set(leads.filter((x) => x.dup_of && x.status !== "duplicate").map((x) => x.dup_of));
  // Channel chips count what the status and date filters leave, so they match the table.
  const base = leads.filter((l) => (_statusFilter === "all" || l.status === _statusFilter) && (_aeF ? _aeMatches(l) : dayMatches(_leadDay(l), _leadF)));
  renderChannelFilter(base);
  renderStatusBar();
  $("#leadStatus").value = _statusFilter;
  const shown = base.filter((l) => _chanFilter === "all" || (l.channel || "Not provided") === _chanFilter);
  setHTML($("#leadHead"), _aeF ? _AE_HEAD : _LEAD_HEAD);
  $("#leadRows").closest("table").classList.toggle("ae-view", !!_aeF);
  // The bar's period sets the dates here, so the date picker doesn't apply.
  $("#leadWhen").hidden = $("#leadDate").hidden = !!_aeF;
  if (_aeF) { renderAeRows(shown, pd_domain); return; }
  $("#leadShown").textContent = `${shown.length} lead${shown.length === 1 ? "" : "s"}` + (_leadF.when === "all" ? "" : _statusFilter === "rejected" ? " · by date rejected" : " · by date it came in");
  if (!shown.length) { setHTML(tb, `<tr><td colspan="7" class="empty">No ${_statusFilter === "all" ? "" : esc(_statusFilter) + " "}${_chanFilter === "all" ? "" : esc(_CHAN_LABEL[_chanFilter] || _chanFilter) + " "}leads${_leadF.when === "all" ? "" : " for this date"}.</td></tr>`); return; }
  if (setHTML(tb, shown.map((l) => `<tr>
    <td class="sub">${l.id}</td>
    <td class="name-cell">${esc(l.name || "—")}<div class="sub">${esc(l.email || "")}</div></td>
    <td>${l.channel ? `<span class="chip">${esc(l.channel)}</span>` : '<span class="sub">—</span>'}</td>
    <td>${l.status === "duplicate" ? (l.prior_status && l.prior_status !== "queued" ? badge(l.prior_status) : '<span class="badge duplicate">merged on arrival</span>') : badge(l.status, l.stage)}${l.dup_of && l.status !== "duplicate" ? `<div><span class="dup-flag" title="${esc(l.dup_reason || "")}">possible duplicate of #${l.dup_of}</span></div>` : _dupTargets.has(l.id) ? `<div><span class="dup-flag">possible duplicate — check Duplicates</span></div>` : ""}${l.status === "duplicate" && l.merged_into ? `<div class="sub dup-merged">duplicate · merged into #${l.merged_into}</div>` : ""}${l.status === "rejected" ? `<div class="sub">rejected ${new Date((l.rejected_at || l.updated_at) * 1000).toLocaleDateString([], { day: "numeric", month: "short" })}</div>` : ""}</td>
    <td>${topMatch(l)}</td>
    <td>${aeCell(l)}</td>
    <td>${rowActions(l)}</td></tr>`).join(""))) wireRowButtons(tb);
}
wireDateFilter("#leadWhen", "#leadDate", _leadF, () => loadLeads());
$("#leadStatus").addEventListener("change", (e) => { _aeF = null; location.hash = e.target.value === "all" ? "leads" : `leads/${e.target.value}`; });
async function loadReview() {
  const { leads } = await (await fetch("/api/leads?status=review&fresh=1")).json();
  $("#reviewCount").textContent = leads.length;
  const w = $("#reviewCards");
  if (!leads.length) { setHTML(w, `<div class="review-empty">Nothing needs review — you're all caught up.</div>`); return; }
  if (setHTML(w, leads.map((l) => { const ch = l.chosen || (l.candidates || [])[0] || {}; const label = SOURCE_LABELS[ch.source_type] || ch.source_type || "—"; return `<div class="review-card">
    <div class="rc-row"><h4>${esc(l.name || "Lead #" + l.id)}</h4></div>
    <div class="rc-meta">${esc(l.company || l.email || "")}${l.owner ? " · AE: " + esc(l.owner) : ""}</div>
    <div><div class="tm-label">${esc(label)}</div>${ch.url ? `<a class="rc-url" href="${ch.url}" target="_blank" rel="noopener">${esc(prettyUrl(ch.url))}</a>` : ""}</div>
    <div class="cand-reason">${esc((l.reasoning || "").slice(0, 180))}</div>
    ${agentNote(l.agent_note)}
    <div class="rc-actions"><button class="mini ok" data-accept="${l.id}">Accept</button><button class="mini no" data-reject="${l.id}">Reject</button><button class="link-btn" data-open="${l.id}">Details ▸</button></div></div>`; }).join(""))) wireRowButtons(w);
}

const _AGENT_SAYS = { accept: "Accept", reject: "Reject", unsure: "Not sure" };
function agentNote(n) {   // the review agent's suggestion; the reviewer decides
  if (!n || !n.suggest) return "";
  return `<div class="rc-agent ${esc(n.suggest)}"><span class="rc-agent-k">Agent suggests</span> <b>${esc(_AGENT_SAYS[n.suggest] || n.suggest)}</b>${n.reason ? ` — ${esc(n.reason)}` : ""}</div>`;
}

function _dupSide(l, label) {
  const ch = l.chosen || {}; const li = (ch.url && ch.url.includes("linkedin")) ? ch.url : (l.linkedin || "");
  const row = (k, v) => v ? `<div class="dk">${k}</div><div class="dv">${esc(v)}</div>` : "";
  return `<div class="dup-side"><div class="dup-label">${label} · #${l.id}</div><h4>${esc(l.name || "—")}</h4>
    <div class="dup-grid">${row("Channel", l.channel)}${row("Email", l.email)}${row("Phone", l.phone)}${row("LinkedIn", li ? prettyUrl(li) : "")}${row("Visa", l.visa)}${row("Date", l.lead_date)}${row("Status", l.status)}${row("AE", l.owner)}${row("Message", (l.message || "").slice(0, 220))}</div></div>`;
}
async function loadDuplicates() {
  let pairs = []; try { pairs = (await (await fetch("/api/duplicates")).json()).pairs || []; } catch { return; }
  $("#dupCount").textContent = pairs.length;
  const w = $("#dupCards");
  if (!pairs.length) { setHTML(w, `<div class="review-empty">No possible duplicates to check.</div>`); return; }
  if (setHTML(w, pairs.map((p) => `<div class="dup-card">
      <div class="dup-head"><span class="dup-flag">${esc(p.reason || "possible duplicate")}</span><span class="sub">Are these the same person?</span></div>
      <div class="dup-pair">${_dupSide(p.other, "Existing")}${_dupSide(p.lead, "New")}</div>
      <div class="rc-actions"><button class="mini ok" data-same="${p.lead.id}">Same person — merge</button><button class="mini" data-diff="${p.lead.id}">Different people — keep both</button></div>
    </div>`).join(""))) {
    w.querySelectorAll("[data-same],[data-diff]").forEach((b) => b.addEventListener("click", async () => {
      const id = b.dataset.same || b.dataset.diff; b.disabled = true;
      try { await readResponse(await fetch(`/api/duplicates/${id}/resolve`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ same: !!b.dataset.same }) })); refresh(); }
      catch (e) { alert(e.message); b.disabled = false; }
    }));
  }
}

const _IC = 'width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"';
const ICONS = {
  people: `<svg ${_IC}><circle cx="9" cy="8" r="3"/><path d="M3 20c0-3.3 2.7-6 6-6s6 2.7 6 6"/><path d="M16 6a3 3 0 0 1 0 6"/></svg>`,
  check: `<svg ${_IC}><circle cx="12" cy="12" r="9"/><path d="M8 12l3 3 5-5"/></svg>`,
  clock: `<svg ${_IC}><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>`,
  x: `<svg ${_IC}><circle cx="12" cy="12" r="9"/><path d="M9 9l6 6M15 9l-6 6"/></svg>`,
};
function sparkline(vals) {
  if (!vals || vals.length < 2) vals = [1, 1];
  const w = 84, h = 30, max = Math.max(...vals), min = Math.min(...vals), rng = (max - min) || 1;
  const pts = vals.map((v, i) => [(i / (vals.length - 1)) * w, h - 2 - ((v - min) / rng) * (h - 5)]);
  const d = pts.map((p, i) => (i ? "L" : "M") + p[0].toFixed(1) + " " + p[1].toFixed(1)).join(" ");
  return `<svg class="spark" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none"><path d="${d} L ${w} ${h} L 0 ${h} Z" fill="var(--muted)" opacity=".12"/><path d="${d}" fill="none" stroke="var(--muted)" stroke-width="1.6"/></svg>`;
}
// Filled by loadAnalytics, rendered inside the tiles (so a tile re-render never
// leaves an empty slot that pops in later and shifts the layout).
let _spark = sparkline([1, 1]), _trend = { text: "", cls: "trend" };
async function loadStats() {
  const st = await (await fetch("/api/status")).json();
  const { stats, running, providers } = st;
  if (st.aes) { const first = !_aes.length; _aes = st.aes; if (first) { loadLeads(); if (typeof drawAnalytics === "function") drawAnalytics(); } }
  renderTeam(st.aes || [], st.aes_on_leave || []);
  renderSheetLinks(st.sheet_links || []);
  $("#dupCount").textContent = st.duplicate_checks || 0;
  const wk = _anRows ? _inRange("tiles") : [], cnt = (s) => wk.filter((x) => x[2] === s).length;   // this week (or the chosen period), not all time
  const tot = wk.length, pct = (n) => (tot ? ((n / tot) * 100).toFixed(1) + "%" : "0%");
  const per = (_RANGES.find(([v]) => v === _range.tiles) || ["", "This week"])[1];
  const tiles = [
    { c: "total", ic: ICONS.people, title: "Total Leads", badge: `<span id="trendTotal" class="${_trend.cls}">${_trend.text}</span>`, num: tot, sub: `${per} · ${stats.queued || 0} queued · ${stats.processing || 0} processing` },
    { c: "accepted", ic: ICONS.check, title: "Accepted", badge: `<span class="trend up">${pct(cnt("accepted"))}</span>`, num: cnt("accepted"), sub: "of total" },
    { c: "review", ic: ICONS.clock, title: "In Review", badge: `<span class="trend">${pct(cnt("review"))}</span>`, num: cnt("review"), sub: "of total" },
    { c: "rejected", ic: ICONS.x, title: "Rejected", badge: `<span class="trend down">${pct(cnt("rejected"))}</span>`, num: cnt("rejected"), sub: "of total" },
  ];
  setHTML($("#stats"), tiles.map((t) => `<a class="panel tile ${t.c} tile-link" href="#leads/${t.c === "total" ? "all" : t.c}" title="Show ${t.c === "total" ? "all" : t.c} leads"><div class="ic">${t.ic}</div><div class="body">
    <div class="t-row"><span class="t-title">${t.title}</span>${t.badge}</div>
    <div class="t-num">${t.num}</div>
    <div class="t-row2"><span class="t-sub">${t.sub}</span><span class="spark-slot">${_spark}</span></div></div></a>`).join(""));
  const prov =[["OpenRouter", providers.openrouter], ["Tavily", providers.tavily], ["Firecrawl", providers.firecrawl], ["Apify", providers.apify], ["Sheets", providers.sheets]];
  if (st.scheduler && st.scheduler.enabled) prov.push([`Auto ${Math.round((st.scheduler.interval || 900) / 60)}m`, true]);
  setHTML($("#providers"), prov.map(([n, on]) => `<li class="${on ? "on" : ""}"><span class="dot"></span>${n}</li>`).join(""));

  renderAutomation(st.scheduler);
  const bad = ((st.scheduler || {}).last || {}).pull_issues || [];
  $("#sheetWarn").hidden = !bad.length;
  setHTML($("#sheetWarn"), bad.map((x) => `<div><b>Some new leads are not coming in.</b> ${esc(x)}</div>`).join(""));
  updatePipeline(st);
  const cycle = !!(st.scheduler && st.scheduler.running);
  if (running || cycle) startPolling();
  else if (!_rescreening && stats.queued === 0 && stats.processing === 0) stopPolling();
  return running;
}

// ── Sidebar shortcuts to the Google Sheets in use ────────────────────────
const _SHEETS_ICON = `<svg class="gs-ico" viewBox="0 0 24 32" aria-hidden="true"><path d="M2 0h14l8 8v22a2 2 0 0 1-2 2H2a2 2 0 0 1-2-2V2a2 2 0 0 1 2-2z" fill="#0F9D58"/><path d="M16 0l8 8h-6a2 2 0 0 1-2-2z" fill="#87CEAC"/><path d="M5 13h14v12H5z" fill="#fff"/><path d="M5 17h14M5 21h14M11 13v12" stroke="#0F9D58" stroke-width="1.4"/></svg>`;
function renderSheetLinks(links) {
  setHTML($("#sheetLinks"), links.map((s) => `<a class="sheet-btn" href="${esc(s.url)}" target="_blank" rel="noopener" title="Open “${esc(s.name)}” in Google Sheets">${_SHEETS_ICON}<span class="sb-txt"><span class="sb-name">${esc(s.name)}</span><span class="sb-role">${esc(s.role)}</span></span><span class="sb-ext">↗</span></a>`).join(""));
}

// ── Team on duty: untick an AE on leave -> no new leads for them ─────────
function renderTeam(aes, off) {
  const offSet = new Set(off.map((x) => x.toLowerCase()));
  setHTML($("#teamOnDuty"), aes.map((a) => { const on = !offSet.has(a.toLowerCase());
    return `<li class="${on ? "on" : "off"}"><label title="${on ? "On duty — gets new leads. Untick if on leave." : "On leave — gets no new leads. Tick when back."}"><input type="checkbox" data-ae-duty="${esc(a)}" ${on ? "checked" : ""}/> ${esc(a)}${on ? "" : ' <span class="leave-tag">on leave</span>'}</label></li>`; }).join(""));
  const n = aes.filter((a) => !offSet.has(a.toLowerCase())).length;
  $("#teamNote").textContent = !aes.length ? "" : n === 0 ? "Nobody on duty — new leads wait without an AE." : n < aes.length ? `${aes.length - n} on leave · new leads go to the other ${n}` : "";
}
document.addEventListener("change", async (e) => {
  const cb = e.target.closest && e.target.closest("[data-ae-duty]"); if (!cb) return;
  cb.disabled = true;
  try { await readResponse(await fetch("/api/aes/availability", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name: cb.dataset.aeDuty, available: cb.checked }) })); loadStats(); }
  catch (err) { alert(err.message); cb.checked = !cb.checked; }
  finally { cb.disabled = false; }
});

// ── Automation status ─────────────────────────────────────────────────────
let _autoNextAt = null;
function _ago(t) { const s = Math.max(0, Math.round(Date.now() / 1000 - t)); return s < 60 ? "just now" : s < 3600 ? `${Math.round(s / 60)} min ago` : `${Math.round(s / 3600)} h ago`; }
function _lastRunText(l) {
  if (!l) return "no run yet";
  if (l.error) return `last run ${_ago(l.finished)} failed: ${l.error}`;
  const p = (l.pull_issues || []).map((x) => `⚠ ${x}`);
  if (l.baselined != null) p.push(`marked ${l.baselined} existing rows as seen (backlog skipped)`);
  if (l.pulled != null) p.push(`${l.pulled} new lead${l.pulled === 1 ? "" : "s"}`);
  if (l.added || l.updated) p.push(`sheet: ${l.added || 0} added, ${l.updated || 0} updated`);
  else if (l.added == null) p.push("not pushed (push paused)");
  if (l.in_review) p.push(`${l.in_review} awaiting review`);
  if (l.marked_in_progress) p.push(`${l.marked_in_progress} marked In Progress`);
  if (l.source_cleaned) p.push(`${l.source_cleaned} cell(s) cleaned in the lead sheet`);
  if (l.incomplete) p.push(`${l.incomplete} incomplete held back`);
  return `last run ${_ago(l.finished)}${l.trigger === "manual" ? " (resumed)" : ""}: ${p.join(" · ") || "nothing new"}`;
}
function _pipeLastText(r) {
  const at = new Date(r.slot * 1000).toLocaleString([], { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  if (r.error) return `Pipedrive run ${at} failed: ${r.error}`;
  const p = [`${r.added || 0} pushed to the sheet`, `${r.created || 0} new deal${r.created === 1 ? "" : "s"} created`];
  if (r.held && r.held.length) p.push(`${r.held.length} older/undated left for Write on Pipe`);
  if (r.errors && r.errors.length) p.push(`${r.errors.length} failed`);
  return `Pipedrive run ${at}: ${p.join(" · ")}`;
}
let _autoPushing = false;   // push automation playing -> manual Push is redundant
function renderAutomation(a) {
  const el = $("#autoBar"); if (!el || !a) return;
  el.hidden = false;
  _autoPushing = !!(a.enabled && !a.push_paused);
  const pb = $("#pushBtn");
  if (pb) { pb.classList.toggle("is-auto", _autoPushing); pb.title = _autoPushing ? "Automation is pushing leads to the sheet automatically" : "Push decided leads to the sheet now"; }
  if (!a.enabled) { _autoNextAt = null; setHTML(el, `<span class="auto-dot"></span><b>Automation off</b><span class="sub">Set SCHEDULER_ENABLED=true on Render to run every ${Math.round(a.interval / 60)} min.</span>`); return; }
  const min = Math.round(a.interval / 60), both = a.paused && a.push_paused;
  _autoNextAt = a.running || both || a.next_in == null ? null : Date.now() + a.next_in * 1000;
  const disk = a.persistent_disk ? "" : `<span class="auto-warn">⚠ No persistent disk (DATA_DIR not set) — data resets on deploy</span>`;
  const toggle = (target, paused) => paused
    ? `<button class="auto-btn" data-target="${target}" data-pause="0" title="Resume ${target}: runs now, then every ${min} min">▶ ${target === "pull" ? "Pull" : "Push"}</button>`
    : `<button class="auto-btn on" data-target="${target}" data-pause="1" title="Pause ${target}">⏸ ${target === "pull" ? "Pull" : "Push"}</button>`;
  _pipeHold = !!a.pipe_hold; pdPicked();
  const pipe = a.pipe_hold
    ? `<button class="auto-btn locked" disabled title="Locked: Pipedrive writes are on hold (HOLD_GTM_PIPEDRIVE). No deals are created and the ${esc((a.pipe_times || []).join(" / "))} runs don't happen.">🔒 Pipe</button>`
    : a.pipe_paused
    ? `<button class="auto-btn" data-target="pipe" data-pause="0" title="Create Pipedrive deals for new leads on their own (links, updates and returning leads stay manual)">▶ Pipe</button>`
    : `<button class="auto-btn on" data-target="pipe" data-pause="1" title="Stop creating Pipedrive deals automatically">⏸ Pipe</button>`;
  const part = (label, paused) => `${label} <b class="${paused ? "st-off" : "st-on"}">${paused ? "paused" : "on"}</b>`;
  const title = both ? "<b>Automation paused</b>" : !a.paused && !a.push_paused ? "<b>Automation on</b>" : "<b>Automation partly on</b>";
  const when = both ? (a.running ? " · finishing the current cycle…" : "") : ` · every ${min} min · <span id="autoNext">${a.running ? "running now…" : ""}</span>`;
  setHTML(el, `${toggle("pull", a.paused)}${toggle("push", a.push_paused)}${pipe}<span class="auto-dot ${both ? "paused" : "on"}"></span>${title}${when}` +
    `<span class="sub">${part("pull", a.paused)} · ${part("push to sheet", a.push_paused)} · ${part("new deals", a.pipe_paused || a.pipe_hold)}${a.push_paused ? " — use ↑ Push" : ""}</span>` +
    `<span class="sub">${esc(_lastRunText(a.last))}</span>${disk}`);
  tickAutomation();
}
$("#autoBar").addEventListener("click", async (e) => {
  const b = e.target.closest("[data-pause]"); if (!b) return;
  b.disabled = true;
  try { const a = await readResponse(await fetch("/api/automation/pause", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ target: b.dataset.target, paused: b.dataset.pause === "1" }) })); renderAutomation(a); setTimeout(loadStats, 1500); }
  catch (err) { alert(err.message); b.disabled = false; }
});
function tickAutomation() {
  const n = $("#autoNext"); if (!n || _autoNextAt == null) return;
  const s = Math.max(0, Math.round((_autoNextAt - Date.now()) / 1000));
  n.textContent = s ? `next run in ${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}` : "starting…";
}
setInterval(tickAutomation, 1000);
setInterval(loadStats, 30000);   // keep the automation status fresh while idle

// ── Charts ────────────────────────────────────────────────────────────────
const _charts = {};
const _ready = () => typeof Chart !== "undefined";
function _grad(ctx, a, b) { const ch = ctx.chart, area = ch.chartArea; if (!area) return cssVar(a); const g = ch.ctx.createLinearGradient(0, area.top, 0, area.bottom); g.addColorStop(0, cssVar(a)); g.addColorStop(1, cssVar(b)); return g; }
// Animate on first draw only; afterwards update silently, and skip entirely when
// the data hasn't changed (polling would otherwise replay the animation every 2s).
function _draw(id, cfg) {
  if (!_ready()) return; const el = document.getElementById(id); if (!el) return;
  const sig = JSON.stringify([cfg.data.labels, cfg.data.datasets.map((d) => d.data)]);
  const ch = _charts[id];
  if (!ch) { _charts[id] = new Chart(el, cfg); _charts[id]._sig = sig; return; }
  if (ch._sig === sig) return;
  ch._sig = sig; ch.data = cfg.data; ch.options = cfg.options; ch.update("none");
}
// Brand font and Forest tooltips on every chart.
function _brandCharts() { Chart.defaults.font.family = "Inter, sans-serif"; Object.assign(Chart.defaults.plugins.tooltip, { backgroundColor: "#0C1F1B", titleColor: "#C8A870", bodyColor: "#FFFFFF" }); }
function _axisOpts() { _brandCharts(); const grid = cssVar("--border"), tick = cssVar("--muted"); return { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false }, tooltip: { enabled: true } }, scales: { x: { grid: { display: false }, ticks: { color: tick, font: { size: 11 } } }, y: { beginAtZero: true, grid: { color: grid }, ticks: { color: tick, precision: 0, font: { size: 11 } } } } }; }
function _bar(labels, data) { return { type: "bar", data: { labels, datasets: [{ data, backgroundColor: cssVar("--accent"), borderRadius: 7, maxBarThickness: 46 }] }, options: _axisOpts() }; }
function _line(labels, data) { return { type: "line", data: { labels, datasets: [{ data, borderColor: cssVar("--accent"), backgroundColor: (c) => _grad(c, "--accent", "--bg"), fill: true, tension: .35, pointRadius: 2, pointBackgroundColor: cssVar("--accent") }] }, options: _axisOpts() }; }
function _donut(data, colors) { return { type: "doughnut", data: { labels: ["Accepted", "In Review", "Rejected"], datasets: [{ data, backgroundColor: colors, borderColor: cssVar("--panel"), borderWidth: 3 }] }, options: { responsive: true, maintainAspectRatio: false, cutout: "70%", plugins: { legend: { display: false } } } }; }
// Each chart has its own period (remembered per browser). Rows come per lead:
// [day, channel, status, tier, owner]; day = the lead's date.
let _anRows = null, _sinceId = 0;
// Periods offered on every chart (and in the toolbar, for all charts at once).
const _RANGES = [["today", "Today"], ["yesterday", "Yesterday"], ["3", "Last 3 days"], ["7", "Last 7 days"],
  ["14", "Last 14 days"], ["30", "Last 30 days"], ["week", "This week"], ["lastweek", "Last week"],
  ["month", "This month"], ["lastmonth", "Last month"], ["all", "All time"]];
const _dayAgo = (n) => { const d = new Date(); d.setDate(d.getDate() - n); return _isoDay(d); };
function _span(r) {                   // [first day, last day] of a period; weeks start on Sunday
  const now = new Date(), dow = now.getDay();
  if (r === "today") return [_dayAgo(0), _dayAgo(0)];
  if (r === "yesterday") return [_dayAgo(1), _dayAgo(1)];
  if (r === "week") return [_dayAgo(dow), _dayAgo(0)];
  if (r === "lastweek") return [_dayAgo(dow + 7), _dayAgo(dow + 1)];
  if (r === "month") return [_isoDay(new Date(now.getFullYear(), now.getMonth(), 1)), _dayAgo(0)];
  if (r === "lastmonth") return [_isoDay(new Date(now.getFullYear(), now.getMonth() - 1, 1)), _isoDay(new Date(now.getFullYear(), now.getMonth(), 0))];
  if (r === "all") return [null, _dayAgo(0)];
  return [_dayAgo(+r - 1), _dayAgo(0)];
}
const _range = { tiles: "week", channels: "week", outcomes: "week", owners: "week", time: "week" };   // the dashboard shows this week unless you pick another period
try { Object.assign(_range, JSON.parse(localStorage.getItem("ls-ranges2") || "{}")); } catch {}
Object.keys(_range).forEach((k) => { if (!_RANGES.some(([v]) => v === _range[k])) _range[k] = "week"; });
document.querySelectorAll(".range-sel").forEach((s) => {
  s.innerHTML = _RANGES.map(([v, l]) => `<option value="${v}">${l}</option>`).join("");
  s.value = _range[s.dataset.chart] || "week";
  s.addEventListener("change", () => { _range[s.dataset.chart] = s.value; try { localStorage.setItem("ls-ranges2", JSON.stringify(_range)); } catch {} syncRangeAll(); drawAnalytics(); loadStats(); });
});
$("#rangeAll").innerHTML = _RANGES.map(([v, l]) => `<option value="${v}">All charts: ${l.toLowerCase()}</option>`).join("")
  + `<option value="mixed" hidden>Charts: mixed periods</option>`;
function syncRangeAll() {           // the toolbar picker shows the shared period, if any
  const v = new Set(Object.values(_range)); $("#rangeAll").value = v.size === 1 ? [...v][0] : "mixed";
}
syncRangeAll();
$("#rangeAll").addEventListener("change", (e) => {
  if (e.target.value === "mixed") return;
  Object.keys(_range).forEach((k) => (_range[k] = e.target.value));
  document.querySelectorAll(".range-sel").forEach((s) => (s.value = e.target.value));
  try { localStorage.setItem("ls-ranges2", JSON.stringify(_range)); } catch {}
  drawAnalytics(); loadStats();
});
const _inRange = (chart) => { const [from, to] = _span(_range[chart]); return _anRows.filter((x) => (!from || x[0] >= from) && x[0] <= to); };
const _tally = (rows, i, skip = "") => rows.reduce((m, x) => { if (x[i] && x[i] !== skip) m[x[i]] = (m[x[i]] || 0) + 1; return m; }, {});
async function loadAnalytics() {
  if (!_ready()) { setTimeout(loadAnalytics, 400); return; }
  let a; try { a = await (await fetch("/api/analytics")).json(); } catch { return; }
  _sinceId = a.since_id || 0;
  _anRows = (a.rows || []).filter((r) => (r[6] || 0) > _sinceId);   // only leads handled since the handover
  drawAnalytics();
  loadStats();
}
function drawAnalytics() {
  if (!_anRows) return;
  const barOf = (m) => { const k = Object.keys(m).sort((x, y) => m[y] - m[x]); return _bar(k.length ? k : ["—"], k.length ? k.map((x) => m[x]) : [0]); };
  _draw("chChannels", barOf(_tally(_inRange("channels"), 1)));
  const [oFrom, oTo] = _span(_range.owners);
  const assigned = _anRows.filter((x) => { if (x[2] !== "accepted" || !x[5]) return false; const d = _tsDay(x[5]); return (!oFrom || d >= oFrom) && d <= oTo; });
  const ownerTally = _tally(assigned, 4);
  for (const k of Object.keys(ownerTally)) if (_aes.length ? !_aes.includes(k) : k.toLowerCase() === "rahul") delete ownerTally[k];   // AEs who left aren't shown, even before the AE list has loaded
  const owners = barOf(ownerTally);
  owners.options.onClick = (_e, els, chart) => {
    const ae = els.length && chart.data.labels[els[0].index];
    if (!ae || ae === "—") return;
    const [from, to] = _span(_range.owners);
    _chanFilter = "all"; try { localStorage.setItem("ls-chan", "all"); } catch {}   // show every lead in the bar
    location.hash = `leads/accepted?${new URLSearchParams({ ae, from: from || "", to })}`;
  };
  owners.options.onHover = (e, els) => { e.native.target.style.cursor = els.length ? "pointer" : "default"; };
  _draw("chOwners", owners);
  // Leads over time: every day in the period, zero days included.
  const tr = _inRange("time"), perDay = _tally(tr, 0);
  const [from, to] = _span(_range.time), first = from || Object.keys(perDay).sort()[0] || to;
  const labels = []; for (let d = new Date(first + "T00:00"); _isoDay(d) <= to; d.setDate(d.getDate() + 1)) labels.push(_isoDay(d));
  _draw("chTime", _line(labels.map((d) => d.slice(5)), labels.map((d) => perDay[d] || 0)));
  const a = { statuses: _tally(_inRange("outcomes"), 2) };
  // Outcomes donut + legend
  const oc = a.statuses || {}, acc = oc.accepted || 0, rev = oc.review || 0, rej = oc.rejected || 0, tot = acc + rev + rej;
  const sw = [cssVar("--accent"), cssVar("--accent-2"), cssVar("--donut-3")];
  _draw("chOutcomes", _donut([acc, rev, rej], sw));
  if ($("#ocTotal").textContent !== String(tot)) $("#ocTotal").textContent = tot;
  const pct = (n) => (tot ? (n / tot * 100).toFixed(1) : "0.0") + "%";
  const rows = [["Accepted", acc, sw[0]], ["In Review", rev, sw[1]], ["Rejected", rej, sw[2]]];
  setHTML($("#ocLegend"), rows.map(([lbl, n, color]) => `<li>
    <span class="lg"><span class="sw" style="background:${color}"></span>${lbl}</span>
    <span class="cnt">${n}</span><span class="pct">${pct(n)}</span>
    <span class="bar"><span style="width:${tot ? (n / tot * 100) : 0}%;background:${color}"></span></span></li>`).join(""));
  // sparklines + total trend (always the last 14 days): stored for loadStats,
  // re-render tiles only if changed
  const all = _tally(_anRows, 0), series = [...Array(14)].map((_, i) => all[_dayAgo(13 - i)] || 0);
  const sp = sparkline(series.length ? series : [tot, tot]);
  let trend = { text: "", cls: "trend" };
  if (series.length >= 2) { const half = Math.ceil(series.length / 2), older = series.slice(0, half).reduce((x, y) => x + y, 0), recent = series.slice(half).reduce((x, y) => x + y, 0); const pc = older ? Math.round((recent - older) / older * 100) : (recent ? 100 : 0); trend = { text: `${pc >= 0 ? "↗" : "↘"} ${Math.abs(pc)}%`, cls: "trend " + (pc >= 0 ? "up" : "down") }; }
  if (sp !== _spark || trend.text !== _trend.text) { _spark = sp; _trend = trend; loadStats(); }
}

// ── Drawer ──────────────────────────────────────────────────────────────────
async function openDrawer(id) {
  const lead = await (await fetch(`/api/leads/${id}`)).json();
  const ex = lead.extracted || {}, cands = lead.candidates || [], scr = lead.screening || {};
  const candHtml = cands.map((c, i) => { const sig = c.signals || {}, rv = lead.status === "review" || lead.status === "accepted"; const st = (l, v) => `<span class="sig ${v ? "yes" : "no"}">${l} ${v ? "✓" : "✕"}</span>`;
    return `<div class="cand ${i === 0 ? "best" : ""}"><div class="cand-head"><span class="cand-type">${esc(c.source_type)}${c.provided ? " · <b>provided by lead</b>" : ""} · <span class="src-tag">via ${esc(c.content_source || "—")}</span></span><span class="cand-score">${c.score == null ? "" : (+c.score).toFixed(2)}</span></div>
      <b>${esc(c.person?.name || c.title || "")}</b><a class="cand-url" href="${c.url}" target="_blank" rel="noopener">${esc(c.url)}</a>
      <div class="signals">${st("name", sig.name)}${st("company", sig.company)}${st("school", sig.school)}${st("location", sig.location)}${st("role", sig.role)}</div>
      <div class="cand-reason">${esc(c.reasoning || "")}</div>${rv ? `<div class="rc-actions"><button class="mini ok" data-choose="${i}">Select this match</button></div>` : ""}</div>`; }).join("") || '<p class="sub">No candidates.</p>';
  const kv = (k, v) => v ? `<span class="k">${k}</span><span>${esc(v)}</span>` : "";
  const hs = scr.tier || scr.answer || scr.note || scr.error;
  const screen = "" && hs ? `<h3>Screening verdict (RAG fit-eval)</h3>${scr.tier ? `<div class="sub" style="margin-bottom:8px"><span class="tier ${esc(scr.tier)}">${esc(scr.tier)}</span> ${esc(scr.confidence || "")}</div>` : ""}<div class="kv">${kv("Best path", scr.best_path)}${kv("Backup path", scr.backup_path)}${kv("Key strength", scr.key_strength)}${kv("Red flag", scr.red_flag)}${kv("Flip trigger", scr.flip_trigger)}${kv("Matched cases", scr.matched_cases)}${kv("Note", scr.note)}${kv("Error", scr.error)}</div>${scr.answer ? `<div class="cand-reason" style="white-space:pre-wrap;margin-top:8px">${esc(scr.answer)}</div>` : ""}` : "";
  $("#drawerBody").innerHTML = `<h2>${esc(lead.name || "Lead #" + lead.id)}</h2>
    <div class="sub">${badge(lead.status, lead.stage)}${lead.channel ? ` · ${esc(lead.channel)}` : ""}</div>
    ${lead.status === "duplicate" ? `<div class="dup-note">${lead.prior_status && lead.prior_status !== "queued" ? `Was <b>${esc(lead.prior_status)}</b>, then merged` : "Merged on arrival"} into lead #${lead.merged_into} (${esc(lead.dup_reason || "")}). Change this person's AE on the Leads table or in lead #${lead.merged_into}.</div>` : `<div class="ae-pick"><span class="k">AE</span><select id="aeSelect"><option value="">${lead.owner ? "" : "— not assigned yet —"}</option>${_aes.map((a) => `<option ${a === lead.owner ? "selected" : ""}>${esc(a)}</option>`).join("")}</select><span id="aeMsg" class="sub"></span></div>`}
    ${(lead.merged_from || []).length ? `<div class="dup-note">Combined with duplicate lead${lead.merged_from.length > 1 ? "s" : ""} ${lead.merged_from.map((x) => "#" + x).join(", ")} (same person from another channel).</div>` : ""}
    ${lead.dup_of && lead.status !== "duplicate" ? `<div class="dup-note warn">Possible duplicate of #${lead.dup_of} (${esc(lead.dup_reason || "")}) — both leads are held back from the Pipedrive sheet. Decide on the <a href="#duplicates" onclick="closeDrawer()">Duplicates</a> page.</div>` : ""}
    ${screen}<h3>Raw input</h3><div class="kv">${kv("Company", lead.company)}${kv("Email", lead.email)}${kv("Phone", lead.phone)}${kv("LinkedIn", lead.li_optout ? "Lead says they don't have one (LinkedIn search skipped, not screened)" : lead.linkedin)}${kv("Link given", lead.other_link)}${lead.link_raw && lead.link_raw !== lead.linkedin && lead.link_raw !== lead.other_link ? kv("Typed as", lead.link_raw) : ""}${kv("Visa", lead.visa)}${kv("Heard about us", lead.heard_about)}${kv("Message", lead.message)}</div>
    ${ex.location || ex.role_guess || ex.school || ex.notes ? `<h3>Extracted &amp; enriched</h3><div class="kv">${kv("Company", ex.company)}${kv("School", ex.school)}${kv("Location", ex.location)}${kv("Role guess", ex.role_guess)}${kv("Notes", ex.notes)}</div>${(ex.keywords || []).length ? `<div class="tags" style="margin-top:8px">${ex.keywords.map((k) => `<span class="tag">${esc(k)}</span>`).join("")}</div>` : ""}` : ""}
    ${lead.queries ? `<h3>Search queries</h3><div class="tags">${lead.queries.map((q) => `<span class="tag">${esc(q)}</span>`).join("")}</div>` : ""}
    ${lead.error ? `<h3>Error</h3><div class="cand-reason" style="color:var(--bad)">${esc(lead.error)}</div>` : ""}
    ${lead.status === "review" || lead.status === "accepted" ? `<h3>LinkedIn used</h3><div class="li-fix"><input id="liFix" type="url" aria-label="LinkedIn profile link" placeholder="https://www.linkedin.com/in/…" value="${esc((lead.chosen || {}).url && lead.chosen.url.includes("linkedin.com") ? lead.chosen.url : "")}" /><button class="mini ok" id="liSave">Save</button>${(lead.chosen || {}).url ? `<button class="mini no" id="liClear">Not their LinkedIn</button>` : ""}</div><div class="msg" id="liFixMsg"></div>` : ""}
    <h3>Candidates (${cands.length})</h3>${candHtml}
    <div class="row-actions" style="justify-content:flex-start;margin-top:14px">${lead.status === "review" || lead.status === "accepted" ? `<button class="mini no" id="rejectBtn">Reject lead</button>` : lead.status === "rejected" ? `<button class="mini" id="restoreBtn">Restore lead</button>` : ""}<button class="mini no" id="deleteBtn">Delete lead</button></div>`;
  $("#drawerBody").querySelectorAll("[data-choose]").forEach((b) => b.addEventListener("click", async () => {
    try { await readResponse(await fetch(`/api/leads/${id}/choose`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ candidate_index: +b.dataset.choose }) })); closeDrawer(); }
    catch (e) { toast(`Not saved: ${e.message}`, { err: true }); }
    refresh();
  }));
  const rej = $("#rejectBtn"); if (rej) rej.addEventListener("click", async () => { if (await rejectLead(id)) closeDrawer(); });
  const back = $("#restoreBtn"); if (back) back.addEventListener("click", async () => { if (await restoreLead(id)) closeDrawer(); });
  const fixLi = async (path, body, done) => {
    const m = $("#liFixMsg"); m.className = "msg"; m.textContent = "Saving…";
    try { await readResponse(await fetch(`/api/leads/${id}/${path}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })); await openDrawer(id); toast(done); refresh(); }
    catch (e) { m.className = "msg err"; m.textContent = e.message; }
  };
  $("#liSave")?.addEventListener("click", () => fixLi("linkedin", { url: $("#liFix").value }, "LinkedIn saved. The sheet follows; nothing is sent to Pipedrive yet."));
  $("#liClear")?.addEventListener("click", () => fixLi("clear-linkedin", {}, "LinkedIn removed. The lead keeps the name they gave."));
  $("#deleteBtn").addEventListener("click", async () => { if (await deleteLead(id)) closeDrawer(); });
  const sel = $("#aeSelect");
  if (sel) sel.addEventListener("change", async () => {
    if (!sel.value) return; const msg = $("#aeMsg"); msg.textContent = "Saving…";
    try {
      const d = await readResponse(await fetch(`/api/leads/${id}/owner`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ owner: sel.value }) }));
      msg.textContent = d.synced ? "Saved — updating the Pipedrive sheet and GTM report now." : "Saved.";
      refresh();
    } catch (e) { msg.textContent = e.message; }
  });
  const dr = $("#drawer"); if (!dr.classList.contains("open")) { _drawerFrom = document.activeElement; dr.classList.add("open"); $("#drawerClose").focus(); }
}
let _drawerFrom = null;
function closeDrawer() { const d = $("#drawer"); if (!d.classList.contains("open")) return; d.classList.remove("open"); if (_drawerFrom && _drawerFrom.isConnected) _drawerFrom.focus(); }
// Escape closes whatever is on top; Tab stays inside it.
document.addEventListener("keydown", (e) => {
  const top = !$("#pdConfirm").hidden ? $("#pdConfirm") : !$("#pdEdit").hidden ? $("#pdEdit") : $("#drawer").classList.contains("open") ? $("#drawer") : null;
  if (!top) return;
  if (e.key === "Escape") { top.id === "pdConfirm" ? $("#pdConfirmNo").click() : top.id === "pdEdit" ? ($("#pdEdit").hidden = true) : closeDrawer(); return; }
  if (e.key !== "Tab") return;
  const f = [...top.querySelectorAll("button,a[href],input,select")].filter((x) => x.offsetParent && !x.disabled); if (!f.length) return;
  if (!top.contains(document.activeElement)) { e.preventDefault(); f[0].focus(); }
  else if (e.shiftKey && document.activeElement === f[0]) { e.preventDefault(); f[f.length - 1].focus(); }
  else if (!e.shiftKey && document.activeElement === f[f.length - 1]) { e.preventDefault(); f[0].focus(); }
});
$("#drawerClose").addEventListener("click", closeDrawer);
$("#drawer").addEventListener("click", (e) => { if (e.target.id === "drawer") closeDrawer(); });

// ── Boot ────────────────────────────────────────────────────────────────────
function startPolling() { if (!pollTimer) pollTimer = setInterval(refresh, 2000); }
function stopPolling() { clearInterval(pollTimer); pollTimer = null; }
function refresh() { loadStats(); loadLeads(); loadReview(); loadDuplicates(); loadAnalytics(); }
setTheme(document.documentElement.dataset.theme || "dark");
setPage(location.hash.slice(1) || "dashboard");
refresh();
loadStats().then((r) => { if (r) startPolling(); });

// ── Pipedrive: preview (read-only) + write the ticked leads ─────────────────
const _PD_LABEL = { create: "New deal", link: "Has a deal already: marked duplicate, no new deal", update: "Changed — update", duplicate: "DUPLICATE: existing lead", unchanged: "Up to date", skipped: "Not ready", error: "Error" };
const _PD_DONE = { create: "Deal created", link: "Linked", update: "Updated", error: "Error" };
const _PD_WRITABLE = new Set(["create", "link", "update", "duplicate"]);
const pdCan = (e) => _PD_WRITABLE.has(e.status) && !(e.dup && e.dup.blocked);   // a duplicate that needs a manual check can't be written
const _DUP_MSG = "This is an existing lead. Clicking 'Write on Pipe' will notify the existing deal owner, update the existing deal with newly submitted information, and reopen the deal if it is currently marked as Lost.";
function pdDup(e) {
  const x = e.dup; if (!x) return "";
  const dl = x.deal || {}, n = x.notify || {}, info = Object.entries(x.new_info || {});
  const st = n.status === "Sent" ? "ok" : n.status === "Failed" ? "err" : "";
  return `<div class="pd-dup"><div class="pd-dupmsg">${esc(_DUP_MSG)}</div>
    <div>Existing deal: ${dl.url ? `<a href="${esc(dl.url)}" target="_blank" rel="noopener">#${dl.id} ${esc(dl.title || "")} ↗</a>` : "#" + dl.id} · owner <b>${esc(dl.owner || "?")}</b> · status <b>${esc(dl.status || "?")}</b></div>
    <div>Deal will be reopened: <b>${x.reopen ? "Yes (it is Lost)" : x.won ? "No (Won: stays Won, flagged for the AE)" : "No (stays as it is)"}</b>${(x.merge || []).length ? " · will merge duplicate deal " + x.merge.map((m) => "#" + m.id).join(", ") + " into it" : ""}</div>
    ${x.reassign ? `<div>Will be reassigned: <b>${esc(x.reassign.from)} (${x.reassign.silent ? "not an AE" : "left"}) → ${esc(x.reassign.to)}</b></div>` : ""}
    <div>Notify: ${esc(n.to || (x.quiet ? "nobody, " + x.quiet : "nobody (owner is not a known AE)"))} · <span class="msg ${st}">${esc(n.status || "Pending")}</span></div>
    <div>Newly submitted: ${info.length ? info.map(([k, v]) => `<b>${esc(k)}</b>: ${esc(v)}`).join(" · ") : "nothing new, the submission is still recorded in a note"}</div>
    ${x.review ? `<div class="msg err">⚠ ${esc(x.review)}</div>` : ""}</div>`;
}
var _pdLoading = false, _pdWriting = false;
let _pdPlan = null;
// Segments + filters. The selection is kept by lead (row|key), so switching a
// segment or filter never loses what's ticked; Write on Pipe writes all of it.
const _pdSel = new Set(), _pdF = { seg: "all", when: "all", date: "", ae: "all", source: "all", newOnly: false };
let _pdNew = new Set(), _pdKnown = new Set();
const pdId = (e) => `${e.row}|${e.key}`;
const pdDeal = (e, domain) => e.deal_id && domain ? `<a href="https://${esc(domain)}.pipedrive.com/deal/${e.deal_id}" target="_blank">${esc(e.title)} ↗</a>` : esc(e.title);
const pdWhat = (e) => `<div class="subtle">${e.actions.map(esc).join("<br>")}${e.notes.length ? "<br>⚠ " + e.notes.map(esc).join("<br>⚠ ") : ""}</div>`;
function pdWhen(day) {                        // weeks start on Sunday, like the GTM report
  const now = new Date(), y = new Date(now), ws = new Date(now), lws = new Date(now);
  y.setDate(now.getDate() - 1); ws.setDate(now.getDate() - now.getDay()); lws.setDate(ws.getDate() - 7);
  const tags = [];
  if (!day) return ["older"];
  if (day === _isoDay(now)) tags.push("today");
  if (day === _isoDay(y)) tags.push("yesterday");
  if (day >= _isoDay(ws)) tags.push("week");
  else if (day >= _isoDay(lws)) tags.push("lastweek");
  else tags.push("older");
  return tags;
}
function pdMatch(e, ignoreSeg) {
  const f = _pdF;
  if (!ignoreSeg && f.seg !== "all" && e.status !== f.seg) return false;
  if (!dayMatches(e.day, f)) return false;
  if (f.ae !== "all" && (e.owner || "—") !== f.ae) return false;
  if (f.source !== "all" && (e.source || "—") !== f.source) return false;
  if (f.newOnly && !_pdNew.has(pdId(e))) return false;
  return true;
}
function pdOptions(sel, label, values, cur) {
  setHTML(sel, `<option value="all">All ${label}</option>` + values.map((v) => `<option value="${esc(v)}"${v === cur ? " selected" : ""}>${esc(v)}</option>`).join(""));
  sel.value = values.includes(cur) ? cur : "all";
}
function pdRender(d) {
  if (d) {
    _pdPlan = d;
    const live = new Set(d.plan.filter(pdCan).map(pdId));
    [..._pdSel].forEach((k) => { if (!live.has(k)) _pdSel.delete(k); });
    pdOptions($("#pdAe"), "AEs", [...new Set(d.plan.map((e) => e.owner || "—"))].sort(), _pdF.ae);
    pdOptions($("#pdSource"), "sources", [...new Set(d.plan.map((e) => e.source || "—"))].sort(), _pdF.source);
    _pdF.ae = $("#pdAe").value; _pdF.source = $("#pdSource").value;
    $("#pdFilters").hidden = $("#pdSelbar").hidden = false;
  }
  d = _pdPlan; if (!d) return;
  const todo = d.plan.map((e, i) => ({ ...e, i })).filter((e) => e.status !== "unchanged");
  // Segment chips count what the other filters leave, so the numbers match the table.
  const base = todo.filter((e) => pdMatch(e, true)), by = {};
  base.forEach((e) => (by[e.status] = (by[e.status] || 0) + 1));
  const chip = (k, label, n) => `<button class="chan-chip${_pdF.seg === k ? " active" : ""}" data-seg="${k}" role="tab" aria-selected="${_pdF.seg === k}">${label} <span class="n">${n}</span></button>`;
  setHTML($("#pdSegs"), chip("all", "All", base.length) + ["create", "duplicate", "link", "update", "skipped", "error"].filter((k) => by[k] || _pdF.seg === k).map((k) => chip(k, _PD_LABEL[k], by[k] || 0)).join(""));
  $("#pdNewN").textContent = _pdNew.size ? `(${todo.filter((e) => _pdNew.has(pdId(e))).length})` : "";
  $("#pdCount").textContent = d.plan.filter(pdCan).length;   // deals still to be pushed
  const synced = d.plan.length - todo.length;
  setHTML($("#pdSynced"), synced ? `${synced} lead(s) already synced and unchanged are hidden here: see <a href="#written">Written on Pipedrive</a>.` : "");
  const shown = todo.filter((e) => pdMatch(e));
  setHTML($("#pdRows"), shown.map((e) => `<tr><td>${pdCan(e) ? `<input type="checkbox" class="pd-pick" aria-label="Write ${esc(e.name)} to Pipedrive" data-id="${esc(pdId(e))}"${_pdSel.has(pdId(e)) ? " checked" : ""} />` : ""}</td><td>${e.row}</td><td><b>${esc(e.name)}</b>${_pdNew.has(pdId(e)) ? '<span class="pd-new">NEW</span>' : ""}<div class="subtle">${esc(e.email)}${(e.linkedin || "").toLowerCase().startsWith("http") ? ` · <a href="${esc(e.linkedin)}" target="_blank" rel="noopener">LinkedIn</a>` : ""}${e.day ? " · " + esc(e.day) : ""}${e.source ? " · " + esc(e.source) : ""}</div><button class="btn ghost pd-edit" data-id="${esc(pdId(e))}" title="Fix the email, LinkedIn, phone… before it goes to Pipedrive">✎ Edit</button></td><td>${pdDeal(e, d.domain)}</td><td>${esc(e.owner)}</td>
    <td><span class="pd-tag pd-${e.status}">${_PD_LABEL[e.status] || e.status}</span>${pdWhat(e)}${pdDup(e)}</td></tr>`).join("")
    || `<tr><td colspan="6" class="empty">${!d.plan.length ? "The Pipedrive sheet is empty." : !todo.length ? "Everything in the sheet is already synced." : "No leads match these filters."}</td></tr>`);
  const nNew = base.filter((e) => e.status === "create").length, nLink = base.filter((e) => e.status === "link").length;
  $("#pdPickNew").textContent = `Select all new deals (${nNew})`; $("#pdPickNew").disabled = !nNew;
  $("#pdPickLink").textContent = `Select all with a deal (${nLink})`; $("#pdPickLink").disabled = !nLink;
  const vis = shown.filter(pdCan);
  $("#pdAll").checked = vis.length > 0 && vis.every((e) => _pdSel.has(pdId(e))); $("#pdAll").disabled = !vis.length;
  pdPicked(shown.length, todo.length);
}
// Only ticked leads the filters show are written; ticks hidden by a filter wait.
const pdPicks = () => (_pdPlan ? _pdPlan.plan.filter((e) => _pdSel.has(pdId(e)) && pdCan(e) && pdMatch(e)) : []);
function pdPicked(shown, total) {
  const n = pdPicks().length, off = _pdSel.size - n, b = $("#pdWriteBtn");
  b.disabled = !n || _pipeHold; b.textContent = _pipeHold ? "🔒 Write on Pipe (on hold)" : n ? `Write on Pipe (${n})` : "Write on Pipe";
  b.title = _pipeHold ? "Locked: Pipedrive writes are on hold (HOLD_GTM_PIPEDRIVE)" : "";
  if (shown !== undefined) $("#pdShown").textContent = `Showing ${shown} of ${total}` + (n ? ` · ${n} selected` : "") + (off > 0 ? ` · ${off} more ticked but hidden by the filter: not written` : "");
  else if (_pdPlan) $("#pdShown").textContent = $("#pdShown").textContent.replace(/ · .*$/, "") + (n ? ` · ${n} selected` : "");
}
async function pdPreview(note) {
  const b = $("#pdPreviewBtn"), m = $("#pdMsg"); b.disabled = true; _pdLoading = true;
  if (!note) { m.className = "msg"; m.textContent = "Reading the sheet and Pipedrive (read-only)…"; }
  try {
    const d = await readResponse(await fetch("/api/pipedrive/preview"));
    let prev = null; try { prev = JSON.parse(localStorage.getItem("ls-pd-seen") || "null"); } catch {}
    if (!note) {
      _pdNew = new Set(prev ? d.plan.map(pdId).filter((k) => !prev.includes(k)) : []);
      try { localStorage.setItem("ls-pd-seen", JSON.stringify(d.plan.map(pdId))); } catch {}
    }
    if (!note) { m.className = "msg ok"; m.textContent = `Preview only, nothing written · pipeline “${d.pipeline}” → stage “${d.stage}”` + (d.missing_fields.length ? ` · not in Pipedrive: ${d.missing_fields.join(", ")}` : ""); }
    // Every brand-new deal is ticked already: open the page, check, press Write on Pipe.
    const seenKeys = new Set(_pdKnown); d.plan.forEach((e) => { if (e.status === "create" && !seenKeys.has(pdId(e))) _pdSel.add(pdId(e)); _pdKnown.add(pdId(e)); });
    pdRender(d);
  } catch (e) { m.className = "msg err"; m.textContent = (note ? note + " · " : "") + e.message; }
  finally { b.disabled = false; _pdLoading = false; }
}
const _wrF = { when: "all", date: "" };
async function pdLoadWritten() {
  let d; try { d = await (await fetch("/api/pipedrive/written")).json(); } catch { return; }
  $("#writtenCount").textContent = d.written.filter((e) => pdWhen(_tsDay(e.at)).includes("week")).length;   // this week only (weeks start on Sunday)
  const shown = d.written.filter((e) => dayMatches(_tsDay(e.at), _wrF));
  $("#wrShown").textContent = `${shown.length} written`;
  setHTML($("#pdWritten"), shown.map((e) => `<tr><td>${new Date(e.at * 1000).toLocaleString([], { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}</td><td><b>${esc(e.name)}</b><div class="subtle">${esc(e.email)}</div></td><td>${pdDeal(e, d.domain)}</td><td>${esc(e.owner)}</td>
    <td><span class="pd-tag pd-${e.status}">${_PD_DONE[e.status] || e.status}</span>${pdWhat(e)}</td></tr>`).join("") || `<tr><td colspan="5" class="empty">${_wrF.when === "all" ? "Nothing written yet." : "Nothing written on this date."}</td></tr>`);
}
wireDateFilter("#wrWhen", "#wrDate", _wrF, () => pdLoadWritten());
const _ipF = { when: "all", date: "", status: "all" };
async function ipLoad() {
  let d; try { d = await readResponse(await fetch("/api/source-status/history")); } catch { return; }
  $("#ipCount").textContent = d.items.filter((e) => pdWhen(_tsDay(e.at)).includes("week")).length;   // this week, like Written on Pipedrive
  const shown = d.items.filter((e) => dayMatches(_tsDay(e.at), _ipF) && (_ipF.status === "all" || (e.status || "In Progress") === _ipF.status));
  const checked = d.checked ? ` · last checked ${new Date(d.checked * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}` : "";
  $("#ipShown").textContent = `${shown.length} marked${checked}` + (d.error ? ` · last check failed: ${d.error}` : "");
  setHTML($("#ipRows"), shown.map((e) => `<tr><td>${new Date(e.at * 1000).toLocaleString([], { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}</td><td><b>${esc(e.name)}</b><div class="subtle">${esc(e.email)}</div></td><td>${pdDeal({ deal_id: e.deal_id, title: e.deal || "Deal " + e.deal_id }, d.domain)}</td><td>${esc(e.ae)}</td><td>${esc(e.stage)}</td><td><span class="pd-tag">${esc(e.status || "In Progress")}</span></td><td>${esc(e.tab)} · ${esc(e.cell)}</td></tr>`).join("")
    || `<tr><td colspan="7" class="empty">${_ipF.when === "all" && _ipF.status === "all" ? "Nothing marked yet." : "Nothing marked for this filter."}</td></tr>`);
}
wireDateFilter("#ipWhen", "#ipDate", _ipF, () => ipLoad());
$("#ipStatus").addEventListener("change", (e) => { _ipF.status = e.target.value; ipLoad(); });
window.addEventListener("hashchange", () => { if (location.hash === "#leadstatus") ipLoad(); });
setTimeout(ipLoad, 0);
setInterval(() => { if (!document.hidden) ipLoad(); }, 60000);
$("#pdRows").addEventListener("change", (e) => {
  const c = e.target; if (!c.classList.contains("pd-pick")) return;
  c.checked ? _pdSel.add(c.dataset.id) : _pdSel.delete(c.dataset.id); pdRender();
});
$("#pdAll").addEventListener("change", (e) => {   // ticks / unticks the rows on screen
  document.querySelectorAll(".pd-pick").forEach((c) => (e.target.checked ? _pdSel.add(c.dataset.id) : _pdSel.delete(c.dataset.id)));
  pdRender();
});
$("#pdSegs").addEventListener("click", (e) => { const b = e.target.closest("[data-seg]"); if (b) { _pdF.seg = b.dataset.seg; pdRender(); } });
wireDateFilter("#pdWhen", "#pdDate", _pdF, () => pdRender());
[["#pdAe", "ae"], ["#pdSource", "source"]].forEach(([s, k]) => $(s).addEventListener("change", (e) => { _pdF[k] = e.target.value; pdRender(); }));
$("#pdNewOnly").addEventListener("change", (e) => { _pdF.newOnly = e.target.checked; pdRender(); });
$("#pdSelbar").addEventListener("click", (e) => {   // select by kind, within the date/AE/source filters
  const b = e.target.closest("[data-pick]"); if (!b || !_pdPlan) return;
  if (b.dataset.pick === "none") _pdSel.clear();
  else _pdPlan.plan.filter((x) => x.status === b.dataset.pick && pdMatch(x, true)).forEach((x) => _pdSel.add(pdId(x)));
  pdRender();
});
$("#pdPreviewBtn").addEventListener("click", () => pdPreview());
// In-page confirm (the desktop app's browser blocks window.confirm, which made
// the button silently do nothing). Resolves true on "Write on Pipe".
function pdConfirm(picks) {
  const nNew = picks.filter((e) => e.status === "create").length;
  $("#pdConfirmTitle").textContent = `Write ${picks.length} lead(s) to Pipedrive?`;
  setHTML($("#pdConfirmBody"), `<ul>${picks.map((e) => `<li><b>${esc(e.name)}</b>: ${_PD_LABEL[e.status]}${e.status === "duplicate" ? " (notifies the deal owner, updates the existing deal)" : ""}${e.status === "create" ? ` “${esc(e.title)}” → ${esc(e.owner)}` : ""}</li>`).join("")}</ul>`
    + (nNew ? `<p class="subtle">This creates <b>${nNew}</b> deal(s) in Pipedrive.</p>` : ""));
  const box = $("#pdConfirm"); box.hidden = false; $("#pdConfirmYes").focus();
  return new Promise((resolve) => {
    const done = (ok) => { box.hidden = true; $("#pdConfirmYes").onclick = $("#pdConfirmNo").onclick = box.onclick = null; resolve(ok); };
    $("#pdConfirmYes").onclick = () => done(true);
    $("#pdConfirmNo").onclick = () => done(false);
    box.onclick = (ev) => { if (ev.target === box) done(false); };
  });
}
function pdProgress(j) {
  const total = j.total || 0, done = Math.min(j.done || 0, total);
  $("#pdProgress").hidden = false;
  $("#pdProgText").textContent = !j.running ? "Done" : j.current ? `Writing ${j.current}…` : "Preparing (reading Pipedrive)…";
  $("#pdProgNum").textContent = total ? `${done} of ${total}` : "";
  $("#pdBarFill").style.width = (total ? Math.round((done / total) * 100) : 0) + "%";
}
// ── Edit a lead here before it is written (email, LinkedIn, phone…) ──
let _pdEditing = null;
const _PD_ED = { name: "#pdEdName", email: "#pdEdEmail", number: "#pdEdNumber", linkedin: "#pdEdLinkedin", visa: "#pdEdVisa", company: "#pdEdCompany", designation: "#pdEdDesignation" };
$("#pdRows").addEventListener("click", (ev) => {
  const b = ev.target.closest(".pd-edit"); if (!b || !_pdPlan) return;
  const e = _pdPlan.plan.find((x) => pdId(x) === b.dataset.id); if (!e) return;
  _pdEditing = e;
  for (const k in _PD_ED) $(_PD_ED[k]).value = e[k] || "";
  $("#pdEditTitle").textContent = "Edit " + (e.name || "lead");
  $("#pdEdMsg").className = "msg"; $("#pdEdMsg").textContent = "";
  $("#pdEdit").hidden = false; $("#pdEdLinkedin").focus();
});
$("#pdEdNo").onclick = () => ($("#pdEdit").hidden = true);
$("#pdEdit").addEventListener("click", (ev) => { if (ev.target === $("#pdEdit")) $("#pdEdit").hidden = true; });
$("#pdEdYes").onclick = async () => {
  const e = _pdEditing, m = $("#pdEdMsg"), b = $("#pdEdYes"); if (!e) return;
  const changes = {};
  for (const k in _PD_ED) { const v = $(_PD_ED[k]).value.trim(); if (v !== (e[k] || "").trim()) changes[k] = v; }
  if (!Object.keys(changes).length) { $("#pdEdit").hidden = true; return; }
  b.disabled = true; m.className = "msg"; m.textContent = "Saving…";
  try {
    await readResponse(await fetch("/api/pipedrive/edit-row", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ row: e.row, key: e.key, changes }) }));
    $("#pdEdit").hidden = true; _pdSel.delete(pdId(e)); _pdSel.add(`${e.row}|${(changes.email || e.email || "").toLowerCase() || e.key}`);
    await pdPreview("saved");
    const pm = $("#pdMsg"); pm.className = "msg ok"; pm.textContent = `Saved ${e.name}: ${Object.keys(changes).join(", ")} · nothing sent to Pipedrive yet`;
  } catch (err) { m.className = "msg err"; m.textContent = err.message; }
  finally { b.disabled = false; }
};
$("#pdWriteBtn").addEventListener("click", async () => {
  const picks = pdPicks();
  if (!picks.length || !(await pdConfirm(picks))) return;
  _pdWriting = true;
  const b = $("#pdWriteBtn"), m = $("#pdMsg"); b.disabled = true; $("#pdPreviewBtn").disabled = true; m.className = "msg"; m.textContent = "";
  try {
    let j = await readResponse(await fetch("/api/pipedrive/sync", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ rows: picks.map((e) => ({ row: e.row, key: e.key })) }) }));
    pdProgress(j);
    while (j.running) { await new Promise((r) => setTimeout(r, 700)); j = await readResponse(await fetch("/api/pipedrive/job")); pdProgress(j); }
    if (j.error) throw new Error(j.error);
    const d = j.result, bad = d.counts.error || 0;
    const note = `Written to Pipedrive: ${picks.length - bad} lead(s)` + (bad ? `, ${bad} failed` : "") + " · details on the “Written on Pipedrive” page" + (d.linkedin_sheet ? (d.linkedin_sheet.issue ? ` · LinkedIn not written back to the lead sheet: ${d.linkedin_sheet.issue}` : d.linkedin_sheet.written ? ` · LinkedIn written back to the lead sheet: ${d.linkedin_sheet.written}` : "") : "");
    m.className = bad ? "msg err" : "msg ok"; m.textContent = note;
    pdLoadWritten();
    picks.forEach((e) => _pdSel.delete(pdId(e)));   // ticks hidden by a filter stay
    await pdPreview(note);          // refresh the list: written leads drop out of it
  } catch (e) { m.className = "msg err"; m.textContent = e.message; pdPicked(); $("#pdPreviewBtn").disabled = false; }
  finally { _pdWriting = false; setTimeout(() => ($("#pdProgress").hidden = true), 2500); }
});
pdLoadWritten();
setTimeout(() => { if (!_pdLoading) pdPreview("auto"); }, 1500);   // fills the sidebar number
setInterval(() => { if (!document.hidden && !_pdLoading && !_pdWriting) { pdPreview("auto"); pdLoadWritten(); } }, 60000);   // new deals appear by themselves; paused while writing

// ── GTM report: last recount, week by week, lead by lead ───────────────────
let _gtm = null, _gtmWeek = "", _gtmKind = "all";
const _GTM_KIND = { counted: "Counted", "re-engagement": "Re-engagement (not counted)", repeat: "Same person again (not counted)", junk: "Test / junk (not counted)" };
const _CHAN_TAB = { Meta: "Meta form", WhatsApp: "WhatsApp chatbot", Website: "Website form" };
function gtmRender() {
  const d = _gtm; if (!d || !d.weeks) { setHTML($("#gtmRows"), `<tr><td colspan="5" class="empty">No recount yet. Click “Recount now”.</td></tr>`); return; }
  const weeks = Object.keys(d.weeks).sort().reverse();
  if (!weeks.includes(_gtmWeek)) _gtmWeek = weeks[0];
  const fmt = (iso) => new Date(iso + "T00:00").toLocaleDateString([], { day: "numeric", month: "short" });
  setHTML($("#gtmWeeks"), weeks.map((w, i) => `<button class="chan-chip${w === _gtmWeek ? " active" : ""}" data-week="${w}" role="tab">${i === 0 ? "This week" : "Last week"} <span class="n">from ${fmt(w)}</span></button>`).join(""));
  const c = d.weeks[_gtmWeek] || {}, rows = d.rows || Object.keys(c);
  const inbound = rows.filter((r) => !r.endsWith(" - SQL")), ae = rows.filter((r) => r.endsWith(" - SQL"));
  const total = inbound.reduce((s, r) => s + (c[r] || 0), 0);
  const cell = (k, v, cls = "") => `<div class="gtm-cell ${cls}"><div class="k">${esc(k)}</div><div class="v">${v}</div></div>`;
  setHTML($("#gtmNumbers"), cell("Inbound counted (all channels)", total, "total") + inbound.map((r) => cell(r, c[r] || 0)).join("") + ae.map((r) => cell(r, c[r] || 0, "ae")).join(""));
  const leads = (d.detail || {})[_gtmWeek] || [], by = {};
  leads.forEach((l) => (by[l.kind] = (by[l.kind] || 0) + 1));
  setHTML($("#gtmKinds"), [["all", "All", leads.length], ...Object.keys(_GTM_KIND).map((k) => [k, _GTM_KIND[k], by[k] || 0])].map(([k, label, n]) => `<button class="chan-chip${_gtmKind === k ? " active" : ""}" data-kind="${k}" role="tab">${label} <span class="n">${n}</span></button>`).join(""));
  const shown = leads.filter((l) => _gtmKind === "all" || l.kind === _gtmKind);
  setHTML($("#gtmRows"), shown.map((l) => `<tr><td>${esc(fmt(l.date))}</td><td><b>${esc(l.name)}</b><div class="subtle">${esc(l.email || l.phone)}${l.form ? " · " + esc(l.form) : ""}</div></td><td>${esc(_CHAN_TAB[l.channel] || l.channel)}${l.heard ? `<div class="subtle">${esc(l.heard)}</div>` : ""}</td>
    <td>${l.kind === "counted" ? esc(l.row) : `<span class="gtm-kind ${l.kind === "repeat" ? "repeat" : "reeng"}">${esc(_GTM_KIND[l.kind])}</span>`}</td><td>${l.kind === "counted" ? esc(l.ae || "Not distributed") : ""}</td></tr>`).join("") || `<tr><td colspan="5" class="empty">${(d.history || []).length ? `Nothing is waiting: every deal written on Pipedrive so far is already in the GTM sheet (last push ${new Date(d.history[0].at * 1000).toLocaleString([], { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}, see “Pushed before” below).` : "No leads here."}</td></tr>`);
}
let _gtmShowAll = false, _gtmLoading = false, _gtmArmed = 0;
const fmtDay = (iso) => { const [y, m, dd] = iso.split("-"); return `${+m}/${+dd}/${y}`; };
function gtmChanges() {
  const d = _gtm; if (!d || !d.cells) return;
  const changed = d.cells.filter((c) => c.changed), shown = _gtmShowAll ? d.cells : changed;
  setHTML($("#gtmChangeBar"), `<span class="subtle">${changed.length} cell(s) would change · ${d.cells.length - changed.length} have no new deals (tick “show unchanged” to see every row)</span> <label class="subtle"><input type="checkbox" id="gtmAllBox"${_gtmShowAll ? " checked" : ""}/> show unchanged too</label>`);
  setHTML($("#gtmChanges"), shown.map((c) => `<tr><td>${esc(fmtDay(c.week))}</td><td>${esc(c.label)}</td><td>${esc(c.cell)}</td><td>${c.current === "" ? '<span class="sub">empty</span>' : esc(c.current)}</td><td><b>${c.new === "" ? "empty" : esc(c.new)}</b>${c.changed ? ` <span class="sub">+${c.add} new deal(s)</span>` : ' <span class="sub">no new deals</span>'}</td></tr>`).join("") || `<tr><td colspan="5" class="empty">The sheet already has every number. Nothing to push.</td></tr>`);
  setHTML($("#gtmSetup"), (d.setup || []).length ? `New week(s) ${d.setup.map(esc).join(", ")}: the push also copies the formula cells from the last set-up week into the blank ones.` : "");
  setHTML($("#gtmHistory"), (d.history || []).map((h) => `<tr><td>${new Date(h.at * 1000).toLocaleString([], { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}</td><td>${h.cells.map((c) => `${esc(c.label)} ${esc(c.cell)}: ${c.old === "" ? "empty" : esc(c.old)} → ${c.new === "" ? "empty" : esc(c.new)}`).join("<br>") || "—"}${h.formulas_copied ? `<br>${h.formulas_copied} formula cell(s) copied` : ""}</td></tr>`).join("") || `<tr><td colspan="2" class="empty">Nothing pushed yet.</td></tr>`);
  $("#gtmCount").textContent = changed.length;   // cells waiting to be pushed to the GTM sheet
  const b = $("#gtmPush"); b.disabled = !(changed.length || (d.setup || []).length); b.textContent = changed.length ? `Push to GTM sheet (${changed.length})` : "Push to GTM sheet";
}
async function gtmLoad(note) {
  if (_gtmLoading) return; _gtmLoading = true; const m = $("#gtmMsg"), r = $("#gtmRecount"); r.disabled = true;
  m.className = "msg"; m.textContent = "Counting from the lead sheet and Pipedrive (nothing is written)…";
  try { _gtm = await readResponse(await fetch("/api/gtm/preview")); } catch (e) { m.className = "msg err"; m.textContent = e.message; _gtmLoading = false; r.disabled = false; return; }
  if (_gtm.sheet_id) { $("#gtmSheet").href = `https://docs.google.com/spreadsheets/d/${_gtm.sheet_id}`; $("#gtmSheet").hidden = false; }
  m.className = "msg ok"; m.textContent = (note ? note + " · " : "") + `Counted ${new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })} · preview only, the sheet is only changed when you push` + ((_gtm.skipped || []).length ? " · " + _gtm.skipped[0] : "");
  _gtmLoading = false; r.disabled = false; gtmChanges(); gtmRender();
}
$("#gtmWeeks").addEventListener("click", (e) => { const b = e.target.closest("[data-week]"); if (b) { _gtmWeek = b.dataset.week; gtmRender(); } });
$("#gtmKinds").addEventListener("click", (e) => { const b = e.target.closest("[data-kind]"); if (b) { _gtmKind = b.dataset.kind; gtmRender(); } });
document.addEventListener("change", (e) => { if (e.target.id === "gtmAllBox") { _gtmShowAll = e.target.checked; gtmChanges(); } });
$("#gtmRecount").addEventListener("click", () => gtmLoad());
$("#gtmPush").addEventListener("click", async () => {
  const b = $("#gtmPush"), m = $("#gtmMsg"), d = _gtm; if (!d) return;
  const cells = d.cells.filter((c) => c.changed);
  if (Date.now() - _gtmArmed > 6000) { _gtmArmed = Date.now(); b.textContent = `Click again to confirm: write ${cells.length} cell(s)`; setTimeout(() => { if (Date.now() - _gtmArmed >= 5900) gtmChanges(); }, 6100); return; }
  _gtmArmed = 0; b.disabled = true; m.className = "msg"; m.textContent = "Writing to the GTM sheet…";
  try {
    const res = await readResponse(await fetch("/api/gtm/push", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ cells, setup: d.setup || [], deal_keys: d.deal_keys || [] }) }));
    await gtmLoad(`Pushed ${res.written} cell(s)` + (res.formulas_copied ? `, ${res.formulas_copied} formula cell(s) copied` : "") + (res.stale.length ? ` · ${res.stale.length} left alone because the sheet changed since the preview (refresh and check)` : ""));
  } catch (e) { m.className = "msg err"; m.textContent = e.message; b.disabled = false; }
});


// ── LinkedIn check ──────────────────────────────────────────────────────────
const _LI_WHY = { dead: "Page doesn't open", other_person: "Someone else's profile", wrong_work: "Different company / designation from the lead's",unsure: "Maybe not the same person" };
const _liLink = (u) => u ? `<a href="${esc(u)}" target="_blank" rel="noopener">${esc(u.replace(/^https?:\/\/(www\.)?linkedin\.com/, ""))}</a>` : `<span class="subtle">cleared</span>`;
let _liTimer = null;
function liRender(d) {
  const m = $("#liMsg"), b = $("#liRun"); b.disabled = !!d.running;
  const when = (t) => new Date(t * 1000).toLocaleString([], { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  if (d.running) { m.className = "msg"; m.textContent = "Opening the links… this takes a few minutes."; }
  else if (d.error) { m.className = "msg err"; m.textContent = d.error; }
  else if (d.finished) { m.className = "msg"; m.textContent = `Last check ${when(d.finished)}${d.only_new ? " (new rows after a Push)" : " (all rows)"}.`; }
  else { m.className = "msg"; m.textContent = ""; }
  const changed = d.changed || [], left = d.left || [];
  if (!d.finished && !d.running) return;
  const cell = (k, v, cls = "") => `<div class="gtm-cell ${cls}"><div class="k">${esc(k)}</div><div class="v">${v}</div></div>`;
  setHTML($("#liNumbers"), cell("Links checked", d.checked || 0, "total") + cell("Good", d.good || 0) + cell("Fixed", changed.filter((c) => c.new).length) + cell("Cleared", changed.filter((c) => !c.new).length) + cell("Left for a person", left.length));
  const row = (c, now) => `<tr><td>${c.row}</td><td><b>${esc(c.name)}</b><div class="subtle">${esc(c.email)}</div></td><td>${esc(_LI_WHY[c.why] || c.why)}${c.who ? `<div class="subtle">Page is ${esc(c.who)}</div>` : ""}${c.reason ? `<div class="subtle">${esc(c.reason)}</div>` : ""}</td><td>${_liLink(c.old)}</td><td>${now}</td></tr>`;
  setHTML($("#liRows"), changed.map((c) => row(c, _liLink(c.new) + `<div class="subtle">Needs Write on Pipe</div>`)).join("") + left.map((c) => row(c, `<span class="subtle">${esc(c.note || "Left for a person")}</span>`)).join("") || `<tr><td colspan="5" class="empty">${d.running ? "Checking…" : "Every link checked out."}</td></tr>`);
}
async function liLoad() {
  try { const d = await readResponse(await fetch("/api/linkedin-review")); liRender(d); clearTimeout(_liTimer); if (d.running) _liTimer = setTimeout(liLoad, 5000); }
  catch (e) { $("#liMsg").className = "msg err"; $("#liMsg").textContent = e.message; }
}
$("#liRun").addEventListener("click", async () => {
  const b = $("#liRun"); b.disabled = true;
  try { await readResponse(await fetch("/api/linkedin-review", { method: "POST" })); liLoad(); }
  catch (e) { b.disabled = false; $("#liMsg").className = "msg err"; $("#liMsg").textContent = e.message; }
});
liLoad();


// Profiles found by the search: loaded when the page is opened, filtered by the day.
const _lfF = { when: "all", date: "" };
let _lf = [];
function lfRender() {
  const shown = _lf.filter((e) => dayMatches(_tsDay(e.at), _lfF));
  $("#lfShown").textContent = `${shown.length} profile${shown.length === 1 ? "" : "s"}`;
  setHTML($("#lfRows"), shown.map((e) => `<tr><td>${new Date(e.at * 1000).toLocaleDateString([], { day: "numeric", month: "short", year: "numeric" })}</td><td><b>${esc(e.name)}</b><div class="subtle">${esc(e.email)}${e.channel ? " · " + esc(e.channel) : ""}</div></td><td><a href="${esc(e.url)}" target="_blank" rel="noopener">${esc(e.url.replace(/^https?:\/\/(www\.)?/, "").replace(/\/$/, ""))}</a></td><td>${e.typed ? esc(e.typed.slice(0, 120)) : '<span class="subtle">(blank)</span>'}</td><td><span class="pd-tag">${e.confirmed ? "Confirmed" : "Needs review"}</span></td></tr>`).join("")
    || `<tr><td colspan="5" class="empty">${_lfF.when === "all" ? "No profiles found yet." : "No profiles found on this date."}</td></tr>`);
}
async function lfLoad() {
  try { _lf = (await readResponse(await fetch("/api/linkedin-found"))).items; lfRender(); }
  catch (e) { $("#lfShown").textContent = e.message; }
}
wireDateFilter("#lfWhen", "#lfDate", _lfF, () => lfRender());
window.addEventListener("hashchange", () => { if (location.hash === "#licheck") lfLoad(); });
if (location.hash === "#licheck") setTimeout(lfLoad, 0);


// ── Services: credit check + API check, status bar ─────────────────────────
const _SVC_STATE = { ok: "Working", low: "Running low", down: "Down", off: "Not set up" };
function svcAmt(s, v) {
  if (v === null || v === undefined || v === "") return "—";
  const n = Number(v);
  return s.unit === "$" ? `$${n.toFixed(2)}` : `${Math.round(n).toLocaleString()} ${s.unit || ""}`.trim();
}
function svcShort(s) {
  if (s.state === "off") return "off";
  if (s.memory) return `${Math.round(s.memory.pct)}% memory`;
  if (s.state === "down" && !s.api_ok) return "down";
  if (s.remaining !== null && s.remaining !== undefined && s.unit) return svcAmt(s, s.remaining) + " left";
  if (s.paygo && s.state === "ok") return "pay-as-you-go";
  return s.state === "ok" ? "OK" : _SVC_STATE[s.state];
}
function svcAgo(t) { if (!t) return "never"; const m = Math.round((Date.now() / 1000 - t) / 60); return m < 1 ? "just now" : m < 60 ? `${m} min ago` : `${Math.round(m / 60)} h ago`; }
let _svc = null;
const _svcEditing = new Set();   // services whose alert cap is being edited
async function loadServices() {
  try { _svc = await readResponse(await fetch("/api/services")); } catch (e) { return; }
  renderServices();
}
function renderServices() {
  if (!_svc) return;
  const list = Object.values(_svc.services || {});
  const bad = list.filter((s) => s.state === "down" || s.state === "low");
  const badge = $("#svcCount"); if (badge) { badge.textContent = bad.length; badge.classList.toggle("alert", bad.length > 0); }
  setHTML($("#svcBar"), (list.length ? list.filter((s) => s.state !== "off").map((s) => {
    const tip = `${s.name}: ${_SVC_STATE[s.state]}${s.detail ? " · " + s.detail : ""}${s.url ? " · click to open " + s.name : ""}`;
    const inner = `<i></i>${esc(s.name)} <b>${esc(svcShort(s))}</b>`;
    return s.url ? `<a class="svc-pill ${s.state}" href="${esc(s.url)}" target="_blank" rel="noopener" title="${esc(tip)}">${inner}</a>`
                 : `<span class="svc-pill ${s.state}" title="${esc(tip)}">${inner}</span>`;
  }).join("") : `<span class="svc-pill"><i></i>Services: not checked yet</span>`)
    + `<a class="svc-pill svc-more" href="#services" title="Credits, API checks and alert caps for every service">Details ›</a>`);
  if ($("#svcEvery")) $("#svcEvery").textContent = _svc.every_minutes || 15;
  if ($("#svcLowAlert")) $("#svcLowAlert").checked = !!_svc.alert_low;
  if ($("#svcChecked")) $("#svcChecked").textContent = `Last checked ${svcAgo(_svc.at)}`;
  const ch = _svc.channels || {};
  setHTML($("#svcChannels"), ch.google_chat ? 'Alerts go to: <span class="svc-ok">Google Chat ✓</span>'
    : 'Alerts go to: <span class="svc-no">Google Chat off — nobody is told. Set SYSTEM_ALERTS_WEBHOOK_URL and MUTE_ALERTS=false on Render.</span>');
  const order = { down: 0, low: 1, ok: 2, off: 3 };
  const rows = [...list].sort((a, b) => (order[a.state] ?? 9) - (order[b.state] ?? 9));
  setHTML($("#svcGrid"), `<div class="svc-head"><span>Service</span><span>Status</span><span>API check</span><span>Credits</span><span>Plan</span><span>Alert cap</span><span></span></div>` + rows.map((s) => {
    const hasCredit = s.unit && s.remaining !== null && s.remaining !== undefined;
    const pct = hasCredit && s.limit ? Math.max(0, Math.min(100, (Number(s.remaining) / Number(s.limit)) * 100)) : null;
    const plan = [s.plan, s.paid === true ? "paid" : s.paid === false ? "free" : ""].filter(Boolean).join(" · ");
    let credit = '<span class="subtle">No credits</span>';
    if (s.memory) {
      const m = s.memory;
      credit = `<b class="svc-amt">${m.used_mb} MB</b> <span class="subtle">of ${m.limit_mb} MB memory</span><div class="subtle svc-sub">${m.pct}% used${m.source === "process" ? " (this process)" : ""}</div><div class="svc-meter mem"><span style="width:${Math.min(100, m.pct)}%"></span></div>`;
    } else if (hasCredit) {
      const sub = s.balance ? `$${Number(s.bought).toFixed(2)} bought · $${Number(s.used).toFixed(2)} used`
        : `of ${svcAmt(s, s.limit)}${s.per ? " " + s.per : ""}`;
      credit = `<b class="svc-amt">${esc(svcAmt(s, s.remaining))}</b> <span class="subtle">${s.balance ? "balance" : "left"}</span><div class="subtle svc-sub">${esc(sub)}</div>${pct !== null ? `<div class="svc-meter"><span style="width:${pct}%"></span></div>` : ""}`;
    } else if (s.paygo) {
      credit = `<b class="svc-amt">Pay-as-you-go</b><div class="subtle svc-sub">${esc(svcAmt(s, s.limit))} plan used up ${esc(s.per || "")} · ${esc(Math.round(Number(s.paygo_used || 0)).toLocaleString())} more billed</div>`;
    } else if (s.unit) credit = "—";
    const capTxt = s.unit === "$" ? `$${Number(s.cap)}` : `${Number(s.cap).toLocaleString()} ${s.unit}`;
    const cap = s.cap === null || s.cap === undefined ? '<span class="subtle">—</span>'
      : _svcEditing.has(s.key)
        ? `<span class="svc-cap">${s.unit === "$" ? "$" : ""}<input type="number" min="0" step="${s.unit === "$" ? "0.5" : "10"}" value="${esc(s.cap)}" data-cap="${esc(s.key)}" aria-label="Alert cap for ${esc(s.name)}" />${s.unit === "$" ? "" : " " + esc(s.unit)} <button class="mini" data-cap-save="${esc(s.key)}">Save</button><button class="svc-x" data-cap-cancel="${esc(s.key)}" title="Cancel" aria-label="Cancel">✕</button></span>`
        : `<span class="svc-cap-view">at ${esc(capTxt)} <button class="svc-pen" data-cap-edit="${esc(s.key)}" title="Change the alert cap" aria-label="Change the alert cap for ${esc(s.name)}"><svg viewBox="0 0 24 24" width="14" height="14"><path d="M4 20h4L19 9l-4-4L4 16v4z"/><path d="M13.5 6.5l4 4"/></svg></button></span>`;
    return `<div class="panel svc-card ${s.state}">
      <div class="svc-c svc-who"><i class="svc-dot"></i><div><div class="svc-name">${s.url ? `<a href="${esc(s.url)}" target="_blank" rel="noopener" title="Open ${esc(s.name)}">${esc(s.name)} ↗</a>` : esc(s.name)}</div><div class="subtle">${esc(s.role || "")}</div></div></div>
      <div class="svc-c"><span class="svc-state ${s.state}">${esc(_SVC_STATE[s.state] || s.state)}</span></div>
      <div class="svc-c"><span class="svc-lbl">API check</span>${s.state === "off" ? "—" : s.api_ok ? '<span class="svc-ok">Key works ✓</span>' : '<span class="svc-no">Failing ✕</span>'}</div>
      <div class="svc-c"><span class="svc-lbl">Credits</span>${credit}</div>
      <div class="svc-c"><span class="svc-lbl">Plan</span>${esc(plan) || "—"}</div>
      <div class="svc-c"><span class="svc-lbl">Alert cap</span>${cap}</div>
      <div class="svc-c svc-end">${s.topup ? `<a href="${esc(s.topup)}" target="_blank" rel="noopener">${s.unit ? "Top up ↗" : s.memory ? "Dashboard ↗" : "Open ↗"}</a>` : ""}<span class="subtle">${esc(svcAgo(s.checked_at))}</span></div>
      ${s.detail ? `<div class="svc-detail">${esc(s.detail)}</div>` : ""}
      ${s.note ? `<div class="svc-note">${esc(s.note)}</div>` : ""}
    </div>`;
  }).join(""));
  const log = _svc.alerts || [];
  setHTML($("#svcLog"), log.length ? log.map((a) => `<div class="svc-alert"><div class="subtle">${new Date(a.at * 1000).toLocaleString()} · ${esc(Object.entries(a.delivered || {}).map(([k, v]) => `${k.replace("_", " ")}: ${v}`).join(", "))}</div><pre>${esc(a.text)}</pre></div>`).join("") : '<p class="subtle" style="padding:14px">No alerts sent yet.</p>');
}
$("#svcGrid").addEventListener("keydown", (e) => {   // Enter saves, Escape cancels
  const i = e.target.closest("[data-cap]"); if (!i) return;
  if (e.key === "Enter") document.querySelector(`[data-cap-save="${i.dataset.cap}"]`)?.click();
  if (e.key === "Escape") { _svcEditing.delete(i.dataset.cap); renderServices(); }
});
$("#svcCheckBtn").addEventListener("click", async () => {
  const b = $("#svcCheckBtn"), m = $("#svcMsg"); b.disabled = true; m.className = "msg"; m.textContent = "Checking every service…";
  try { _svc = await readResponse(await fetch("/api/services/check", { method: "POST" })); renderServices(); m.textContent = "Done."; }
  catch (e) { m.className = "msg err"; m.textContent = e.message; } finally { b.disabled = false; }
});
$("#svcLowAlert").addEventListener("change", async (e) => {
  const box = e.target, m = $("#svcMsg"); box.disabled = true; m.className = "msg"; m.textContent = "Saving…";
  try {
    _svc = await readResponse(await fetch("/api/services/alert-low", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ value: box.checked }) }));
    renderServices(); m.textContent = box.checked ? "Running-low messages are on." : "Chat gets outages only.";
  } catch (err) { box.checked = !box.checked; m.className = "msg err"; m.textContent = err.message; } finally { box.disabled = false; }
});
$("#svcTestBtn").addEventListener("click", async () => {
  const m = $("#svcMsg"); m.className = "msg"; m.textContent = "Sending…";
  try { const r = await readResponse(await fetch("/api/services/test-alert", { method: "POST" })); m.textContent = "Test alert: " + Object.entries(r.delivered || {}).map(([k, v]) => `${k.replace("_", " ")} ${v}`).join(", "); }
  catch (e) { m.className = "msg err"; m.textContent = e.message; }
});
$("#svcGrid").addEventListener("click", async (e) => {
  const ed = e.target.closest("[data-cap-edit]"), cx = e.target.closest("[data-cap-cancel]");
  if (ed || cx) {
    const k = (ed || cx).dataset.capEdit || (ed || cx).dataset.capCancel;
    ed ? _svcEditing.add(k) : _svcEditing.delete(k);
    renderServices();
    if (ed) { const i = document.querySelector(`[data-cap="${k}"]`); if (i) { i.focus(); i.select(); } }
    return;
  }
  const b = e.target.closest("[data-cap-save]"); if (!b) return;
  const key = b.dataset.capSave, inp = document.querySelector(`[data-cap="${key}"]`), m = $("#svcMsg");
  b.disabled = true; m.className = "msg"; m.textContent = "Saving the cap…";
  try { _svc = await readResponse(await fetch("/api/services/cap", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ service: key, value: Number(inp.value) }) })); _svcEditing.delete(key); renderServices(); m.textContent = "Cap saved."; }
  catch (err) { m.className = "msg err"; m.textContent = err.message; } finally { b.disabled = false; }
});
loadServices();
setInterval(loadServices, 60000);
setTimeout(() => { if (typeof gtmLoad === "function") gtmLoad(); }, 6000);                                   // fills the GTM sidebar number
setInterval(() => { if (!document.hidden && typeof gtmLoad === "function") gtmLoad("auto"); }, 180000);   // and keeps it current
