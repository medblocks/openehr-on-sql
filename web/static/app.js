// The page talks to the API at paths relative to itself, so that it works at / and under a prefix such as
// medblocks.com/openehr-on-sql/.
const BASE = location.pathname.endsWith("/") ? location.pathname : location.pathname.replace(/[^/]*$/, "");
const api = (p) => BASE + "api/" + p;
const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };

// The tabs, in the order people are likely to know them: the contract, then the formats most teams use.
const TABS = ["contract", "sql", "odcs", "excel", "dbt-models", "jsonschema", "great-expectations", "pydantic-model",
  "spark", "sodacl", "dqx", "avro", "protobuf", "sqlalchemy", "polars", "dbml", "xsd", "go", "dcs", "data-caterer"];
const TAB_LABEL = { contract: "Overview", sql: "SQL", "dbt-models": "dbt" };
// highlight.js language by file extension
const LANG = { yaml: "yaml", yml: "yaml", py: "python", sql: "sql", xsd: "xml", go: "go", json: "json", avsc: "json",
  md: "markdown", proto: "protobuf", dbml: "sql" };
const HLJS = "https://cdn.jsdelivr.net/npm/@highlightjs/cdn-assets@11.11.1/es/";
const MAX_HIGHLIGHT = 400_000;

const state = { meta: null, contract: null, schema: [], table: null, view: "contract", outBlob: null, outName: "",
  outText: "", seq: 0, stem: "contract" };

async function main() {
  $("year").textContent = new Date().getFullYear();
  // Wake the Cloud Run backend in the background while the visitor explores the pre-rendered page,
  // so format exports and template uploads do not wait on a cold start.
  fetch(api("health"), { priority: "low" }).catch(() => {});
  const meta = await (await fetch(api("meta"))).json();
  state.meta = meta;
  $("version").textContent = `ehrsql ${meta.version}`;

  for (const ex of meta.examples) {
    const b = el("button", { type: "button" }, el("span", { className: "ex-title", textContent: ex.title }), el("span", { className: "ex-desc", textContent: ex.description }));
    b.dataset.key = ex.key;
    b.setAttribute("aria-pressed", "false");
    b.addEventListener("click", () => loadExample(ex.key));
    $("examples").append(el("li", {}, b));
  }

  buildTabs();
  for (const d of meta.dialects) $("dialect").append(new Option(d, d));
  $("table").addEventListener("change", render);
  $("dialect").addEventListener("change", render);
  $("copy").addEventListener("click", copy);
  $("download").addEventListener("click", download);
  $("download2").addEventListener("click", download);
  $("bundle").addEventListener("click", bundle);
  $("toggle-warnings").addEventListener("click", () => { $("warnings").hidden = !$("warnings").hidden; });
  setupUpload();
  $("home").addEventListener("click", home);
  $("home-link").addEventListener("click", (e) => { e.preventDefault(); home(); });

  const params = new URLSearchParams(location.search);
  const f = params.get("format");
  if (f === "contract" || meta.formats.some((x) => x.id === f)) state.view = f;
  selectTab();
  // Start empty: the visitor uploads a template or picks an example. A link with ?example= opens that example.
  const key = params.get("example");
  if (meta.examples.some((e) => e.key === key)) loadExample(key);
  else home();
}

/* ---------- tabs ---------- */

// Every format is a tab, in one row that scrolls sideways: the main ones first, then the rest by group.
function buildTabs() {
  const tabs = $("tabs");
  const tab = (id, label) => {
    const b = el("button", { type: "button", className: "tab", role: "tab", textContent: label });
    b.dataset.view = id;
    b.addEventListener("click", () => setView(id));
    tabs.append(b);
  };
  const label = Object.fromEntries(state.meta.formats.map((f) => [f.id, f.label]));
  for (const id of TABS) if (id === "contract" || label[id]) tab(id, TAB_LABEL[id] || label[id]);
  // A format the server offers that is not in the list above still gets a tab, at the end.
  for (const f of state.meta.formats) if (f.menu && !TABS.includes(f.id)) tab(f.id, f.label);

  // A mouse wheel scrolls the row sideways; the arrows and the faded edges show there is more.
  tabs.addEventListener("wheel", (e) => {
    if (Math.abs(e.deltaY) > Math.abs(e.deltaX) && tabs.scrollWidth > tabs.clientWidth) {
      tabs.scrollLeft += e.deltaY;
      e.preventDefault();
    }
  }, { passive: false });
  $("tabs-left").addEventListener("click", () => tabs.scrollBy({ left: -tabs.clientWidth * 0.7, behavior: "smooth" }));
  $("tabs-right").addEventListener("click", () => tabs.scrollBy({ left: tabs.clientWidth * 0.7, behavior: "smooth" }));
  const edges = () => {
    const wrap = $("tabs-wrap");
    wrap.classList.toggle("can-left", tabs.scrollLeft > 2);
    wrap.classList.toggle("can-right", tabs.scrollLeft + tabs.clientWidth < tabs.scrollWidth - 2);
  };
  tabs.addEventListener("scroll", edges);
  addEventListener("resize", edges);
  state.tabEdges = edges;
}

// Scrolls the row so that the chosen tab is in sight; the row has no size while it is hidden, so this runs again
// when the contract is shown.
function revealTab() {
  const tabs = $("tabs");
  const current = tabs.querySelector(`.tab[data-view="${state.view}"]`);
  if (current && tabs.clientWidth) {
    const left = current.offsetLeft - 48, right = current.offsetLeft + current.offsetWidth + 48;
    if (left < tabs.scrollLeft) tabs.scrollLeft = left;
    else if (right > tabs.scrollLeft + tabs.clientWidth) tabs.scrollLeft = right - tabs.clientWidth;
  }
  state.tabEdges?.();
}

function setView(id) {
  state.view = id;
  selectTab();
  render();
}

function fmt() {
  return state.meta.formats.find((f) => f.id === state.view);
}

function selectTab() {
  for (const b of document.querySelectorAll(".tab")) b.setAttribute("aria-selected", String(b.dataset.view === state.view));
  revealTab();
  const f = fmt();
  $("view-contract").hidden = !!f;
  if (!f && state.erdPending) { state.erdPending(); state.erdPending = null; }
  $("view-format").hidden = !f;
  if (f) {
    $("table-field").hidden = !f.per_table;
    $("dialect-field").hidden = !f.dialect;
    $("format-note").textContent = f.note || (f.per_table ? `${f.label} is written for one table at a time.` : "");
    $("optbar").hidden = !(f.per_table || f.dialect || f.note);
  }
  const url = new URL(location.href);
  url.searchParams.set("format", state.view);
  history.replaceState(null, "", url);
}

/* ---------- templates ---------- */

function setupUpload() {
  const file = $("file");
  file.addEventListener("change", () => file.files[0] && upload(file.files[0]));
  // Only the upload box takes a dropped file. A file dropped anywhere else is ignored, so the browser does not open it.
  addEventListener("dragover", (e) => e.preventDefault());
  addEventListener("drop", (e) => e.preventDefault());
  const box = document.querySelector(".dropbox");
  let depth = 0;
  box.addEventListener("dragenter", () => { depth++; box.classList.add("over"); });
  box.addEventListener("dragleave", () => { if (--depth <= 0) { depth = 0; box.classList.remove("over"); } });
  box.addEventListener("drop", (e) => {
    depth = 0;
    box.classList.remove("over");
    const f = e.dataTransfer.files[0];
    if (f) upload(f);
  });
}

function show(which) {
  for (const id of ["empty", "loading", "refused", "contract"]) $(id).hidden = id !== which;
}

function setParam(name, value) {
  const url = new URL(location.href);
  value ? url.searchParams.set(name, value) : url.searchParams.delete(name);
  history.replaceState(null, "", url);
}

// Back to the first view: the upload box, with the arrow to the examples.
function home() {
  for (const b of document.querySelectorAll(".examples button")) b.setAttribute("aria-pressed", "false");
  setParam("example", null);
  $("home").setAttribute("aria-pressed", "true");
  show("empty");
  window.scrollTo({ top: 0, behavior: "smooth" });
}

async function loadExample(key) {
  for (const b of document.querySelectorAll(".examples button")) b.setAttribute("aria-pressed", String(b.dataset.key === key));
  setParam("example", key);
  show("loading");
  await handle(fetch(api("examples/" + encodeURIComponent(key))), state.meta.examples.find((e) => e.key === key).title);
}

async function upload(f) {
  for (const b of document.querySelectorAll(".examples button")) b.setAttribute("aria-pressed", "false");
  setParam("example", null);
  show("loading");
  const body = new FormData();
  body.append("template", f);
  await handle(fetch(api("compile"), { method: "POST", body }), f.name);
  $("file").value = "";
}

async function handle(request, name) {
  let res, data;
  try {
    res = await request;
    data = await res.json();
  } catch (e) {
    return refuse(name, `The server could not be reached: ${e.message}`);
  }
  if (!res.ok) return refuse(name, data.detail || res.statusText);
  if (!data.ok) return refuse(data.template_id || name, data.error);

  state.contract = data.contract;
  state.schema = data.schema;
  state.info = data.info;
  state.erd = state.erdPending = null;
  state.stem = (data.id.split(":").pop() || "contract").replace(/[^\w.-]+/g, "_");
  $("title").textContent = data.template_id;
  $("title").title = data.id;
  const cols = data.tables.reduce((n, t) => n + t.columns, 0);
  const rules = data.tables.reduce((n, t) => n + t.rules, 0);
  const n = (k, w) => `${k} ${w}${k === 1 ? "" : "s"}`;
  $("summary").textContent = `${n(data.tables.length, "table")}, ${n(cols, "column")}, ${n(rules, "rule")}`;
  const w = data.warnings || [];
  $("warn-wrap").hidden = !w.length;
  $("warnings").hidden = true;
  $("toggle-warnings").textContent = n(w.length, "warning");
  $("warnings-list").replaceChildren(...w.map((x) => el("li", { textContent: x })));

  // The first table under the composition is the template's main one.
  const main = data.tables.find((t) => !["ehr", "composition"].includes(t.name)) || data.tables[0];
  $("table").replaceChildren(...data.tables.map((t) => new Option(t.name, t.name)));
  $("table").value = main.name;
  show("contract");
  revealTab();
  drawContract();
  render();
}

function refuse(name, message) {
  $("refused-title").textContent = name;
  $("refused-text").textContent = message;
  show("refused");
}

/* ---------- the contract, drawn ---------- */

const anchor = (table) => "t-" + table;

function jump(table) {
  document.getElementById(anchor(table))?.scrollIntoView({ behavior: "smooth", block: "start" });
}

function tableLink(table, text, className) {
  const a = el("a", { href: "#" + anchor(table), textContent: text, className: className || "" });
  a.addEventListener("click", (e) => { e.preventDefault(); jump(table); });
  return a;
}

function section(title, sub, ...body) {
  return el("section", {}, el("h3", { textContent: title }), sub ? el("p", { className: "sub", textContent: sub }) : "", ...body);
}

function fundamentals(body) {
  const copyMd = el("button", { type: "button", className: "link", textContent: "Copy as Markdown" });
  copyMd.title = "The whole contract, as Markdown";
  copyMd.addEventListener("click", () => copyExport("markdown", copyMd));
  return el("section", {},
    el("div", { className: "section-head" }, el("h3", { textContent: "Fundamentals" }),
      el("span", { className: "section-actions" }, copyMd)),
    el("p", { className: "sub", textContent: "About the data contract" }),
    body);
}

function drawContract() {
  const info = state.info || {};
  const fact = (k, v, wide) => v ? el("div", { className: wide ? "wide" : "" }, el("dt", { textContent: k }), el("dd", { textContent: String(v) })) : "";
  const parts = [
    fundamentals(el("dl", { className: "card facts" }, fact("Name", info.name), fact("ID", info.id), fact("Standard", info.apiVersion && `ODCS ${info.apiVersion}`), fact("Purpose", info.purpose, true))),
    section("Tables", `${state.schema.length} tables, each a section below`,
      el("nav", { className: "card index" }, ...state.schema.map((s) => tableLink(s.name, s.name)))),
    erdSection(),
    ...state.schema.map(tableCard),
  ];
  $("view-contract").replaceChildren(...parts);
  drawErd(state.contract);
}

function tableCard(s) {
  const rows = (s.properties || []).map((p) => {
    const nameCell = el("td", { className: "n", textContent: p.name });
    if (p.primaryKey) nameCell.append(el("span", { className: "badge pk", textContent: "key" }));
    for (const r of p.relationships || []) {
      if (r.type !== "foreignKey") continue;
      const link = tableLink(String(r.to).split(".")[0], `→ ${r.to}`, "badge fk");
      link.title = `Joins ${r.to}`;
      nameCell.append(link);
    }
    const o = p.logicalTypeOptions || {};
    let type = p.logicalType || "";
    if (o.format) type += ` (${o.format})`;
    if (o.timezone) type += " tz";
    const desc = el("td", { className: "d", textContent: p.description || "" });
    const chips = (label, values) => desc.append(el("div", { className: "vals" }, el("span", { className: "lbl", textContent: label }),
      ...values.map((v) => el("span", { textContent: String(v) }))));
    for (const q of p.quality || []) if (q.arguments?.validValues) chips("one of", q.arguments.validValues);
    if (o.pattern) chips("matches", [o.pattern]);
    if (o.minimum !== undefined) chips("at least", [o.minimum]);
    return el("tr", {}, nameCell, el("td", { className: "t", textContent: type }),
      el("td", { className: "r" + (p.required ? " yes" : ""), textContent: p.required ? "yes" : "–" }), desc);
  });

  const card = el("div", { className: "card" },
    el("div", { className: "tcard-head" }, el("h4", { textContent: s.name }), tableLink("top", "↑ top")),
    s.description ? el("p", { className: "tdesc", textContent: s.description }) : "",
    el("div", { className: "tscroll" }, el("table", { className: "cols" },
      el("colgroup", {}, ...["c-n", "c-t", "c-r", "c-d"].map((c) => el("col", { className: c }))),
      el("thead", {}, el("tr", {}, ...["Column", "Type", "Required", "Description"].map((h) =>
        el("th", { textContent: h, className: h === "Required" ? "r" : "" })))),
      el("tbody", {}, ...rows))));
  const rules = s.quality || [];
  if (rules.length) {
    const list = rules.map((q) => {
      if (!q.query) {
        const cols = q.arguments?.properties;
        return el("div", { className: "plain", textContent: q.description + (cols ? ` (${cols.join(", ")})` : "") });
      }
      const pre = el("pre", {}, el("code", { textContent: q.query.replaceAll("{object}", s.name) }));
      const d = el("details", {}, el("summary", {}, q.description || q.id, el("code", { textContent: q.id })), pre);
      d.addEventListener("toggle", () => d.open && highlight(pre.firstChild, "sql"), { once: true });
      return d;
    });
    card.append(el("div", { className: "rules" }, el("h5", { textContent: `${rules.length} rule${rules.length === 1 ? "" : "s"} on the table` }), ...list));
  }
  return el("section", { id: anchor(s.name) }, card);
}

let mermaidReady = null;
function loadMermaid() {
  return (mermaidReady ||= import("https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs").then(({ default: mermaid }) => {
    mermaid.initialize({ startOnLoad: false, theme: "base", securityLevel: "strict", maxTextSize: 2_000_000, maxEdges: 5000,
      themeVariables: { fontFamily: "Inter, sans-serif", fontSize: "13px", primaryColor: "#ffffff", primaryBorderColor: "#d1d5db",
        primaryTextColor: "#111827", lineColor: "#9ca3af", tertiaryColor: "#f9fafb",
        attributeBackgroundColorOdd: "#ffffff", attributeBackgroundColorEven: "#f9fafb" },
      er: { useMaxWidth: false } });
    return mermaid;
  }));
}

function erdSection() {
  const copyMmd = el("button", { type: "button", className: "link", textContent: "Copy as Mermaid" });
  copyMmd.addEventListener("click", () => copyExport("mermaid", copyMmd));
  const ctl = (label, title, fn) => {
    const b = el("button", { type: "button", textContent: label, title });
    b.setAttribute("aria-label", title);
    b.addEventListener("click", fn);
    return b;
  };
  return el("section", {},
    el("div", { className: "section-head" }, el("h3", { textContent: "Entity relationship diagram" }),
      el("span", { className: "section-actions" }, copyMmd)),
    el("p", { className: "sub", textContent: "How the tables join. Drag to move around; pinch, or hold Ctrl or ⌘ and scroll, to zoom." }),
    el("div", { className: "card erd", id: "erd" },
      el("div", { className: "erd-canvas", id: "erd-canvas" }, el("div", { className: "loading" }, el("span", { className: "spinner" }))),
      el("div", { className: "erd-controls" },
        ctl("+", "Zoom in", () => state.erd?.zoom(1 / 1.3)),
        ctl("−", "Zoom out", () => state.erd?.zoom(1.3)),
        ctl("Fit", "Show the whole diagram", () => state.erd?.fit()))));
}

// Pan and zoom by moving the SVG's viewBox: drag to pan, pinch or Ctrl/⌘ + wheel to zoom about the pointer.
function panZoom(canvas, svg) {
  const full = svg.viewBox.baseVal;
  const content = { x: full.x, y: full.y, w: full.width, h: full.height };
  let vb = { ...content };
  const apply = () => svg.setAttribute("viewBox", `${vb.x} ${vb.y} ${vb.w} ${vb.h}`);
  const scale = () => vb.w / canvas.clientWidth; // diagram units per screen pixel
  const fit = () => {
    const pad = 16, cw = canvas.clientWidth, ch = canvas.clientHeight;
    // Never larger than the diagram's own size, so a small diagram is not blown up.
    const s = Math.max(content.w / (cw - 2 * pad), content.h / (ch - 2 * pad), 1);
    vb = { w: cw * s, h: ch * s, x: content.x - (cw * s - content.w) / 2, y: content.y - (ch * s - content.h) / 2 };
    apply();
  };
  const zoom = (factor, px = canvas.clientWidth / 2, py = canvas.clientHeight / 2) => {
    const s = scale();
    const w = Math.min(Math.max(vb.w * factor, content.w / 20), Math.max(content.w, content.h * canvas.clientWidth / canvas.clientHeight) * 4);
    const f = w / vb.w;
    const ax = vb.x + px * s, ay = vb.y + py * s;
    vb = { x: ax - (ax - vb.x) * f, y: ay - (ay - vb.y) * f, w: vb.w * f, h: vb.h * f };
    apply();
  };
  svg.removeAttribute("style");
  svg.setAttribute("width", "100%");
  svg.setAttribute("height", "100%");
  svg.setAttribute("preserveAspectRatio", "xMidYMid meet");
  let drag = null;
  canvas.addEventListener("pointerdown", (e) => {
    drag = { x: e.clientX, y: e.clientY };
    canvas.setPointerCapture(e.pointerId);
    canvas.classList.add("dragging");
  });
  canvas.addEventListener("pointermove", (e) => {
    if (!drag) return;
    const s = scale();
    vb.x -= (e.clientX - drag.x) * s;
    vb.y -= (e.clientY - drag.y) * s;
    drag = { x: e.clientX, y: e.clientY };
    apply();
  });
  const end = () => { drag = null; canvas.classList.remove("dragging"); };
  canvas.addEventListener("pointerup", end);
  canvas.addEventListener("pointercancel", end);
  canvas.addEventListener("wheel", (e) => {
    if (!(e.ctrlKey || e.metaKey)) return; // a plain wheel scrolls the page
    e.preventDefault();
    const r = canvas.getBoundingClientRect();
    zoom(Math.exp(e.deltaY * 0.01), e.clientX - r.left, e.clientY - r.top);
  }, { passive: false });
  canvas.addEventListener("dblclick", fit);
  // A diagram that fits at a readable size is shown whole. A larger one starts readable, at the top, where the EHR
  // and the composition are; Fit shows all of it.
  const READABLE = 1.8; // at most this many diagram units per screen pixel
  const pad = 16, cw = canvas.clientWidth, ch = canvas.clientHeight;
  const fitScale = Math.max(content.w / (cw - 2 * pad), content.h / (ch - 2 * pad), 1);
  if (fitScale <= READABLE) fit();
  else {
    const s = READABLE;
    const w = cw * s;
    // Centre on the composition, which the other tables hang from; Mermaid names each entity's node <diagram>-entity-<name>-<n>
    const root = svg.querySelector('g.node[id*="-entity-composition-"]') || svg.querySelector('g.node[id*="-entity-ehr-"]');
    let cx = content.x + content.w / 2, top = content.y;
    if (root) {
      const b = root.getBBox();
      const m = root.transform.baseVal.consolidate()?.matrix;
      cx = b.x + b.width / 2 + (m ? m.e : 0);
      const ehr = svg.querySelector('g.node[id*="-entity-ehr-"]');
      if (ehr) { const eb = ehr.getBBox(); const em = ehr.transform.baseVal.consolidate()?.matrix; top = eb.y + (em ? em.f : 0); }
    }
    vb = { w, h: ch * s, x: cx - w / 2, y: top - pad * s };
    apply();
  }
  return { fit, zoom: (f) => zoom(f) };
}

async function drawErd(contract) {
  const canvas = $("erd-canvas");
  try {
    const body = new FormData();
    body.append("contract", contract);
    body.append("format", "mermaid");
    const res = await fetch(api("export"), { method: "POST", body });
    if (!res.ok) throw new Error((await res.json()).detail);
    const text = await res.text();
    const mermaid = await loadMermaid();
    const { svg } = await mermaid.render("erd" + Date.now(), text);
    if (state.contract !== contract) return; // another template was chosen meanwhile
    canvas.innerHTML = svg;
    const g = canvas.querySelector("svg");
    if (g?.viewBox?.baseVal?.width) {
      // Hidden behind another tab the canvas has no size; set it up when the contract is shown.
      state.erdPending = () => { state.erd = panZoom(canvas, g); };
      if (canvas.clientWidth) { state.erdPending(); state.erdPending = null; }
    }
  } catch (e) {
    if (state.contract === contract) canvas.replaceChildren(el("p", { className: "sub", textContent: `The diagram could not be drawn: ${e.message}` }));
  }
}

/* ---------- other formats ---------- */

function outputs(which) {
  for (const id of ["out-text", "out-binary", "out-error"]) $(id).hidden = id !== which;
}

async function render() {
  if (!state.contract) return;
  const f = fmt();
  const seq = ++state.seq;
  if (!f) return;
  const body = new FormData();
  body.append("contract", state.contract);
  body.append("format", f.id);
  if (f.per_table) body.append("table", $("table").value);
  if (f.dialect) body.append("dialect", $("dialect").value);
  $("out-loading").hidden = false;
  $("copy").disabled = $("download").disabled = true;
  let res = null;
  try { res = await fetch(api("export"), { method: "POST", body }); } catch {}
  if (seq !== state.seq) return; // a later choice won
  $("out-loading").hidden = true;
  if (!res || !res.ok) {
    let msg = "The server could not be reached.";
    if (res) { try { msg = (await res.json()).detail; } catch { msg = res.statusText; } }
    $("out-error").textContent = msg;
    return outputs("out-error");
  }
  state.outName = res.headers.get("X-Filename") || `contract.${f.ext}`;
  state.outBlob = await res.blob();
  if (seq !== state.seq) return;
  $("download").disabled = false;
  $("code-actions").hidden = !!f.binary; // the workbook has its own button in the body
  if (f.binary) { state.outText = ""; return outputs("out-binary"); }
  state.outText = await state.outBlob.text();
  state.outBlob = new Blob([state.outText], { type: f.mime });
  $("copy").disabled = false;
  const code = el("code", { textContent: state.outText });
  $("out-text").replaceChildren(code);
  outputs("out-text");
  const lang = LANG[f.ext.split(".").pop()];
  if (lang) highlight(code, lang);
}

let hljsReady = null;
function loadHljs() {
  return (hljsReady ||= import(HLJS + "highlight.min.js").then(async ({ default: hljs }) => {
    const { default: protobuf } = await import(HLJS + "languages/protobuf.min.js");
    hljs.registerLanguage("protobuf", protobuf);
    return hljs;
  }));
}

async function highlight(code, lang) {
  if (code.textContent.length > MAX_HIGHLIGHT) return;
  try {
    const hljs = await loadHljs();
    if (!hljs.getLanguage(lang)) return;
    code.innerHTML = hljs.highlight(code.textContent, { language: lang, ignoreIllegals: true }).value;
    code.classList.add("hljs");
  } catch { /* plain text is fine */ }
}

/* ---------- copy and download ---------- */

// Copies a format the page does not list, such as Markdown or Mermaid, straight to the clipboard.
async function copyExport(format, button) {
  const label = button.textContent;
  const text = (async () => {
    const body = new FormData();
    body.append("contract", state.contract);
    body.append("format", format);
    const res = await fetch(api("export"), { method: "POST", body });
    if (!res.ok) throw new Error((await res.json()).detail);
    return res.text();
  })();
  try {
    // Handing the clipboard a promise keeps the click's permission while the text is fetched (Safari needs this).
    if (window.ClipboardItem && navigator.clipboard.write) {
      await navigator.clipboard.write([new ClipboardItem({ "text/plain": text.then((t) => new Blob([t], { type: "text/plain" })) })]);
    } else {
      await navigator.clipboard.writeText(await text);
    }
    button.textContent = "Copied";
  } catch {
    button.textContent = "Could not copy";
  }
  setTimeout(() => (button.textContent = label), 1400);
}

async function copy() {
  await navigator.clipboard.writeText(state.outText);
  const b = $("copy");
  b.classList.add("copied");
  b.title = "Copied";
  setTimeout(() => { b.classList.remove("copied"); b.title = "Copy"; }, 1400);
}

function save(blob, name) {
  const a = el("a", { href: URL.createObjectURL(blob), download: name });
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

function download() {
  if (state.outBlob) save(state.outBlob, state.outName);
}

async function bundle() {
  const b = $("bundle");
  b.disabled = true;
  $("bundle-label").textContent = "Preparing…";
  try {
    const body = new FormData();
    body.append("contract", state.contract);
    body.append("dialect", $("dialect").value);
    const res = await fetch(api("bundle"), { method: "POST", body });
    if (!res.ok) throw new Error((await res.json()).detail);
    const name = (res.headers.get("Content-Disposition") || "").match(/filename="([^"]+)"/)?.[1] || "contract.zip";
    save(await res.blob(), name);
  } catch (e) {
    alert(`Could not prepare the zip file: ${e.message}`);
  } finally {
    b.disabled = false;
    $("bundle-label").textContent = "Download all formats";
  }
}

main();
