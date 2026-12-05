import * as THREE from "three";
import { OrbitControls } from "three/addons/OrbitControls.js";
import { STLLoader } from "three/addons/STLLoader.js";
import { initKit, fatal, need } from "./kit/kit.js";

const REGENERATE = "python3 04-viewer/make_viewer.py";
const SCHEMA = 2;

const $ = (id) => document.getElementById(id);
const stageEl = $("scene");
const overlayEl = $("overlay");
const octx = overlayEl.getContext("2d");
const calloutLayer = $("callout-layer");
const tipEl = $("tip");
const plateBanner = $("plate-banner");
const plateBannerText = $("plate-banner-text");
const plateDownload = $("plate-download");
const mediaEl = $("media");
const docEl = $("doc");
const captionEl = $("caption");

// Everything is in millimetres, in the frame coordinates of the master file (Z up, Y = 0 at the front face)
const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
renderer.localClippingEnabled = true;
stageEl.appendChild(renderer.domElement);

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(36, 1, 2, 40000);
camera.up.set(0, 0, 1);
camera.position.set(1400, -1400, 1200);

const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;

// The machine is black on a dark stage: a bright sky and ground keep its unlit faces readable
scene.add(new THREE.HemisphereLight(0xffffff, 0xb2bdcc, 2.1));
const key = new THREE.DirectionalLight(0xffffff, 2.4);
key.position.set(-400, -500, 800);
scene.add(key);
const rim = new THREE.DirectionalLight(0x9ec5ff, 1.0);
rim.position.set(1100, 1400, 300);
scene.add(rim);

const clipPlane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);
const rootGroup = new THREE.Group();
scene.add(rootGroup);

// Print bed scene (shown instead of the assembly)
const bedGroup = new THREE.Group();
bedGroup.visible = false;
scene.add(bedGroup);

// How a group or a part is made: words, pill class of the kit, colour in "Printed / bought" mode
const KINDS = {
  frame: { word: "Frame", pill: "price", color: 0x9aa7b8 },
  printed: { word: "Printed", pill: "buy", color: 0xf04d10 },
  bought: { word: "Bought", pill: "info", color: 0x228be6 },
  own: { word: "Print-ready", pill: "pass", color: 0xe55341 },
};
const COLOR_MODES = [["reference", "Reference"], ["kind", "Printed / bought"], ["group", "By group"]];
// "By group": one clearly different colour per group, repeated if a model ever has more groups than colours
const GROUP_COLORS = [0x4e79a7, 0xf28e2b, 0xe15759, 0xbab0ac, 0x76b7b2, 0x59a14f, 0xedc948, 0xb07aa1, 0xff9da7, 0x9c755f];
const SEVERITY_PILL = { BLOCKER: "fs", HIGH: "hold", MEDIUM: "info", LOW: "price" };
const STATE_PILL = { FIXED: ["FIXED", "pass"], "OWNER ACTION": ["OWNER", "buy"] };
const STATUS_PILL = { PASS: "pass", FAIL: "fail", SKIP: "hold" };
const MATERIAL_PILL = { "ASA / ABS": "hold", TPU: "info" };
const PART_COLOR = 0xe55341;

// The fields this page reads. "name[]" is a list whose every entry needs the fields. A part's `place` is not
// listed: it is null for a part that has no place in the machine.
const FIELDS = {
  "": ["generator", "generated", "project", "machine", "assembly", "assemblySTL", "materials", "source", "bounds_mm", "groups", "callouts", "views",
    "sections", "parts", "print_density_g_cm3", "printers", "upstream", "bom", "documents", "premortem", "gate"],
  project: ["name", "version", "printer", "toolchanger", "status", "built"],
  machine: ["frame_mm", "y_extension_mm", "tophat_mm", "height_mm", "bed_mm", "bed_origin_mm", "tools", "dock_xs_mm", "dock_xs_klipper_mm", "crossbar",
    "travel_mm", "print_volume", "dock_zone"],
  "machine.crossbar": ["length_mm", "z_mm", "in_front_mm"],
  "machine.print_volume": ["size_mm", "box_mm"],
  "machine.dock_zone": ["y_mm", "box_mm"],
  "groups[]": ["id", "label", "kind", "material", "shell", "explode", "contents", "triangles", "bbox_mm", "size_mm"],
  "callouts[]": ["id", "group", "label", "anchor_mm", "below"],
  "views[]": ["id", "label", "dir", "box_mm", "whole"],
  "sections[]": ["id", "label", "normal", "constant"],
  "parts[]": ["id", "label", "url", "file", "source", "qty", "material", "settings", "purpose", "triangles", "bbox_mm", "size_mm", "volume_cm3", "mass_solid_g"],
  "printers[]": ["id", "name", "volume_mm", "gate", "note"],
  upstream: ["fetch", "files", "pieces", "groups", "largest", "parts", "also"],
  "upstream.parts[]": ["group", "file", "path", "repo", "commit", "link", "qty", "material", "purpose", "note", "size_mm", "bytes", "sha256"],
  "upstream.also[]": ["repo", "note", "link"],
  bom: ["xlsx", "csv", "lines", "total_usd"],
  "documents[]": ["label", "url"],
  premortem: ["file", "date", "title", "verdict", "counts", "findings", "results", "order", "left_open"],
  "premortem.counts": ["total", "severity", "fixed", "owner_action", "fixed_with_owner_step"],
  "premortem.findings[]": ["id", "severity", "section", "finding", "evidence", "status", "state", "owner"],
  "premortem.results[]": ["check", "before", "after"],
  "premortem.order[]": ["step", "text", "findings"],
  gate: ["command", "ran", "seconds", "python", "passed", "failed", "total", "skipped", "stale", "sections", "checks"],
  "gate.checks[]": ["id", "name", "status"],
};
const NOT_EMPTY = ["groups", "callouts", "views", "sections", "parts", "printers", "upstream.parts", "premortem.findings", "gate.checks"];

const loader = new STLLoader();
const geoCache = new Map();

let manifest = null;
let kit = null;
const records = [];
const groupById = new Map();
const partById = new Map();
const hiddenParts = new Set();
const hiddenCallouts = new Set();
const callouts = [];
let bedCallouts = [];
let colorMode = "reference";
let selectedName = null;
let isolatedName = null;
let explodeAmt = 0;
let xrayOn = false;
let sectionKey = "none";
let labelsOn = true;
let currentView = null;
let assemblyView = null;
let cameraFree = false;
let bedSpec = null;
let bedBox = null;
let bedToken = 0;
let printerId = null;
let partFilterKind = "all";
let gateFilter = "all";
let findingFilter = "all";
let findingStep = null;
let activeFinding = null;
let upstreamFilter = "all";
let activeUpstream = null;
let docToken = 0;
let volumeBox = null;
let dockZoneBox = null;
let placeMarker = null;
let assemblyGrid = null;

const esc = (s) => String(s).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const mm = (v) => String(Number(Number(v).toFixed(1))).replace("-", "−");
const dims = (a) => a.map(mm).join(" × ");
const brief = (s, n = 128) => {
  const plain = s.replace(/[`*]/g, "");
  return plain.length > n ? `${plain.slice(0, n).replace(/\s+\S*$/, "")}…` : plain;
};

async function load(url, what) {
  let res;
  try {
    res = await fetch(url, { cache: "no-store" });
  } catch (err) {
    throw new Error(`${what} did not load (${url}: ${err.message}). Start the viewer with python3 04-viewer/serve_viewer.py.`);
  }
  if (!res.ok) throw new Error(`${what} did not load (${url}: HTTP ${res.status}). Run ${REGENERATE}.`);
  return res.text();
}

function checkManifest(m) {
  if (m.schema !== SCHEMA) {
    throw new Error(`manifest.json has ${m.schema ? `layout ${m.schema}` : "the layout of the old viewer"}, this page reads layout ${SCHEMA}. Run ${REGENERATE}.`);
  }
  if (!m.gate) throw new Error(`manifest.json holds no gate result. Run ${REGENERATE} (it runs 05_Tools/gate.py).`);
  const at = (path) => path.split(".").reduce((o, k) => (o == null ? o : o[k]), m);
  for (const [path, keys] of Object.entries(FIELDS)) {
    const list = path.endsWith("[]");
    const name = list ? path.slice(0, -2) : path;
    const node = name ? need(at(name), name) : m;
    if (list !== Array.isArray(node)) throw new Error(`the viewer data has a wrong "${name}". Run ${REGENERATE}.`);
    (list ? node : [node]).forEach((item, i) => {
      for (const k of keys) need(item == null ? item : item[k], `${list ? `${name}[${i}]` : name}${name ? "." : ""}${k}`);
    });
  }
  for (const path of NOT_EMPTY) if (!at(path).length) throw new Error(`the viewer data has an empty "${path}". Run ${REGENERATE}.`);
}

/** Triangles of each `usemtl` group of a triangulated OBJ, as flat x, y, z lists. */
function parseObj(text) {
  const vertices = [];
  const groups = new Map();
  let current = null;
  text.split("\n").forEach((line, n) => {
    const f = line.trim().split(/\s+/);
    if (f[0] === "v") vertices.push(Number(f[1]), Number(f[2]), Number(f[3]));
    else if (f[0] === "usemtl") {
      current = f[1];
      if (!groups.has(current)) groups.set(current, []);
    } else if (f[0] === "f") {
      const corners = f.slice(1).map((c) => parseInt(c, 10) - 1);
      if (!current || corners.length !== 3 || corners.some((i) => !(i >= 0 && 3 * i + 2 < vertices.length))) {
        throw new Error(`The assembly OBJ, line ${n + 1}, is not a triangle of known vertices inside a usemtl group. Run python3 02_CAD_Master_Assembly/src/build.py.`);
      }
      for (const i of corners) groups.get(current).push(vertices[3 * i], vertices[3 * i + 1], vertices[3 * i + 2]);
    }
  });
  return groups;
}

/** Diffuse colour (Kd) of each material of an MTL file. */
function parseMtl(text) {
  const colors = new Map();
  let current = null;
  for (const line of text.split("\n")) {
    const f = line.trim().split(/\s+/);
    if (f[0] === "newmtl") current = f[1];
    else if (f[0] === "Kd" && current) colors.set(current, f.slice(1, 4).map(Number));
  }
  return colors;
}

async function loadPart(part) {
  if (!geoCache.has(part.url)) {
    const geo = await loader.loadAsync(part.url);
    if (geo.attributes.position.count !== 3 * part.triangles) {
      throw new Error(`${part.file} has ${geo.attributes.position.count / 3} triangles, manifest.json says ${part.triangles}`);
    }
    geo.computeVertexNormals();
    geoCache.set(part.url, geo);
  }
  return geoCache.get(part.url);
}

function resize() {
  const w = stageEl.clientWidth || 640;
  const h = stageEl.clientHeight || 480;
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
  renderer.setSize(w, h);
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  overlayEl.width = Math.round(w * dpr);
  overlayEl.height = Math.round(h * dpr);
  octx.setTransform(dpr, 0, 0, dpr, 0, 0);
  if (currentView && !cameraFree) frameView();
}
new ResizeObserver(resize).observe(stageEl);
resize();
controls.addEventListener("start", () => { cameraFree = true; });

// ---------------------------------------------------------------- camera
const _dir = new THREE.Vector3();
const _right = new THREE.Vector3();
const _up = new THREE.Vector3();
const _center = new THREE.Vector3();
const _corner = new THREE.Vector3();

/**
 * Puts the camera in direction `dir` from the centre of `box`, as close as shows the whole box between the
 * title block at the top of the stage and the hint line at its bottom.
 */
function fitCamera(dir, box, margin) {
  const h = stageEl.clientHeight || 480;
  const top = Math.min(bedSpec ? 128 : 92, h * 0.22);
  const bottom = Math.min(36, h * 0.08);
  _center.set(box[0][0] + box[1][0], box[0][1] + box[1][1], box[0][2] + box[1][2]).multiplyScalar(0.5);
  _dir.set(...dir).normalize();
  _right.crossVectors(camera.up, _dir).normalize();
  _up.crossVectors(_dir, _right);
  const tanFull = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
  const tanV = tanFull * (h - top - bottom) / h;
  const tanH = tanFull * camera.aspect;
  let dist = 0;
  for (let n = 0; n < 8; n++) {
    _corner.set(box[n & 1][0], box[(n >> 1) & 1][1], box[(n >> 2) & 1][2]).sub(_center);
    const toward = _corner.dot(_dir);
    dist = Math.max(dist, toward + Math.abs(_corner.dot(_right)) / tanH, toward + Math.abs(_corner.dot(_up)) / tanV);
  }
  dist *= margin;
  // the free part of the stage lies below its middle: look at a point that much above the box
  _center.addScaledVector(_up, (top - bottom) / h * dist * tanFull);
  // what is left of a drag or of the turntable must not carry the camera on from here
  controls.enableDamping = false;
  controls.update();
  controls.enableDamping = true;
  camera.position.copy(_center).addScaledVector(_dir, dist);
  controls.target.copy(_center);
  controls.update();
}

/** The box around all groups where the explode slider has put them. */
function explodedBounds() {
  const lo = [Infinity, Infinity, Infinity];
  const hi = [-Infinity, -Infinity, -Infinity];
  for (const r of records) {
    for (let k = 0; k < 3; k++) {
      const shift = r.item.explode[k] * explodeAmt;
      lo[k] = Math.min(lo[k], r.item.bbox_mm[0][k] + shift);
      hi[k] = Math.max(hi[k], r.item.bbox_mm[1][k] + shift);
    }
  }
  return [lo, hi];
}

function frameView() {
  if (bedSpec) fitCamera(currentView.dir, bedBox, 1.3);
  else if (currentView.whole) fitCamera(currentView.dir, explodedBounds(), 1.1);
  else fitCamera(currentView.dir, currentView.box_mm, 1.12);
}

function setCameraView(id) {
  const view = manifest.views.find((v) => v.id === id);
  if (!view || (bedSpec && !view.whole)) return;
  hideMedia();
  currentView = view;
  cameraFree = false;
  frameView();
  $("view-label").textContent = bedSpec ? `Print bed · ${view.label}` : view.label;
}

// ---------------------------------------------------------------- document reader (build guide, premortem)
function hideMedia() {
  docToken++;
  mediaEl.hidden = true;
}

function linkTo(href, words, base) {
  let url;
  try {
    url = new URL(href, base);
  } catch {
    return words;
  }
  if (url.origin === location.origin && /\.md$/i.test(url.pathname)) return `<a href="${esc(url.href)}" data-doc="${esc(url.href)}">${words}</a>`;
  return `<a href="${esc(url.href)}" target="_blank" rel="noopener">${words}</a>`;
}

/** Inline Markdown of the project's own documents: `code`, **bold**, [words](link) and bare links. */
function md(text, base = location.href) {
  let out = "";
  let last = 0;
  for (const m of text.matchAll(/`([^`]+)`|\*\*([^*]+)\*\*|\[([^\]]+)\]\(([^)\s]+)\)|https?:\/\/[^\s<>`]+/g)) {
    out += esc(text.slice(last, m.index));
    last = m.index + m[0].length;
    if (m[1] !== undefined) out += `<code>${esc(m[1])}</code>`;
    else if (m[2] !== undefined) out += `<strong>${md(m[2], base)}</strong>`;
    else if (m[3] !== undefined) out += linkTo(m[4], md(m[3], base), base);
    else {
      // punctuation after a link belongs to the sentence, a closing bracket only if the link opened it
      let url = m[0];
      for (;;) {
        const cut = /[.,;:]$/.test(url) || (url.endsWith(")") && url.split("(").length <= url.split(")").length - 1);
        if (!cut) break;
        url = url.slice(0, -1);
      }
      // a long address shows its site, its first two folders and its last name
      const parts = url.replace(/^https?:\/\//, "").replace(/\/$/, "").split("/");
      const shown = parts.length > 4 && parts.join("/").length > 48 ? `${parts.slice(0, 3).join("/")}/…/${parts[parts.length - 1]}` : parts.join("/");
      out += linkTo(url, esc(shown), base) + esc(m[0].slice(url.length));
    }
  }
  return out + esc(text.slice(last));
}

/** Block Markdown: headings, fenced code, tables, list items and paragraphs. */
function renderMarkdown(src, base) {
  const lines = src.replace(/\r\n?/g, "\n").split("\n");
  const out = [];
  let para = [];
  const flush = () => {
    if (para.length) out.push(`<p>${md(para.join(" "), base)}</p>`);
    para = [];
  };
  const cells = (line) => line.trim().replace(/^\||\|$/g, "").split(/(?<!\\)\|/).map((c) => c.trim());
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    const head = /^(#{1,4}) (.+)$/.exec(line);
    const item = /^(\s*)([-*]|\d+\.) (.*)$/.exec(line);
    if (/^```/.test(line)) {
      flush();
      const code = [];
      for (i++; i < lines.length && !/^```/.test(lines[i]); i++) code.push(lines[i]);
      i++;
      out.push(`<pre>${esc(code.join("\n"))}</pre>`);
    } else if (head) {
      flush();
      out.push(`<h${head[1].length}>${md(head[2], base)}</h${head[1].length}>`);
      i++;
    } else if (line.startsWith("|")) {
      flush();
      const rows = [];
      for (; i < lines.length && lines[i].startsWith("|"); i++) rows.push(cells(lines[i]));
      const ruled = rows.length > 1 && rows[1].every((c) => /^:?-+:?$/.test(c));
      const row = (r, tag) => `<tr>${r.map((c) => `<${tag}>${md(c, base)}</${tag}>`).join("")}</tr>`;
      out.push(`<table>${ruled ? `<thead>${row(rows[0], "th")}</thead>` : ""}<tbody>${rows.slice(ruled ? 2 : 0).map((r) => row(r, "td")).join("")}</tbody></table>`);
    } else if (item) {
      flush();
      const words = [item[3]];
      for (i++; i < lines.length && lines[i].trim() && /^\s/.test(lines[i]) && !/^\s*([-*]|\d+\.) /.test(lines[i]); i++) words.push(lines[i].trim());
      out.push(`<div class="doc-item" style="margin-left:${item[1].length * 8}px"><span>${/\d/.test(item[2]) ? item[2] : "•"}</span><span>${md(words.join(" "), base)}</span></div>`);
    } else if (!line.trim()) {
      flush();
      i++;
    } else {
      para.push(line.trim());
      i++;
    }
  }
  flush();
  return out.join("\n");
}

async function openDocument(url, label) {
  const token = ++docToken;
  const address = new URL(url, location.href).href;
  let text;
  try {
    text = await load(address, label || address.split("/").pop());
  } catch (err) {
    kit.toast(err.message, 7000);
    return;
  }
  if (token !== docToken) return;
  const file = decodeURIComponent(address.split("/").pop());
  docEl.innerHTML = renderMarkdown(text, address);
  docEl.scrollTop = 0;
  captionEl.innerHTML = `${esc(label || file)} · <code>${esc(file)}</code> of this repository · <a href="${esc(address)}" download>Download</a>`;
  mediaEl.hidden = false;
  docEl.focus();
}

docEl.addEventListener("click", (e) => {
  const a = e.target.closest("a[data-doc]");
  if (!a) return;
  e.preventDefault();
  openDocument(a.dataset.doc, "");
});

// ---------------------------------------------------------------- assembly: colours, visibility, explode, cut
function colorOf(rec, index) {
  if (colorMode === "kind") return new THREE.Color(KINDS[rec.item.kind].color);
  if (colorMode === "group") return new THREE.Color(GROUP_COLORS[index % GROUP_COLORS.length]);
  return new THREE.Color(...rec.reference);
}

function applyColorsAndOpacity() {
  const part = partById.get(selectedName);
  records.forEach((r, index) => {
    const visByHide = !hiddenParts.has(r.item.id);
    const visByIso = !isolatedName || r.item.id === isolatedName;
    r.group.visible = visByHide && visByIso;

    r.mat.color.copy(colorOf(r, index));
    const isSel = r.item.id === selectedName;
    const faded = (xrayOn && r.item.shell && !isSel) || (selectedName && !isSel && !isolatedName);
    r.mat.transparent = Boolean(faded);
    r.mat.opacity = faded ? (xrayOn && r.item.shell ? 0.16 : 0.22) : 1;
    r.mat.depthWrite = !faded;
    r.mat.emissive.setHex(isSel ? 0x5c1d05 : 0x000000);
    r.mat.clippingPlanes = sectionKey !== "none" ? [clipPlane] : [];
    r.mat.needsUpdate = true;
    const swatch = r.legend.querySelector("i");
    swatch.style.background = `#${r.mat.color.getHexString()}`;
    r.legend.querySelector("input").checked = visByHide;
  });
  // a print-ready part is not a mesh of the layout model: mark the box that stands for it
  placeMarker.visible = Boolean(part && part.place) && !bedSpec;
  if (placeMarker.visible) {
    const box = part.place.box_mm;
    placeMarker.scale.set(box[1][0] - box[0][0] + 3, box[1][1] - box[0][1] + 3, box[1][2] - box[0][2] + 3);
    placeMarker.userData.home = [(box[0][0] + box[1][0]) / 2, (box[0][1] + box[1][1]) / 2, (box[0][2] + box[1][2]) / 2];
    placeMarker.userData.group = part.place.group;
    updateExplode();
  }
  $("show-all-btn").checked = !hiddenParts.size && !isolatedName;
  document.querySelectorAll("#part-list .item-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.name === selectedName);
    b.classList.toggle("dim", hiddenParts.has(b.dataset.name));
  });
  callouts.forEach((c) => c.el.classList.toggle("active", Boolean(c.group) && c.group === selectedName));
}

function setSection(id) {
  const cut = manifest.sections.find((s) => s.id === id);
  sectionKey = cut ? cut.id : "none";
  if (cut) {
    clipPlane.normal.set(...cut.normal);
    clipPlane.constant = cut.constant;
  }
  $("section-sel").value = sectionKey;
  applyColorsAndOpacity();
}

function updateExplode() {
  for (const r of records) r.group.position.set(...r.item.explode.map((v) => v * explodeAmt));
  if (placeMarker.visible) {
    const shift = groupById.get(placeMarker.userData.group).explode;
    placeMarker.position.set(...placeMarker.userData.home.map((v, k) => v + shift[k] * explodeAmt));
  }
}

function renderPartInspector() {
  const g = groupById.get(selectedName);
  const p = partById.get(selectedName);
  if (g) {
    kit.inspector({
      name: esc(g.label),
      sub: `Assembly group <code>${esc(g.id)}</code> · layout model, not a printable part`,
      pill: [KINDS[g.kind].word.toUpperCase(), KINDS[g.kind].pill],
      rows: [
        ["Material", esc(g.material)],
        ["Envelope", `${dims(g.size_mm)} mm`],
        ["Triangles", String(g.triangles)],
      ],
      note: g.contents.map(esc).join("<br>"),
      isolated: isolatedName === g.id,
      canHide: true,
      canBed: false,
      downloads: [["Assembly STL", manifest.assemblySTL], ["OBJ", manifest.assembly]],
      onAction: (act) => {
        if (act === "close") selectPart(null);
        else if (act === "isolate") {
          isolatedName = isolatedName === g.id ? null : g.id;
          applyColorsAndOpacity();
          renderPartInspector();
        } else if (act === "hide") {
          hiddenParts.add(g.id);
          selectPart(null);
        }
      },
    });
  } else if (p) {
    const where = p.place
      ? `In the layout model it is the box inside “${esc(groupById.get(p.place.group).label)}” that is outlined now.`
      : "It is not a part of the machine, so the layout model does not show it.";
    kit.inspector({
      name: esc(p.label),
      sub: `<code>${esc(p.file)}</code> · print ×${p.qty}`,
      pill: [KINDS.own.word.toUpperCase(), KINDS.own.pill],
      rows: [
        ["Material", esc(p.material)],
        ["Settings", esc(p.settings)],
        ["Size", `${dims(p.size_mm)} mm`],
        ["Triangles", String(p.triangles)],
        ["Volume", `${p.volume_cm3.toFixed(2)} cm³`],
        ["Mass if solid", `<strong>${p.mass_solid_g.toFixed(1)} g</strong> (ABS / ASA at ${manifest.print_density_g_cm3} g/cm³)`],
      ],
      note: `${esc(p.purpose)}<br>${where}<br>The mass is the upper limit: with the walls and infill above the part is lighter, and the slicer gives the real figure.`,
      canHide: false,
      canBed: true,
      downloads: [["STL", p.url], ["SCAD", p.source]],
      onAction: (act) => {
        if (act === "close") selectPart(null);
        else if (act === "bed") showOnBed({ type: "own", ids: [p.id] });
      },
    });
  } else {
    kit.inspector(null);
  }
}

function selectPart(name) {
  if (name) hideMedia();
  if (name && bedSpec) exitPrintBedMode();
  selectedName = name && selectedName === name ? null : name;
  if (!selectedName) isolatedName = null;
  applyColorsAndOpacity();
  renderPartInspector();
}

function syncLabelToggleUI() {
  $("labels").checked = labelsOn;
  const qbtn = $("quick-labels");
  qbtn.classList.toggle("active", labelsOn);
  qbtn.textContent = labelsOn ? "Labels: ON" : "Labels: OFF";
}

/** A standard control that means nothing on the print bed is disabled there, not removed. */
function syncAvailability() {
  const onBed = Boolean(bedSpec);
  for (const id of ["explode", "section-sel", "show-all-btn", "volume", "dock-zone"]) {
    const n = $(id);
    n.disabled = onBed;
    const label = n.closest(".switches label");
    if (label) label.classList.toggle("off", onBed);
  }
  document.querySelectorAll("#colors button, #legend input").forEach((n) => { n.disabled = onBed; });
  document.querySelectorAll("#legend .legend-row").forEach((n) => n.classList.toggle("off", onBed));
  document.querySelectorAll("#views button").forEach((b) => { b.disabled = onBed && b.dataset.whole !== "true"; });
}

// ---------------------------------------------------------------- labels with leader lines
function addCallout(list, id, words, group, anchor, visible) {
  const el = document.createElement("div");
  el.className = "callout-pill";
  el.innerHTML = `<span>${esc(words)}</span><span class="x-btn" title="Hide this label">×</span>`;
  el.style.display = "none";
  el.onclick = (e) => {
    if (e.target.classList.contains("x-btn")) hiddenCallouts.add(id);
    else if (group) selectPart(group);
  };
  calloutLayer.appendChild(el);
  list.push({ id, el, group, anchor, visible, bed: list !== callouts, rank: list.length, want: false, on: false, w: 0 });
}

const _tmpA = new THREE.Vector3();
const LABEL_PITCH = 25;
// the camera looks up at the underside of the whole machine by more than 30 degrees: the bed and the power
// supply cover what stands above them
let fromBelow = false;

/**
 * Labels stand in two columns beside the model, each at the height of its part where there is room, in the
 * order of the parts from top to bottom so that no two leader lines cross.
 */
function updateCallouts() {
  const w = stageEl.clientWidth || 640;
  const h = stageEl.clientHeight || 480;
  octx.clearRect(0, 0, w, h);
  const top = bedSpec ? 122 : 70;
  const bottom = h - 46;
  fromBelow = explodeAmt === 0 && sectionKey === "none" && records.every((r) => r.group.visible)
    && camera.position.z - controls.target.z < -0.5 * camera.position.distanceTo(controls.target);
  const all = [...callouts, ...bedCallouts];
  for (const c of all) {
    c.want = labelsOn && mediaEl.hidden && !hiddenCallouts.has(c.id) && c.bed === Boolean(bedSpec) && c.visible();
    if (!c.want) continue;
    c.anchor(_tmpA).project(camera);
    c.ax = (_tmpA.x * 0.5 + 0.5) * w;
    c.ay = (-_tmpA.y * 0.5 + 0.5) * h;
    // a part that is behind the camera or outside the stage gets no label
    c.want = _tmpA.z <= 1 && c.ax >= 0 && c.ax <= w && c.ay >= 0 && c.ay <= h;
    if (c.want && !c.w) {
      c.el.style.display = "inline-flex";
      c.on = true;
      c.w = c.el.offsetWidth;
    }
  }

  // the model on the stage: the columns stand just outside it, the split is at its middle
  const box = bedSpec ? bedBox : explodedBounds();
  let lo = Infinity;
  let hi = -Infinity;
  for (let n = 0; n < 8; n++) {
    _tmpA.set(box[n & 1][0], box[(n >> 1) & 1][1], box[(n >> 2) & 1][2]).project(camera);
    if (_tmpA.z > 1) continue;
    lo = Math.min(lo, (_tmpA.x * 0.5 + 0.5) * w);
    hi = Math.max(hi, (_tmpA.x * 0.5 + 0.5) * w);
  }
  if (lo > hi) { lo = 0; hi = w; }
  const mid = Math.max(w * 0.25, Math.min(w * 0.75, (lo + hi) / 2));
  // the inspector card covers the lower left corner of the stage while a part is selected
  const hud = $("inspect-hud");
  for (const left of [true, false]) {
    const limit = left && !hud.hidden ? Math.min(bottom, hud.offsetTop - 16) : bottom;
    const room = Math.max(0, Math.floor((limit - top) / LABEL_PITCH) + 1);
    const side = all.filter((c) => c.want && (c.ax < mid) === left).sort((p, q) => p.rank - q.rank);
    for (const c of side.splice(room)) c.want = false;
    side.sort((p, q) => p.ay - q.ay);
    side.forEach((c, i) => {
      c.by = Math.max(i ? side[i - 1].by + LABEL_PITCH : top, c.ay);
      c.bx = left ? Math.max(c.w / 2 + 10, lo - 26 - c.w / 2) : Math.min(w - c.w / 2 - 10, hi + 26 + c.w / 2);
    });
    for (let i = side.length - 1, y = limit; i >= 0; i--, y -= LABEL_PITCH) side[i].by = Math.min(side[i].by, y);
  }

  for (const c of all) {
    if (c.on !== c.want) {
      c.on = c.want;
      c.el.style.display = c.want ? "inline-flex" : "none";
    }
    if (!c.want) continue;
    const isSel = Boolean(c.group) && c.group === selectedName;
    octx.strokeStyle = isSel ? "#f04d10" : "rgba(180, 198, 224, 0.55)";
    octx.lineWidth = isSel ? 1.8 : 1.1;
    octx.beginPath();
    octx.moveTo(c.ax, c.ay);
    octx.lineTo(c.bx + (c.bx < c.ax ? c.w / 2 : -c.w / 2), c.by);
    octx.stroke();
    octx.fillStyle = isSel ? "#f04d10" : "#ecf1f8";
    octx.beginPath();
    octx.arc(c.ax, c.ay, isSel ? 3.5 : 2.5, 0, Math.PI * 2);
    octx.fill();
    c.el.style.left = `${c.bx}px`;
    c.el.style.top = `${c.by}px`;
  }
}

// ---------------------------------------------------------------- print bed
/** A see-through box with its edges, one unit large, to be scaled to a size in mm. */
function unitBox(color, opacity) {
  const box = new THREE.BoxGeometry(1, 1, 1);
  const g = new THREE.Group();
  g.add(new THREE.Mesh(box, new THREE.MeshBasicMaterial({ color, transparent: true, opacity, depthWrite: false, side: THREE.DoubleSide })));
  g.add(new THREE.LineSegments(new THREE.EdgesGeometry(box), new THREE.LineBasicMaterial({ color })));
  return g;
}

function placedBox(box, color, opacity) {
  const g = unitBox(color, opacity);
  g.scale.set(box[1][0] - box[0][0], box[1][1] - box[0][1], box[1][2] - box[0][2]);
  g.position.set((box[0][0] + box[1][0]) / 2, (box[0][1] + box[1][1]) / 2, (box[0][2] + box[1][2]) / 2);
  return g;
}

function clearBed() {
  bedGroup.traverse((o) => {
    if (o.geometry && !geoCache.has(o.userData.url)) o.geometry.dispose();
    if (o.material) o.material.dispose();
  });
  bedGroup.clear();
  for (const c of bedCallouts) {
    c.el.remove();
    hiddenCallouts.delete(c.id);
  }
  bedCallouts = [];
}

/** Sorted sizes against sorted limits: the part fits in some upright or lying position (the rule of gate.py, C06). */
function fitsVolume(size, volume) {
  const a = [...size].sort((p, q) => p - q);
  const b = [...volume].sort((p, q) => p - q);
  return a.every((v, k) => v <= b[k]);
}

function clearUpstreamChoice() {
  activeUpstream = null;
  $("upstream-detail").textContent = "Click a part to see what it is for and how large it is on the bed.";
  document.querySelectorAll("#upstream-list .item-btn").forEach((b) => b.classList.remove("active"));
}

/** Puts the assembly back on the stage; false when it was there already. */
function leaveBed() {
  bedToken++;
  if (!bedSpec) return false;
  bedSpec = null;
  clearBed();
  bedGroup.visible = false;
  rootGroup.visible = true;
  assemblyGrid.visible = true;
  plateBanner.hidden = true;
  document.querySelectorAll("#solo-parts .item-btn").forEach((b) => b.classList.remove("active"));
  clearUpstreamChoice();
  setStageTitle();
  syncAvailability();
  return true;
}

function exitPrintBedMode() {
  if (!leaveBed()) return;
  applyColorsAndOpacity();
  setCameraView(assemblyView.id);
}

/** Shows parts of this repository ({ type: "own", ids }) or the envelope of an upstream part ({ type: "upstream", index }). */
async function showOnBed(spec) {
  const token = ++bedToken;
  const printer = manifest.printers.find((p) => p.id === printerId);
  const [bx, by, bz] = printer.volume_mm;
  let items;
  if (spec.type === "own") {
    const parts = spec.ids.map((id) => partById.get(id));
    let geos;
    try {
      geos = await Promise.all(parts.map(loadPart));
    } catch (err) {
      fatal(`A print-ready part did not load: ${err.message}\nRun ${REGENERATE}, then reload the page.`);
      return;
    }
    items = parts.map((p, n) => ({ label: p.label, lo: p.bbox_mm[0], size: p.size_mm, geo: geos[n], url: p.url }));
  } else {
    const u = manifest.upstream.parts[spec.index];
    items = [{ label: u.file, lo: [0, 0, 0], size: u.size_mm, geo: null }];
  }
  if (token !== bedToken) return;

  hideMedia();
  if (!bedSpec) assemblyView = currentView;
  bedSpec = spec;
  selectedName = null;
  isolatedName = null;
  applyColorsAndOpacity();
  renderPartInspector();
  if (spec.type !== "upstream") clearUpstreamChoice();
  clearBed();
  rootGroup.visible = false;
  assemblyGrid.visible = false;
  bedGroup.visible = true;

  // build plate, its border, a 10 mm grid with every fifth line stronger, and the outline of the build volume
  const slab = new THREE.Mesh(new THREE.BoxGeometry(bx, by, 4), new THREE.MeshStandardMaterial({ color: 0x1e2533, metalness: 0.25, roughness: 0.65 }));
  slab.position.z = -2.1;
  bedGroup.add(slab);
  const border = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry(bx, by, 4)), new THREE.LineBasicMaterial({ color: 0xf04d10 }));
  border.position.z = -2.1;
  bedGroup.add(border);
  for (const [step, color] of [[10, 0x263144], [50, 0x4b5c78]]) {
    const pts = [];
    for (let x = -Math.floor(bx / 2 / step) * step; x <= bx / 2; x += step) pts.push(x, -by / 2, 0, x, by / 2, 0);
    for (let y = -Math.floor(by / 2 / step) * step; y <= by / 2; y += step) pts.push(-bx / 2, y, 0, bx / 2, y, 0);
    const lines = new THREE.BufferGeometry();
    lines.setAttribute("position", new THREE.Float32BufferAttribute(pts, 3));
    const grid = new THREE.LineSegments(lines, new THREE.LineBasicMaterial({ color }));
    grid.position.z = step === 10 ? 0.05 : 0.1;
    bedGroup.add(grid);
  }
  const volume = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry(bx, by, bz)), new THREE.LineBasicMaterial({ color: 0x5a6b85, transparent: true, opacity: 0.55 }));
  volume.position.z = bz / 2;
  bedGroup.add(volume);

  // one row of parts, centred on the bed
  const pad = 12;
  const rowW = items.reduce((s, it) => s + it.size[0], 0) + pad * (items.length - 1);
  const rowD = Math.max(...items.map((it) => it.size[1]));
  const rowH = Math.max(...items.map((it) => it.size[2]));
  const fits = items.length > 1 ? rowW <= bx && rowD <= by && rowH <= bz : fitsVolume(items[0].size, printer.volume_mm);
  let x = -rowW / 2;
  for (const it of items) {
    const at = [x, -rowD / 2, 0];
    let body;
    if (it.geo) {
      body = new THREE.Mesh(it.geo, new THREE.MeshStandardMaterial({ color: PART_COLOR, metalness: 0.05, roughness: 0.5, side: THREE.DoubleSide }));
      body.userData.url = it.url;
      body.position.set(at[0] - it.lo[0], at[1] - it.lo[1], at[2] - it.lo[2]);
    } else {
      body = placedBox([at, [at[0] + it.size[0], at[1] + it.size[1], it.size[2]]], 0xf04d10, 0.2);
    }
    body.userData.bedPart = true;
    bedGroup.add(body);
    const top = new THREE.Vector3(at[0] + it.size[0] / 2, at[1] + it.size[1] / 2, it.size[2]);
    addCallout(bedCallouts, `bed:${it.label}`, `${it.label} · ${dims(it.size)} mm`, null, (v) => v.copy(top), () => true);
    x += it.size[0] + pad;
  }
  applyBedLook();
  bedBox = items.length > 1 || spec.type === "upstream"
    ? [[-bx / 2, -by / 2, 0], [bx / 2, by / 2, rowH]]
    : [[-rowW / 2 - 30, -rowD / 2 - 30, 0], [rowW / 2 + 30, rowD / 2 + 30, rowH + 20]];

  // words on the stage: which bed is drawn, what lies on it
  const bedWords = `${esc(printer.name)} bed, ${dims(printer.volume_mm)} mm`;
  $("eyebrow").textContent = `PRINT BED · ${printer.name.toUpperCase()} · ${dims(printer.volume_mm)} mm`;
  plateDownload.hidden = true;
  plateDownload.removeAttribute("href");
  if (spec.type === "upstream") {
    const u = manifest.upstream.parts[spec.index];
    $("stage-title").textContent = u.file;
    $("dimension").textContent = `${dims(u.size_mm)} mm envelope · print ×${u.qty}`;
    plateBannerText.innerHTML = `<strong>${esc(u.file)}</strong> · ${esc(u.group)} · print ×${u.qty} in ${esc(u.material)} · only its envelope of ${dims(u.size_mm)} mm is drawn: the STL is not stored in this repository · ` +
      `<span class="pill ${fits ? "pass" : "fail"}">${fits ? "fits" : "does not fit"} the ${bedWords}</span>`;
  } else if (items.length === 1) {
    const p = partById.get(spec.ids[0]);
    $("stage-title").textContent = p.label;
    $("dimension").textContent = `${dims(p.size_mm)} mm · ${p.volume_cm3.toFixed(2)} cm³`;
    plateBannerText.innerHTML = `<strong>${esc(p.label)}</strong> · ${esc(p.material)} · ${esc(p.settings)} · ${dims(p.size_mm)} mm · at most <strong>${p.mass_solid_g.toFixed(1)} g</strong> · ` +
      `<span class="pill ${fits ? "pass" : "fail"}">${fits ? "fits" : "does not fit"} the ${bedWords}</span>`;
    plateDownload.href = p.url;
    plateDownload.hidden = false;
  } else {
    const solid = spec.ids.reduce((s, id) => s + partById.get(id).mass_solid_g, 0);
    $("stage-title").textContent = `${items.length} parts of this repository`;
    $("dimension").textContent = `${mm(rowW)} × ${mm(rowD)} mm on the bed`;
    plateBannerText.innerHTML = `<strong>${items.length} parts of this repository</strong> · side by side, ${pad} mm apart · at most <strong>${solid.toFixed(1)} g</strong> together · ` +
      `<span class="pill ${fits ? "pass" : "fail"}">${fits ? "fit" : "do not fit"} the ${bedWords}</span>`;
  }
  plateBanner.hidden = false;
  const ownKey = spec.type === "own" ? spec.ids.join("+") : "";
  document.querySelectorAll("#solo-parts .item-btn").forEach((b) => b.classList.toggle("active", b.dataset.ids === ownKey));
  document.querySelectorAll("#upstream-list .item-btn").forEach((b) => b.classList.toggle("active", spec.type === "upstream" && Number(b.dataset.index) === spec.index));
  syncAvailability();
  setCameraView(manifest.views.find((v) => v.whole).id);
}

function applyBedLook() {
  bedGroup.children.forEach((o) => {
    if (!o.userData.bedPart || !o.isMesh) return;
    o.material.transparent = xrayOn;
    o.material.opacity = xrayOn ? 0.35 : 1;
    o.material.depthWrite = !xrayOn;
  });
}

function setStageTitle() {
  const p = manifest.project;
  const m = manifest.machine;
  $("eyebrow").textContent = `${p.name.toUpperCase()} ${p.version} / LAYOUT MODEL · ${p.built ? p.status.toUpperCase() : "NOT BUILT"}`;
  $("stage-title").textContent = `${p.printer} · ${m.tools}-Tool ${p.toolchanger}`;
  $("dimension").textContent = `${dims(m.frame_mm)} mm · ${mm(m.height_mm)} mm with tophat`;
}

// ---------------------------------------------------------------- inspector panel
function pills(el, entries, current, pick) {
  el.innerHTML = "";
  for (const [k, lbl] of entries) {
    const b = document.createElement("button");
    b.textContent = lbl;
    b.dataset.key = k;
    if (k === current) b.classList.add("active");
    b.onclick = () => {
      el.querySelectorAll("button").forEach((x) => x.classList.toggle("active", x === b));
      pick(k);
    };
    el.appendChild(b);
  }
}

function flipSwitch(id) {
  const n = $(id);
  if (n.disabled) { kit.toast("Not available in this view"); return; }
  n.checked = !n.checked;
  n.dispatchEvent(new Event("change", { bubbles: true }));
}

function buildModelTab() {
  const m = manifest.machine;

  // Camera views
  const viewsEl = $("views");
  for (const v of manifest.views) {
    const b = document.createElement("button");
    b.textContent = v.label;
    b.dataset.whole = String(v.whole);
    b.onclick = () => setCameraView(v.id);
    viewsEl.appendChild(b);
  }

  // Color modes
  const colorsEl = $("colors");
  COLOR_MODES.forEach(([k, lbl], i) => {
    const b = document.createElement("button");
    b.textContent = lbl;
    if (i === 0) b.classList.add("active");
    b.onclick = () => {
      colorMode = k;
      colorsEl.querySelectorAll("button").forEach((x) => x.classList.remove("active"));
      b.classList.add("active");
      applyColorsAndOpacity();
    };
    colorsEl.appendChild(b);
  });

  // Assembly groups: colour key and visibility
  const legendEl = $("legend");
  for (const r of records) {
    const row = document.createElement("label");
    row.className = "legend-row";
    row.title = `Show or hide “${r.item.label}”`;
    row.innerHTML = `<input type="checkbox" checked /><i></i><span>${esc(r.item.label)}</span><span class="pill ${KINDS[r.item.kind].pill}">${KINDS[r.item.kind].word.toUpperCase()}</span>`;
    row.querySelector("input").onchange = (e) => {
      if (e.target.checked) hiddenParts.delete(r.item.id);
      else hiddenParts.add(r.item.id);
      if (!e.target.checked && selectedName === r.item.id) selectPart(null);
      else applyColorsAndOpacity();
    };
    legendEl.appendChild(row);
    r.legend = row;
  }

  // Section cuts of this machine
  const sectionEl = $("section-sel");
  for (const s of manifest.sections) sectionEl.add(new Option(s.label, s.id));

  // Sliders & toggles
  $("explode").oninput = (e) => {
    explodeAmt = Number(e.target.value) / 100;
    $("amount").textContent = `${e.target.value}%`;
    updateExplode();
    if (!cameraFree && currentView.whole && !bedSpec) frameView();
  };
  $("xray").onchange = (e) => { xrayOn = e.target.checked; applyColorsAndOpacity(); applyBedLook(); };
  sectionEl.onchange = (e) => setSection(e.target.value);
  $("spin").onchange = (e) => { controls.autoRotate = e.target.checked; if (e.target.checked) cameraFree = true; };
  $("labels").onchange = (e) => { labelsOn = e.target.checked; syncLabelToggleUI(); };
  $("quick-labels").onclick = () => { labelsOn = !labelsOn; syncLabelToggleUI(); };
  $("show-all-btn").onchange = (e) => {
    if (e.target.checked) { hiddenParts.clear(); isolatedName = null; }
    applyColorsAndOpacity();
    renderPartInspector();
  };
  $("volume").onchange = (e) => { volumeBox.visible = e.target.checked; };
  $("dock-zone").onchange = (e) => { dockZoneBox.visible = e.target.checked; };
  $("volume-label").title = `${dims(m.print_volume.size_mm)} mm: the X, Y and Z travel over the bed in printer.cfg`;
  $("dock-zone-label").title = `Y ${mm(m.dock_zone.y_mm[0])} to ${mm(m.dock_zone.y_mm[1])} mm in printer.cfg: where the tools are changed, in front of the bed`;

  $("reset").onclick = () => {
    leaveBed();
    selectedName = null; isolatedName = null; hiddenParts.clear(); hiddenCallouts.clear();
    explodeAmt = 0; xrayOn = false; sectionKey = "none"; labelsOn = true;
    controls.autoRotate = false;
    volumeBox.visible = false; dockZoneBox.visible = false;
    $("explode").value = "0";
    $("amount").textContent = "0%";
    $("xray").checked = false;
    $("section-sel").value = "none";
    $("spin").checked = false;
    $("volume").checked = false;
    $("dock-zone").checked = false;
    syncLabelToggleUI();
    updateExplode(); renderPartInspector(); applyColorsAndOpacity(); setCameraView(manifest.views[0].id);
  };

  $("media-close").onclick = hideMedia;
  $("exit-plate").onclick = exitPrintBedMode;
  $("back-3d-print").onclick = exitPrintBedMode;

  // Files & documents
  const linksEl = $("links");
  const files = [["Assembly STL", manifest.assemblySTL], ["Assembly OBJ", manifest.assembly], ["Assembly MTL", manifest.materials],
    ["Layout source (SCAD)", manifest.source], ["BOM (xlsx)", manifest.bom.xlsx], ["BOM (csv)", manifest.bom.csv]];
  linksEl.innerHTML = files.map(([lbl, href]) => `<a class="hud-btn" href="${esc(href)}" download>${esc(lbl)}</a>`).join("");
  for (const d of manifest.documents) {
    const b = document.createElement("button");
    b.className = "hud-btn";
    b.textContent = d.label;
    b.onclick = () => openDocument(d.url, d.label);
    linksEl.appendChild(b);
  }
  $("bom-link").href = manifest.bom.xlsx;
}

function buildPartsTab() {
  const rows = [
    ...manifest.groups.map((g) => ({ name: g.id, kind: g.kind, label: g.label, sub: `${g.material} · ${g.triangles} triangles`,
      hay: `${g.label} ${g.id} ${g.material} ${KINDS[g.kind].word} ${g.contents.join(" ")}` })),
    ...manifest.parts.map((p) => ({ name: p.id, kind: "own", label: p.label, sub: `${p.file} · ${dims(p.size_mm)} mm`,
      hay: `${p.label} ${p.file} ${p.material} ${p.settings} ${p.purpose} print-ready printed stl` })),
  ];
  $("part-count").textContent = rows.length;
  const listEl = $("part-list");
  const renderPartList = () => {
    listEl.innerHTML = "";
    const ql = $("filter").value.trim().toLowerCase();
    for (const row of rows) {
      if (partFilterKind !== "all" && row.kind !== partFilterKind && !(partFilterKind === "printed" && row.kind === "own")) continue;
      if (ql && !row.hay.toLowerCase().includes(ql)) continue;
      const b = document.createElement("button");
      b.className = "item-btn" + (row.name === selectedName ? " active" : "") + (hiddenParts.has(row.name) ? " dim" : "");
      b.dataset.name = row.name;
      b.innerHTML = `<span class="row-text">${esc(row.label)}<small class="muted">${esc(row.sub)}</small></span><span class="pill ${KINDS[row.kind].pill}">${KINDS[row.kind].word.toUpperCase()}</span>`;
      b.onclick = () => selectPart(row.name);
      listEl.appendChild(b);
    }
    if (!listEl.children.length) listEl.innerHTML = `<div class="muted">No part matches this filter.</div>`;
  };
  pills($("part-filters"), [["all", "All"], ["frame", "Frame"], ["printed", "Printed"], ["bought", "Bought"], ["own", "Print-ready"]], partFilterKind, (k) => {
    partFilterKind = k;
    renderPartList();
  });
  $("filter").oninput = renderPartList;
  renderPartList();
}

function buildChecksTab() {
  const p = manifest.project;
  const m = manifest.machine;
  const gate = manifest.gate;
  const pm = manifest.premortem;
  const up = manifest.upstream;

  // Headline numbers
  const span = (a) => `${mm(a[0])}…${mm(a[1])}`;
  const facts = [
    ["Status", p.status],
    ["Frame, outside", `${dims(m.frame_mm)} mm`],
    ["Vorlong extension in Y", `+${mm(m.y_extension_mm)} mm`],
    ["Tophat / total height", `${mm(m.tophat_mm)} / ${mm(m.height_mm)} mm`],
    ["Bed", `${dims(m.bed_mm)} mm`],
    ["Klipper 0, 0, 0 in the frame", `${m.bed_origin_mm.map(mm).join(", ")} mm`],
    ["Travel X · Y · Z in printer.cfg", `${span(m.travel_mm.x)} · ${span(m.travel_mm.y)} · ${span(m.travel_mm.z)}`],
    ["Tools and docks", `${m.tools} at X ${m.dock_xs_mm.map(mm).join(", ")}`],
    ["Dock X in Klipper", m.dock_xs_klipper_mm.map(mm).join(", ")],
    ["Dock crossbar", `${mm(m.crossbar.length_mm)} mm, Z ${m.crossbar.z_mm.map(mm).join("–")}`],
    ["Crossbar in front of the frame", `${mm(m.crossbar.in_front_mm)} mm`],
    ["Print-ready parts here", String(manifest.parts.length)],
    ["Upstream parts", `${up.files} files, ${up.pieces} pieces`],
    ["Bill of materials", `${manifest.bom.lines} lines, about ${Math.round(manifest.bom.total_usd)} USD`],
  ];
  $("headline-dl").innerHTML = facts.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("");

  // Gate
  const ran = new Date(gate.ran);
  $("gate-summary").innerHTML =
    `<span class="pill ${gate.failed ? "fail" : "pass"}">${gate.passed}/${gate.total} passed</span>` +
    (gate.failed ? `<span class="pill fail">${gate.failed} failed</span>` : "") +
    (gate.skipped ? `<span class="pill hold">${gate.skipped} not run</span>` : "") +
    (gate.stale ? `<span class="pill fail">out of date</span>` : "");
  $("gate-note").innerHTML = `<code>${esc(gate.command)}</code> ran on ${esc(Number.isNaN(ran.getTime()) ? gate.ran : ran.toLocaleString())} with Python ${esc(gate.python)} and took ${Math.round(gate.seconds)} s.` +
    (gate.stale ? ` Files of the package changed after that run: run <code>${REGENERATE}</code> again.` : "");
  kit.setTabBadge("checks", `${gate.passed}/${gate.total}`);
  const letters = [...new Set(gate.checks.map((c) => c.id[0]))].filter((l) => gate.sections[l]);
  const gateList = $("gate-list");
  const renderGate = () => {
    gateList.innerHTML = "";
    for (const c of gate.checks) {
      if (gateFilter === "FAIL" || gateFilter === "SKIP" ? c.status !== gateFilter : gateFilter !== "all" && c.id[0] !== gateFilter) continue;
      const div = document.createElement("div");
      div.className = "item-btn";
      div.innerHTML = `<span class="row-text"><b>${esc(c.id)}</b> ${esc(c.name)}${c.detail ? `<small class="muted">${esc(c.detail)}</small>` : ""}</span>` +
        `<span class="pill ${STATUS_PILL[c.status] || "price"}">${c.status === "SKIP" ? "NOT RUN" : esc(c.status)}</span>`;
      gateList.appendChild(div);
    }
    if (!gateList.children.length) gateList.innerHTML = `<div class="muted">No check in this group.</div>`;
  };
  const title = (s) => s[0].toUpperCase() + s.slice(1);
  pills($("gate-filters"), [["all", "All"], ["FAIL", "Failed"], ["SKIP", "Not run"], ...letters.map((l) => [l, `${l} · ${title(gate.sections[l])}`])], gateFilter, (k) => {
    gateFilter = k;
    renderGate();
  });
  renderGate();

  // Premortem
  $("finding-count").textContent = pm.counts.total;
  $("verdict").innerHTML = `<strong>${esc(pm.date)} ${esc(pm.title)}</strong><br>${md(pm.verdict)}<div class="badges">` +
    `<span class="pill pass">${pm.counts.fixed} fixed</span><span class="pill buy">${pm.counts.owner_action} owner actions</span>` +
    (pm.counts.fixed_with_owner_step ? `<span class="pill hold">${pm.counts.fixed_with_owner_step} fixed, one step left</span>` : "") + "</div>";
  const findingList = $("finding-list");
  const showFinding = (f) => {
    activeFinding = f.id;
    findingList.querySelectorAll(".item-btn").forEach((b) => b.classList.toggle("active", b.dataset.id === f.id));
    $("finding-detail").innerHTML =
      `<div class="card-head"><strong>${esc(f.id)} · ${esc(f.section)}</strong><span class="pill ${SEVERITY_PILL[f.severity] || "price"}">${esc(f.severity)}</span></div>` +
      `<h4>Finding</h4>${md(f.finding)}<h4>Evidence</h4>${md(f.evidence)}<h4>Status</h4>${md(f.status)}`;
  };
  const renderFindings = () => {
    findingList.innerHTML = "";
    const step = pm.order.find((o) => o.step === findingStep);
    for (const f of pm.findings) {
      if (step ? !step.findings.includes(f.id) : findingFilter === "owner" ? !f.owner : findingFilter !== "all" && f.severity !== findingFilter) continue;
      const b = document.createElement("button");
      b.className = "item-btn" + (f.id === activeFinding ? " active" : "");
      b.dataset.id = f.id;
      const [word, cls] = STATE_PILL[f.state] || [f.state, "price"];
      b.innerHTML = `<span class="row-text"><b>${esc(f.id)}</b> ${esc(brief(f.finding))}<small class="muted">${esc(f.section)}${f.owner && f.state === "FIXED" ? " · fixed, one step left for the owner" : ""}</small></span>` +
        `<span class="row-pills"><span class="pill ${SEVERITY_PILL[f.severity] || "price"}">${esc(f.severity)}</span><span class="pill ${cls}">${esc(word)}</span></span>`;
      b.onclick = () => showFinding(f);
      findingList.appendChild(b);
    }
    if (!findingList.children.length) findingList.innerHTML = `<div class="muted">No finding in this group.</div>`;
    $("owner-steps").querySelectorAll(".item-btn").forEach((b) => b.classList.toggle("active", Number(b.dataset.step) === findingStep));
  };
  const severities = Object.keys(pm.counts.severity).filter((s) => pm.counts.severity[s]);
  const owner = pm.counts.owner_action + pm.counts.fixed_with_owner_step;
  const findingPills = [["all", `All ${pm.counts.total}`], ...severities.map((s) => [s, `${title(s.toLowerCase())} ${pm.counts.severity[s]}`]), ["owner", `Owner action ${owner}`]];
  const drawFindingPills = () => pills($("finding-filters"), findingPills, findingStep ? "" : findingFilter, (k) => {
    findingFilter = k;
    findingStep = null;
    renderFindings();
  });
  drawFindingPills();

  // Order of work: a step shows the findings it deals with
  const stepsEl = $("owner-steps");
  for (const o of pm.order) {
    const b = document.createElement("button");
    b.className = "item-btn";
    b.dataset.step = o.step;
    b.title = "Show the findings of this step";
    b.innerHTML = `<span class="row-text"><b>${o.step}.</b> ${md(o.text)}</span><span class="pill info">${o.findings.length}</span>`;
    b.onclick = () => {
      findingStep = findingStep === o.step ? null : o.step;
      drawFindingPills();
      renderFindings();
      findingList.scrollIntoView({ block: "nearest", behavior: "smooth" });
    };
    stepsEl.appendChild(b);
  }
  if (!pm.order.length) stepsEl.innerHTML = `<div class="muted">The premortem lists no order of work.</div>`;
  renderFindings();

  $("recorded-list").innerHTML = pm.results.length
    ? pm.results.map((r) => `<div class="item-btn"><span class="row-text">${md(r.check)}<small class="muted">Before: ${md(r.before)}</small><small>After: <b>${md(r.after)}</b></small></span></div>`).join("")
    : `<div class="muted">The premortem records no check results.</div>`;
  $("left-open").innerHTML = pm.left_open ? md(pm.left_open) : "The premortem leaves nothing open.";
  $("open-premortem").onclick = () => openDocument(pm.file, "Premortem");
  const written = new Date(manifest.generated);
  $("data-note").innerHTML = `Viewer data written on ${esc(Number.isNaN(written.getTime()) ? manifest.generated : written.toLocaleString())} by <code>${esc(manifest.generator)}</code>.`;
}

function buildPrintTab() {
  const up = manifest.upstream;

  // Which bed is drawn
  const drawNote = () => {
    const pr = manifest.printers.find((x) => x.id === printerId);
    $("printer-note").innerHTML = `Drawn: <strong>${esc(pr.name)}</strong>, ${dims(pr.volume_mm)} mm. ${esc(pr.note)}`;
    renderUpstream();
  };
  pills($("printer-filter"), manifest.printers.map((pr) => [pr.id, `${pr.name.replace(/^Anycubic /, "")} (${dims(pr.volume_mm)})`]), printerId, (k) => {
    printerId = k;
    drawNote();
    if (bedSpec) showOnBed(bedSpec);
  });

  // Parts of this repository
  $("own-count").textContent = manifest.parts.length;
  const soloEl = $("solo-parts");
  const ownRow = (ids, words, sub) => {
    const b = document.createElement("button");
    b.className = "item-btn";
    b.dataset.ids = ids.join("+");
    b.innerHTML = `<span class="row-text">${words}<small class="muted">${sub}</small></span><span class="pill pass">BED</span>`;
    b.onclick = () => showOnBed({ type: "own", ids });
    soloEl.appendChild(b);
  };
  if (manifest.parts.length > 1) {
    ownRow(manifest.parts.map((p) => p.id), `<b>All ${manifest.parts.length} parts on one bed</b>`, esc(manifest.parts.map((p) => p.label).join(" + ")));
  }
  for (const p of manifest.parts) {
    ownRow([p.id], `<b>${esc(p.label)}</b> ×${p.qty}`, `${esc(p.material)} · ${dims(p.size_mm)} mm · ${p.volume_cm3.toFixed(1)} cm³ · at most ${p.mass_solid_g.toFixed(1)} g`);
  }

  // Parts printed from the upstream projects
  $("upstream-count").textContent = `${up.files} files · ${up.pieces} pieces`;
  $("upstream-note").innerHTML = `<code>${esc(up.fetch)}</code> downloads them at the audited commits and checks their SHA-256. ` +
    `The largest, ${esc(up.largest.file)}, measures ${mm(up.largest.mm)} mm.`;
  const listEl = $("upstream-list");
  const showUpstream = (index) => {
    const u = up.parts[index];
    activeUpstream = index;
    $("upstream-detail").innerHTML =
      `<div class="card-head"><strong>${esc(u.file)}</strong><span class="pill ${MATERIAL_PILL[u.material] || "price"}">${esc(u.material)}</span></div>` +
      `${esc(u.group)} · print ×${u.qty} · ${dims(u.size_mm)} mm as published · ${(u.bytes / 1024).toFixed(0)} kB` +
      `<h4>Purpose</h4>${esc(u.purpose)}${u.note ? `<h4>Note</h4>${md(u.note)}` : ""}` +
      `<h4>Source</h4><a href="${esc(u.link)}" target="_blank" rel="noopener">${esc(u.repo)} @ ${esc(u.commit.slice(0, 7))}</a>: <code>${esc(u.path)}</code>` +
      `<br>SHA-256 <code>${esc(u.sha256.slice(0, 16))}…</code>`;
    showOnBed({ type: "upstream", index });
  };
  function renderUpstream() {
    const volume = manifest.printers.find((x) => x.id === printerId).volume_mm;
    const ql = $("upstream-filter").value.trim().toLowerCase();
    listEl.innerHTML = "";
    up.parts.forEach((u, index) => {
      if (upstreamFilter !== "all" && u.group !== upstreamFilter) return;
      if (ql && !`${u.file} ${u.group} ${u.material} ${u.purpose} ${u.note} ${u.repo}`.toLowerCase().includes(ql)) return;
      const fits = fitsVolume(u.size_mm, volume);
      const b = document.createElement("button");
      b.className = "item-btn" + (index === activeUpstream ? " active" : "");
      b.dataset.index = index;
      b.innerHTML = `<span class="row-text"><b>${esc(u.file)}</b> ×${u.qty}<small class="muted">${esc(u.group)} · ${dims(u.size_mm)} mm${fits ? "" : " · larger than this bed"}</small></span>` +
        `<span class="pill ${fits ? MATERIAL_PILL[u.material] || "price" : "fail"}">${esc(u.material)}</span>`;
      b.onclick = () => showUpstream(index);
      listEl.appendChild(b);
    });
    if (!listEl.children.length) listEl.innerHTML = `<div class="muted">No upstream part matches this filter.</div>`;
  }
  pills($("upstream-filters"), [["all", "All"], ...up.groups.map((name) => [name, name])], upstreamFilter, (k) => {
    upstreamFilter = k;
    renderUpstream();
  });
  $("upstream-filter").oninput = renderUpstream;
  drawNote();

  $("upstream-also").innerHTML = up.also.map((a) =>
    `<div class="card prose"><strong>Also to print: ${esc(a.repo)}</strong><br>${esc(a.note)} <a href="${esc(a.link)}" target="_blank" rel="noopener">Open it at the audited commit</a></div>`).join("");
}

function buildUI() {
  const p = manifest.project;
  const m = manifest.machine;

  // Shared chrome (Viewer Standard v1): tabs, header tools, shortcuts, collapsible panel
  kit = initKit({
    project: "valkyrie-4",
    title: `${p.name} ${p.version}`,
    canvas: renderer.domElement,
    overlay: overlayEl,
    render: () => renderer.render(scene, camera),
    tabs: ["model", "parts", "checks", "print"],
    onTab: (id) => {
      if (id !== "print" && bedSpec) exitPrintBedMode();
    },
    shortcuts: [
      { key: "V", label: "Print volume on / off", run: () => flipSwitch("volume") },
      { key: "D", label: "Dock zone on / off", run: () => flipSwitch("dock-zone") },
      { key: "B", label: "Parts of this repository on the print bed", run: () => showOnBed({ type: "own", ids: manifest.parts.map((x) => x.id) }) },
    ],
  });

  buildModelTab();
  buildPartsTab();
  buildChecksTab();
  buildPrintTab();

  $("hdr-summary").textContent = `${p.printer} · frame ${dims(m.frame_mm)} mm + ${mm(m.tophat_mm)} mm tophat · bed ${dims(m.bed_mm)} mm · ` +
    `${m.tools} tools · ${p.built ? p.status : "not built"}`;
  $("aside-status").textContent = `${p.name.toUpperCase()} / ${p.built ? p.status.toUpperCase() : "NOT BUILT"} · GATE ${manifest.gate.passed}/${manifest.gate.total}`;
  setStageTitle();
}

// Raycast hover tooltip & click-to-inspect part
const raycaster = new THREE.Raycaster();
const pointer = new THREE.Vector2();
let downPos = null;

function pickRecord(clientX, clientY) {
  if (bedSpec || !mediaEl.hidden || !records.length) return null;
  const rect = renderer.domElement.getBoundingClientRect();
  pointer.x = ((clientX - rect.left) / rect.width) * 2 - 1;
  pointer.y = -((clientY - rect.top) / rect.height) * 2 + 1;
  raycaster.setFromCamera(pointer, camera);
  const hits = raycaster.intersectObjects(records.filter((r) => r.group.visible).map((r) => r.mesh), false);
  // what the section cut removed cannot be picked
  const hit = hits.find((x) => sectionKey === "none" || clipPlane.distanceToPoint(x.point) >= 0);
  return hit ? records.find((r) => r.mesh === hit.object) : null;
}

renderer.domElement.addEventListener("pointermove", (e) => {
  const rec = pickRecord(e.clientX, e.clientY);
  if (!rec) { tipEl.hidden = true; renderer.domElement.style.cursor = "grab"; return; }
  renderer.domElement.style.cursor = "pointer";
  tipEl.textContent = `${rec.item.label} · ${KINDS[rec.item.kind].word.toLowerCase()}`;
  tipEl.style.left = `${e.clientX + 14}px`;
  tipEl.style.top = `${e.clientY + 14}px`;
  tipEl.hidden = false;
});
renderer.domElement.addEventListener("pointerleave", () => { tipEl.hidden = true; });
renderer.domElement.addEventListener("pointerdown", (e) => { downPos = [e.clientX, e.clientY]; });
renderer.domElement.addEventListener("pointerup", (e) => {
  if (!downPos || Math.hypot(e.clientX - downPos[0], e.clientY - downPos[1]) > 5) return;
  const rec = pickRecord(e.clientX, e.clientY);
  if (rec) selectPart(rec.item.id);
});
window.addEventListener("keydown", (e) => {
  if (e.key !== "Escape" || !kit) return;
  if (!mediaEl.hidden) hideMedia();
  else if (bedSpec) exitPrintBedMode();
  else selectPart(null);
});

function buildScene(objGroups, mtlColors) {
  const b = manifest.bounds_mm;
  assemblyGrid = new THREE.GridHelper(1600, 16, 0x3b485e, 0x1d2533);
  assemblyGrid.rotation.x = Math.PI / 2;
  assemblyGrid.position.set((b[0][0] + b[1][0]) / 2, (b[0][1] + b[1][1]) / 2, b[0][2]);
  scene.add(assemblyGrid);

  manifest.groups.forEach((item, index) => {
    const positions = objGroups.get(item.id);
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
    geo.computeVertexNormals();
    const metal = item.kind === "frame" ? 0.5 : item.kind === "bought" ? 0.3 : 0.05;
    const mat = new THREE.MeshStandardMaterial({
      metalness: metal, roughness: 0.5, side: THREE.DoubleSide,
      // where faces of two groups lie in one plane the later group is drawn in front
      polygonOffset: true, polygonOffsetFactor: -0.5 * index, polygonOffsetUnits: -index,
    });
    const mesh = new THREE.Mesh(geo, mat);
    const group = new THREE.Group();
    group.add(mesh);
    rootGroup.add(group);
    records.push({ item, group, mesh, mat, reference: mtlColors.get(item.id), legend: null });
    groupById.set(item.id, item);
  });
  for (const part of manifest.parts) partById.set(part.id, part);

  const m = manifest.machine;
  volumeBox = placedBox(m.print_volume.box_mm, 0x2fb344, 0.1);
  dockZoneBox = placedBox(m.dock_zone.box_mm, 0xf59f00, 0.14);
  placeMarker = unitBox(0xf04d10, 0.3);
  for (const o of [volumeBox, dockZoneBox, placeMarker]) {
    o.visible = false;
    rootGroup.add(o);
  }

  for (const c of manifest.callouts) {
    const rec = records.find((r) => r.item.id === c.group);
    const home = new THREE.Vector3(...c.anchor_mm);
    const at = new THREE.Vector3();
    // no label for a part that is hidden, that the section cut has removed at this point, or that the bed covers
    const seen = () => rec.group.visible && (c.below || !fromBelow)
      && (sectionKey === "none" || clipPlane.distanceToPoint(at.copy(home).add(rec.group.position)) >= 0);
    addCallout(callouts, c.id, c.label, c.group, (v) => v.copy(home).add(rec.group.position), seen);
  }
  const corner = (box) => new THREE.Vector3(box[1][0], box[0][1], box[1][2]);
  const volumeAt = corner(m.print_volume.box_mm);
  const zoneAt = corner(m.dock_zone.box_mm);
  addCallout(callouts, "volume", `Print volume ${dims(m.print_volume.size_mm)} mm`, null, (v) => v.copy(volumeAt), () => volumeBox.visible);
  addCallout(callouts, "dock-zone", `Dock zone, Y ${mm(m.dock_zone.y_mm[0])} to ${mm(m.dock_zone.y_mm[1])} mm`, null, (v) => v.copy(zoneAt), () => dockZoneBox.visible);
}

async function init() {
  const text = await load("manifest.json", "The viewer data");
  try {
    manifest = JSON.parse(text);
  } catch (err) {
    throw new Error(`manifest.json is not valid JSON (${err.message}). Run ${REGENERATE}.`);
  }
  checkManifest(manifest);
  printerId = manifest.printers[0].id;

  const [objText, mtlText] = await Promise.all([load(manifest.assembly, "The assembly model"), load(manifest.materials, "The assembly colours")]);
  const objGroups = parseObj(objText);
  const mtlColors = parseMtl(mtlText);
  const stale = manifest.groups.filter((g) => !objGroups.has(g.id) || objGroups.get(g.id).length !== 9 * g.triangles || !mtlColors.has(g.id));
  if (stale.length || objGroups.size !== manifest.groups.length) {
    throw new Error(`manifest.json no longer matches the assembly model (${stale.map((g) => g.id).join(", ") || "the model has another set of groups"}). Run ${REGENERATE}.`);
  }

  buildScene(objGroups, mtlColors);
  buildUI();
  syncLabelToggleUI();
  syncAvailability();
  applyColorsAndOpacity();
  setCameraView(manifest.views[0].id);
  kit.ready();

  const clock = new THREE.Clock();
  function animate() {
    requestAnimationFrame(animate);
    controls.update(clock.getDelta());
    renderer.render(scene, camera);
    updateCallouts();
  }
  animate();
}

init().catch((err) => {
  $("dimension").textContent = "The model did not load";
  throw err;
});
