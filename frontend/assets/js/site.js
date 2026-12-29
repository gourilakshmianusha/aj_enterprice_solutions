/* AJ Enterprise Solutions – public site script (vanilla JS, no build step).
   Each page sets <body data-page="..."> and this file runs the matching init. */
(() => {
  "use strict";

  // ---------- helpers ----------
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const lines = (t) => String(t || "").split(/\r?\n/).map((s) => s.trim()).filter(Boolean);
  const csv = (t) => String(t || "").split(",").map((s) => s.trim()).filter(Boolean);
  const qs = (k) => new URLSearchParams(location.search).get(k);

  async function api(path, opts = {}) {
    const res = await fetch(path, { headers: opts.body && !(opts.body instanceof FormData) ? { "Content-Type": "application/json" } : {}, ...opts });
    let data = null;
    try { data = await res.json(); } catch { /* empty */ }
    if (!res.ok) {
      const err = new Error((data && data.detail) || `Request failed (${res.status})`);
      err.fields = (data && data.fields) || {};
      err.status = res.status;
      throw err;
    }
    return data;
  }

  // ---------- icons (inline SVG, stroke style) ----------
  const P = {
    code: '<path d="M8 6 2 12l6 6M16 6l6 6-6 6M14 4l-4 16"/>',
    gear: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
    globe: '<circle cx="12" cy="12" r="10"/><path d="M2 12h20M12 2a15 15 0 0 1 0 20M12 2a15 15 0 0 0 0 20"/>',
    chip: '<rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/>',
    cloud: '<path d="M17.5 19a4.5 4.5 0 1 0-1.4-8.8A6 6 0 1 0 6 17.7"/><path d="M6 19h11.5"/>',
    shield: '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="m9 12 2 2 4-4"/>',
    mobile: '<rect x="7" y="2" width="10" height="20" rx="2"/><path d="M11 18h2"/>',
    chart: '<path d="M3 3v18h18"/><path d="m7 15 4-4 3 3 5-6"/>',
    phone: '<path d="M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3.1 19.5 19.5 0 0 1-6-6A19.8 19.8 0 0 1 2.1 4.2 2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1.9.4 1.8.7 2.7a2 2 0 0 1-.5 2.1L8 9.8a16 16 0 0 0 6 6l1.3-1.3a2 2 0 0 1 2.1-.4c.9.3 1.8.6 2.7.7a2 2 0 0 1 1.7 2z"/>',
    mail: '<rect x="2" y="4" width="20" height="16" rx="2"/><path d="m22 7-10 6L2 7"/>',
    pin: '<path d="M20 10c0 7-8 12-8 12s-8-5-8-12a8 8 0 0 1 16 0z"/><circle cx="12" cy="10" r="3"/>',
    clock: '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
    check: '<path d="M22 11.1V12a10 10 0 1 1-5.9-9.1"/><path d="m22 4-10 10-3-3"/>',
    arrow: '<path d="M5 12h14M13 6l6 6-6 6"/>',
    search: '<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>',
    briefcase: '<rect x="2" y="7" width="20" height="14" rx="2"/><path d="M16 7V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v2"/>',
    calendar: '<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/>',
    upload: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M17 8l-5-5-5 5M12 3v12"/>',
    linkedin: '<path d="M16 8a6 6 0 0 1 6 6v7h-4v-7a2 2 0 0 0-4 0v7h-4v-7a6 6 0 0 1 6-6zM2 9h4v12H2z"/><circle cx="4" cy="4" r="2"/>',
    facebook: '<path d="M18 2h-3a5 5 0 0 0-5 5v3H7v4h3v8h4v-8h3l1-4h-4V7a1 1 0 0 1 1-1h3z"/>',
    instagram: '<rect x="2" y="2" width="20" height="20" rx="5"/><circle cx="12" cy="12" r="4"/><path d="M17.5 6.5h.01"/>',
    youtube: '<path d="M22.5 6.4a2.8 2.8 0 0 0-2-2C18.9 4 12 4 12 4s-6.9 0-8.5.4a2.8 2.8 0 0 0-2 2A29 29 0 0 0 1 12a29 29 0 0 0 .5 5.6 2.8 2.8 0 0 0 2 2c1.6.4 8.5.4 8.5.4s6.9 0 8.5-.4a2.8 2.8 0 0 0 2-2A29 29 0 0 0 23 12a29 29 0 0 0-.5-5.6z"/><path d="m10 15 5-3-5-3z"/>',
  };
  const icon = (n) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${P[n] || P.code}</svg>`;
  const WA = '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M17.5 14.4c-.3-.1-1.8-.9-2-1-.3-.1-.5-.1-.7.2l-.9 1.1c-.2.2-.3.2-.6.1-1.6-.8-2.7-1.5-3.8-3.3-.3-.5.3-.5.8-1.6.1-.2 0-.4 0-.5l-.9-2.2c-.2-.6-.5-.5-.7-.5h-.6c-.2 0-.5.1-.8.4-.3.3-1 1-1 2.5s1.1 2.9 1.2 3.1c.1.2 2.1 3.2 5.1 4.5 1.9.8 2.6.9 3.6.7.6-.1 1.8-.7 2-1.4.3-.7.3-1.3.2-1.4-.1-.1-.3-.2-.6-.3zM12 2a10 10 0 0 0-8.6 15.1L2 22l5-1.3A10 10 0 1 0 12 2zm0 18.2c-1.5 0-3-.4-4.3-1.2l-.3-.2-3 .8.8-2.9-.2-.3A8.2 8.2 0 1 1 12 20.2z"/></svg>';

  // ---------- site data (cached 5 min per tab) ----------
  async function siteData() {
    const KEY = "ajes_site_v1";
    try {
      const c = JSON.parse(sessionStorage.getItem(KEY) || "null");
      if (c && Date.now() - c.t < 300000) return c.d;
    } catch { /* storage unavailable */ }
    const d = await api("/api/public/site");
    try { sessionStorage.setItem(KEY, JSON.stringify({ t: Date.now(), d })); } catch { /* ignore */ }
    return d;
  }

  // ---------- layout ----------
  const NAV = [["index.html", "Home"], ["about.html", "About"], ["services.html", "Services"], ["products.html", "Products"], ["careers.html", "Careers"], ["contact.html", "Contact"]];

  function renderHeader(s) {
    const here = (location.pathname.split("/").pop() || "index.html").toLowerCase();
    const cur = here === "product.html" ? "products.html" : here;
    const tel = (s.phone || "").replace(/[^\d+]/g, "");
    $("#site-header").outerHTML = `
      <div class="topbar"><div class="wrap">
        <div><span>${icon("phone")}<a href="tel:${esc(tel)}">${esc(s.phone)}</a></span>
             <span>${icon("mail")}<a href="mailto:${esc(s.email)}">${esc(s.email)}</a></span></div>
        <div class="hide-sm"><span>${icon("pin")}${esc((s.address || "").split(",").slice(-3).join(",").trim())}</span></div>
      </div></div>
      <header class="site-header"><div class="wrap nav">
        <a class="logo" href="/" aria-label="${esc(s.company_name)} home"><img src="/assets/img/logo.webp" alt="${esc(s.company_name)}" width="205" height="52"></a>
        <button class="menu-toggle" aria-label="Open menu" aria-expanded="false"><span></span><span></span><span></span></button>
        <ul id="main-nav">
          ${NAV.map(([h, t]) => `<li><a href="/${h}" class="${cur === h || (cur === "" && h === "index.html") ? "active" : ""}">${t}</a></li>`).join("")}
          <li><a class="btn btn-primary" href="/demo.html">Book a Demo</a></li>
        </ul>
      </div></header>`;
    const btn = $(".menu-toggle"), ul = $("#main-nav");
    btn.addEventListener("click", () => { const o = ul.classList.toggle("open"); btn.setAttribute("aria-expanded", o); });
  }

  function renderFooter(d) {
    const s = d.settings;
    const social = ["linkedin", "facebook", "instagram", "youtube"].filter((k) => s[k] && /^https:\/\//.test(s[k]))
      .map((k) => `<a href="${esc(s[k])}" target="_blank" rel="noopener" aria-label="${k}">${icon(k)}</a>`).join("");
    $("#site-footer").outerHTML = `
      <footer class="site-footer"><div class="wrap">
        <div class="cols">
          <div class="brand"><img src="/assets/img/logo.webp" alt="${esc(s.company_name)}">
            <p>${esc(s.about_intro).slice(0, 220)}…</p>${social ? `<div class="social">${social}</div>` : ""}</div>
          <div><h4>Company</h4><ul>${NAV.map(([h, t]) => `<li><a href="/${h}">${t}</a></li>`).join("")}<li><a href="/privacy.html">Privacy Policy</a></li></ul></div>
          <div><h4>Products</h4><ul>${d.products.slice(0, 6).map((p) => `<li><a href="/product.html?slug=${encodeURIComponent(p.slug)}">${esc(p.name)}</a></li>`).join("")}<li><a href="/products.html">View all →</a></li></ul></div>
          <div><h4>Get in touch</h4>
            <div class="contact-line">${icon("pin")}<span>${esc(s.address)}</span></div>
            <div class="contact-line">${icon("phone")}<a href="tel:${esc((s.phone || "").replace(/[^\d+]/g, ""))}">${esc(s.phone)}</a></div>
            <div class="contact-line">${icon("mail")}<a href="mailto:${esc(s.email)}">${esc(s.email)}</a></div>
            <a class="btn btn-primary" style="margin-top:10px" href="/demo.html">Book a Demo</a></div>
        </div>
        <div class="copyright"><span>© ${new Date().getFullYear()} ${esc(s.company_name)}. All rights reserved.</span><span>Hubballi, Karnataka · ${esc(s.tagline)}</span></div>
      </div></footer>
      ${s.whatsapp ? `<a class="wa-float" href="https://wa.me/${esc(s.whatsapp.replace(/\D/g, ""))}?text=${encodeURIComponent("Hello AJ Enterprise Solutions, I would like to know more about your services.")}" target="_blank" rel="noopener" aria-label="Chat on WhatsApp">${WA}</a>` : ""}`;
  }

  function fillSettings(s) {
    $$("[data-setting]").forEach((el) => { const v = s[el.dataset.setting]; if (v) el.textContent = v; });
  }

  function reveal() {
    const els = $$(".reveal");
    if (!("IntersectionObserver" in window)) { els.forEach((e) => e.classList.add("in")); return; }
    const io = new IntersectionObserver((ents) => ents.forEach((e) => { if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); } }), { threshold: .12 });
    els.forEach((e) => io.observe(e));
  }

  // ---------- reusable renderers ----------
  const serviceCard = (s) => `<div class="card reveal"><div class="icon">${icon(s.icon)}</div><h3>${esc(s.title)}</h3><p>${esc(s.description)}</p></div>`;
  const productCard = (p) => `
    <a class="product-card reveal" href="/product.html?slug=${encodeURIComponent(p.slug)}">
      <div class="thumb">${p.image ? `<img src="${esc(p.image)}" alt="${esc(p.name)}" loading="lazy">` : ""}</div>
      <div class="body"><h3>${esc(p.name)}</h3><p>${esc(p.short_desc)}</p><span class="more">Learn more ${icon("arrow")}</span></div>
    </a>`;
  const testimonial = (t) => `<div class="quote reveal"><div class="stars">${"★".repeat(t.rating)}${"☆".repeat(5 - t.rating)}</div><p>“${esc(t.quote)}”</p><b>${esc(t.name)}</b><small>${esc(t.company)}</small></div>`;

  // ---------- forms ----------
  function setFieldErrors(form, fields) {
    $$(".field", form).forEach((f) => f.classList.remove("invalid"));
    Object.entries(fields || {}).forEach(([name, msg]) => {
      const input = form.elements[name];
      const field = input && (input.closest ? input.closest(".field") : null);
      if (field) { field.classList.add("invalid"); const e = $(".err", field); if (e) e.textContent = msg; }
    });
  }

  function clientValidate(form) {
    const errors = {};
    $$("[required]", form).forEach((el) => {
      if (el.type === "checkbox" ? !el.checked : !String(el.value).trim()) errors[el.name] = "This field is required";
    });
    const email = form.elements.email;
    if (email && email.value && !/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(email.value.trim())) errors.email = "Enter a valid email address";
    const phone = form.elements.phone;
    if (phone && phone.value) {
      const digits = phone.value.replace(/\D/g, "");
      if (!/^\+?[0-9][0-9 \-]{6,18}$/.test(phone.value.trim()) || digits.length < 7 || digits.length > 15) errors.phone = "Enter a valid phone number";
    }
    return errors;
  }

  function bindForm(form, { endpoint, multipart = false, build, success }) {
    const msg = $(".form-msg", form);
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      msg.className = "form-msg";
      const errs = clientValidate(form);
      if (Object.keys(errs).length) { setFieldErrors(form, errs); msg.className = "form-msg bad"; msg.textContent = "Please correct the highlighted fields."; return; }
      setFieldErrors(form, {});
      const btn = $("button[type=submit]", form), label = btn.innerHTML;
      btn.disabled = true; btn.textContent = "Sending…";
      try {
        let body;
        if (multipart) body = new FormData(form);
        else {
          const raw = Object.fromEntries(new FormData(form).entries());
          delete raw.consent;
          body = JSON.stringify(build ? build(raw) : raw);
        }
        await api(endpoint, { method: "POST", body });
        form.reset();
        form.dispatchEvent(new Event("reset-ui"));
        msg.className = "form-msg ok";
        msg.textContent = success;
      } catch (e) {
        setFieldErrors(form, e.fields);
        msg.className = "form-msg bad";
        msg.textContent = e.status === 429 ? "Too many submissions from your network. Please try again in a few minutes." : e.message.replace(/^[a-z_]+: /, "");
      } finally { btn.disabled = false; btn.innerHTML = label; }
    });
  }

  const emptyToNull = (o, keys) => { keys.forEach((k) => { if (o[k] === "" || o[k] === undefined) o[k] = null; }); return o; };

  function productOptions(select, products, selected) {
    select.innerHTML = `<option value="">Select a product…</option>` +
      products.map((p) => `<option value="${p.id}" ${String(p.id) === String(selected) || p.slug === selected ? "selected" : ""}>${esc(p.name)}</option>`).join("");
  }

  function bindDemoForm(form, products, preselect) {
    productOptions(form.elements.product_id, products, preselect);
    const date = form.elements.preferred_date;
    if (date) { const t = new Date(); t.setDate(t.getDate() + 1); date.min = t.toISOString().slice(0, 10); }
    bindForm(form, {
      endpoint: "/api/public/demo",
      build: (o) => { o.source_page = location.pathname; o.product_id = o.product_id ? Number(o.product_id) : null; return emptyToNull(o, ["preferred_date"]); },
      success: "Thank you! Your demo request is booked. Our team will confirm the date and time with you shortly.",
    });
  }

  // ---------- pages ----------
  const pages = {
    async home(d) {
      const s = d.settings;
      if (s.hero_title) {
        const w = s.hero_title.trim().split(/\s+/), last = w.pop();
        $("#hero-title").innerHTML = `${esc(w.join(" "))} <em>${esc(last)}</em>`;
      }
      if (s.hero_subtitle) $("#hero-sub").textContent = s.hero_subtitle;
      $("#stats").innerHTML = [["stat_years", "Years of experience"], ["stat_products", "Ready products"], ["stat_clients", "Happy clients"], ["stat_support", "Support"]]
        .map(([k, l]) => `<div class="stat"><b>${esc(s[k] || "–")}</b><span>${l}</span></div>`).join("");
      $("#home-services").innerHTML = d.services.slice(0, 6).map(serviceCard).join("");
      $("#home-products").innerHTML = d.products.slice(0, 6).map(productCard).join("");
      if (d.testimonials.length) { $("#testimonials").hidden = false; $("#testimonial-list").innerHTML = d.testimonials.map(testimonial).join(""); }
      bindForm($("#contact-form"), { endpoint: "/api/public/contact", build: (o) => ({ ...o, source_page: "home" }), success: "Thank you! We have received your enquiry and will contact you shortly." });
    },
    about() {},
    services(d) { $("#service-list").innerHTML = d.services.map(serviceCard).join(""); },
    async products() {
      const list = await api("/api/public/products");
      const industries = [...new Set(list.flatMap((p) => csv(p.industries)))].sort();
      let active = "All", term = "";
      $("#industry-chips").innerHTML = ["All", ...industries].map((i) => `<button class="chip ${i === "All" ? "active" : ""}" data-i="${esc(i)}">${esc(i)}</button>`).join("");
      const draw = () => {
        const t = term.toLowerCase();
        const f = list.filter((p) => (active === "All" || csv(p.industries).includes(active)) &&
          (!t || [p.name, p.short_desc, p.description, p.features].join(" ").toLowerCase().includes(t)));
        $("#product-list").innerHTML = f.length ? f.map(productCard).join("") : `<div class="empty" style="grid-column:1/-1">No products match your search.</div>`;
        reveal();
      };
      $("#industry-chips").addEventListener("click", (e) => {
        const b = e.target.closest(".chip"); if (!b) return;
        $$(".chip", e.currentTarget).forEach((c) => c.classList.toggle("active", c === b)); active = b.dataset.i; draw();
      });
      $("#product-search").addEventListener("input", (e) => { term = e.target.value; draw(); });
      draw();
    },
    async product(d) {
      const slug = qs("slug");
      let p;
      try { p = await api(`/api/public/products/${encodeURIComponent(slug || "")}`); } catch {
        $("#product").innerHTML = `<div class="empty">Product not found. <a href="/products.html">Browse all products</a></div>`; return;
      }
      document.title = `${p.name} | AJ Enterprise Solutions`;
      $('meta[name="description"]').setAttribute("content", p.short_desc);
      $("#p-name").textContent = p.name;
      $("#p-crumb").textContent = p.name;
      $("#p-short").textContent = p.short_desc;
      $("#product").innerHTML = `
        <div class="grid-2" style="align-items:start">
          <div>${p.image ? `<img class="product-hero-img" src="${esc(p.image)}" alt="${esc(p.name)}">` : ""}</div>
          <div>
            <span class="eyebrow">Overview</span><h2>${esc(p.name)}</h2>
            ${lines(p.description).map((l) => `<p class="muted">${esc(l)}</p>`).join("")}
            ${lines(p.features).length ? `<h3>Key features</h3><ul class="feature-list">${lines(p.features).map((f) => `<li>${icon("check")}<span>${esc(f)}</span></li>`).join("")}</ul>` : ""}
            ${csv(p.industries).length ? `<h3>Ideal for</h3><div class="chips" style="margin-bottom:24px">${csv(p.industries).map((i) => `<span class="tag">${esc(i)}</span>`).join("")}</div>` : ""}
            <a href="#book" class="btn btn-primary">Book a free demo ${icon("arrow")}</a>
          </div>
        </div>`;
      bindDemoForm($("#demo-form"), d.products, p.id);
      const others = d.products.filter((x) => x.slug !== p.slug).slice(0, 3);
      $("#related").innerHTML = others.map(productCard).join("");
    },
    async careers(d) {
      $("[data-setting=hiring_banner]") && ($("[data-setting=hiring_banner]").textContent = d.settings.hiring_banner || "");
      const jobs = await api("/api/public/jobs");
      $("#job-list").innerHTML = jobs.length ? jobs.map((j) => `
        <details class="job reveal">
          <summary><div><h3>${esc(j.title)}</h3><div class="meta"><span class="tag">${esc(j.department)}</span><span class="tag">${esc(j.location)}</span><span class="tag orange">${esc(j.employment_type)}</span>${j.experience ? `<span class="tag">${esc(j.experience)}</span>` : ""}</div></div>
            <a class="btn btn-outline apply-btn" data-id="${j.id}" href="#apply">Apply</a></summary>
          <div class="content">${esc(j.description)}</div>
        </details>`).join("") : `<div class="empty">No open positions right now — send us a general application below and we will reach out when something fits.</div>`;
      const sel = $("#apply-form").elements.job_id;
      sel.innerHTML = `<option value="">General application</option>` + jobs.map((j) => `<option value="${j.id}">${esc(j.title)}</option>`).join("");
      $("#job-list").addEventListener("click", (e) => { const b = e.target.closest(".apply-btn"); if (b) sel.value = b.dataset.id; });
      const pre = qs("job"); if (pre) { const j = jobs.find((x) => x.slug === pre); if (j) sel.value = j.id; }

      // resume drop zone
      const dz = $("#dropzone"), file = $("#resume"), label = $("#resume-label");
      const show = () => { label.innerHTML = file.files[0] ? `<b>${esc(file.files[0].name)}</b> (${(file.files[0].size / 1048576).toFixed(2)} MB)` : "<b>Click to upload</b> or drag & drop — PDF, DOC or DOCX, max 5 MB"; };
      dz.addEventListener("click", () => file.click());
      dz.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); file.click(); } });
      ["dragenter", "dragover"].forEach((t) => dz.addEventListener(t, (e) => { e.preventDefault(); dz.classList.add("drag"); }));
      ["dragleave", "drop"].forEach((t) => dz.addEventListener(t, (e) => { e.preventDefault(); dz.classList.remove("drag"); }));
      dz.addEventListener("drop", (e) => { if (e.dataTransfer.files.length) { file.files = e.dataTransfer.files; show(); } });
      file.addEventListener("change", () => {
        const f = file.files[0];
        if (f && (f.size > 5 * 1048576 || !/\.(pdf|docx?)$/i.test(f.name))) { alert("Please choose a PDF, DOC or DOCX file under 5 MB."); file.value = ""; }
        show();
      });
      const form = $("#apply-form");
      form.addEventListener("reset-ui", show);
      bindForm(form, { endpoint: "/api/public/apply", multipart: true, success: "Thank you for applying! We have received your resume and will be in touch if your profile matches." });
    },
    contact(d) {
      const s = d.settings;
      $("#map").src = `https://www.google.com/maps?q=${encodeURIComponent(s.map_embed_query || s.address)}&output=embed`;
      productOptions($("#contact-form").elements.product_id, d.products, qs("product"));
      $("#contact-form").elements.product_id.options[0].textContent = "General enquiry";
      bindForm($("#contact-form"), {
        endpoint: "/api/public/contact",
        build: (o) => { o.source_page = "contact"; o.product_id = o.product_id ? Number(o.product_id) : null; return o; },
        success: "Thank you! We have received your enquiry and will contact you shortly.",
      });
    },
    demo(d) { bindDemoForm($("#demo-form"), d.products, qs("product")); },
    privacy() {},
    notfound() {},
  };

  // ---------- boot ----------
  document.addEventListener("DOMContentLoaded", async () => {
    let d;
    try { d = await siteData(); } catch {
      d = { settings: { company_name: "AJ Enterprise Solutions", phone: "", email: "", address: "", tagline: "" }, services: [], products: [], testimonials: [] };
    }
    renderHeader(d.settings);
    renderFooter(d);
    fillSettings(d.settings);
    const page = document.body.dataset.page;
    try { if (pages[page]) await pages[page](d); } catch (e) { console.error(e); }
    reveal();
  });
})();
