/* Viewer Kit 1.0.7 - shared behaviour of every project viewer under "3D Print" (Viewer Standard v1).
 * MASTER COPY: Mach-X/08-viewer/viewer/kit/kit.js. Never edit a project copy: edit the master, then run
 *   python3 Mach-X/08-viewer/sync_viewer_kit.py
 *
 * The kit owns what must be identical everywhere: the inspector tabs (names, order, deep links), the header
 * tools (screenshot, fullscreen, shortcut help), the keyboard shortcuts, the collapsible panel, the part
 * inspector markup and the check of the page against the standard. The project app owns its 3-D scene.
 *
 *   import { initKit } from "./kit/kit.js";
 *   const kit = initKit({ project, title, canvas, overlay, render, tabs, onTab, shortcuts });
 *   ...build the user interface...
 *   kit.ready();
 */
export const KIT_VERSION = "1.0.7";

/** Standard tabs, in the order they must appear. Project tabs may sit between them, after "Parts". */
export const CANON_TABS = [
  ["model", "Model"],
  ["parts", "Parts"],
  ["checks", "Checks"],
  ["print", "Print"],
  ["renders", "Renders"],
  ["sim", "Simulation"],
  ["checklist", "Checklist"],
];

export const KIT_TEXT = {
  inspector: "Engineering Inspector",
  hint: "Drag to orbit · Right-drag to pan · Scroll to zoom · Click a part for details · ? for shortcuts",
  headings: ["Camera view", "Color mode", "Look inside & overlays"],
  switches: { labels: "Part labels", xray: "X-ray", spin: "Turntable", "show-all-btn": "All parts visible" },
  explode: "Explode",
  section: "Section cut",
  noCut: "No cut",
  reset: "Reset view",
  firstColor: "Reference",
  emptyDetail: "Click any part in the 3-D model or in the list to inspect it.",
  mediaClose: "✕ Back to 3-D",
  exitPlate: "← Back to the assembly",
  back3d: "← Back to 3-D",
  titleSuffix: "· Engineering Viewer",
};

const REQUIRED = [
  "header .wordmark", "header .wordmark i", "header .wordmark b", "#hdr-summary", "header .hdr-actions",
  "#quick-labels", "#kit-shot", "#kit-full", "#kit-help", "header .hdr-actions a[download]",
  "main", "#stage", "#scene", "#overlay", "#callout-layer", ".stage-title", "#eyebrow", "#stage-title",
  "#dimension", "#inspect-hud", "#tip", "#stage-foot", "#view-label", "#media", "#media-close",
  "aside", ".aside-head", ".aside-head small", ".aside-head h2", "#collapse", "#controls", "nav#tabs",
  "#model", "#views", "#colors", "#explode", "#amount", "#section-sel", "#labels", "#xray", "#spin",
  "#show-all-btn", "#reset",
  "#parts", "#part-count", "#filter", "#part-filters", "#part-list", "#detail",
];

const CANON = new Map(CANON_TABS);
const CANON_ORDER = CANON_TABS.map(([id]) => id);
const TYPING = new Set(["INPUT", "TEXTAREA", "SELECT"]);

const $ = (sel) => document.querySelector(sel);
const text = (node) => (node ? node.textContent.replace(/\s+/g, " ").trim() : "");

function make(tag, props = {}, html = "") {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "class") node.className = v;
    else if (k === "dataset") Object.assign(node.dataset, v);
    else node.setAttribute(k, v);
  }
  if (html) node.innerHTML = html;
  return node;
}

function fire(node, type) {
  node.dispatchEvent(new Event(type, { bubbles: true }));
}

/**
 * A visible, blocking error on the stage. Use it for anything that leaves the viewer unusable (a data file
 * that did not load, a manifest of the wrong shape). Works before initKit.
 */
export function fatal(message) {
  const host = $("#stage") || document.body;
  let box = document.getElementById("kit-fatal");
  if (!box) {
    box = make("div", { id: "kit-fatal", role: "alert" });
    host.appendChild(box);
  }
  box.textContent = message;
  document.body.dataset.kit = "failed";
}

/**
 * A fact the page shows must come from the data: need(manifest.massprops.auw_kg, "massprops.auw_kg") returns
 * the value, or throws when it is missing, so a stale typed-in fallback can never stand in for it.
 */
export function need(value, name) {
  if (value === undefined || value === null || (typeof value === "number" && Number.isNaN(value))) {
    throw new Error(`the viewer data has no "${name}"`);
  }
  return value;
}

/**
 * Part labels must not cover each other. A viewer works out where each label wants to be and hands the list
 * to this function, which moves overlapping labels apart and keeps every one inside the stage.
 *   labels: [{ el, x, y }]  el: the label's element (already displayed), x, y: the centre it asks for, in stage px
 *   bounds: { x0, y0, x1, y1 }  the part of the stage labels may use
 * The same objects come back with x and y adjusted and w and h filled in. Labels are wide and low, so two that
 * overlap are parted up and down unless sideways is the shorter way. A label's size is measured once: a viewer
 * that changes a label's text has to make a new element for it.
 */
const labelSizes = new WeakMap();
export function spreadLabels(labels, bounds, gap = 4) {
  for (const b of labels) {
    let s = labelSizes.get(b.el);
    if (!s) {
      s = { w: b.el.offsetWidth, h: b.el.offsetHeight };
      if (s.w && s.h) labelSizes.set(b.el, s);
    }
    b.w = s.w;
    b.h = s.h;
  }
  const clamp = (b) => {
    b.x = Math.max(bounds.x0 + b.w / 2, Math.min(bounds.x1 - b.w / 2, b.x));
    b.y = Math.max(bounds.y0 + b.h / 2, Math.min(bounds.y1 - b.h / 2, b.y));
  };
  labels.forEach(clamp);
  for (let pass = 0; pass < 60; pass++) {
    let moved = false;
    for (let i = 0; i < labels.length; i++) {
      for (let j = i + 1; j < labels.length; j++) {
        const a = labels[i], b = labels[j];
        const ox = (a.w + b.w) / 2 + gap - Math.abs(a.x - b.x);
        const oy = (a.h + b.h) / 2 + gap - Math.abs(a.y - b.y);
        if (ox <= 0.01 || oy <= 0.01) continue;
        moved = true;
        if (oy <= ox) {
          const [up, down] = a.y <= b.y ? [a, b] : [b, a];
          up.y -= oy / 2;
          down.y += oy / 2;
        } else {
          const [left, right] = a.x <= b.x ? [a, b] : [b, a];
          left.x -= ox / 2;
          right.x += ox / 2;
        }
        clamp(a);
        clamp(b);
      }
    }
    if (!moved) break;
  }
  return labels;
}

// An error before kit.ready() means the page never came up: say so on the page, not only in the console.
// After kit.ready() an error is shown as a message on the stage: a control that silently does nothing is worse.
let started = false;
let notify = null;
function earlyError(what) {
  if (/ResizeObserver loop/.test(what)) return;                 // the browser's own notice about a late layout, not a fault
  if (started) {
    if (notify) notify(`Viewer error: ${what}`, 7000);
    return;
  }
  const hint = /WebGL/i.test(what)
    ? "The browser could not start 3-D graphics: close other 3-D tabs or switch hardware acceleration on, then reload the page."
    : "If a data file is missing or out of date, regenerate the viewer data with this project's make_viewer script, then reload the page.";
  fatal(`The viewer could not start: ${what}\n${hint}`);
}
window.addEventListener("error", (e) => earlyError(e.message || String(e.error)));
window.addEventListener("unhandledrejection", (e) => earlyError((e.reason && e.reason.message) || String(e.reason)));

/** The words of a switch: the label's own text without its checkbox. */
function switchText(input) {
  return text(input.closest("label"));
}

/**
 * @param {object} o
 * @param {string} o.project   short id, e.g. "mach-x" (file names, storage keys)
 * @param {string} o.title     display name, e.g. "Mach-X M2.1"
 * @param {HTMLCanvasElement|function():HTMLCanvasElement|null} o.canvas  the WebGL canvas (or a getter)
 * @param {HTMLCanvasElement} [o.overlay]  2-D overlay drawn over the canvas (leader lines)
 * @param {function():void} o.render       draws one frame now (needed for the screenshot)
 * @param {Array<string|[string,string]>} o.tabs  standard tab ids and [id, label] project tabs, in order
 * @param {function(string,string|null):void} [o.onTab]  called after a tab is shown (id, previous id)
 * @param {Array<{key:string,label:string,run:function():void}>} [o.shortcuts]  project shortcuts
 */
export function initKit(o) {
  if (!o || typeof o !== "object") throw new TypeError("initKit: an options object is required");
  for (const k of ["project", "title"]) {
    if (typeof o[k] !== "string" || !o[k]) throw new TypeError(`initKit: "${k}" must be a non-empty string`);
  }
  if (typeof o.render !== "function") throw new TypeError('initKit: "render" must be a function');
  if (!Array.isArray(o.tabs) || o.tabs.length < 2) throw new TypeError('initKit: "tabs" must list at least Model and Parts');
  const getCanvas = typeof o.canvas === "function" ? o.canvas : () => o.canvas;
  if (typeof o.canvas !== "function" && !(o.canvas instanceof HTMLCanvasElement)) {
    throw new TypeError('initKit: "canvas" must be the WebGL canvas or a function returning it');
  }
  if (window.__viewerKit) throw new Error("initKit: the kit is already initialised on this page");

  const mainEl = $("main");
  const stageEl = $("#stage");
  const tabsEl = $("nav#tabs");
  const actionsEl = $("header .hdr-actions");
  const collapseBtn = $("#collapse");
  const missingShell = Object.entries({ main: mainEl, "#stage": stageEl, "nav#tabs": tabsEl, "header .hdr-actions": actionsEl, "#collapse": collapseBtn })
    .filter(([, n]) => !n).map(([k]) => k);
  if (missingShell.length) throw new Error(`initKit: the page lacks ${missingShell.join(", ")}`);

  // ---------------------------------------------------------------- tabs
  const tabs = o.tabs.map((t) => {
    if (typeof t === "string") {
      if (!CANON.has(t)) throw new Error(`initKit: "${t}" is not a standard tab; pass [id, label] for a project tab`);
      return { id: t, label: CANON.get(t), canon: true };
    }
    if (!Array.isArray(t) || t.length !== 2) throw new TypeError("initKit: a project tab is [id, label]");
    if (CANON.has(t[0])) throw new Error(`initKit: "${t[0]}" is a standard tab; pass the id alone`);
    return { id: t[0], label: t[1], canon: false };
  });
  const seen = new Set();
  for (const t of tabs) {
    if (seen.has(t.id)) throw new Error(`initKit: tab "${t.id}" is listed twice`);
    seen.add(t.id);
    if (!document.getElementById(t.id)) throw new Error(`initKit: tab "${t.id}" has no <section id="${t.id}">`);
  }

  let activeTab = null;
  tabsEl.innerHTML = "";
  tabsEl.setAttribute("role", "tablist");
  tabs.forEach((t, i) => {
    const btn = make("button", { type: "button", role: "tab", id: `tab-btn-${t.id}`, "aria-controls": t.id, dataset: { tab: t.id }, title: i < 9 ? `${t.label} (key ${i + 1})` : t.label });
    btn.textContent = t.label;
    btn.onclick = () => showTab(t.id);
    tabsEl.appendChild(btn);
    t.btn = btn;
    const sec = document.getElementById(t.id);
    sec.setAttribute("role", "tabpanel");
    sec.setAttribute("aria-labelledby", btn.id);
  });
  if (tabs.length % 3 === 1) tabs[tabs.length - 1].btn.classList.add("tab-wide");

  function writeHash(id) {
    const params = new URLSearchParams(location.hash.replace(/^#/, ""));
    if (id === tabs[0].id) params.delete("tab");
    else params.set("tab", id);
    const h = params.toString();
    history.replaceState(null, "", h ? `#${h}` : location.pathname + location.search);
  }

  /** quiet: leave the address bar alone. The very first activation (prev === null) never calls onTab. */
  function showTab(id, { quiet = false } = {}) {
    const t = tabs.find((x) => x.id === id);
    if (!t) return false;
    const prev = activeTab;
    activeTab = id;
    for (const x of tabs) {
      const on = x.id === id;
      x.btn.classList.toggle("active", on);
      x.btn.setAttribute("aria-selected", String(on));
      document.getElementById(x.id).hidden = !on;
    }
    if (!quiet) writeHash(id);
    if (prev !== null && prev !== id && typeof o.onTab === "function") o.onTab(id, prev);
    return true;
  }

  function tabFromHash() {
    return new URLSearchParams(location.hash.replace(/^#/, "")).get("tab");
  }

  /** A small counter beside a tab's name, e.g. checklist progress "12/40"; an empty string removes it. */
  function setTabBadge(id, words) {
    const t = tabs.find((x) => x.id === id);
    if (!t) throw new Error(`kit.setTabBadge: there is no tab "${id}"`);
    let badge = t.btn.querySelector("small.kit-badge");
    if (!words) { if (badge) badge.remove(); return; }
    if (!badge) {
      badge = make("small", { class: "kit-badge" });
      t.btn.appendChild(badge);
    }
    badge.textContent = words;
  }

  showTab(tabs[0].id, { quiet: true });

  // ---------------------------------------------------------------- header tools
  const quick = $("#quick-labels");
  const tool = (id, label, title, run) => {
    const b = make("button", { type: "button", id, class: "hdr-btn kit-tool", title, "aria-label": title });
    b.textContent = label;
    b.onclick = run;
    return b;
  };
  const shotBtn = tool("kit-shot", "PNG", "Save a PNG screenshot of the 3-D view (P)", () => screenshot());
  const fullBtn = tool("kit-full", "⛶", "Fullscreen (F)", () => toggleFullscreen());
  const helpBtn = tool("kit-help", "?", "Keyboard shortcuts (?)", () => toggleHelp());
  const anchor = quick && quick.parentElement === actionsEl ? quick.nextSibling : actionsEl.firstChild;
  for (const b of [shotBtn, fullBtn, helpBtn]) actionsEl.insertBefore(b, anchor);

  // ---------------------------------------------------------------- toast
  let toastEl = null;
  let toastTimer = 0;
  function toast(msg, ms = 2200) {
    if (!toastEl) {
      toastEl = make("div", { id: "kit-toast", role: "status", "aria-live": "polite" });
      stageEl.appendChild(toastEl);
    }
    toastEl.textContent = msg;
    toastEl.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { toastEl.hidden = true; }, ms);
  }

  notify = toast;

  // ---------------------------------------------------------------- collapsible panel
  function setCollapsed(on) {
    mainEl.classList.toggle("collapsed", on);
    collapseBtn.textContent = on ? "Show" : "Hide";
    collapseBtn.setAttribute("aria-expanded", String(!on));
    collapseBtn.title = on ? "Show the inspector panel (H)" : "Hide the inspector panel (H)";
    setTimeout(() => window.dispatchEvent(new Event("resize")), 30);
  }
  collapseBtn.onclick = () => setCollapsed(!mainEl.classList.contains("collapsed"));
  setCollapsed(false);

  // ---------------------------------------------------------------- fullscreen
  function toggleFullscreen() {
    if (document.fullscreenElement) document.exitFullscreen();
    else document.documentElement.requestFullscreen().catch((err) => toast(`Fullscreen is not available: ${err.message}`));
  }
  document.addEventListener("fullscreenchange", () => fullBtn.classList.toggle("active", Boolean(document.fullscreenElement)));

  // ---------------------------------------------------------------- screenshot
  function stamp() {
    const d = new Date();
    const p = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}${p(d.getMonth() + 1)}${p(d.getDate())}-${p(d.getHours())}${p(d.getMinutes())}${p(d.getSeconds())}`;
  }

  /** Draws the stage as seen (background, 3-D frame, leader lines, labels, title block) on a new canvas. */
  function composeShot() {
    const canvas = getCanvas();
    if (!canvas || canvas.hidden || !canvas.width || !canvas.height || !canvas.isConnected) return null;
    o.render();
    const w = canvas.width;
    const h = canvas.height;
    const box = canvas.getBoundingClientRect();
    const k = w / Math.max(1, box.width);
    const out = make("canvas");
    out.width = w;
    out.height = h;
    const ctx = out.getContext("2d");
    const bg = ctx.createRadialGradient(w * 0.45, h * 0.42, 0, w * 0.45, h * 0.42, Math.hypot(w, h) * 0.62);
    bg.addColorStop(0, "#1d2636");
    bg.addColorStop(1, "#0b0f16");
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, w, h);
    ctx.drawImage(canvas, 0, 0);
    if (o.overlay && !o.overlay.hidden && o.overlay.width && o.overlay.height) ctx.drawImage(o.overlay, 0, 0, w, h);

    const font = (px, weight = 600) => `${weight} ${Math.round(px * k)}px system-ui, -apple-system, "Segoe UI", sans-serif`;
    ctx.textBaseline = "middle";
    for (const pill of document.querySelectorAll("#callout-layer .callout-pill")) {
      const r = pill.getBoundingClientRect();
      if (!r.width || getComputedStyle(pill).display === "none") continue;
      const label = text(pill.firstElementChild || pill);
      ctx.font = font(10.5);
      const tw = ctx.measureText(label).width + 14 * k;
      const th = 18 * k;
      const cx = (r.left + r.width / 2 - box.left) * k;
      const cy = (r.top + r.height / 2 - box.top) * k;
      ctx.fillStyle = "rgba(12, 16, 23, 0.86)";
      ctx.strokeStyle = pill.classList.contains("active") ? "#f04d10" : "rgba(147, 163, 186, 0.42)";
      ctx.lineWidth = k;
      ctx.beginPath();
      ctx.roundRect(cx - tw / 2, cy - th / 2, tw, th, th / 2);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = "#edf3fc";
      ctx.textAlign = "center";
      ctx.fillText(label, cx, cy);
    }
    ctx.textAlign = "left";
    ctx.textBaseline = "alphabetic";
    ctx.fillStyle = "#f04d10";
    ctx.font = font(10, 700);
    ctx.fillText(text($("#eyebrow")), 18 * k, 26 * k);
    ctx.fillStyle = "#ecf1f8";
    ctx.font = font(19, 700);
    ctx.fillText(text($("#stage-title")), 18 * k, 50 * k);
    ctx.fillStyle = "#93a3ba";
    ctx.font = font(11, 500);
    ctx.fillText(text($("#dimension")), 18 * k, 70 * k);
    ctx.fillText(`${text($("#view-label"))} · ${o.title} · ${new Date().toISOString().slice(0, 10)}`, 18 * k, h - 14 * k);
    return out;
  }

  function screenshot() {
    requestAnimationFrame(() => {
      const out = composeShot();
      if (!out) { toast("There is no 3-D view to capture here"); return; }
      const view = text($("#view-label")).toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "view";
      const name = `${o.project}_${view}_${stamp()}.png`;
      out.toBlob((blob) => {
        if (!blob) { toast("The screenshot could not be encoded"); return; }
        const a = make("a", { href: URL.createObjectURL(blob), download: name });
        document.body.appendChild(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(a.href), 4000);
        toast(`Saved ${name}`);
      }, "image/png");
    });
  }

  // ---------------------------------------------------------------- keyboard shortcuts and their help
  // [ and ] continue from the view last chosen, whether a key or the mouse chose it.
  let viewBtn = null;
  document.addEventListener("click", (e) => {
    const b = e.target instanceof Element ? e.target.closest("#views button") : null;
    if (b) viewBtn = b;
  }, true);
  const control = (id) => {
    const n = document.getElementById(id);
    if (!n || n.disabled) { toast("Not available in this view"); return null; }
    return n;
  };
  const flip = (id) => {
    const n = control(id);
    if (!n) return;
    n.checked = !n.checked;
    fire(n, "change");
  };
  const cycleView = (step) => {
    const btns = [...document.querySelectorAll("#views button")].filter((b) => !b.disabled);
    if (!btns.length) return;
    // Before any view was chosen the camera is in the first view's place.
    const at = Math.max(0, btns.indexOf(viewBtn));
    btns[(at + step + btns.length) % btns.length].click();
  };
  const KEYS = [
    { key: "?", label: "Show or hide this help", run: () => toggleHelp() },
    { key: "1–9", label: "Open inspector tab 1–9", run: null },
    { key: "[ ]", label: "Previous / next camera view", run: null },
    { key: "L", label: "Part labels on / off", run: () => { const n = control("quick-labels"); if (n) n.click(); } },
    { key: "X", label: "X-ray on / off", run: () => flip("xray") },
    { key: "C", label: "Next section cut", run: () => {
      const n = control("section-sel");
      if (!n) return;
      n.selectedIndex = (n.selectedIndex + 1) % n.options.length;
      fire(n, "change");
      toast(`${KIT_TEXT.section}: ${text(n.options[n.selectedIndex])}`, 1400);
    } },
    { key: "E", label: "Explode in / out", run: () => {
      const n = control("explode");
      if (!n) return;
      n.value = Number(n.value) > Number(n.min || 0) ? n.min || "0" : n.max || "100";
      fire(n, "input");
    } },
    { key: "T", label: "Turntable on / off", run: () => flip("spin") },
    { key: "A", label: "Show all parts again", run: () => {
      const n = control("show-all-btn");
      if (!n) return;
      n.checked = true;
      fire(n, "change");
    } },
    { key: "R", label: "Reset the view", run: () => { const n = control("reset"); if (n) n.click(); } },
    { key: "H", label: "Hide / show the inspector panel", run: () => collapseBtn.click() },
    { key: "F", label: "Fullscreen", run: () => toggleFullscreen() },
    { key: "P", label: "Save a PNG screenshot", run: () => screenshot() },
    { key: "Esc", label: "Close an overlay, then clear the selection", run: null },
  ];
  const extra = (o.shortcuts || []).map((s) => {
    if (!s || typeof s.key !== "string" || s.key.length !== 1 || typeof s.run !== "function" || !s.label) {
      throw new TypeError("initKit: a project shortcut is { key: one character, label, run() }");
    }
    const key = s.key.toUpperCase();
    if (KEYS.some((x) => x.key === key) || /[0-9\[\]?]/.test(key)) throw new Error(`initKit: the key "${key}" belongs to the standard`);
    return { key, label: s.label, run: s.run };
  });

  let helpEl = null;
  function toggleHelp(force) {
    const open = force === undefined ? !helpEl || helpEl.hidden : force;
    if (open && !helpEl) {
      const row = (s) => `<div><span class="kit-keycap">${s.key.split(" ").map((c) => `<span class="kit-kbd">${c}</span>`).join("")}</span><span>${s.label}</span></div>`;
      helpEl = make("div", { id: "kit-help-overlay", role: "dialog", "aria-modal": "true", "aria-label": "Viewer shortcuts" }, `
        <div id="kit-help-card">
          <header><h2>${o.title} · viewer shortcuts</h2><button type="button" class="hud-btn primary" id="kit-help-close">✕ Close</button></header>
          <h3>Mouse</h3>
          <div class="kit-keys">
            <div><span class="kit-keycap"><span class="kit-kbd">Drag</span></span><span>Orbit</span></div>
            <div><span class="kit-keycap"><span class="kit-kbd">Right</span></span><span>Pan (right-drag)</span></div>
            <div><span class="kit-keycap"><span class="kit-kbd">Wheel</span></span><span>Zoom</span></div>
            <div><span class="kit-keycap"><span class="kit-kbd">Click</span></span><span>Inspect a part or a label</span></div>
          </div>
          <h3>Keyboard</h3>
          <div class="kit-keys">${KEYS.map(row).join("")}</div>
          ${extra.length ? `<h3>${o.title}</h3><div class="kit-keys">${extra.map(row).join("")}</div>` : ""}
          <div id="kit-help-foot" class="muted">Viewer Standard v1 · kit ${KIT_VERSION} · link to a tab with <code>#tab=${tabs[Math.min(1, tabs.length - 1)].id}</code></div>
        </div>`);
      helpEl.addEventListener("click", (e) => { if (e.target === helpEl) toggleHelp(false); });
      document.body.appendChild(helpEl);
      helpEl.querySelector("#kit-help-close").onclick = () => toggleHelp(false);
    }
    if (helpEl) helpEl.hidden = !open;
    helpBtn.classList.toggle("active", open);
    if (open) helpEl.querySelector("#kit-help-close").focus();
  }

  window.addEventListener("keydown", (e) => {
    if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey) return;
    const helpOpen = helpEl && !helpEl.hidden;
    if (e.key === "Escape") {
      if (helpOpen) { toggleHelp(false); e.stopImmediatePropagation(); e.preventDefault(); }
      return;
    }
    const a = document.activeElement;
    if (a && (TYPING.has(a.tagName) && !(a.tagName === "INPUT" && ["checkbox", "range", "radio", "button"].includes(a.type)) || a.isContentEditable)) return;
    let run = null;
    if (e.key === "?" || e.key === "/") run = () => toggleHelp();
    else if (helpOpen) return;
    else if (/^[1-9]$/.test(e.key)) { const t = tabs[Number(e.key) - 1]; if (t) run = () => showTab(t.id); }
    else if (e.key === "[") run = () => cycleView(-1);
    else if (e.key === "]") run = () => cycleView(1);
    else if (e.key.length === 1) {
      const key = e.key.toUpperCase();
      const s = KEYS.find((x) => x.key === key && x.run) || extra.find((x) => x.key === key);
      if (s) run = s.run;
    }
    if (run) { e.preventDefault(); run(); }
  }, true);

  // ---------------------------------------------------------------- part inspector (HUD on the stage + card in "Parts")
  /**
   * Shows one part in the stage HUD and in the "Parts" card, or clears both with inspector(null).
   * Strings are trusted HTML from the project's own manifest.
   * @param {null|{name:string, sub?:string, pill?:[string,string], rows?:Array<[string,string]>, note?:string,
   *   isolated?:boolean, canHide?:boolean, canBed?:boolean, downloads?:Array<[string,string]>,
   *   extra?:Array<{act:string,label:string}>, onAction:function(string):void}} p
   */
  function inspector(p) {
    const hud = $("#inspect-hud");
    const detail = $("#detail");
    if (!p) {
      if (hud) hud.hidden = true;
      if (detail) detail.textContent = KIT_TEXT.emptyDetail;
      return;
    }
    if (typeof p.onAction !== "function") throw new TypeError("kit.inspector: onAction is required");
    const btns = [];
    if (p.isolated !== undefined) btns.push(`<button type="button" class="hud-btn" data-act="isolate">${p.isolated ? "Show All" : "Isolate"}</button>`);
    if (p.canHide) btns.push('<button type="button" class="hud-btn" data-act="hide">Hide Part</button>');
    if (p.canBed) btns.push('<button type="button" class="hud-btn primary" data-act="bed">View on Print Bed</button>');
    for (const x of p.extra || []) btns.push(`<button type="button" class="hud-btn" data-act="${x.act}">${x.label}</button>`);
    for (const [label, href] of p.downloads || []) if (href) btns.push(`<a class="hud-btn" href="${href}" download>${label}</a>`);
    btns.push('<button type="button" class="hud-btn" data-act="close" title="Close (Esc)">✕</button>');
    const html = `
      <div class="hud-top">
        <div><strong>${p.name}</strong>${p.sub ? `<div class="muted">${p.sub}</div>` : ""}</div>
        ${p.pill ? `<span class="pill ${p.pill[1] || ""}">${p.pill[0]}</span>` : ""}
      </div>
      ${(p.rows || []).length ? `<div class="hud-grid">${p.rows.map(([a, b]) => `<span>${a}</span><span>${b}</span>`).join("")}</div>` : ""}
      ${p.note ? `<div class="muted">${p.note}</div>` : ""}
      <div class="hud-actions">${btns.join("")}</div>`;
    for (const root of [hud, detail]) {
      if (!root) continue;
      root.innerHTML = html;
      root.querySelectorAll("[data-act]").forEach((b) => { b.onclick = () => p.onAction(b.dataset.act); });
    }
    if (hud) hud.hidden = false;
  }

  // ---------------------------------------------------------------- the standard, checked on the live page
  function audit() {
    const bad = [];
    for (const sel of REQUIRED) {
      const n = document.querySelectorAll(sel).length;
      if (n === 0) bad.push(`missing ${sel}`);
      else if (sel.startsWith("#") && !sel.includes(" ") && n > 1) bad.push(`duplicate ${sel}`);
    }
    const canvas = getCanvas();
    if (canvas && !$("#scene")?.contains(canvas)) bad.push("the WebGL canvas is not inside #scene");
    if (!document.title.endsWith(KIT_TEXT.titleSuffix)) bad.push(`document.title must end with "${KIT_TEXT.titleSuffix}"`);
    if (!stageEl.getAttribute("aria-label")) bad.push("#stage needs an aria-label");
    if (text($(".aside-head h2")) !== KIT_TEXT.inspector) bad.push(`.aside-head h2 must read "${KIT_TEXT.inspector}"`);
    if (!/^Labels: (ON|OFF)$/.test(text(quick))) bad.push('#quick-labels must read "Labels: ON" or "Labels: OFF"');
    const kids = [...actionsEl.children].map((n) => n.id || n.tagName.toLowerCase());
    const order = ["quick-labels", "kit-shot", "kit-full", "kit-help"].map((id) => kids.indexOf(id));
    if (order.some((i, n) => i < 0 || (n > 0 && i !== order[n - 1] + 1))) bad.push("header tools must be: Labels, PNG, fullscreen, help, in a row");

    const ids = tabs.map((t) => t.id);
    if (ids[0] !== "model" || ids[1] !== "parts") bad.push('the first two tabs must be "model" and "parts"');
    const canonSeq = ids.filter((id) => CANON.has(id)).map((id) => CANON_ORDER.indexOf(id));
    if (canonSeq.some((v, i) => i > 0 && v < canonSeq[i - 1])) bad.push(`standard tabs are out of order (${CANON_ORDER.join(", ")})`);
    const shown = [...tabsEl.querySelectorAll("button")].map((b) => `${b.dataset.tab}=${text(b.firstChild)}`).join("|");
    if (shown !== tabs.map((t) => `${t.id}=${t.label}`).join("|")) bad.push("nav#tabs was changed after initKit");

    const heads = [...document.querySelectorAll("#model h3")].map(text);
    let at = -1;
    for (const want of KIT_TEXT.headings) {
      const i = heads.indexOf(want, at + 1);
      if (i < 0) bad.push(`#model needs the heading "${want}" (in the standard order)`);
      else at = i;
    }
    for (const [id, want] of Object.entries(KIT_TEXT.switches)) {
      const n = document.getElementById(id);
      if (!n) continue;
      if (n.type !== "checkbox") bad.push(`#${id} must be a checkbox`);
      else if (switchText(n) !== want) bad.push(`the #${id} switch must read "${want}" (it reads "${switchText(n)}")`);
    }
    const ex = document.getElementById("explode");
    if (ex) {
      if (ex.type !== "range" || ex.min !== "0" || ex.max !== "100") bad.push("#explode must be a 0–100 range");
      const lab = ex.closest("label");
      if (!lab || !text(lab).startsWith(KIT_TEXT.explode)) bad.push(`the #explode label must start with "${KIT_TEXT.explode}"`);
      if (!/^\d+%$/.test(text($("#amount")))) bad.push('#amount must show a percentage such as "0%"');
    }
    const sec = document.getElementById("section-sel");
    if (sec) {
      if (sec.tagName !== "SELECT") bad.push("#section-sel must be a <select>");
      else {
        if (sec.options.length < 2) bad.push("#section-sel needs at least one cut besides “No cut”");
        if (!sec.options.length || sec.options[0].value !== "none" || text(sec.options[0]) !== KIT_TEXT.noCut) bad.push(`the first #section-sel option must be value "none", text "${KIT_TEXT.noCut}"`);
        const lab = sec.closest("label");
        if (!lab || !text(lab).startsWith(KIT_TEXT.section)) bad.push(`the #section-sel label must start with "${KIT_TEXT.section}"`);
      }
    }
    if (text($("#reset")) !== KIT_TEXT.reset) bad.push(`#reset must read "${KIT_TEXT.reset}"`);
    const viewBtns = document.querySelectorAll("#views button").length;
    if (viewBtns < 3) bad.push(`#views needs at least 3 camera views (it has ${viewBtns})`);
    const colorBtns = [...document.querySelectorAll("#colors button")];
    if (colorBtns.length < 2) bad.push(`#colors needs at least 2 color modes (it has ${colorBtns.length})`);
    else if (text(colorBtns[0]) !== KIT_TEXT.firstColor) bad.push(`the first color mode must read "${KIT_TEXT.firstColor}"`);
    const partsHead = text($("#parts h3"));
    if (!/^Parts \(\d+\)$/.test(partsHead)) bad.push(`the first #parts heading must read "Parts (N)" (it reads "${partsHead}")`);
    if (!document.querySelector("#part-list .item-btn")) bad.push("#part-list has no .item-btn");
    if (!/^[1-9]\d*$/.test(text($("#part-count")))) bad.push("#part-count must be a positive integer");
    return bad;
  }

  const api = {
    version: KIT_VERSION,
    project: o.project,
    title: o.title,
    tabs: tabs.map((t) => ({ id: t.id, label: t.label, canon: t.canon })),
    get activeTab() { return activeTab; },
    showTab,
    setTabBadge,
    toast,
    inspector,
    screenshot,
    composeShot,
    toggleHelp,
    setCollapsed,
    audit,
    deviations: null,
    isReady: false,
    /** Call once the user interface is built: applies the standard hint and the #tab link, checks the page. */
    ready() {
      if (document.body.dataset.kit === "failed") return api;      // an error is already on the stage: do not hide it
      const hint = $("#stage-foot span:last-child");
      if (hint && hint.id !== "view-label") hint.textContent = KIT_TEXT.hint;
      const say = (sel, words) => document.querySelectorAll(sel).forEach((n) => { n.textContent = words; });
      say("#media-close", KIT_TEXT.mediaClose);
      say("#exit-plate", KIT_TEXT.exitPlate);
      say('button[id^="back-3d"]', KIT_TEXT.back3d);
      api.deviations = audit();
      if (api.deviations.length) {
        console.warn(`[viewer-kit] ${o.project}: ${api.deviations.length} deviation(s) from Viewer Standard v1\n - ${api.deviations.join("\n - ")}`);
        const banner = make("div", { id: "kit-contract", role: "alert" });
        banner.textContent = `This viewer deviates from Viewer Standard v1 (kit ${KIT_VERSION}):\n• ${api.deviations.join("\n• ")}`;
        stageEl.appendChild(banner);
      }
      const want = tabFromHash();
      if (want && !showTab(want, { quiet: true })) toast(`There is no tab "${want}" in this viewer`);
      window.addEventListener("hashchange", () => {
        const id = tabFromHash() || tabs[0].id;
        if (id !== activeTab) showTab(id, { quiet: true });
      });
      api.isReady = true;
      started = true;
      document.body.dataset.kit = "ready";
      return api;
    },
  };
  window.__viewerKit = api;
  return api;
}
