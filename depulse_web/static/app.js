/* de-Pulse console. Plain JavaScript, no external code, no network beyond this server.
   Every number on screen comes from the run's own files through /api; nothing is estimated
   here. Untrusted text (file contents, paths) is only ever set as text, never as HTML.
   Wording rule: short, plain words. "patient code" = pseudonym, "cleaned" = sanitized,
   "held back" = quarantined, "personal details" = identifiers. */
"use strict";

// ------------------------------------------------------------------ helpers
const $ = (s, r = document) => r.querySelector(s);
const SVGNS = "http://www.w3.org/2000/svg";
const BRAND = "de-Pulse";

function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  if (attrs) {
    for (const [k, v] of Object.entries(attrs)) {
      if (v === null || v === undefined || v === false) continue;
      if (k === "class") el.className = v;
      else if (k === "text") { if (String(v).includes(BRAND)) append(el, [v]); else el.textContent = v; }
      else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
      else if (k === "style") Object.assign(el.style, v);
      else if (k === "dataset") Object.assign(el.dataset, v);
      else el.setAttribute(k, v === true ? "" : v);
    }
  }
  append(el, kids);
  return el;
}
function append(el, kids) {
  for (const k of kids.flat(Infinity)) {
    if (k === null || k === undefined || k === false) continue;
    if (k instanceof Node) { el.append(k); continue; }
    // keep the brand on one line: browsers may break a line after its hyphen
    String(k).split(BRAND).forEach((part, i) => {
      if (i) { const b = document.createElement("span"); b.className = "nowrap"; b.textContent = BRAND; el.append(b); }
      if (part) el.append(document.createTextNode(part));
    });
  }
  return el;
}
const ICONS = {
  check: "M4 10.5l4 4 8-9",
  x: "M5 5l10 10M15 5L5 15",
  alert: "M10 3l8 14H2zM10 8v4M10 14.6v.1",
  download: "M10 3v10M5.5 8.5L10 13l4.5-4.5M4 17h12",
  trash: "M4 6h12M8 6V4h4v2M6 6l1 11h6l1-11",
  arrowL: "M12 4l-6 6 6 6",
  arrowR: "M8 4l6 6-6 6",
  play: "M6 4l10 6-10 6z",
  key: "M12.5 3.5a4 4 0 1 1-3.6 5.8L3 15.2V17h2.2v-1.6h1.6v-1.6h1.6l1.5-1.5a4 4 0 0 1 2.6-8.8zM13.5 6.5v.1",
  eye: "M2 10s3-6 8-6 8 6 8 6-3 6-8 6-8-6-8-6zM10 12.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5z",
  copy: "M7 7h9v9H7zM4 13V4h9",
  folder: "M3 6a1 1 0 0 1 1-1h4l2 2h6a1 1 0 0 1 1 1v7a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1z",
  file: "M5 3h6l4 4v10H5zM11 3v4h4",
  zip: "M5 3h10v14H5zM10 3v2M10 7v2M10 11v2",
  shield: "M10 3l6 2.5v4.2c0 3.6-2.6 6.1-6 7.3-3.4-1.2-6-3.7-6-7.3V5.5z",
  lock: "M5 9h10v8H5zM7 9V6.5a3 3 0 0 1 6 0V9",
};
function icon(name, cls) {
  const s = document.createElementNS(SVGNS, "svg");
  s.setAttribute("viewBox", "0 0 20 20");
  s.setAttribute("aria-hidden", "true");
  if (cls) s.setAttribute("class", cls);
  const p = document.createElementNS(SVGNS, "path");
  p.setAttribute("d", ICONS[name]);
  s.append(p);
  return s;
}

const nf = new Intl.NumberFormat("en-IN");
const fmt = {
  n: (x) => (x === null || x === undefined ? "n/a" : nf.format(x)),
  pct: (x, d = 1) => (x === null || x === undefined || Number.isNaN(x) ? "n/a" : (x * 100).toFixed(d) + "%"),
  bytes(b) {
    if (b === null || b === undefined) return "n/a";
    if (b < 1024) return b + " B";
    if (b < 1048576) return (b / 1024).toFixed(1) + " KB";
    return (b / 1048576).toFixed(1) + " MB";
  },
  when(ts) {
    return new Date(ts * 1000).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  },
  secs: (s) => (s === null || s === undefined ? "n/a" : s < 60 ? s.toFixed(1) + " s" : Math.floor(s / 60) + " min " + Math.round(s % 60) + " s"),
  plural: (n, one, many) => `${nf.format(n)} ${n === 1 ? one : many}`,
};

async function api(path, opts = {}) {
  const res = await fetch(path, opts);
  if (!res.ok) {
    let msg = res.status + " " + res.statusText;
    try { const j = await res.json(); if (j.detail) msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail); } catch (_) { /* not JSON */ }
    const err = new Error(msg);
    err.status = res.status;
    throw err;
  }
  const type = res.headers.get("content-type") || "";
  return type.includes("json") ? res.json() : res.text();
}
const sentence = (s) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : s);

let toastTimer;
function toast(msg) {
  const t = $("#toast");
  t.textContent = msg;
  t.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { t.hidden = true; }, 3200);
}

const tip = {
  show(e, ...kids) {
    const t = $("#tooltip");
    t.replaceChildren();
    append(t, kids);
    t.hidden = false;
    tip.move(e);
  },
  move(e) {
    const t = $("#tooltip");
    t.style.left = Math.min(e.clientX + 14, window.innerWidth - t.offsetWidth - 10) + "px";
    t.style.top = Math.min(e.clientY + 14, window.innerHeight - t.offsetHeight - 10) + "px";
  },
  hide() { $("#tooltip").hidden = true; },
  bind(el, fn) {
    el.addEventListener("mouseenter", (e) => tip.show(e, ...fn()));
    el.addEventListener("mousemove", tip.move);
    el.addEventListener("mouseleave", tip.hide);
    return el;
  },
};

function pill(kind, text) {
  const p = h("span", { class: "pill " + kind });
  if (kind === "run") p.append(h("span", { class: "spin", "aria-hidden": "true" }));
  else if (kind === "good") p.append(icon("check"));
  else if (kind === "bad") p.append(icon("x"));
  p.append(text);
  return p;
}
function statusPill(status) {
  if (status === "done") return pill("good", "Done");
  if (status === "failed") return pill("bad", "Failed");
  if (status === "running") return pill("run", "Running");
  return pill("", "Waiting");
}
const fileStatusPill = (f) => (f.status === "sanitized" ? pill("good", "Cleaned") : pill("bad", "Held back"));

// ------------------------------------------------------------------ plain words
const STAGES = {
  ingest: "Read files",
  learn: "Learn layout",
  detect: "Find personal details",
  link: "Match patients",
  privacy: "Plan protection",
  rewrite: "Write clean files",
  report: "Write report",
  evaluate: "Check answers",
  attack: "Test attacks",
};
// why a file was held back: [short title, one plain sentence]
const REASONS = {
  empty_file: ["Empty file", "There was nothing in it to clean."],
  too_large: ["Too large", "It is bigger than the size limit."],
  unsupported_binary: ["PDF or image", "Scans and pictures cannot be cleaned yet."],
  undecodable_text: ["Unreadable text", "Its text could not be read safely."],
  unsupported_markup: ["XML or HTML", "Markup files are not cleaned."],
  malformed_json: ["Broken JSON", "The file could not be read as JSON."],
  malformed_csv: ["Broken CSV", "The file could not be read as a table."],
  too_deep: ["Too deeply nested", "The JSON goes deeper than the safe limit."],
  format_mismatch: ["Wrong file type", "The content does not match the file name, for example JSON saved as .csv."],
  unsupported_format: ["Unsupported format", "This kind of file is not cleaned."],
  residual_pii: ["Failed the final check", "Personal details were still found after cleaning."],
  handler_error: ["Could not be processed", "Something went wrong while reading it."],
  symlink: ["Shortcut", "Shortcuts and links are never followed."],
  special_file: ["Not a normal file", "It is a device or a pipe, not a file."],
  unreadable: ["Could not open", "The file could not be opened."],
};
const reason = (code) => REASONS[code] || ["Held back", "It could not be cleaned safely."];
// personal detail types, as written by the pipeline (report.json) and the answer key
const TYPES = {
  NAME: "Names", PATIENT_NAME: "Patient names", RELATIVE_NAME: "Relative names",
  MRN: "Hospital IDs", PHONE: "Phone numbers", EMAIL: "Emails",
  AADHAAR: "Aadhaar numbers", AADHAAR_MASKED: "Masked Aadhaar", PAN: "PAN numbers",
  ABHA: "ABHA numbers", ABHA_NUMBER: "ABHA numbers", ABHA_ADDR: "ABHA addresses",
  INSURANCE: "Insurance IDs", INSURANCE_ID: "Insurance IDs",
  HOUSE: "House numbers", LOCALITY: "Localities", LANDMARK: "Landmarks", VILLAGE: "Villages",
  TEHSIL: "Tehsils", PIN: "PIN codes", ADDRESS: "Addresses", DOB: "Birth dates",
  ENCODED: "Hidden in encoded text",
};
const typeName = (t) => TYPES[t] || sentence(t.toLowerCase().replace(/_/g, " "));
const ATTACKS = {
  "A1 direct exposure": "Name or ID left behind",
  "A2/A3 record linkage": "Match with a voter list",
  "A4 profile re-id": "Join a patient's records",
  "A5 targeted attack": "Knows a visit date",
  "A6 pseudonym inversion": "Undo the patient code",
};
const SCRIPTS = { latin: "English letters", deva: "Hindi (Devanagari)", hinglish: "Hinglish" };
const PLACES = { content: "Text", filename: "File names", base64: "Encoded text", metadata: "Metadata", key: "JSON keys", header: "Column headers" };

// ------------------------------------------------------------------ router
const main = () => $("#main");
let pollTimer = null;
let routeToken = 0;

function route() {
  clearTimeout(pollTimer);
  tip.hide();
  const token = ++routeToken;
  const parts = (location.hash.replace(/^#\/?/, "").split("?")[0] || "").split("/").map(decodeURIComponent);
  const navKey = parts[0] === "run" ? "runs" : parts[0] || "new";
  document.querySelectorAll("[data-nav]").forEach((a) => a.classList.toggle("on", a.dataset.nav === navKey));
  const m = main();
  m.replaceChildren(h("div", { class: "loading" }, h("span", { class: "spin" }), "Loading"));
  const go = {
    "": viewNew, new: viewNew, runs: viewRuns, policy: viewPolicy, about: viewAbout,
    run: () => viewRun(parts[1], parts[2] || "overview", parts[3], token),
  }[parts[0]] || viewNotFound;
  Promise.resolve(go(token)).catch((err) => {
    if (token !== routeToken) return;
    if (err.status === 401) { viewLocked(); return; }
    m.replaceChildren(h("div", { class: "callout bad" }, h("b", { text: "Something went wrong. " }), sentence(err.message)));
  });
  m.focus({ preventScroll: true });
}
const stale = (token) => token !== routeToken;

function viewLocked() {
  main().replaceChildren(
    pageHead("Locked", "Open the console with its link", "For safety, this console only works from the link shown in the terminal window when it started. The link changes every time the console starts."),
    h("div", { class: "card" }, h("p", { class: "muted", style: { margin: 0 } }, "Look for a line like ",
      h("span", { class: "mono", text: "http://127.0.0.1:8765/?token=..." }), " and open it in this browser.")));
}

function viewNotFound() {
  main().replaceChildren(h("h1", { text: "Page not found" }), h("p", { class: "lede" }, h("a", { href: "#/new", text: "Start a new run" })));
}

function pageHead(eyebrow, title, lede, actions) {
  return h("div", { class: "page-head" },
    h("div", {}, h("p", { class: "eyebrow", text: eyebrow }), typeof title === "string" ? h("h1", { text: title }) : title,
      lede ? h("p", { class: "lede", text: lede }) : null),
    actions || null);
}

// ------------------------------------------------------------------ new run
const draft = { source: "practice", files: [], mode: "files", secret: "" };

async function viewNew(token) {
  const info = await api("/api/info");
  if (stale(token)) return;
  if (!info.practice.available && draft.source === "practice") draft.source = "upload";

  const err = h("p", { class: "hint err", hidden: true });
  const runBtn = h("button", { class: "btn primary lg", type: "button" }, icon("play"), "Start");
  const pickedBox = h("div");
  const sourcesEl = h("div", { class: "sources" });
  const dropEl = h("div");

  const srcCard = (key, title, desc, tag, disabled) => h("button", {
    class: "source", type: "button", "aria-pressed": String(draft.source === key), disabled: disabled || null,
    onclick: () => { draft.source = key; renderSources(); validate(); },
  }, h("span", { class: "tick", "aria-hidden": "true" }), h("span", { class: "t", text: title }), h("span", { class: "d", text: desc }),
  h("span", { class: "tag", text: tag }));

  function renderSources() {
    sourcesEl.replaceChildren(
      srcCard("practice", "Sample data",
        "200 made-up hospital files. Comes with the right answers, so the result is scored.",
        info.practice.available ? `${fmt.n(info.practice.files)} files` : "not available", !info.practice.available),
      srcCard("upload", "Your files",
        "Tables (CSV), JSON, FHIR and text notes.",
        draft.files.length ? `${fmt.n(draft.files.length)} chosen` : "none chosen yet"),
    );
    dropEl.hidden = draft.source !== "upload";
  }

  const inFiles = h("input", { type: "file", multiple: true, hidden: true });
  const inFolder = h("input", { type: "file", multiple: true, hidden: true, webkitdirectory: true });
  const inZip = h("input", { type: "file", accept: ".zip,application/zip", hidden: true });
  const take = (list, mode) => {
    const arr = Array.from(list).map((f) => ({ file: f, path: f.webkitRelativePath || f.name }));
    if (!arr.length) return;
    Object.assign(draft, { files: arr, mode, source: "upload" });
    renderSources(); renderPicked(); validate();
  };
  inFiles.addEventListener("change", () => take(inFiles.files, "files"));
  inFolder.addEventListener("change", () => take(inFolder.files, "files"));
  inZip.addEventListener("change", () => take(inZip.files, "zip"));

  const zone = h("div", { class: "drop" },
    h("div", { class: "eyebrow", text: "Drop files or a folder here" }),
    h("p", { text: "Files stay on this computer." }),
    h("div", { class: "btns" },
      h("button", { class: "btn sm", type: "button", onclick: () => inFiles.click() }, icon("file"), "Files"),
      h("button", { class: "btn sm", type: "button", onclick: () => inFolder.click() }, icon("folder"), "Folder"),
      h("button", { class: "btn sm", type: "button", onclick: () => inZip.click() }, icon("zip"), "ZIP")),
    inFiles, inFolder, inZip);
  zone.addEventListener("dragover", (e) => { e.preventDefault(); zone.classList.add("over"); });
  zone.addEventListener("dragleave", () => zone.classList.remove("over"));
  zone.addEventListener("drop", async (e) => {
    e.preventDefault();
    zone.classList.remove("over");
    const items = Array.from(e.dataTransfer.items || []).map((i) => i.webkitGetAsEntry && i.webkitGetAsEntry()).filter(Boolean);
    const out = [];
    if (items.length) await Promise.all(items.map((en) => walkEntry(en, "", out)));
    else for (const f of e.dataTransfer.files) out.push({ file: f, path: f.name });
    if (!out.length) return;
    Object.assign(draft, { files: out, mode: out.length === 1 && /\.zip$/i.test(out[0].path) ? "zip" : "files", source: "upload" });
    renderSources(); renderPicked(); validate();
  });
  dropEl.append(zone, pickedBox);

  function renderPicked() {
    if (!draft.files.length) { pickedBox.replaceChildren(); return; }
    const total = draft.files.reduce((a, f) => a + f.file.size, 0);
    pickedBox.replaceChildren(h("div", { class: "picked" },
      h("div", { class: "picked-head" },
        h("b", { text: draft.mode === "zip" ? "ZIP file (opened on start)" : fmt.plural(draft.files.length, "file", "files") }),
        h("span", { class: "muted", text: fmt.bytes(total) }),
        h("button", { class: "btn ghost sm", type: "button", onclick: () => { draft.files = []; renderSources(); renderPicked(); validate(); } }, "Clear")),
      draft.files.slice(0, 200).map((f) => h("div", { class: "picked-row" }, h("span", { text: f.path }), h("span", { text: fmt.bytes(f.file.size) }))),
      draft.files.length > 200 ? h("div", { class: "picked-row", text: `and ${fmt.n(draft.files.length - 200)} more` }) : null));
  }

  const secretIn = h("input", { class: "input", type: "password", value: draft.secret, autocomplete: "off", spellcheck: "false",
    placeholder: "At least 8 characters", "aria-label": "Secret key" });
  secretIn.addEventListener("input", () => { draft.secret = secretIn.value; validate(); });
  const showBtn = h("button", { class: "btn", type: "button", title: "Show or hide",
    onclick: () => { secretIn.type = secretIn.type === "password" ? "text" : "password"; } }, icon("eye"));
  const genBtn = h("button", { class: "btn", type: "button", onclick: () => {
    const b = crypto.getRandomValues(new Uint8Array(24));
    draft.secret = btoa(String.fromCharCode(...b)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
    secretIn.value = draft.secret; secretIn.type = "text"; validate();
  } }, icon("key"), "Make one");
  const copyBtn = h("button", { class: "btn", type: "button", title: "Copy", onclick: async () => {
    if (!draft.secret) return;
    try { await navigator.clipboard.writeText(draft.secret); toast("Key copied. Keep it safe."); }
    catch (_) { toast("Copy is not available here. Select the text instead."); }
  } }, icon("copy"));

  function validate() {
    let msg = "";
    if (draft.source === "upload" && !draft.files.length) msg = "Choose your files first.";
    else if (draft.secret.trim().length < 8) msg = "Type or make a key of at least 8 characters.";
    runBtn.disabled = !!msg;
    runBtn.title = msg;
    return !msg;
  }

  runBtn.addEventListener("click", async () => {
    if (!validate()) return;
    err.hidden = true;
    runBtn.disabled = true;
    const label = runBtn.lastChild;
    const fd = new FormData();
    fd.append("secret", draft.secret.trim());
    fd.append("source", draft.source);
    if (draft.source === "upload") {
      for (const f of draft.files) {
        fd.append("files", f.file, f.file.name);
        if (draft.mode !== "zip") fd.append("paths", f.path);
      }
    }
    try {
      const job = await upload(fd, (p) => { label.textContent = p < 1 ? `Uploading ${Math.round(p * 100)}%` : "Starting"; });
      draft.files = [];
      location.hash = "#/run/" + job.id;
    } catch (e) {
      err.textContent = sentence(e.message);
      err.hidden = false;
      label.textContent = "Start";
      runBtn.disabled = false;
    }
  });

  renderSources(); renderPicked(); validate();

  const grid = h("div", { class: "hero-grid", "aria-hidden": "true" });
  const pattern = "ooooooooooss" + "oooooosoooso" + "oooooooooooo" + "sooooooooooo";
  for (let i = 0; i < 48; i++) grid.append(h("i", { class: pattern[i] === "s" ? (i % 3 ? "sq" : "sq2") : "" }));

  const step = (n, title, desc, ...body) => h("div", { class: "step" }, h("span", { class: "step-n", text: n }),
    h("div", {}, h("h2", { text: title }), desc ? h("p", { class: "muted", style: { margin: 0 }, text: desc }) : null, body));

  main().replaceChildren(
    h("div", { class: "page-head" },
      h("div", {}, h("p", { class: "eyebrow", text: "New run" }),
        h("h1", {}, "Share health data. ", h("em", { text: "Never the patient." })),
        h("p", { class: "lede", text: "Remove names, phone numbers and IDs from hospital records. Medical facts stay exactly the same." })),
      grid),
    h("div", { class: "grid g3" },
      h("div", { class: "card steps" },
        step("01", "Pick records", null, sourcesEl, dropEl),
        step("02", "Set a secret key", "Use the same key for every batch. A patient keeps the same code when their IDs are the same as before.",
          h("div", { class: "field" }, secretIn, showBtn, genBtn, copyBtn),
          h("p", { class: "hint", text: "The key is never saved. Keep a copy somewhere safe." })),
        h("div", { class: "step" }, h("span", { class: "step-n", text: "03" }),
          h("div", {}, h("div", { class: "split" },
            h("div", {}, h("h2", { text: "Start" }), h("p", { class: "muted", style: { margin: 0 }, text: "Works offline. Small sets take seconds." })),
            runBtn), err))),
      h("div", { class: "card" },
        h("p", { class: "eyebrow", text: "What happens" }),
        h("h2", { text: "Five steps, all on this computer" }),
        stepsList(),
        h("ul", { class: "promise" },
          h("li", {}, icon("check"), "No internet used"),
          h("li", {}, icon("check"), "No AI model"),
          h("li", {}, icon("check"), "Files it cannot clean are locked away, not shared")))));
}

function stepsList() {
  const P = [
    ["01", "Read", "Open each file and check it is safe to read."],
    ["02", "Find", "Find names, IDs, phone numbers and addresses, in English and Hindi."],
    ["03", "Match", "Give each patient one code across all files."],
    ["04", "Protect", "Shift dates, turn ages into ranges, make places less exact."],
    ["05", "Check", "Scan every file again before saving it."],
  ];
  return h("ol", { class: "passes" }, P.map(([k, t, d]) => h("li", {}, h("span", { class: "k", text: k }), h("div", {}, h("b", { text: t }), h("span", { text: d })))));
}

function walkEntry(entry, prefix, out) {
  return new Promise((resolve) => {
    if (entry.isFile) {
      entry.file((f) => { out.push({ file: f, path: prefix + f.name }); resolve(); }, () => resolve());
    } else if (entry.isDirectory) {
      const reader = entry.createReader();
      const all = [];
      const readMore = () => reader.readEntries(async (batch) => {
        if (!batch.length) {
          await Promise.all(all.map((e) => walkEntry(e, prefix + entry.name + "/", out)));
          resolve();
        } else { all.push(...batch); readMore(); }
      }, () => resolve());
      readMore();
    } else resolve();
  });
}

function upload(fd, onProgress) {
  return new Promise((resolve, reject) => {
    const x = new XMLHttpRequest();
    x.open("POST", "/api/runs");
    x.upload.onprogress = (e) => { if (e.lengthComputable) onProgress(e.loaded / e.total); };
    x.onload = () => {
      let body = null;
      try { body = JSON.parse(x.responseText); } catch (_) { /* not JSON */ }
      if (x.status >= 200 && x.status < 300) resolve(body);
      else if (x.status === 401) reject(new Error("The console is locked. Open it with the link shown in the terminal."));
      else reject(new Error((body && (typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail))) || `Upload failed (${x.status})`));
    };
    x.onerror = () => reject(new Error("The upload failed. Is the console still running?"));
    x.send(fd);
  });
}

// ------------------------------------------------------------------ runs list
async function viewRuns(token) {
  const runs = await api("/api/runs");
  if (stale(token)) return;
  const head = pageHead("History", "Runs", "Every run on this computer.",
    h("div", { class: "actions" }, h("a", { class: "btn primary", href: "#/new" }, "New run")));
  if (!runs.length) {
    main().replaceChildren(head, h("div", { class: "card empty" }, "No runs yet. ", h("a", { href: "#/new", text: "Start one" }), "."));
    return;
  }
  const body = h("tbody");
  for (const r of runs) {
    const del = h("button", { class: "btn ghost sm danger", type: "button", title: "Delete this run and its files", disabled: r.status === "running" || null,
      onclick: async (e) => {
        e.stopPropagation();
        if (!confirmInline(del)) return;
        try { await api("/api/runs/" + r.id, { method: "DELETE" }); toast("Run deleted"); route(); } catch (er) { toast(sentence(er.message)); }
      } }, icon("trash"));
    body.append(h("tr", { class: "click", onclick: () => { location.hash = "#/run/" + r.id; } },
      h("td", {}, h("div", { text: r.label }), h("div", { class: "faint mono", style: { fontSize: "11.5px" }, text: r.id })),
      h("td", { class: "num", text: fmt.when(r.created) }),
      h("td", { class: "r num", text: fmt.n(r.input_files) }),
      h("td", { class: "r num", text: r.elapsed !== null ? fmt.secs(r.elapsed) : "" }),
      h("td", {}, statusPill(r.status)),
      h("td", { class: "r" }, del)));
  }
  main().replaceChildren(head, h("div", { class: "table-wrap" }, h("table", {},
    h("thead", {}, h("tr", {}, ["Run", "Started", "Files", "Time", "Status", ""].map((t, i) => h("th", { class: [2, 3].includes(i) ? "r" : null, text: t })))),
    body)));
}

function confirmInline(btn) {
  // first click arms the button, a second click within 6 s confirms (no browser dialogs)
  if (btn.dataset.armed) return true;
  btn.dataset.armed = "1";
  btn.classList.remove("ghost");
  btn.append(" Delete?");
  setTimeout(() => { if (btn.isConnected) { delete btn.dataset.armed; btn.classList.add("ghost"); btn.replaceChildren(icon("trash")); } }, 6000);
  return false;
}

// ------------------------------------------------------------------ run view
const cache = new Map();   // run id -> { files, patients }

async function viewRun(id, tab, arg, token) {
  const job = await api("/api/runs/" + encodeURIComponent(id));
  if (stale(token)) return;
  if (job.status !== "done") {
    renderProgress(job);
    if (job.status === "running" || job.status === "queued") pollTimer = setTimeout(() => pollRun(id, token), 700);
    return;
  }
  const c = cache.get(id) || {};
  cache.set(id, c);
  const s = job.summary;
  const tabs = [["overview", "Overview"], ["files", "Files", s ? s.counts.files_total : null], ["patients", "Patients", s ? s.patients : null]];
  if (job.evaluation) tabs.push(["privacy", "Privacy check"]);
  tabs.push(["report", "Report"]);
  const cur = tab === "file" ? "files" : tab;
  const head = h("div", { class: "page-head" },
    h("div", {},
      h("p", { class: "eyebrow", text: "Run " + job.id }),
      h("h1", { text: job.label }),
      h("div", { class: "fmeta", style: { margin: 0 } },
        statusPill(job.status),
        h("span", {}, h("b", { text: "Started" }), fmt.when(job.created)),
        s ? h("span", {}, h("b", { text: "Took" }), fmt.secs(s.timing.seconds)) : null)),
    h("div", { class: "actions" },
      originalsControl(job),
      h("a", { class: "btn primary", href: `/api/runs/${job.id}/download` }, icon("download"), "Download clean files"),
      h("a", { class: "btn", href: "#/new" }, "New run")));
  const tabEl = h("nav", { class: "tabs", "aria-label": "Run sections" }, tabs.map(([k, t, n]) =>
    h("a", { href: `#/run/${job.id}/${k}`, class: k === cur ? "on" : null, "aria-current": k === cur ? "page" : null }, t,
      n !== null && n !== undefined ? h("span", { class: "count", text: fmt.n(n) }) : null)));
  const body = h("div");
  main().replaceChildren(head, tabEl, body);
  if (!s) { body.append(h("div", { class: "callout bad", text: "The files of this run are no longer on disk." })); return; }
  if (!s.paired) body.append(h("div", { class: "callout bad", style: { marginBottom: "16px" }, text: "The input folder changed after this run, so files cannot be matched to their results." }));

  if (tab === "overview") return renderOverview(job, body);
  if (tab === "files") return renderFiles(job, body, c, token);
  if (tab === "file") return renderFile(job, body, c, Number(arg), token);
  if (tab === "patients") return renderPatients(job, body, c, arg, token);
  if (tab === "privacy" && job.evaluation) return renderPrivacy(job, body);
  if (tab === "report") return renderReport(job, body, token);
  body.append(h("p", { class: "muted", text: "Unknown section." }));
}

function originalsControl(job) {
  if (job.source !== "upload") return null;
  if (job.originals_deleted) return pill("good", "Originals deleted");
  const btn = h("button", { class: "btn danger", type: "button", title: "Keep only the clean files on this computer" }, icon("trash"), "Delete originals");
  btn.addEventListener("click", async () => {
    if (!btn.dataset.armed) {
      btn.dataset.armed = "1";
      btn.lastChild.textContent = "Sure? Click again";
      setTimeout(() => { if (btn.isConnected) { delete btn.dataset.armed; btn.lastChild.textContent = "Delete originals"; } }, 6000);
      return;
    }
    try {
      await api(`/api/runs/${job.id}/originals`, { method: "DELETE" });
      cache.delete(job.id);
      toast("Originals deleted. The clean files are kept.");
      route();
    } catch (e) { toast(sentence(e.message)); }
  });
  return btn;
}

async function pollRun(id, token) {
  // refresh the progress view in place (no loading flash); a finished run re-routes once
  if (stale(token)) return;
  let job;
  try { job = await api("/api/runs/" + encodeURIComponent(id)); } catch (_) { pollTimer = setTimeout(() => pollRun(id, token), 1500); return; }
  if (stale(token)) return;
  if (job.status === "done") { route(); return; }
  renderProgress(job);
  if (job.status !== "failed") pollTimer = setTimeout(() => pollRun(id, token), 700);
}

function renderProgress(job) {
  const order = job.stages;
  const idx = job.stage ? order.indexOf(job.stage) : (job.status === "running" ? 0 : -1);
  const failed = job.status === "failed";
  const stepper = h("div", { class: "stepper" }, order.map((k, i) => {
    let cls = "stage";
    if (i < idx) cls += " done";
    else if (i === idx && !failed) cls += " now";
    return h("div", { class: cls }, h("span", { class: "b" }), h("div", { class: "l", text: STAGES[k] || k }));
  }));
  main().replaceChildren(
    pageHead("Run " + job.id, job.label, null),
    h("div", { class: "card" },
      h("div", { class: "section-head" }, h("h2", { text: failed ? "The run stopped" : "Cleaning..." }),
        h("p", { text: failed ? "" : fmt.secs(job.elapsed || 0) })),
      stepper),
    failed ? h("div", { class: "callout bad", style: { marginTop: "18px" } }, h("b", { text: "Error: " }), sentence(job.error || "unknown"),
      h("p", { class: "hint", text: "Error messages never include file content." })) : "");
}

// ---- overview
function kpi(k, v, sub, cls, ic) {
  return h("div", { class: "kpi " + (cls || "") },
    h("div", { class: "k" }, ic ? icon(ic, "ico") : null, k), h("div", { class: "v" }, v), sub ? h("div", { class: "s", text: sub }) : null);
}

function renderOverview(job, body) {
  const s = job.summary;
  const c = s.counts;
  const ev = job.evaluation && job.evaluation.check && job.evaluation.check.ok ? job.evaluation.check : null;

  body.append(h("div", { class: "kpis" },
    kpi("Files cleaned", [fmt.n(c.files_sanitized), h("small", { text: "of " + fmt.n(c.files_total) })], "same format as before"),
    kpi("Files held back", fmt.n(c.files_quarantined), "locked, not shared", c.files_quarantined ? "" : "good"),
    kpi("Patients", fmt.n(s.patients), "one code each"),
    kpi("Personal details removed", fmt.n(c.identifiers_detected), "names, IDs, phones, addresses")));

  body.append(h("div", { class: "chips", style: { marginBottom: "18px" } },
    h("span", { class: "chip", text: `${fmt.n(c.records_processed)} records` }),
    h("span", { class: "chip", text: `${fmt.pct(c.records_processed ? c.records_linked / c.records_processed : null)} matched to a patient` }),
    h("span", { class: "chip", text: `${fmt.n(c.records_generalized)} with age or place made less exact` }),
    s.resources.peak_rss_mb ? h("span", { class: "chip", text: `${s.resources.peak_rss_mb} MB memory` }) : null));

  if (ev) {
    const clean = ev.pii_leaked === 0 && ev.canaries_found === 0;
    body.append(h("div", { class: "callout " + (clean ? "" : "bad"), style: { marginBottom: "18px" } },
      h("b", { text: clean ? "Check passed. " : "Check found leaks. " }),
      `${fmt.n(ev.pii_leaked)} of ${fmt.n(ev.pii_total)} personal details left. ${fmt.pct(ev.medical_kept / ev.medical_total)} of medical values kept. `,
      h("a", { href: `#/run/${job.id}/privacy`, text: "See details" })));
  }

  const ents = Object.entries(s.entities).sort((a, b) => b[1] - a[1]);
  const total = ents.reduce((a, [, v]) => a + v, 0);
  const max = ents.length ? ents[0][1] : 1;
  const chart = h("div", { class: "bars", role: "list" }, ents.map(([k, v]) => tip.bind(
    h("div", { class: "bar-row", role: "listitem", "aria-label": `${typeName(k)}: ${v}` },
      h("span", { class: "lbl", style: { fontFamily: "var(--sans)", fontSize: "12.5px" }, text: typeName(k) }),
      h("span", { class: "bar-track" }, h("span", { class: "bar-fill", style: { width: (v / max * 100) + "%" } })),
      h("span", { class: "val", text: fmt.n(v) })),
    () => [h("b", { text: typeName(k) }), h("br"), `${fmt.n(v)} removed (${fmt.pct(v / total)} of all)`])));

  const reasons = Object.entries(s.quarantine_reasons);
  const qList = reasons.length
    ? h("ul", { class: "reasons" }, reasons.map(([r, n]) => h("li", {},
        h("b", { text: reason(r)[0] }), h("span", { class: "num muted", text: fmt.plural(n, "file", "files") }),
        h("span", { class: "why", text: reason(r)[1] }))))
    : h("p", { class: "muted", text: "Every file was cleaned." });

  body.append(h("div", { class: "grid g3" },
    h("div", { class: "card" },
      h("div", { class: "section-head" }, h("h2", { text: "What was removed" })),
      ents.length ? chart : h("p", { class: "muted", text: "No personal details were found." })),
    h("div", { class: "card" },
      h("div", { class: "section-head" }, h("h2", { text: "Held back" }),
        reasons.length ? h("a", { class: "btn ghost sm", href: `#/run/${job.id}/files?status=quarantined`, text: "See files" }) : null),
      h("p", { class: "muted", style: { margin: "0 0 4px", fontSize: "13px" }, text: "These files are kept locked on this computer and are not in the download." }),
      qList)));
}

// ---- files
async function loadFiles(job, c) {
  if (!c.files) c.files = await api(`/api/runs/${job.id}/files`);
  return c.files;
}

async function renderFiles(job, body, c, token) {
  const files = await loadFiles(job, c);
  if (stale(token)) return;
  const q = new URLSearchParams(location.hash.split("?")[1] || "");
  const st = { text: q.get("q") || "", status: q.get("status") || "all", folder: q.get("folder") || "" };
  const folders = [...new Set(files.map((f) => f.folder))].sort();
  const search = h("input", { class: "input", type: "search", placeholder: "Search files", value: st.text, "aria-label": "Search files" });
  const seg = h("div", { class: "seg", role: "group", "aria-label": "Show" });
  const segBtns = [["all", "All"], ["sanitized", "Cleaned"], ["quarantined", "Held back"]].map(([k, t]) => {
    const b = h("button", { type: "button", "aria-pressed": String(st.status === k), onclick: () => { st.status = k; segBtns.forEach((x) => x.setAttribute("aria-pressed", String(x === b))); draw(); } }, t);
    seg.append(b);
    return b;
  });
  const sel = h("select", { class: "input", "aria-label": "Folder" }, h("option", { value: "", text: "All folders" }),
    folders.map((f) => h("option", { value: f, text: f, selected: f === st.folder || null })));
  sel.addEventListener("change", () => { st.folder = sel.value; draw(); });
  search.addEventListener("input", () => { st.text = search.value; draw(); });
  const count = h("span", { class: "faint", style: { marginLeft: "auto", fontSize: "12.5px" } });
  const tbody = h("tbody");

  function draw() {
    const t = st.text.trim().toLowerCase();
    const rows = files.filter((f) => (st.status === "all" || f.status === st.status) && (!st.folder || f.folder === st.folder) && (!t || f.input.toLowerCase().includes(t)));
    count.textContent = `${fmt.n(rows.length)} of ${fmt.n(files.length)}`;
    tbody.replaceChildren(...rows.map((f) => h("tr", { class: "click", onclick: () => { location.hash = `#/run/${job.id}/file/${f.i}`; } },
      h("td", { class: "path", title: f.input, text: f.input }),
      h("td", { class: "r num", text: fmt.bytes(f.size) }),
      h("td", {}, fileStatusPill(f)),
      h("td", { class: "r num", text: f.status === "sanitized" ? fmt.n(f.patients) : "" }))));
    if (!rows.length) tbody.append(h("tr", {}, h("td", { colspan: "4", class: "empty", text: "No files match." })));
  }
  draw();
  body.append(h("div", { class: "toolbar" }, search, seg, sel, count),
    h("div", { class: "table-wrap" }, h("table", {},
      h("thead", {}, h("tr", {}, ["File", "Size", "Status", "Patients"].map((t, i) => h("th", { class: [1, 3].includes(i) ? "r" : null, text: t })))),
      tbody)));
  search.focus();
}

async function renderFile(job, body, c, i, token) {
  const [files, f] = await Promise.all([loadFiles(job, c), api(`/api/runs/${job.id}/files/${i}`)]);
  if (stale(token)) return;
  const prev = files[i - 1], next = files[i + 1];
  const nav = h("div", { class: "actions", style: { display: "flex", gap: "6px" } },
    h("a", { class: "btn sm", href: prev ? `#/run/${job.id}/file/${prev.i}` : null, "aria-disabled": !prev || null, title: "Previous file" }, icon("arrowL")),
    h("a", { class: "btn sm", href: next ? `#/run/${job.id}/file/${next.i}` : null, "aria-disabled": !next || null, title: "Next file" }, icon("arrowR")),
    f.output ? h("a", { class: "btn sm", href: `/api/runs/${job.id}/sanitized/${f.i}` }, icon("download"), "Download") : null);

  const render = (segs) => {
    const pre = h("pre", { class: "code" });
    for (const [op, text] of segs) pre.append(op === "eq" ? document.createTextNode(text) : h("span", { class: op, text }));
    return pre;
  };
  const d = f.diff;
  const leftBody = d && d.left.length ? render(d.left) : h("div", { class: "code-note", text:
    f.original_note === "deleted after the run" ? "The original was deleted after cleaning." :
    f.original_note ? `Cannot show the original: ${f.original_note}.` : "Nothing to show." });
  const rightBody = !f.output
    ? h("div", { class: "code-note" }, h("b", { text: "Held back: " }), reason(f.reason)[1])
    : d && d.right.length ? render(d.right) : h("div", { class: "code-note", text: f.sanitized_note ? `Cannot show: ${f.sanitized_note}.` : "Empty." });

  const recs = f.records_detail || [];
  const recBox = recs.length ? h("div", { class: "card", style: { marginTop: "18px" } },
    h("div", { class: "section-head" }, h("h2", { text: "Patients in this file" })),
    h("div", { class: "table-wrap", style: { boxShadow: "none", maxHeight: "320px" } }, h("table", {},
      h("thead", {}, h("tr", {}, h("th", { text: "Part of file" }), h("th", { text: "Patient code" }))),
      h("tbody", {}, recs.map((r) => h("tr", {}, h("td", { class: "mono", text: r.loc === "doc" ? "whole file" : r.loc }),
        h("td", {}, r.patient ? h("a", { class: "chip psn", href: `#/run/${job.id}/patients/${encodeURIComponent(r.patient)}`, text: r.patient }) : h("span", { class: "faint", text: "not matched" })))))))) : null;

  body.append(
    h("div", { class: "crumbs" }, h("a", { href: `#/run/${job.id}/files`, text: "Files" }), "/", h("span", { class: "mono", text: f.input })),
    h("div", { class: "split" },
      h("div", {}, h("h2", { class: "mono", style: { fontFamily: "var(--mono)", fontSize: "17px", wordBreak: "break-all" }, text: f.input }),
        h("div", { class: "fmeta" },
          fileStatusPill(f),
          h("span", {}, h("b", { text: "Size" }), fmt.bytes(f.size)),
          f.output ? h("span", {}, h("b", { text: "Patients" }), fmt.n(f.patients)) : null,
          d && d.changes !== null && d.changes !== undefined ? h("span", {}, h("b", { text: "Changes" }), fmt.n(d.changes)) : null)),
      nav),
    h("div", { class: "key", style: { margin: "0 0 12px" } },
      h("span", {}, h("i", { class: "d" }), "Removed"),
      h("span", {}, h("i", { class: "n" }), "Put in its place"),
      d && d.highlighted === false && f.output && !f.original_note ? h("span", { class: "faint", text: "File too big to highlight." }) : null),
    h("div", { class: "panes" },
      h("section", { class: "pane", "aria-label": "Before" },
        h("div", { class: "pane-head" }, h("span", { class: "t" }, icon("lock"), "Before"), h("span", { class: "p", text: "stays in the hospital" })),
        leftBody),
      h("section", { class: "pane", "aria-label": "After" },
        h("div", { class: "pane-head" }, h("span", { class: "t" }, icon("shield"), "After"), h("span", { class: "p", text: f.output ? "safe to share" : "not shared" })),
        rightBody)),
    recBox);
  syncScroll(body.querySelectorAll(".pane .code"));
}

function syncScroll(panes) {
  if (panes.length !== 2) return;
  let lock = false;
  const [a, b] = panes;
  const link = (src, dst) => src.addEventListener("scroll", () => {
    if (lock) return;
    lock = true;
    dst.scrollTop = src.scrollTop / Math.max(1, src.scrollHeight - src.clientHeight) * (dst.scrollHeight - dst.clientHeight);
    requestAnimationFrame(() => { lock = false; });
  });
  link(a, b); link(b, a);
}

// ---- patients
async function renderPatients(job, body, c, psn, token) {
  if (!c.patients) c.patients = await api(`/api/runs/${job.id}/patients`);
  if (stale(token)) return;
  const { patients, unlinked_records } = c.patients;
  const folders = job.summary.folders.map((f) => f.folder);
  if (!patients.length) { body.append(h("div", { class: "card empty", text: "No records were matched to a patient in this run." })); return; }
  const selected = patients.find((p) => p.pseudonym === psn) || patients[0];

  const search = h("input", { class: "input", type: "search", placeholder: "Find a patient code", "aria-label": "Find a patient code", style: { width: "100%", minWidth: 0 } });
  const list = h("div", { class: "pat-list" });
  function drawList() {
    const t = search.value.trim().toUpperCase();
    list.replaceChildren(...patients.filter((p) => !t || p.pseudonym.includes(t)).map((p) => tip.bind(
      h("a", { class: "pat-item" + (p === selected ? " on" : ""), href: `#/run/${job.id}/patients/${encodeURIComponent(p.pseudonym)}` },
        h("span", { class: "n", text: p.pseudonym }), h("span", { class: "c", text: fmt.plural(p.n_files, "file", "files") }),
        folders.length > 1 ? h("span", { class: "dots", "aria-hidden": "true" }, folders.map((f) => h("i", { class: p.folders.includes(f) ? "f" : "" }))) : null),
      () => [h("b", { text: p.pseudonym }), h("br"), "Found in: " + p.folders.join(", ")])));
  }
  search.addEventListener("input", drawList);
  drawList();

  const byFolder = {};
  for (const r of selected.records) (byFolder[r.folder || "?"] = byFolder[r.folder || "?"] || []).push(r);
  const detail = h("div", { class: "card" },
    h("p", { class: "eyebrow", text: "Patient code" }),
    h("h2", { class: "mono", style: { fontFamily: "var(--mono)", fontSize: "24px", fontWeight: 500 }, text: selected.pseudonym }),
    h("p", { class: "muted", text: `One person, found in ${fmt.plural(selected.n_files, "file", "files")} (${fmt.plural(selected.n_records, "record", "records")}). The real name never leaves the hospital.` }),
    h("ul", { class: "timeline" }, Object.keys(byFolder).sort().flatMap((fd) => byFolder[fd].map((r) =>
      h("li", {}, h("span", { class: "fd", text: fd === "(top level)" ? "" : fd }),
        r.i !== null ? h("a", { href: `#/run/${job.id}/file/${r.i}`, title: r.file, text: r.file.replace(/^sanitized\//, "") }) : h("span", { text: r.file }),
        h("span", { class: "loc", text: r.loc === "doc" ? "whole file" : r.loc }))))));

  body.append(
    h("div", { class: "callout", style: { marginBottom: "18px" } },
      h("b", { text: `${fmt.plural(patients.length, "patient", "patients")} found.` }), " Each has one code in every file.",
      unlinked_records ? ` ${fmt.plural(unlinked_records, "record", "records")} could not be matched with confidence, so they have no code. A missing match is safer than a wrong one.` : ""),
    h("div", { class: "pat" },
      h("div", { class: "card", style: { padding: 0 } }, h("div", { style: { padding: "12px" } }, search), list), detail));
}

// ---- privacy check (sample data only)
function renderPrivacy(job, body) {
  const ev = job.evaluation;
  const ck = ev.check || {};
  const at = ev.attack || {};

  if (ck.ok) {
    body.append(
      h("div", { class: "section-head" }, h("h2", { text: "Did anything leak?" }), h("p", { text: "Checked against the right answers for the sample data" })),
      h("div", { class: "kpis" },
        kpi("Personal details left", [fmt.n(ck.pii_leaked), h("small", { text: "of " + fmt.n(ck.pii_total) })], "lower is better", ck.pii_leaked === 0 ? "good" : "bad", ck.pii_leaked === 0 ? "check" : "alert"),
        kpi("Test markers found", [fmt.n(ck.canaries_found), h("small", { text: "of " + fmt.n(ck.canaries_total) })], "hidden on purpose, must be removed", ck.canaries_found === 0 ? "good" : "bad", ck.canaries_found === 0 ? "check" : "alert"),
        kpi("Medical values kept", fmt.pct(ck.medical_kept / ck.medical_total), `${fmt.n(ck.medical_kept)} of ${fmt.n(ck.medical_total)}, unchanged`),
        kpi("Patient matching", fmt.pct(ck.link_precision, 0), `correct; ${fmt.pct(ck.link_recall, 0)} found; ${fmt.n(ck.wrong_merges)} mixed up`, ck.wrong_merges === 0 ? "good" : "bad")),
      h("div", { class: "grid g2", style: { alignItems: "start" } },
        h("div", { class: "table-wrap" }, h("table", {},
          h("thead", {}, h("tr", {}, ["Type", "In the data", "Left"].map((t, i) => h("th", { class: i ? "r" : null, text: t })))),
          h("tbody", {}, ck.leak_types.slice().sort((a, b) => b.total - a.total).map((r) => h("tr", {},
            h("td", { text: typeName(r.type) }), h("td", { class: "r num", text: fmt.n(r.total) }),
            h("td", { class: "r" }, r.leaked === 0 ? pill("good", "0") : pill("bad", fmt.n(r.leaked)))))))),
        h("div", { class: "card" },
          h("h3", { text: "Left, by writing" }), chipsOf(ck.leak_by_language, SCRIPTS),
          h("h3", { text: "Left, by place in the file", style: { marginTop: "16px" } }), chipsOf(ck.leak_by_place, PLACES))));
  } else {
    body.append(h("div", { class: "callout bad", text: "This check is not available: " + (ck.error || "unknown error") }));
  }

  if (at.ok) {
    const rows = h("div", { class: "pair" }, (at.components || []).map((cp) => h("div", { class: "pair-row" },
      h("div", { class: "lbl", text: ATTACKS[cp.name] || cp.name }),
      h("div", { class: "pair-bars" },
        tip.bind(h("div", { class: "pair-bar raw" }, h("span", { class: "bar-track" }, h("span", { class: "bar-fill", style: { width: (cp.raw * 100) + "%" } })), h("span", { class: "val", text: fmt.pct(cp.raw) })),
          () => [h("b", { text: ATTACKS[cp.name] || cp.name }), h("br"), `Original files: ${fmt.pct(cp.raw, 2)}`]),
        tip.bind(h("div", { class: "pair-bar" }, h("span", { class: "bar-track" }, h("span", { class: "bar-fill", style: { width: (cp.ours * 100) + "%" } })), h("span", { class: "val", text: fmt.pct(cp.ours) })),
          () => [h("b", { text: ATTACKS[cp.name] || cp.name }), h("br"), `After de-Pulse: ${fmt.pct(cp.ours, 2)}`])))));
    body.append(h("div", { style: { marginTop: "26px" } },
      h("div", { class: "section-head" }, h("h2", { text: "Can someone find the real person?" }), h("p", { text: "A test attacker with a voter list and a few known facts" })),
      h("div", { class: "grid g3" },
        h("div", { class: "card" },
          h("div", { class: "legend" }, h("span", {}, h("i", { style: { background: "var(--s2)" } }), "Original files"), h("span", {}, h("i", { style: { background: "var(--s1)" } }), "After de-Pulse")),
          rows,
          h("p", { class: "foot-note", text: "How often each attack worked. Lower is better." })),
        h("div", { class: "stack" },
          kpi("Overall risk", fmt.pct(at.overall_risk, 1), "after de-Pulse; lower is better", at.overall_risk < 0.1 ? "good" : ""),
          h("div", { class: "card" },
            h("h3", { text: "Good to know" }),
            h("p", { class: "muted", style: { margin: 0, fontSize: "13px" }, text: "This is a practice test on made-up data. A real attacker will differ." }))))));
  } else if (at.error) {
    body.append(h("div", { class: "callout bad", style: { marginTop: "18px" }, text: "The attack test is not available: " + at.error }));
  }
}
function chipsOf(obj, names) {
  if (!obj) return h("p", { class: "faint", text: "n/a" });
  return h("div", { class: "chips" }, Object.entries(obj).map(([k, v]) => h("span", { class: "chip", text: `${names[k] || k}: ${v.toFixed(1)}%` })));
}

// ---- report
async function renderReport(job, body, token) {
  const text = await api(`/api/runs/${job.id}/report`);
  if (stale(token)) return;
  const item = (name, what) => [h("dt", { text: name }), h("dd", { style: { fontFamily: "var(--sans)" }, text: what })];
  body.append(h("div", { class: "grid g3", style: { alignItems: "start" } },
    h("div", { class: "card" },
      h("h2", { text: "What is in the download" }),
      h("dl", { class: "kv", style: { marginTop: "12px" } },
        item("sanitized/", "The clean files, in the same folders and formats."),
        item("report.json", "Counts for this run. No personal details."),
        item("records.jsonl", "Which patient code each record belongs to.")),
      h("p", { class: "hint", text: "Held-back files are not included. They stay locked on this computer." }),
      h("a", { class: "btn primary", style: { marginTop: "14px" }, href: `/api/runs/${job.id}/download` }, icon("download"), "Download clean files")),
    h("details", { class: "pane" },
      h("summary", { class: "pane-head", style: { cursor: "pointer" } }, h("span", { class: "t", text: "Show report.json" }), h("span", { class: "p", text: "for developers" })),
      h("pre", { class: "json", text: typeof text === "string" ? text : JSON.stringify(text, null, 2) }))));
}

// ------------------------------------------------------------------ policy
function policyRules(v) {
  // plain sentences built from the live values in config/policy.yaml
  const g = (path, dflt) => path.split(".").reduce((o, k) => (o && o[k] !== undefined ? o[k] : undefined), v) ?? dflt;
  const rules = [];
  rules.push(["Names and IDs", `Replaced by a patient code: PSN- and ${g("pseudonym.length", "?")} letters. Within a run, one patient has one code in every file.`]);
  rules.push(["Dates", `All dates of one patient move by the same secret number of days, between ${g("dates.shift_min_days", "?")} and ${g("dates.shift_max_days", "?")}, forward or back.`]);
  rules.push(["Birth dates", g("dob.mode") === "suppress" ? "Removed." : `Mode: ${g("dob.mode", "?")}.`]);
  const ladder = g("age.ladder", []);
  rules.push(["Ages", `Shown as ranges, usually ${Array.isArray(ladder) ? ladder.join(" or ") : ladder} years wide, and wider when a patient's illness is shared by few people. Ages ${g("age.top_code", "?")} and above become "${g("age.top_code", "?")}+".`]);
  rules.push(["Places", `House, locality, landmark, village and tehsil are removed. The ${g("location.keep_level", "district")} is kept, or only the ${g("location.fallback_level", "state")} when fewer than ${g("location.k_patients", "?")} similar patients share it.`]);
  rules.push(["PIN codes", `Only the first ${g("location.pin_prefix_digits", "?")} digits are kept.`]);
  if (g("rare_values.enabled", false)) rules.push(["Rare diagnoses", `Replaced by a broader group when ${g("rare_values.max_profiles_rare", "?")} or fewer patients share them.`]);
  rules.push(["Unsafe files", `Files over ${g("ingest.max_file_mb", "?")} MB, and files that cannot be read safely, are held back${g("quarantine.vault") === "encrypted" ? " and locked (encrypted)" : ""}.`]);
  return rules;
}

async function viewPolicy(token) {
  const p = await api("/api/policy");
  if (stale(token)) return;
  main().replaceChildren(
    pageHead("Settings", "Privacy policy", "The rules every run follows."),
    h("div", { class: "grid g3" },
      h("div", { class: "card" },
        h("ul", { class: "reasons" }, policyRules(p.values).map(([t, d]) => h("li", {}, h("b", { text: t }), h("span"), h("span", { class: "why", style: { color: "var(--ink-2)", fontSize: "13.5px" }, text: d }))))),
      h("div", { class: "stack" },
        h("div", { class: "card" }, h("h3", { text: "Change a rule" }),
          h("p", { class: "muted", style: { margin: 0, fontSize: "13px" } }, "Edit ", h("span", { class: "mono", text: p.path }), ". The next run uses the new values.")),
        h("details", { class: "pane" },
          h("summary", { class: "pane-head", style: { cursor: "pointer" } }, h("span", { class: "t", text: "Show the settings file" }), h("span", { class: "p", text: p.path })),
          h("pre", { class: "json", text: p.text })))));
}

// ------------------------------------------------------------------ about
function viewAbout() {
  const list = (items) => h("ol", { class: "passes" }, items.map(([k, t, d]) => h("li", {}, h("span", { class: "k", text: k }), h("div", {}, h("b", { text: t }), h("span", { text: d })))));
  main().replaceChildren(
    pageHead("How it works", h("h1", {}, "Why deleting names ", h("em", { text: "is not enough" })),
      "Hospital records mix languages and formats, and one patient shows up in many files. de-Pulse deals with all of it, on a normal computer, without the internet."),
    h("div", { class: "grid g2" },
      h("div", { class: "card" }, h("p", { class: "eyebrow", text: "The problem" }), list([
        ["i", "Many languages", "Notes mix English, Hindi and Hinglish."],
        ["ii", "Many formats", "Tables, JSON, FHIR and free-text notes."],
        ["iii", "One patient, many files", "The same person must get the same code everywhere."],
        ["iv", "Hidden clues", "Age, PIN code and a rare illness can point to one person."],
      ])),
      h("div", { class: "card" }, h("p", { class: "eyebrow", text: "The five steps" }), stepsList())),
    h("div", { class: "card", style: { marginTop: "18px" } }, h("p", { class: "eyebrow", text: "Built to be safe" }),
      h("ul", { class: "promise", style: { gridTemplateColumns: "1fr 1fr" } },
        ["No internet while it runs", "The secret key is never saved", "No hidden temporary copies",
         "Unsafe files are locked away", "Reports hold counts only", "This page works only on this computer"].map((t) => h("li", {}, icon("check"), t)))));
}

// ------------------------------------------------------------------ theme + boot
function applyTheme(t) {
  if (t) document.documentElement.dataset.theme = t;
  else delete document.documentElement.dataset.theme;
}
const currentTheme = () => document.documentElement.dataset.theme || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
applyTheme(localStorage.getItem("depulse-theme"));
document.addEventListener("DOMContentLoaded", async () => {
  $("#themeToggle").addEventListener("click", () => {
    const next = currentTheme() === "dark" ? "light" : "dark";
    localStorage.setItem("depulse-theme", next);
    applyTheme(next);
  });
  try { const info = await api("/api/info"); $("#version").textContent = "de-Pulse " + info.version; } catch (_) { /* server offline */ }
  if (!location.hash) {
    try { const runs = await api("/api/runs"); location.hash = runs.length ? "#/runs" : "#/new"; } catch (_) { location.hash = "#/new"; }
  }
  route();
});
window.addEventListener("hashchange", route);
