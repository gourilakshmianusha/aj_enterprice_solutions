/* AJES admin panel – vanilla JS single page app (hash routing). */
(() => {
  "use strict";
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmtDate = (s) => (s ? new Date(s).toLocaleString("en-IN", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }) : "–");
  const fmtDay = (s) => (s ? new Date(s + (s.length === 10 ? "T00:00:00" : "")).toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" }) : "–");
  const slugify = (s) => String(s).toLowerCase().normalize("NFKD").replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 120);
  const cookie = (n) => (document.cookie.split("; ").find((c) => c.startsWith(n + "=")) || "").split("=")[1] || "";

  let ME = null;
  const LEAD_STATUSES = ["new", "contacted", "scheduled", "won", "closed"];
  const APP_STATUSES = ["new", "shortlisted", "interview", "offered", "hired", "rejected"];

  // ---------- API ----------
  async function api(path, { method = "GET", body, raw } = {}) {
    const headers = {};
    if (method !== "GET") headers["X-CSRF-Token"] = decodeURIComponent(cookie("ajes_csrf"));
    if (body && !(body instanceof FormData)) headers["Content-Type"] = "application/json";
    const res = await fetch(path, { method, headers, credentials: "same-origin", body: body && !(body instanceof FormData) ? JSON.stringify(body) : body });
    if (res.status === 401 && !path.endsWith("/login")) { showLogin(); throw new Error("Please sign in again"); }
    if (raw) return res;
    let data = null;
    try { data = await res.json(); } catch { /* no body */ }
    if (!res.ok) throw new Error((data && data.detail) || `Request failed (${res.status})`);
    return data;
  }

  function toast(msg, bad = false) {
    const t = $("#toast");
    t.textContent = msg; t.className = "toast show" + (bad ? " bad" : "");
    clearTimeout(t._h); t._h = setTimeout(() => (t.className = "toast"), 3200);
  }
  const fail = (e) => toast(e.message || String(e), true);

  // ---------- auth ----------
  function showLogin() {
    ME = null;
    $("#app").hidden = true; $("#login-view").hidden = false;
    closeDrawer(); closeModal();
    setTimeout(() => $("#login-form [name=username]").focus(), 50);
  }

  $("#login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = e.currentTarget, btn = $("button", f), msg = $("#login-msg");
    msg.textContent = ""; btn.disabled = true;
    try {
      ME = await api("/api/auth/login", { method: "POST", body: { username: f.username.value.trim(), password: f.password.value } });
      f.reset(); startApp();
    } catch (err) { msg.textContent = err.message; } finally { btn.disabled = false; }
  });

  $("#logout-btn").addEventListener("click", async () => { try { await api("/api/auth/logout", { method: "POST" }); } catch { /* ignore */ } showLogin(); });
  $("#pw-btn").addEventListener("click", () => openForm({
    title: "Change password",
    fields: [{ name: "current_password", label: "Current password", type: "password", full: true, required: true },
             { name: "new_password", label: "New password", type: "password", full: true, required: true, hint: "Minimum 10 characters" },
             { name: "confirm", label: "Confirm new password", type: "password", full: true, required: true }],
    submitLabel: "Update password",
    onSubmit: async (v) => {
      if (v.new_password !== v.confirm) throw new Error("Passwords do not match");
      await api("/api/auth/change-password", { method: "POST", body: { current_password: v.current_password, new_password: v.new_password } });
      toast("Password updated");
    },
  }));
  $("#menu-btn").addEventListener("click", () => $("#side").classList.toggle("open"));

  // ---------- navigation ----------
  const NAV = [
    ["Overview"], ["dashboard", "Dashboard"],
    ["Sales"], ["leads/contact", "Enquiries", "new_enquiries"], ["leads/demo", "Demo requests", "new_demos"],
    ["Hiring"], ["applications", "Applications", "new_applications"], ["jobs", "Job openings"],
    ["Website content"], ["products", "Products"], ["services", "Services"], ["testimonials", "Testimonials"], ["settings", "Site settings", null, "admin"],
    ["Administration", null, null, "admin"], ["users", "Users", null, "admin"], ["audit", "Audit log", null, "admin"],
  ];
  let badges = {};
  function renderNav() {
    const cur = location.hash.replace(/^#\/?/, "").split("?")[0] || "dashboard";
    $("#side-nav").innerHTML = NAV.filter((n) => !n[3] || ME.role === n[3]).map(([r, label, badge]) =>
      label === undefined || (label === null && r) ? `<div class="grp">${esc(r)}</div>` :
        `<a href="#/${r}" class="${cur === r ? "active" : ""}">${esc(label)}${badge && badges[badge] ? `<span class="badge">${badges[badge]}</span>` : ""}</a>`).join("");
  }

  async function refreshBadges() {
    try { const d = await api("/api/admin/dashboard"); badges = d.counts; renderNav(); return d; } catch { return null; }
  }

  async function startApp() {
    try { ME = ME || (await api("/api/auth/me")); } catch { showLogin(); return; }
    $("#login-view").hidden = true; $("#app").hidden = false;
    $("#user-name").textContent = `${ME.full_name || ME.username} · ${ME.role}`;
    await refreshBadges();
    route();
  }

  window.addEventListener("hashchange", route);
  async function route() {
    if (!ME) return;
    $("#side").classList.remove("open");
    closeDrawer();
    const [path, query] = location.hash.replace(/^#\/?/, "").split("?");
    const parts = (path || "dashboard").split("/");
    renderNav();
    const view = $("#view");
    view.innerHTML = `<div class="empty">Loading…</div>`;
    try {
      switch (parts[0]) {
        case "leads": await leadsView(parts[1] === "demo" ? "demo" : "contact"); break;
        case "applications": await applicationsView(new URLSearchParams(query)); break;
        case "jobs": await crudView(CRUD.jobs); break;
        case "products": await crudView(CRUD.products); break;
        case "services": await crudView(CRUD.services); break;
        case "testimonials": await crudView(CRUD.testimonials); break;
        case "settings": await settingsView(); break;
        case "users": await usersView(); break;
        case "audit": await auditView(1); break;
        default: await dashboardView();
      }
    } catch (e) { view.innerHTML = `<div class="empty">${esc(e.message)}</div>`; }
  }
  const setTitle = (t) => { $("#page-title").textContent = t; document.title = `${t} | AJES Admin`; };

  // ---------- drawer / modal ----------
  function openDrawer(html) { $("#overlay").hidden = false; const d = $("#drawer"); d.innerHTML = html; d.hidden = false; return d; }
  function closeDrawer() { const d = $("#drawer"); d.hidden = true; d.innerHTML = ""; if ($("#modal").hidden) $("#overlay").hidden = true; }
  function closeModal() { const m = $("#modal"); m.hidden = true; m.innerHTML = ""; if ($("#drawer").hidden) $("#overlay").hidden = true; }
  $("#overlay").addEventListener("click", () => { closeModal(); closeDrawer(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") { closeModal(); closeDrawer(); } });

  function fieldHTML(f, v) {
    const val = v ?? f.default ?? "";
    const req = f.required ? " required" : "";
    const hint = f.hint ? ` <small>${esc(f.hint)}</small>` : "";
    const cls = f.full ? ' class="full"' : "";
    if (f.type === "section") return `<h3>${esc(f.label)}</h3>`;
    if (f.type === "checkbox") return `<label class="check${f.full ? " full" : ""}"><input type="checkbox" name="${f.name}" ${val ? "checked" : ""}> ${esc(f.label)}</label>`;
    if (f.type === "textarea") return `<label${cls}>${esc(f.label)}${hint}<textarea name="${f.name}" rows="${f.rows || 4}"${req}>${esc(val)}</textarea></label>`;
    if (f.type === "select") return `<label${cls}>${esc(f.label)}${hint}<select name="${f.name}"${req}>${f.options.map((o) => { const [ov, ol] = Array.isArray(o) ? o : [o, o]; return `<option value="${esc(ov)}" ${String(ov) === String(val) ? "selected" : ""}>${esc(ol)}</option>`; }).join("")}</select></label>`;
    if (f.type === "image") return `<label class="full">${esc(f.label)}${hint}<div class="img-field"><img src="${esc(val)}" alt="" data-preview><input name="${f.name}" value="${esc(val)}" placeholder="/assets/img/... or upload →" style="flex:1"><input type="file" accept="image/*" data-upload hidden><button type="button" class="btn sm" data-pick>Upload…</button></div></label>`;
    return `<label${cls}>${esc(f.label)}${hint}<input type="${f.type || "text"}" name="${f.name}" value="${esc(val)}"${req}${f.max ? ` maxlength="${f.max}"` : ""}${f.type === "number" ? ' step="1"' : ""}></label>`;
  }

  function readForm(form, fields) {
    const out = {};
    fields.filter((f) => f.name).forEach((f) => {
      const el = form.elements[f.name];
      if (f.type === "checkbox") out[f.name] = el.checked;
      else if (f.type === "number") out[f.name] = el.value === "" ? 0 : Number(el.value);
      else out[f.name] = el.value.trim();
    });
    return out;
  }

  function openForm({ title, fields, values = {}, onSubmit, submitLabel = "Save", extraButtons = "" }) {
    $("#overlay").hidden = false;
    const m = $("#modal");
    m.innerHTML = `<div class="box" role="dialog" aria-modal="true"><header><h2>${esc(title)}</h2><button class="close" aria-label="Close">×</button></header>
      <form class="body" novalidate><div class="form">${fields.map((f) => fieldHTML(f, values[f.name])).join("")}</div><div class="form-err"></div></form>
      <footer>${extraButtons}<button class="btn" type="button" data-cancel>Cancel</button><button class="btn primary" type="button" data-save>${esc(submitLabel)}</button></footer></div>`;
    m.hidden = false;
    const form = $("form", m), err = $(".form-err", m), save = $("[data-save]", m);
    $(".close", m).onclick = closeModal; $("[data-cancel]", m).onclick = closeModal;
    // slug autofill
    if (form.elements.slug && (form.elements.name || form.elements.title) && !values.slug) {
      const src = form.elements.name || form.elements.title;
      src.addEventListener("input", () => { form.elements.slug.value = slugify(src.value); });
    }
    // image upload
    $$("[data-pick]", m).forEach((b) => {
      const wrap = b.closest(".img-field"), file = $("[data-upload]", wrap), input = $("input[name]", wrap), prev = $("[data-preview]", wrap);
      b.onclick = () => file.click();
      file.onchange = async () => {
        if (!file.files[0]) return;
        const fd = new FormData(); fd.append("file", file.files[0]);
        b.disabled = true; b.textContent = "Uploading…";
        try { const r = await api("/api/admin/upload-image", { method: "POST", body: fd }); input.value = r.url; prev.src = r.url; toast("Image uploaded"); } catch (e) { fail(e); }
        finally { b.disabled = false; b.textContent = "Upload…"; }
      };
      input.addEventListener("change", () => (prev.src = input.value));
    });
    const submit = async () => {
      err.textContent = "";
      const missing = fields.find((f) => f.required && !String(form.elements[f.name].value).trim());
      if (missing) { err.textContent = `${missing.label} is required`; form.elements[missing.name].focus(); return; }
      save.disabled = true;
      try { await onSubmit(readForm(form, fields), m); closeModal(); } catch (e) { err.textContent = e.message; } finally { save.disabled = false; }
    };
    save.onclick = submit;
    form.addEventListener("submit", (e) => { e.preventDefault(); submit(); });
    setTimeout(() => { const first = $("input:not([type=hidden]):not([type=file]), textarea, select", form); if (first) first.focus(); }, 30);
    return m;
  }

  const confirmDel = (what) => window.confirm(`Delete ${what}? This cannot be undone.`);

  // ---------- dashboard ----------
  function barChart(series) {
    const W = 720, H = 220, pad = 26, n = series.length;
    const max = Math.max(1, ...series.map((d) => d.contact + d.demo));
    const bw = (W - pad * 2) / n;
    const y = (v) => H - pad - (v / max) * (H - pad * 2);
    let bars = "";
    series.forEach((d, i) => {
      const x = pad + i * bw + 2, w = Math.max(2, bw - 4);
      const hC = (d.contact / max) * (H - pad * 2), hD = (d.demo / max) * (H - pad * 2);
      bars += `<g><title>${fmtDay(d.date)}: ${d.contact} enquiries, ${d.demo} demos</title>
        <rect x="${x}" y="${H - pad - hC}" width="${w}" height="${hC}" rx="2" fill="#2e6da3"/>
        <rect x="${x}" y="${H - pad - hC - hD}" width="${w}" height="${hD}" rx="2" fill="#e8730c"/></g>`;
    });
    const ticks = [0, Math.ceil(max / 2), max].map((t) => `<text x="${pad - 6}" y="${y(t) + 4}" text-anchor="end" font-size="10" fill="#94a3b8">${t}</text><line x1="${pad}" x2="${W - pad}" y1="${y(t)}" y2="${y(t)}" stroke="#eef2f7"/>`).join("");
    const labels = [0, Math.floor(n / 2), n - 1].map((i) => `<text x="${pad + i * bw + bw / 2}" y="${H - 8}" text-anchor="middle" font-size="10" fill="#94a3b8">${fmtDay(series[i].date).slice(0, 6)}</text>`).join("");
    return `<svg class="chart" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="Leads per day, last 30 days">${ticks}${bars}${labels}</svg>
      <div class="legend"><span><i style="background:#2e6da3"></i>Enquiries</span><span><i style="background:#e8730c"></i>Demo requests</span></div>`;
  }

  async function dashboardView() {
    setTitle("Dashboard");
    const d = await refreshBadges();
    if (!d) throw new Error("Could not load dashboard");
    const c = d.counts;
    const maxTop = Math.max(1, ...d.top_products.map((p) => p.count));
    $("#view").innerHTML = `
      <div class="tiles">
        <a class="tile hl" href="#/leads/contact"><b>${c.new_enquiries}</b><span>New enquiries</span></a>
        <a class="tile hl" href="#/leads/demo"><b>${c.new_demos}</b><span>New demo requests</span></a>
        <a class="tile" href="#/leads/demo"><b>${c.scheduled_demos}</b><span>Demos scheduled</span></a>
        <a class="tile hl" href="#/applications"><b>${c.new_applications}</b><span>New applications</span></a>
        <div class="tile"><b>${c.leads_30d}</b><span>Leads · last 30 days</span></div>
        <a class="tile" href="#/jobs"><b>${c.open_jobs}</b><span>Open positions</span></a>
      </div>
      <div class="cols">
        <div class="panel"><h2>Leads – last 30 days</h2>${barChart(d.series)}</div>
        <div class="panel"><h2>Most requested demos</h2>${d.top_products.length ? d.top_products.map((p) => `<div class="bar-row"><div>${esc(p.name)}<div class="bar"><i style="width:${(p.count / maxTop) * 100}%"></i></div></div><b>${p.count}</b></div>`).join("") : `<div class="empty">No demo requests yet</div>`}</div>
      </div>
      <div class="cols-2">
        <div class="panel"><h2>Recent leads <a class="btn sm" href="#/leads/contact">View all</a></h2>
          <ul class="list-mini">${d.recent_leads.map((l) => `<li data-lead="${l.id}"><div><b>${esc(l.name)}</b><small>${esc(l.product_name || l.company || l.email)}</small></div><div style="text-align:right"><span class="pill ${l.kind}">${l.kind}</span><small>${fmtDate(l.created_at)}</small></div></li>`).join("") || `<li class="empty">No leads yet</li>`}</ul></div>
        <div class="panel"><h2>Recent applications <a class="btn sm" href="#/applications">View all</a></h2>
          <ul class="list-mini">${d.recent_applications.map((a) => `<li data-app="${a.id}"><div><b>${esc(a.name)}</b><small>${esc(a.job_title || "General application")}</small></div><div style="text-align:right"><span class="pill ${a.status}">${a.status}</span><small>${fmtDate(a.created_at)}</small></div></li>`).join("") || `<li class="empty">No applications yet</li>`}</ul></div>
      </div>`;
    $$("[data-lead]").forEach((li) => li.onclick = () => { const l = d.recent_leads.find((x) => x.id == li.dataset.lead); leadDrawer(l, dashboardView); });
    $$("[data-app]").forEach((li) => li.onclick = () => { const a = d.recent_applications.find((x) => x.id == li.dataset.app); appDrawer(a, dashboardView); });
  }

  // ---------- generic paged list ----------
  function pager(total, page, size, go) {
    const pages = Math.max(1, Math.ceil(total / size));
    const el = document.createElement("div");
    el.className = "pager";
    el.innerHTML = `<span>${total} record${total === 1 ? "" : "s"}</span><span><button class="btn sm" ${page <= 1 ? "disabled" : ""} data-p="${page - 1}">‹ Prev</button> Page ${page} / ${pages} <button class="btn sm" ${page >= pages ? "disabled" : ""} data-p="${page + 1}">Next ›</button></span>`;
    $$("[data-p]", el).forEach((b) => (b.onclick = () => go(Number(b.dataset.p))));
    return el;
  }
  const qstr = (o) => new URLSearchParams(Object.entries(o).filter(([, v]) => v !== "" && v != null)).toString();

  // ---------- leads ----------
  async function leadsView(kind) {
    const isDemo = kind === "demo";
    setTitle(isDemo ? "Demo requests" : "Enquiries");
    const st = { kind, status: "", q: "", date_from: "", date_to: "", page: 1, size: 20 };
    $("#view").innerHTML = `
      <div class="toolbar">
        <input type="search" placeholder="Search name, email, phone, company…" data-f="q">
        <select data-f="status"><option value="">All statuses</option>${LEAD_STATUSES.map((s) => `<option>${s}</option>`).join("")}</select>
        <label>From <input type="date" data-f="date_from"></label><label>To <input type="date" data-f="date_to"></label>
        <span class="grow"></span><a class="btn" id="export">⬇ Export CSV</a>
      </div>
      <div class="table-wrap"><table><thead><tr><th>Date</th><th>Name</th><th>Contact</th>${isDemo ? "<th>Product</th><th>Preferred</th>" : "<th>Interest</th><th>Message</th>"}<th>Status</th></tr></thead><tbody></tbody></table></div><div id="pg"></div>`;
    const load = async () => {
      const { page, size, ...filters } = st;
      $("#export").href = `/api/admin/leads/export.csv?${qstr(filters)}`;
      const d = await api(`/api/admin/leads?${qstr(st)}`);
      $("tbody").innerHTML = d.items.map((l) => `<tr data-id="${l.id}">
        <td>${fmtDate(l.created_at)}</td><td><b>${esc(l.name)}</b><small>${esc(l.company)}</small></td>
        <td>${esc(l.email)}<small>${esc(l.phone)}</small></td>
        ${isDemo ? `<td>${esc(l.product_name || "–")}</td><td>${fmtDay(l.preferred_date)}<small>${esc(l.preferred_slot)}</small></td>`
                 : `<td>${esc(l.product_name || "General")}</td><td>${esc((l.message || "").slice(0, 80))}${l.message.length > 80 ? "…" : ""}</td>`}
        <td><span class="pill ${l.status}">${l.status}</span></td></tr>`).join("") || `<tr><td colspan="6" class="empty">No ${isDemo ? "demo requests" : "enquiries"} found</td></tr>`;
      $$("tbody tr[data-id]").forEach((tr) => (tr.onclick = () => leadDrawer(d.items.find((x) => x.id == tr.dataset.id), load)));
      $("#pg").replaceChildren(pager(d.total, st.page, st.size, (p) => { st.page = p; load(); }));
    };
    let t;
    $$("[data-f]").forEach((el) => el.addEventListener(el.type === "search" ? "input" : "change", () => { clearTimeout(t); t = setTimeout(() => { st[el.dataset.f] = el.value; st.page = 1; load().catch(fail); }, 250); }));
    await load();
  }

  function leadDrawer(l, reload) {
    const tel = (l.phone || "").replace(/[^\d+]/g, ""), wa = tel.replace(/\D/g, "").replace(/^(\d{10})$/, "91$1");
    const d = openDrawer(`
      <header><div><h2>${esc(l.name)}</h2><span class="pill ${l.kind}">${l.kind === "demo" ? "Demo request" : "Enquiry"}</span> <span class="pill ${l.status}">${l.status}</span></div><button class="close" aria-label="Close">×</button></header>
      <div class="body">
        <div class="quick"><a class="btn sm" href="mailto:${esc(l.email)}">✉ Email</a><a class="btn sm" href="tel:${esc(tel)}">☎ Call</a><a class="btn sm" target="_blank" rel="noopener" href="https://wa.me/${esc(wa)}">WhatsApp</a></div>
        <dl class="kv">
          <dt>Received</dt><dd>${fmtDate(l.created_at)}</dd>
          <dt>Email</dt><dd>${esc(l.email)}</dd><dt>Phone</dt><dd>${esc(l.phone)}</dd>
          <dt>Company</dt><dd>${esc(l.company || "–")}</dd><dt>Product</dt><dd>${esc(l.product_name || "–")}</dd>
          ${l.kind === "demo" ? `<dt>Preferred</dt><dd>${fmtDay(l.preferred_date)} ${esc(l.preferred_slot)}</dd>` : ""}
          <dt>Message</dt><dd>${esc(l.message || "–")}</dd><dt>Page</dt><dd>${esc(l.source_page || "–")}</dd>
        </dl>
        <form class="form" id="lead-form">
          <label>Status<select name="status">${LEAD_STATUSES.map((s) => `<option ${s === l.status ? "selected" : ""}>${s}</option>`).join("")}</select></label>
          ${l.kind === "demo" ? `<label>Demo date<input type="date" name="preferred_date" value="${esc(l.preferred_date || "")}"></label><label class="full">Time slot<input name="preferred_slot" value="${esc(l.preferred_slot)}" maxlength="40"></label>` : "<span></span>"}
          <label class="full">Internal notes<textarea name="notes" rows="5" placeholder="Call summary, next steps…">${esc(l.notes)}</textarea></label>
        </form>
      </div>
      <footer>${ME.role === "admin" ? `<button class="btn danger" data-del>Delete</button>` : "<span></span>"}<button class="btn primary" data-save>Save changes</button></footer>`);
    $(".close", d).onclick = closeDrawer;
    $("[data-save]", d).onclick = async () => {
      const f = $("#lead-form").elements, body = { status: f.status.value, notes: f.notes.value };
      if (f.preferred_date) { body.preferred_date = f.preferred_date.value || null; body.preferred_slot = f.preferred_slot.value; }
      try { await api(`/api/admin/leads/${l.id}`, { method: "PATCH", body }); toast("Saved"); closeDrawer(); refreshBadges(); reload(); } catch (e) { fail(e); }
    };
    const del = $("[data-del]", d);
    if (del) del.onclick = async () => { if (!confirmDel(`the lead from ${l.name}`)) return; try { await api(`/api/admin/leads/${l.id}`, { method: "DELETE" }); toast("Deleted"); closeDrawer(); refreshBadges(); reload(); } catch (e) { fail(e); } };
  }

  // ---------- applications ----------
  async function applicationsView(params) {
    setTitle("Job applications");
    const jobs = await api("/api/admin/jobs");
    const st = { job_id: params.get("job_id") || "", status: "", q: "", page: 1, size: 20 };
    $("#view").innerHTML = `
      <div class="toolbar">
        <input type="search" placeholder="Search name, email, phone…" data-f="q">
        <select data-f="job_id"><option value="">All positions</option>${jobs.map((j) => `<option value="${j.id}" ${String(j.id) === st.job_id ? "selected" : ""}>${esc(j.title)}${j.is_open ? "" : " (closed)"}</option>`).join("")}</select>
        <select data-f="status"><option value="">All statuses</option>${APP_STATUSES.map((s) => `<option>${s}</option>`).join("")}</select>
        <span class="grow"></span><a class="btn" id="export">⬇ Export CSV</a>
      </div>
      <div class="table-wrap"><table><thead><tr><th>Date</th><th>Candidate</th><th>Position</th><th>Experience</th><th>Resume</th><th>Status</th></tr></thead><tbody></tbody></table></div><div id="pg"></div>`;
    const load = async () => {
      const { page, size, ...filters } = st;
      $("#export").href = `/api/admin/applications/export.csv?${qstr(filters)}`;
      const d = await api(`/api/admin/applications?${qstr(st)}`);
      $("tbody").innerHTML = d.items.map((a) => `<tr data-id="${a.id}">
        <td>${fmtDate(a.created_at)}</td><td><b>${esc(a.name)}</b><small>${esc(a.email)} · ${esc(a.phone)}</small></td>
        <td>${esc(a.job_title || "General")}</td><td>${esc(a.experience_years || "–")}</td>
        <td>${a.has_resume ? `<a href="/api/admin/applications/${a.id}/resume" data-stop>⬇ ${esc(a.resume_name.slice(0, 24))}</a>` : "–"}</td>
        <td><span class="pill ${a.status}">${a.status}</span></td></tr>`).join("") || `<tr><td colspan="6" class="empty">No applications found</td></tr>`;
      $$("[data-stop]").forEach((a) => a.addEventListener("click", (e) => e.stopPropagation()));
      $$("tbody tr[data-id]").forEach((tr) => (tr.onclick = () => appDrawer(d.items.find((x) => x.id == tr.dataset.id), load)));
      $("#pg").replaceChildren(pager(d.total, st.page, st.size, (p) => { st.page = p; load(); }));
    };
    let t;
    $$("[data-f]").forEach((el) => el.addEventListener(el.type === "search" ? "input" : "change", () => { clearTimeout(t); t = setTimeout(() => { st[el.dataset.f] = el.value; st.page = 1; load().catch(fail); }, 250); }));
    await load();
  }

  function appDrawer(a, reload) {
    const d = openDrawer(`
      <header><div><h2>${esc(a.name)}</h2><span class="pill ${a.status}">${a.status}</span></div><button class="close" aria-label="Close">×</button></header>
      <div class="body">
        <div class="quick">${a.has_resume ? `<a class="btn sm primary" href="/api/admin/applications/${a.id}/resume">⬇ Download resume</a>` : ""}<a class="btn sm" href="mailto:${esc(a.email)}">✉ Email</a><a class="btn sm" href="tel:${esc(a.phone)}">☎ Call</a></div>
        <dl class="kv">
          <dt>Applied</dt><dd>${fmtDate(a.created_at)}</dd><dt>Position</dt><dd>${esc(a.job_title || "General application")}</dd>
          <dt>Email</dt><dd>${esc(a.email)}</dd><dt>Phone</dt><dd>${esc(a.phone)}</dd>
          <dt>Experience</dt><dd>${esc(a.experience_years || "–")}</dd>
          <dt>LinkedIn</dt><dd>${/^https?:\/\//.test(a.linkedin) ? `<a href="${esc(a.linkedin)}" target="_blank" rel="noopener noreferrer">${esc(a.linkedin)}</a>` : "–"}</dd>
          <dt>Cover note</dt><dd>${esc(a.cover_note || "–")}</dd>
        </dl>
        <form class="form" id="app-form">
          <label class="full">Status<select name="status">${APP_STATUSES.map((s) => `<option ${s === a.status ? "selected" : ""}>${s}</option>`).join("")}</select></label>
          <label class="full">Interview notes<textarea name="notes" rows="6">${esc(a.notes)}</textarea></label>
        </form>
      </div>
      <footer>${ME.role === "admin" ? `<button class="btn danger" data-del>Delete</button>` : "<span></span>"}<button class="btn primary" data-save>Save changes</button></footer>`);
    $(".close", d).onclick = closeDrawer;
    $("[data-save]", d).onclick = async () => {
      const f = $("#app-form").elements;
      try { await api(`/api/admin/applications/${a.id}`, { method: "PATCH", body: { status: f.status.value, notes: f.notes.value } }); toast("Saved"); closeDrawer(); refreshBadges(); reload(); } catch (e) { fail(e); }
    };
    const del = $("[data-del]", d);
    if (del) del.onclick = async () => { if (!confirmDel(`${a.name}'s application and resume`)) return; try { await api(`/api/admin/applications/${a.id}`, { method: "DELETE" }); toast("Deleted"); closeDrawer(); refreshBadges(); reload(); } catch (e) { fail(e); } };
  }

  // ---------- content CRUD ----------
  const ICONS = ["code", "gear", "globe", "chip", "cloud", "shield", "mobile", "chart"];
  const yesno = (v) => `<span class="pill ${v ? "yes" : "no"}">${v ? "Yes" : "No"}</span>`;
  const CRUD = {
    products: {
      title: "Products", path: "products", label: "product",
      cols: [["", (p) => p.image ? `<img class="thumb" src="${esc(p.image)}" alt="">` : ""], ["Name", (p) => `<b>${esc(p.name)}</b><small>/${esc(p.slug)}</small>`], ["Short description", (p) => esc(p.short_desc)], ["Order", (p) => p.sort_order], ["Visible", (p) => yesno(p.is_active)]],
      fields: [{ name: "name", label: "Name", required: true, max: 160 }, { name: "slug", label: "URL slug", required: true, hint: "lowercase-with-hyphens", max: 120 },
        { name: "short_desc", label: "Short description", full: true, max: 300, hint: "Shown on cards" },
        { name: "description", label: "Full description", type: "textarea", full: true, rows: 5 },
        { name: "features", label: "Key features", type: "textarea", full: true, hint: "One per line", rows: 6 },
        { name: "industries", label: "Ideal for (industries)", full: true, hint: "Comma separated — used for filters", max: 300 },
        { name: "image", label: "Image", type: "image" },
        { name: "sort_order", label: "Display order", type: "number", default: 0 }, { name: "is_active", label: "Visible on website", type: "checkbox", default: true }],
    },
    services: {
      title: "Services", path: "services", label: "service",
      cols: [["Title", (s) => `<b>${esc(s.title)}</b>`], ["Description", (s) => esc(s.description.slice(0, 110))], ["Icon", (s) => esc(s.icon)], ["Order", (s) => s.sort_order], ["Visible", (s) => yesno(s.is_active)]],
      fields: [{ name: "title", label: "Title", required: true, full: true, max: 160 }, { name: "description", label: "Description", type: "textarea", full: true },
        { name: "icon", label: "Icon", type: "select", options: ICONS, default: "code" }, { name: "sort_order", label: "Display order", type: "number", default: 0 },
        { name: "is_active", label: "Visible on website", type: "checkbox", default: true }],
    },
    testimonials: {
      title: "Testimonials", path: "testimonials", label: "testimonial",
      cols: [["Client", (t) => `<b>${esc(t.name)}</b><small>${esc(t.company)}</small>`], ["Quote", (t) => esc(t.quote.slice(0, 120))], ["Rating", (t) => "★".repeat(t.rating)], ["Visible", (t) => yesno(t.is_active)]],
      fields: [{ name: "name", label: "Client name", required: true, max: 120 }, { name: "company", label: "Company / designation", max: 160 },
        { name: "quote", label: "Quote", type: "textarea", full: true, required: true }, { name: "rating", label: "Rating", type: "select", options: [5, 4, 3, 2, 1], default: 5 },
        { name: "sort_order", label: "Display order", type: "number", default: 0 }, { name: "is_active", label: "Visible on website", type: "checkbox", default: true }],
      prep: (v) => ({ ...v, rating: Number(v.rating) }),
    },
    jobs: {
      title: "Job openings", path: "jobs", label: "job",
      cols: [["Title", (j) => `<b>${esc(j.title)}</b><small>${esc(j.department)} · ${esc(j.location)}</small>`], ["Type", (j) => esc(j.employment_type)], ["Experience", (j) => esc(j.experience)], ["Posted", (j) => fmtDay((j.created_at || "").slice(0, 10))], ["Open", (j) => yesno(j.is_open)],
        ["", (j) => `<a class="btn sm" href="#/applications?job_id=${j.id}" data-stop>Applicants</a>`]],
      fields: [{ name: "title", label: "Job title", required: true, full: true, max: 160 }, { name: "slug", label: "URL slug", required: true, max: 140 },
        { name: "department", label: "Department", default: "Engineering", max: 80 }, { name: "location", label: "Location", default: "Hubballi, Karnataka", max: 120 },
        { name: "employment_type", label: "Employment type", type: "select", options: ["Full-time", "Part-time", "Internship", "Contract"], default: "Full-time" },
        { name: "experience", label: "Experience", hint: "e.g. 1–3 years", max: 60 }, { name: "skills", label: "Skills", full: true, hint: "Comma separated", max: 400 },
        { name: "description", label: "Description & responsibilities", type: "textarea", full: true, rows: 8 }, { name: "is_open", label: "Accepting applications", type: "checkbox", default: true }],
    },
  };

  async function crudView(cfg) {
    setTitle(cfg.title);
    const items = await api(`/api/admin/${cfg.path}`);
    $("#view").innerHTML = `<div class="toolbar"><span class="grow muted">${items.length} ${cfg.label}${items.length === 1 ? "" : "s"}</span><button class="btn primary" id="add">+ Add ${cfg.label}</button></div>
      <div class="table-wrap"><table><thead><tr>${cfg.cols.map((c) => `<th>${c[0]}</th>`).join("")}</tr></thead><tbody>
      ${items.map((it) => `<tr data-id="${it.id}">${cfg.cols.map((c) => `<td>${c[1](it)}</td>`).join("")}</tr>`).join("") || `<tr><td colspan="${cfg.cols.length}" class="empty">Nothing here yet</td></tr>`}</tbody></table></div>`;
    $$("[data-stop]").forEach((a) => a.addEventListener("click", (e) => e.stopPropagation()));
    const edit = (it) => {
      const m = openForm({
        title: it ? `Edit ${cfg.label}` : `New ${cfg.label}`, fields: cfg.fields, values: it || {},
        extraButtons: it ? `<button class="btn danger" type="button" data-del style="margin-right:auto">Delete</button>` : "",
        onSubmit: async (v) => {
          const body = cfg.prep ? cfg.prep(v) : v;
          await api(`/api/admin/${cfg.path}${it ? "/" + it.id : ""}`, { method: it ? "PUT" : "POST", body });
          toast("Saved"); crudView(cfg);
        },
      });
      const del = $("[data-del]", m);
      if (del) del.onclick = async () => { if (!confirmDel(`this ${cfg.label}`)) return; try { await api(`/api/admin/${cfg.path}/${it.id}`, { method: "DELETE" }); toast("Deleted"); closeModal(); crudView(cfg); } catch (e) { fail(e); } };
    };
    $("#add").onclick = () => edit(null);
    $$("tbody tr[data-id]").forEach((tr) => (tr.onclick = () => edit(items.find((x) => x.id == tr.dataset.id))));
  }

  // ---------- settings ----------
  const SETTINGS = [
    { type: "section", label: "Company" }, { name: "company_name", label: "Company name" }, { name: "tagline", label: "Tagline" },
    { name: "about_intro", label: "About – introduction", type: "textarea", full: true }, { name: "mission", label: "Mission", type: "textarea" }, { name: "vision", label: "Vision", type: "textarea" },
    { type: "section", label: "Contact" }, { name: "address", label: "Address", full: true }, { name: "phone", label: "Phone" }, { name: "email", label: "Email" },
    { name: "whatsapp", label: "WhatsApp number", hint: "With country code, digits only, e.g. 918660767137. Empty hides the button." }, { name: "map_embed_query", label: "Map location text" },
    { type: "section", label: "Home page" }, { name: "hero_title", label: "Hero title" }, { name: "hero_subtitle", label: "Hero subtitle" },
    { name: "stat_years", label: "Stat – years" }, { name: "stat_products", label: "Stat – products" }, { name: "stat_clients", label: "Stat – clients" }, { name: "stat_support", label: "Stat – support" },
    { type: "section", label: "Careers" }, { name: "hiring_banner", label: "Hiring banner", full: true, hint: "Shown in the careers page header" },
    { type: "section", label: "Social links (https://…)" }, { name: "linkedin", label: "LinkedIn" }, { name: "facebook", label: "Facebook" }, { name: "instagram", label: "Instagram" }, { name: "youtube", label: "YouTube" },
  ];
  async function settingsView() {
    setTitle("Site settings");
    const v = await api("/api/admin/settings");
    $("#view").innerHTML = `<div class="panel"><form class="form" id="settings-form">${SETTINGS.map((f) => fieldHTML(f, v[f.name])).join("")}</form>
      <div style="margin-top:18px;display:flex;justify-content:flex-end"><button class="btn primary" id="save-settings">Save settings</button></div></div>`;
    $("#save-settings").onclick = async () => {
      const body = readForm($("#settings-form"), SETTINGS);
      for (const k of ["linkedin", "facebook", "instagram", "youtube"]) if (body[k] && !/^https:\/\//.test(body[k])) return toast(`${k} link must start with https://`, true);
      try { await api("/api/admin/settings", { method: "PUT", body }); try { sessionStorage.removeItem("ajes_site_v1"); } catch { /* ignore */ } toast("Settings saved"); } catch (e) { fail(e); }
    };
  }

  // ---------- users ----------
  async function usersView() {
    setTitle("Users");
    const users = await api("/api/admin/users");
    $("#view").innerHTML = `<div class="toolbar"><span class="grow muted">Admins manage everything. Editors manage leads, applications and content, but not users, settings or deletions of leads/applications.</span><button class="btn primary" id="add">+ Add user</button></div>
      <div class="table-wrap"><table><thead><tr><th>Username</th><th>Name</th><th>Email</th><th>Role</th><th>Active</th><th>Last login</th></tr></thead><tbody>
      ${users.map((u) => `<tr data-id="${u.id}"><td><b>${esc(u.username)}</b></td><td>${esc(u.full_name)}</td><td>${esc(u.email)}</td><td><span class="pill">${u.role}</span></td><td>${yesno(u.is_active)}</td><td>${fmtDate(u.last_login_at)}</td></tr>`).join("")}</tbody></table></div>`;
    const fields = (isNew) => [{ name: "username", label: "Username", required: true, max: 60 }, { name: "full_name", label: "Full name", max: 120 },
      { name: "email", label: "Email", type: "email", required: true, full: true }, { name: "role", label: "Role", type: "select", options: ["editor", "admin"], default: "editor" },
      { name: "is_active", label: "Active", type: "checkbox", default: true },
      { name: "password", label: isNew ? "Password" : "Reset password", type: "password", full: true, required: isNew, hint: isNew ? "Minimum 10 characters" : "Leave blank to keep the current password" }];
    const edit = (u) => {
      const m = openForm({
        title: u ? `Edit ${u.username}` : "New user", fields: fields(!u), values: u || {},
        extraButtons: u && u.id !== ME.id ? `<button class="btn danger" type="button" data-del style="margin-right:auto">Delete</button>` : "",
        onSubmit: async (v) => { if (!v.password) delete v.password; await api(`/api/admin/users${u ? "/" + u.id : ""}`, { method: u ? "PUT" : "POST", body: v }); toast("Saved"); usersView(); },
      });
      const del = $("[data-del]", m);
      if (del) del.onclick = async () => { if (!confirmDel(`user ${u.username}`)) return; try { await api(`/api/admin/users/${u.id}`, { method: "DELETE" }); toast("Deleted"); closeModal(); usersView(); } catch (e) { fail(e); } };
    };
    $("#add").onclick = () => edit(null);
    $$("tbody tr[data-id]").forEach((tr) => (tr.onclick = () => edit(users.find((x) => x.id == tr.dataset.id))));
  }

  // ---------- audit ----------
  async function auditView(page) {
    setTitle("Audit log");
    const d = await api(`/api/admin/audit?page=${page}&size=50`);
    $("#view").innerHTML = `<div class="table-wrap"><table><thead><tr><th>When</th><th>User</th><th>Action</th><th>Record</th><th>Detail</th><th>IP</th></tr></thead><tbody>
      ${d.items.map((r) => `<tr><td>${fmtDate(r.at)}</td><td>${esc(r.user || "–")}</td><td><span class="pill">${esc(r.action)}</span></td><td>${esc(r.entity)} ${esc(r.entity_id)}</td><td>${esc(r.detail)}</td><td>${esc(r.ip)}</td></tr>`).join("") || `<tr><td colspan="6" class="empty">No entries</td></tr>`}</tbody></table></div><div id="pg"></div>`;
    $("#pg").replaceChildren(pager(d.total, page, 50, auditView));
  }

  // ---------- boot ----------
  document.addEventListener("DOMContentLoaded", startApp);
})();
