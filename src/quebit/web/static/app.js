"use strict";

/* QueBit interface. No framework and no build step: each page is a function
   that returns HTML, and one set of delegated listeners handles every control. */

const $ = (selector, root = document) => root.querySelector(selector);
const esc = (value) =>
  String(value).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const fmt = (n) => Number(n).toLocaleString("en-GB");
const ratio = (a, b) => (b ? (a / b).toFixed(2) + "×" : "–");
const gateText = (g) => `${g.name} ${g.qubits.join(", ")}`;

// --- presets ------------------------------------------------------------------

const range = (n) => Array.from({ length: n }, (_, i) => i);
const PRESETS = [
  {
    key: "blocked",
    label: "Blocked gate (3 qubits, line)",
    chip: { shape: "line", n: 3 },
    text: "# Two H gates that cancel, then a gate\n# between qubits that are not connected.\nh 0\nh 0\ncx 0, 1\ncx 1, 2\ncx 0, 2",
  },
  {
    key: "far",
    label: "Far apart (8 qubits, line)",
    chip: { shape: "line", n: 8 },
    text: "h 0\ncx 0, 7\ncx 3, 4\ncx 7, 2",
  },
  {
    key: "fanout",
    label: "GHZ fan-out (6 qubits, line)",
    chip: { shape: "line", n: 6 },
    text: "h 0\n" + range(5).map((i) => `cx 0, ${i + 1}`).join("\n"),
  },
  {
    key: "bv",
    label: "Bernstein-Vazirani (6 qubits, 2 x 3 grid)",
    chip: { shape: "grid", rows: 2, cols: 3 },
    text: ["x 5", ...range(6).map((q) => `h ${q}`), ...range(5).map((q) => `cx ${q}, 5`), ...range(6).map((q) => `h ${q}`)].join("\n"),
  },
  {
    key: "pairs",
    label: "All pairs (5 qubits, ring)",
    chip: { shape: "ring", n: 5 },
    text: range(5).flatMap((a) => [`h ${a}`, ...range(5).filter((b) => b > a).map((b) => `cz ${a}, ${b}`)]).join("\n"),
  },
  {
    key: "qaoa",
    label: "QAOA pattern (8 qubits, 2 x 4 grid)",
    chip: { shape: "grid", rows: 2, cols: 4 },
    text: [...range(8).map((q) => `h ${q}`), ...range(8).map((i) => `cz ${i}, ${(i + 1) % 8}`), ...range(4).map((i) => `cz ${i}, ${i + 4}`)].join("\n"),
  },
  {
    key: "fanout32",
    label: "GHZ fan-out (32 qubits, heavy-hex)",
    chip: { shape: "heavyhex", rows: 3, cols: 9 },
    text: "h 0\n" + range(31).map((i) => `cx 0, ${i + 1}`).join("\n"),
  },
  {
    key: "qaoa32",
    label: "QAOA pattern (32 qubits, 4 x 8 grid)",
    chip: { shape: "grid", rows: 4, cols: 8 },
    text: [...range(32).map((q) => `h ${q}`), ...range(32).map((i) => `cz ${i}, ${(i + 1) % 32}`), ...range(16).map((i) => `cz ${i}, ${i + 16}`)].join("\n"),
  },
  {
    key: "bv64",
    label: "Bernstein-Vazirani (64 qubits, 8 x 8 grid)",
    chip: { shape: "grid", rows: 8, cols: 8 },
    text: ["x 63", ...range(64).map((q) => `h ${q}`), ...range(63).map((q) => `cx ${q}, 63`), ...range(64).map((q) => `h ${q}`)].join("\n"),
  },
  {
    key: "qaoa64",
    label: "QAOA pattern (64 qubits, 67-qubit heavy-hex)",
    chip: { shape: "heavyhex", rows: 5, cols: 11 },
    text: [...range(64).map((q) => `h ${q}`), ...range(64).map((i) => `cz ${i}, ${(i + 1) % 64}`), ...range(32).map((i) => `cz ${i}, ${i + 32}`)].join("\n"),
  },
];

// --- state ---------------------------------------------------------------------

const state = {
  preset: "blocked",
  text: PRESETS[0].text,
  chip: { ...PRESETS[0].chip },
  model: "naive",
  models: null, // registered models, from the server
  result: null,
  error: null,
  busy: false,
  stage: 4,
  step: 0,
  timer: null,
  bench: null,
  benchError: null,
  benchModel: null, // the model selected on the Iterations page
  runId: null,
  recording: false,
  recordError: null,
  label: "",
  notes: "",
};

try {
  const saved = JSON.parse(localStorage.getItem("quebit-source") || "null");
  if (saved && typeof saved.text === "string" && saved.chip) Object.assign(state, { text: saved.text, chip: saved.chip, preset: saved.preset || "", model: saved.model || "naive" });
} catch (e) {}

function saveSource() {
  try {
    localStorage.setItem("quebit-source", JSON.stringify({ text: state.text, chip: state.chip, preset: state.preset, model: state.model }));
  } catch (e) {}
}

async function api(path, body) {
  const options = body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {};
  const response = await fetch(path, options);
  return response.json();
}

async function compile() {
  stopPlaying();
  state.busy = true;
  saveSource();
  render();
  try {
    const result = await api("/api/compile", { text: state.text, chip: state.chip, model: state.model });
    if (result.error) {
      state.error = result.error;
    } else {
      // Models have different passes, so a new model starts on its final stage.
      const sameModel = state.result && state.result.model.key === result.model.key;
      state.result = result;
      state.error = null;
      state.step = 0;
      if (!sameModel || state.stage >= result.stages.length) state.stage = result.stages.length - 1;
    }
  } catch (e) {
    state.error = "Could not reach the QueBit server. Is `uv run quebit-web` still running?";
  }
  state.busy = false;
  render();
}

// The models live in the Python code, so ask again on every page visit: a model
// added to models.py appears without restarting anything.
async function loadModels() {
  try {
    const answer = await api("/api/models");
    if (answer.error) return false;
    state.models = answer.models;
    if (!answer.models.some((m) => m.key === state.model)) {
      state.model = answer.default;
      return true; // the saved model no longer exists
    }
  } catch (e) {}
  return false;
}

// Registered models first, then any that still have recorded runs but have
// since been removed from the code. The order fixes each model's colour.
function allModels() {
  const list = (state.models || []).map((m) => ({ ...m }));
  ((state.bench && state.bench.runs) || []).forEach((run) => {
    if (!list.some((m) => m.key === run.model)) list.push({ key: run.model, name: run.model_name || run.model, description: "", missing: true });
  });
  return list.map((m, i) => ({ ...m, color: MODEL_COLORS[i] || "var(--muted-foreground)" }));
}
const runsOf = (key) => state.bench.runs.filter((r) => r.model === key);
const bestOf = (runs) => runs.reduce((best, run) => (!best || run.totals.two_qubit_out <= best.totals.two_qubit_out ? run : best), null);

function selectBenchModel(key) {
  state.benchModel = key;
  const runs = runsOf(key);
  state.runId = runs.length ? runs[runs.length - 1].id : null;
}

async function loadBench() {
  try {
    const [bench] = await Promise.all([api("/api/benchmarks"), loadModels()]);
    // Totals from different versions of the suite cannot be compared, so only
    // runs of the newest version are shown. Older ones stay in runs.json.
    const version = Math.max(0, ...bench.runs.map((r) => r.suite_version || 1));
    bench.suite_version = version;
    bench.older = bench.runs.filter((r) => (r.suite_version || 1) !== version).length;
    bench.runs = bench.runs.filter((r) => (r.suite_version || 1) === version);
    if (bench.baselines && bench.baselines.suite_version !== version) {
      bench.stale = bench.baselines.suite_version;
      bench.baselines = null;
    }
    state.bench = bench;
    state.benchError = null;
    const runs = state.bench.runs, models = allModels();
    if (!models.some((m) => m.key === state.benchModel)) {
      selectBenchModel(runs.length ? runs[runs.length - 1].model : models.length ? models[0].key : null);
    } else if (!runs.some((r) => r.id === state.runId && r.model === state.benchModel)) {
      selectBenchModel(state.benchModel);
    }
  } catch (e) {
    state.benchError = "Could not reach the QueBit server. Is `uv run quebit-web` still running?";
  }
  render();
}

async function recordRun() {
  if (!state.label.trim()) {
    state.recordError = "Give the run a label first, for example “v1: look-ahead router”.";
    render();
    return;
  }
  state.recording = true;
  state.recordError = null;
  render();
  try {
    const run = await api("/api/runs", { label: state.label, notes: state.notes, model: state.benchModel });
    if (run.error) {
      state.recordError = run.error;
    } else {
      state.label = "";
      state.notes = "";
      state.runId = run.id;
    }
  } catch (e) {
    state.recordError = "Could not reach the QueBit server.";
  }
  state.recording = false;
  await loadBench();
}

// --- shell ---------------------------------------------------------------------

const ICONS = {
  compiler: '<path d="M4 6h10M4 12h16M4 18h10"/><circle cx="18" cy="6" r="2"/><circle cx="18" cy="18" r="2"/>',
  routing: '<circle cx="5" cy="6" r="2"/><circle cx="19" cy="18" r="2"/><path d="M7 6h7a3 3 0 0 1 0 6h-4a3 3 0 0 0 0 6h7"/>',
  benchmarks: '<path d="M4 19V5M4 19h16M8 15l4-5 3 3 4-6"/>',
  industry: '<path d="M5 20V10M12 20V4M19 20v-7"/>',
};
const PAGES = [
  { key: "compiler", group: "Compiler", label: "Pipeline", render: compilerPage },
  { key: "routing", group: "Compiler", label: "Routing", render: routingPage },
  { key: "benchmarks", group: "Measure", label: "Iterations", render: benchmarksPage },
  { key: "industry", group: "Measure", label: "Industry baselines", render: industryPage },
];

function currentPage() {
  const key = location.hash.replace(/^#\//, "");
  return PAGES.find((p) => p.key === key) || PAGES[0];
}

function renderShell() {
  const page = currentPage();
  const groups = [...new Set(PAGES.map((p) => p.group))];
  $("#nav").innerHTML = groups
    .map(
      (group) => `<div class="nav-group"><div class="nav-label">${group}</div><div class="nav-list">${PAGES.filter((p) => p.group === group)
        .map(
          (p) => `<a class="menu-button" href="#/${p.key}" ${p === page ? 'aria-current="page"' : ""}>
            <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${ICONS[p.key]}</svg>
            <span>${p.label}</span></a>`,
        )
        .join("")}</div></div>`,
    )
    .join("");
  $("#breadcrumb").innerHTML = `<span>${page.group}</span><span>›</span><b>${page.label}</b>`;
  document.title = `${page.label} · QueBit`;
  $("#theme-label").textContent = document.documentElement.classList.contains("dark") ? "Light theme" : "Dark theme";
}

let tips = [];
function tip(html) {
  tips.push(html);
  return `data-tip="${tips.length - 1}"`;
}

function render() {
  const focused = document.activeElement && document.activeElement.dataset ? document.activeElement.dataset.bind : null;
  const caret = focused && document.activeElement.selectionStart;
  tips = [];
  renderShell();
  $("#page").innerHTML = currentPage().render();
  if (currentPage().key === "routing") updateRouting();
  drawCharts();
  if (focused) {
    const again = $(`[data-bind="${focused}"]`);
    if (again) {
      again.focus();
      if (caret != null && again.setSelectionRange) try { again.setSelectionRange(caret, caret); } catch (e) {}
    }
  }
}

// --- shared pieces -------------------------------------------------------------

function statCard({ label, value, badge = "", foot = "", hint = "" }) {
  return `<div class="card stat"><div class="stat-top"><div class="stat-label">${label}</div>${badge}</div>
    <div class="stat-value">${value}</div>
    ${foot ? `<div class="stat-foot">${foot}</div>` : ""}${hint ? `<div class="stat-hint">${hint}</div>` : ""}</div>`;
}

const SHAPES = { line: "Line", ring: "Ring", grid: "Grid", heavyhex: "Heavy-hex (IBM style)", star: "Star", full: "Fully connected" };

// Smallest heavy-hex chip, of a few standard proportions, with at least n qubits.
function heavyHexFor(n) {
  const size = (rows, cols) => rows * cols + range(rows - 1).reduce((sum, r) => sum + Math.ceil((cols - (r % 2 ? 2 : 0)) / 4), 0);
  const options = [[2, 7], [3, 9], [4, 11], [5, 11], [6, 13], [7, 15]];
  const [rows, cols] = options.find(([r, c]) => size(r, c) >= n) || options[options.length - 1];
  return { shape: "heavyhex", rows, cols };
}

function chipLabel(chip) {
  if (chip.shape === "grid") return `Grid ${chip.rows} × ${chip.cols}`;
  if (chip.shape === "heavyhex") return `Heavy-hex, ${chip.rows} rows of ${chip.cols}, ${chip.n} qubits`;
  return `${SHAPES[chip.shape]}, ${chip.n} qubits`;
}

function sourceControls() {
  const c = state.chip;
  const size =
    c.shape === "grid" || c.shape === "heavyhex"
      ? `<label class="label">Rows<input class="field" type="number" min="1" max="16" value="${c.rows}" data-bind="rows"></label>
         <label class="label">${c.shape === "grid" ? "Columns" : "Qubits per row"}<input class="field" type="number" min="${c.shape === "grid" ? 1 : 2}" max="32" value="${c.cols}" data-bind="cols"></label>`
      : `<label class="label">Qubits<input class="field" type="number" min="2" max="128" value="${c.n}" data-bind="n"></label>`;
  const models = state.models || [{ key: state.model, name: state.model, description: "" }];
  const current = models.find((m) => m.key === state.model);
  return `<label class="label">Model
      <select class="field" data-bind="model">
        ${models.map((m) => `<option value="${esc(m.key)}" ${m.key === state.model ? "selected" : ""}>${esc(m.name)}</option>`).join("")}
      </select>${current && current.description ? `<span class="card-note" style="font-weight:400">${esc(current.description)}</span>` : ""}</label>
    <label class="label">Example
      <select class="field" data-bind="preset">
        ${state.preset ? "" : '<option value="" selected>Custom circuit</option>'}
        ${PRESETS.map((p) => `<option value="${p.key}" ${p.key === state.preset ? "selected" : ""}>${p.label}</option>`).join("")}
      </select></label>
    <div class="row">
      <label class="label">Chip shape
        <select class="field" data-bind="shape">
          ${Object.keys(SHAPES).map((s) => `<option value="${s}" ${s === c.shape ? "selected" : ""}>${SHAPES[s]}</option>`).join("")}
        </select></label>
      ${size}
    </div>`;
}

function compileStats() {
  const s = state.result.summary;
  return `<div class="stat-grid">
    ${statCard({ label: "Two-qubit gates", value: fmt(s.two_qubit_out), hint: `${fmt(s.two_qubit_in)} in the original circuit` })}
    ${statCard({ label: "SWAPs added", value: fmt(s.swaps_added), hint: "Each one costs 3 CX gates" })}
    ${statCard({ label: "Two-qubit depth", value: fmt(s.depth_out), hint: `${fmt(s.depth_in)} in the original circuit` })}
    ${statCard({ label: "Overhead", value: ratio(s.two_qubit_out, s.two_qubit_in), hint: "Two-qubit gates out ÷ in" })}
  </div>`;
}

function checks() {
  const s = state.result.summary;
  const fits = s.legal ? '<span class="badge success">Fits the chip</span>' : '<span class="badge danger">Does not fit the chip</span>';
  const same =
    s.verified === true
      ? '<span class="badge success">Same result as the original (simulated)</span>'
      : s.verified === false
        ? '<span class="badge danger">Result differs from the original</span>'
        : `<span class="badge outline">Not simulated: ${esc(s.verified_reason)}</span>`;
  return `<div class="row" style="gap:0.5rem">${fits}${same}</div>`;
}

// --- circuit diagram -------------------------------------------------------------

function drawCircuit(gates, wires, prefix, added) {
  const LIMIT = 600;
  const shown = gates.slice(0, LIMIT);
  const free = new Array(wires).fill(0);
  const placed = shown.map((g) => {
    const lo = Math.min(...g.qubits), hi = Math.max(...g.qubits);
    let col = 0;
    for (let q = lo; q <= hi; q++) col = Math.max(col, free[q]);
    for (let q = lo; q <= hi; q++) free[q] = col + 1;
    return { ...g, col };
  });
  const CW = 34, RH = 34, LEFT = 40, TOP = 18;
  const cols = Math.max(1, ...free);
  const width = LEFT + cols * CW + 12, height = TOP * 2 + (wires - 1) * RH;
  const y = (q) => TOP + q * RH, x = (col) => LEFT + col * CW + CW / 2;
  let svg = "";
  for (let q = 0; q < wires; q++) {
    svg += `<text class="wire-label" x="0" y="${y(q) + 4}">${prefix}${q}</text><line class="wire" x1="${LEFT - 6}" y1="${y(q)}" x2="${width}" y2="${y(q)}"/>`;
  }
  placed.forEach((g, i) => {
    const cx = x(g.col);
    const cross = (q) => `<path class="cross" d="M${cx - 5} ${y(q) - 5}l10 10M${cx + 5} ${y(q) - 5}l-10 10"/>`;
    let body;
    if (g.qubits.length === 1) {
      body = `<rect class="box" x="${cx - 11}" y="${y(g.qubits[0]) - 11}" width="22" height="22" rx="5"/><text class="box-text" x="${cx}" y="${y(g.qubits[0])}">${g.name.toUpperCase()}</text>`;
    } else {
      const [a, b] = g.qubits;
      const link = `<line class="link" x1="${cx}" y1="${y(a)}" x2="${cx}" y2="${y(b)}"/>`;
      if (g.name === "cx") body = `${link}<circle class="dot" cx="${cx}" cy="${y(a)}" r="4"/><circle class="target" cx="${cx}" cy="${y(b)}" r="8"/><path class="link" d="M${cx - 8} ${y(b)}h16M${cx} ${y(b) - 8}v16"/>`;
      else if (g.name === "cz") body = `${link}<circle class="dot" cx="${cx}" cy="${y(a)}" r="4"/><circle class="dot" cx="${cx}" cy="${y(b)}" r="4"/>`;
      else body = `${link}${cross(a)}${cross(b)}`;
    }
    svg += `<g class="${added && added[i] ? "added" : ""}"><title>${esc(gateText(g))}${added && added[i] ? " (added by the router)" : ""}</title>${body}</g>`;
  });
  const more = gates.length > LIMIT ? `<p class="card-note" style="margin-top:0.5rem">Showing the first ${LIMIT} of ${fmt(gates.length)} gates.</p>` : "";
  return `<svg width="${width}" height="${height}" viewBox="0 0 ${width} ${height}" role="img" aria-label="Circuit diagram with ${gates.length} gates">${svg}</svg>${more}`;
}

// --- page: compiler --------------------------------------------------------------

function compilerPage() {
  const r = state.result;
  let right;
  if (!r) {
    right = `<div class="card"><div class="empty">${state.busy ? "Compiling…" : "Compile a circuit to see each stage of the pipeline."}</div></div>`;
  } else {
    const stage = r.stages[state.stage];
    const added = state.stage === r.routed_stage ? r.trace.steps.map((s) => s.inserted) : null;
    const wires = stage.space === "program" ? "Wires are program qubits." : "Wires are physical qubits.";
    right = `${compileStats()}
      <div class="card">
        <div class="card-header"><div class="card-tabs" role="tablist">
          ${r.stages.map((s, i) => `<button class="card-tab" role="tab" aria-selected="${i === state.stage}" data-action="stage" data-i="${i}">${i + 1}. ${s.name} <span class="count">${s.two_qubit}</span></button>`).join("")}
        </div></div>
        <div class="card-content" style="padding-bottom:0.25rem"><p class="muted">${esc(stage.note)} ${wires} ${fmt(stage.gates.length)} gates, ${fmt(stage.two_qubit)} of them two-qubit.</p></div>
        <div class="diagram">${drawCircuit(stage.gates, r.chip.n, stage.space === "program" ? "q" : "p", added)}</div>
        <div class="gate-list">${stage.gates.map((g, i) => `<span class="gate-chip ${added && added[i] ? "added" : ""}">${esc(gateText(g))}</span>`).join("")}</div>
        <div class="card-footer">${checks()}</div>
      </div>`;
  }
  return `<div class="page-head"><div><h1>Compiler pipeline</h1>
      <p>Pick a model, write a circuit, choose a chip, and see what each pass of that model does to it. The numbers on the tabs are two-qubit gate counts.</p></div></div>
    <div class="split compiler">
      <div class="column">
        <div class="card"><div class="card-header"><div class="card-title">Circuit and chip</div></div>
          <div class="card-content stack">
            ${sourceControls()}
            <label class="label">Circuit, one gate per line
              <textarea class="field" rows="12" spellcheck="false" data-bind="text">${esc(state.text)}</textarea></label>
            ${state.error ? `<div class="error">${esc(state.error)}</div>` : ""}
            <button class="button" data-action="compile" ${state.busy ? "disabled" : ""}>${state.busy ? "Compiling…" : "Compile"}</button>
          </div>
          <div class="card-footer">Gates: <code>h x y z s t</code> on one qubit, <code>cx cz swap</code> on two. Lines starting with <code>#</code> are comments.</div>
        </div>
      </div>
      <div class="column">${right}</div>
    </div>`;
}

// --- page: routing ---------------------------------------------------------------

function chipPositions(chip) {
  const n = chip.n, S = n > 40 ? 60 : 76;
  let points;
  if (chip.positions) {
    points = chip.positions.map(([px, py]) => [px * S, py * S]);
  } else if (chip.shape === "grid") {
    points = range(n).map((i) => [(i % chip.cols) * S, Math.floor(i / chip.cols) * S]);
  } else if (chip.shape === "line") {
    const per = Math.min(n, 10); // long lines snake back and forth
    points = range(n).map((i) => {
      const row = Math.floor(i / per), col = i % per;
      return [(row % 2 ? per - 1 - col : col) * S, row * S];
    });
  } else {
    const onCircle = chip.shape === "star" ? n - 1 : n;
    const radius = Math.max(70, (onCircle * S) / (2 * Math.PI));
    const around = (k) => [radius * Math.cos(-Math.PI / 2 + (2 * Math.PI * k) / onCircle), radius * Math.sin(-Math.PI / 2 + (2 * Math.PI * k) / onCircle)];
    points = chip.shape === "star" ? range(n).map((i) => (i === 0 ? [0, 0] : around(i - 1))) : range(n).map(around);
  }
  const minX = Math.min(...points.map((p) => p[0])), minY = Math.min(...points.map((p) => p[1]));
  const PAD = 34;
  points = points.map(([px, py]) => [px - minX + PAD, py - minY + PAD]);
  return { points, width: Math.max(...points.map((p) => p[0])) + PAD + 14, height: Math.max(...points.map((p) => p[1])) + PAD + 8 };
}

function drawChip(result) {
  const { points, width, height } = chipPositions(result.chip);
  const used = new Set(result.stages[0].gates.flatMap((g) => g.qubits));
  const edges = result.chip.connections
    .map(([a, b]) => `<line class="edge" data-edge="${a}-${b}" x1="${points[a][0]}" y1="${points[a][1]}" x2="${points[b][0]}" y2="${points[b][1]}"/>`)
    .join("");
  const sites = points
    .map(([px, py], i) => `<circle class="site" data-site="${i}" cx="${px}" cy="${py}" r="22"/><text class="site-label" x="${px + 26}" y="${py + 27}">p${i}</text>`)
    .join("");
  const tokens = range(result.chip.n)
    .map((q) => `<g class="token ${used.has(q) ? "" : "idle"}" data-token="${q}"><circle r="14"/><text>q${q}</text></g>`)
    .join("");
  return `<svg id="chip-svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}" role="img" aria-label="Chip layout with the current position of each program qubit">${edges}${sites}${tokens}</svg>`;
}

const STEP_LIST_LIMIT = 1500;

function routingPage() {
  const r = state.result;
  const head = `<div class="page-head"><div><h1>Routing</h1>
      <p>Step through the router’s decisions. Dark discs are program qubits; the rings they sit on are physical qubits. A SWAP moves two discs along a connection.</p></div></div>
    <div class="card"><div class="card-content stack">${sourceControls()}
      ${state.error ? `<div class="error">${esc(state.error)}</div>` : ""}
      <p class="card-note">To change the gates themselves, edit the circuit on the <a href="#/compiler" style="text-decoration:underline">Pipeline</a> page.</p></div></div>`;
  if (!r) return `${head}<div class="card"><div class="empty">${state.busy ? "Compiling…" : "Nothing compiled yet."}</div></div>`;
  const steps = r.trace.steps;
  return `${head}${compileStats()}
    <div class="split routing">
      <div class="card">
        <div class="card-header"><div class="card-title">Chip</div><div class="card-note">${chipLabel(r.chip)}</div></div>
        <div class="chip-view">${drawChip(r)}</div>
        <div class="card-content" style="padding-top:0"><div class="legend">
          <span><i class="swatch dot" style="--c:var(--primary)"></i>Program qubit in use</span>
          <span><i class="swatch dot" style="--c:var(--muted);box-shadow:0 0 0 1px var(--border)"></i>Unused</span>
          <span><i class="swatch" style="--c:var(--info)"></i>Gate running</span>
          <span><i class="swatch" style="--c:var(--warning)"></i>SWAP added</span>
        </div></div>
        <div class="controls">
          <button class="button outline" data-action="prev">Back</button>
          <button class="button" data-action="play" id="play-button">Play</button>
          <button class="button outline" data-action="next">Next</button>
          <input type="range" min="0" max="${steps.length}" value="${state.step}" data-bind="step" aria-label="Step">
          <span class="count" id="step-count"></span>
        </div>
        <div class="narration" id="narration"></div>
      </div>
      <div class="card">
        <div class="card-header"><div class="card-title">Router output</div><div class="card-note">${fmt(steps.length)} steps</div></div>
        <div class="steps" id="steps">
          <button class="step" data-action="step" data-i="0"><span class="n">0</span><span class="badge outline">Start</span><span class="why">Starting placement</span></button>
          ${steps
            .slice(0, STEP_LIST_LIMIT)
            .map(
              (s, i) => `<button class="step" data-action="step" data-i="${i + 1}"><span class="n">${i + 1}</span>
                ${s.inserted ? '<span class="badge warning">SWAP</span>' : '<span class="badge info">Gate</span>'}
                <span class="why"><span class="what">${esc(gateText(s))}</span>${s.inserted ? `<span class="for">for ${esc(s.serves)}</span>` : ""}</span></button>`,
            )
            .join("")}
          ${steps.length > STEP_LIST_LIMIT ? `<p class="card-note" style="padding:0.75rem 1rem">Listing the first ${fmt(STEP_LIST_LIMIT)} of ${fmt(steps.length)} steps. The slider and Play still cover all of them.</p>` : ""}
        </div>
      </div>
    </div>`;
}

function updateRouting() {
  const r = state.result, svg = $("#chip-svg");
  if (!r || !svg) return;
  const steps = r.trace.steps;
  state.step = Math.max(0, Math.min(state.step, steps.length));
  const step = state.step ? steps[state.step - 1] : null;
  const placement = step ? step.placement : r.trace.start;
  const { points } = chipPositions(r.chip);
  placement.forEach((phys, q) => {
    $(`[data-token="${q}"]`, svg).style.transform = `translate(${points[phys][0]}px, ${points[phys][1]}px)`;
  });
  svg.querySelectorAll(".gate, .swap").forEach((el) => el.classList.remove("gate", "swap"));
  const identity = r.trace.start.every((phys, q) => phys === q);
  let words = `Start. ${identity ? "Every program qubit q sits on the physical qubit p with the same number." : "Each program qubit q sits on the physical qubit p this model chose for it."} Press Next or Play to watch the router work.`;
  if (step) {
    const kind = step.inserted ? "swap" : "gate";
    step.qubits.forEach((p) => $(`[data-site="${p}"]`, svg).classList.add(kind));
    if (step.qubits.length === 2) {
      const [a, b] = [...step.qubits].sort((m, n) => m - n);
      const edge = $(`[data-edge="${a}-${b}"]`, svg);
      if (edge) edge.classList.add(kind);
    }
    const where = step.qubits.map((p) => "p" + p).join(" and ");
    if (step.inserted) words = `<b>SWAP on ${where}.</b> The router added this for “${esc(step.serves)}”, to bring qubits that need to interact closer together. It costs 3 CX gates.`;
    else if (step.qubits.length === 2) words = `<b>“${esc(step.serves)}” runs on ${where}.</b> Those two physical qubits are connected, so the gate can run.`;
    else words = `<b>“${esc(step.serves)}” runs on ${where}.</b> Single-qubit gates never need routing.`;
  }
  $("#narration").innerHTML = words;
  $("#step-count").textContent = `Step ${state.step} of ${steps.length}`;
  $('[data-bind="step"]').value = state.step;
  $("#play-button").textContent = state.timer ? "Pause" : "Play";
  document.querySelectorAll("#steps .step").forEach((el, i) => {
    if (i === state.step) {
      el.setAttribute("aria-current", "step");
      const box = $("#steps");
      if (el.offsetTop < box.scrollTop || el.offsetTop + el.offsetHeight > box.scrollTop + box.clientHeight) box.scrollTop = el.offsetTop - box.clientHeight / 2;
    } else el.removeAttribute("aria-current");
  });
}

function stopPlaying() {
  clearInterval(state.timer);
  state.timer = null;
}

function togglePlaying() {
  if (state.timer) {
    stopPlaying();
  } else {
    if (state.step >= state.result.trace.steps.length) state.step = 0;
    state.timer = setInterval(() => {
      if (state.step >= state.result.trace.steps.length) stopPlaying();
      else state.step += 1;
      updateRouting();
    }, 800);
  }
  updateRouting();
}

// --- benchmark helpers -------------------------------------------------------------

// Colours are fixed per series and never reused: our models take them in
// registration order, and Qiskit and TKET keep their own two.
// This order (models, then TKET, then Qiskit) was checked so that neighbouring
// colours stay distinct, including for colour-blind readers. A fifth model
// and beyond are drawn grey.
const MODEL_COLORS = ["var(--series-1)", "var(--series-4)", "var(--series-5)", "var(--series-6)"];
const TOOLS = [
  { key: "tket", name: "TKET", color: "var(--series-3)" },
  { key: "qiskit", name: "Qiskit", color: "var(--series-2)" },
];
const dot = (color) => `<i class="swatch dot" style="--c:${color}"></i>`;
const tool = (key) => (state.bench && state.bench.baselines ? state.bench.baselines.tools.find((t) => t.key === key) : null);
const when = (iso) => new Date(iso).toLocaleString("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });

function legend(series) {
  return `<div class="legend">${series.map((s) => `<span>${dot(s.color)}${esc(s.name)}</span>`).join("")}</div>`;
}

function tipLine(series, value) {
  return `<div class="line"><span>${dot(series.color)}${esc(series.name)}</span><i>${value == null ? "–" : fmt(value)}</i></div>`;
}

function codeCell(run) {
  const git = run.git;
  if (!git || !git.commit) return `<span ${tip("Fingerprint of the code this run used. No git commit was recorded.")}>${esc(run.code_hash)}</span>`;
  return git.uncommitted
    ? `<span ${tip(`Commit ${esc(git.commit)} plus edits that were not committed, so this exact code cannot be checked out again.`)}>${esc(git.commit)} + edits</span>`
    : `<span ${tip(`Git commit. Run <code>git checkout ${esc(git.commit)}</code> to get this exact code back.`)}>${esc(git.commit)}</span>`;
}

function niceMax(value) {
  const power = 10 ** Math.floor(Math.log10(Math.max(value, 1)));
  return [1, 2, 2.5, 5, 10].map((m) => m * power).find((v) => v >= value);
}

function deltaBadge(now, before) {
  if (before == null || before === 0) return "";
  const change = ((now - before) / before) * 100;
  if (Math.abs(change) < 0.05) return '<span class="badge outline">No change</span>';
  // Fewer gates is the goal, so a drop is the good direction.
  return `<span class="badge ${change < 0 ? "success" : "danger"}">${change < 0 ? "↓" : "↑"} ${Math.abs(change).toFixed(1)}%</span>`;
}

// --- page: benchmarks --------------------------------------------------------------

function benchmarksPage() {
  const head = `<div class="page-head"><div><h1>Iterations</h1>
    <p>Each model keeps its own history. Record a run each time you change a model. The suite is fixed at 66 cases (6 circuit families, at 8, 16, 32 and 64 qubits, on line, grid and heavy-hex chips), so totals are comparable between iterations and between models.</p></div></div>`;
  if (state.benchError) return `${head}<div class="error">${esc(state.benchError)}</div>`;
  if (!state.bench) return `${head}<div class="card"><div class="empty">Loading…</div></div>`;
  const models = allModels();
  const qiskit = tool("qiskit"), tket = tool("tket");
  const notices = `${state.bench.older ? `<div class="card"><div class="card-content"><p class="muted">${fmt(state.bench.older)} earlier ${state.bench.older === 1 ? "run was" : "runs were"} recorded on an older, smaller version of the suite and ${state.bench.older === 1 ? "is" : "are"} not shown, because totals over different cases cannot be compared. ${state.bench.older === 1 ? "It is" : "They are"} still in <code>benchmarks/runs.json</code>.</p></div></div>` : ""}${state.bench.stale ? `<div class="error">The Qiskit and TKET baselines were measured on suite version ${state.bench.stale}, not the current version ${state.bench.suite_version}. Run <code>uv run --group baselines quebit-baselines</code> to refresh them.</div>` : ""}`;
  const model = models.find((m) => m.key === state.benchModel);
  if (!model) return `${head}<div class="card"><div class="empty">No models are registered. Add one in <code>src/quebit/models.py</code>.</div></div>`;

  const modelRows = models.map((m) => {
    const runs = runsOf(m.key), latest = runs[runs.length - 1], best = bestOf(runs);
    const against = (t) => (best && t ? ratio(best.totals.two_qubit_out, t.totals.two_qubit_out) : "–");
    return `<tr class="selectable" data-action="model" data-key="${esc(m.key)}" aria-selected="${m.key === model.key}">
      <td class="wrap"><b style="font-weight:500">${dot(m.color)}&nbsp; ${esc(m.name)}</b> ${m.missing ? '<span class="badge outline">No longer in the code</span>' : ""}
        ${m.description ? `<div class="card-note">${esc(m.description)}</div>` : ""}</td>
      <td class="mono">${esc(m.key)}</td><td class="num">${runs.length}</td>
      <td class="num">${latest ? fmt(latest.totals.two_qubit_out) : "–"}</td><td class="num">${best ? fmt(best.totals.two_qubit_out) : "–"}</td>
      <td class="num">${against(qiskit)}</td><td class="num">${against(tket)}</td></tr>`;
  });
  const modelsCard = `<div class="card"><div class="card-header"><div class="card-title">Models</div><div class="card-note">Select a model to record and inspect its iterations</div></div>
    <div class="table-wrap"><table><thead><tr><th>Model</th><th>Key</th><th class="num">Iterations</th><th class="num">Latest</th><th class="num">Best</th><th class="num">Best against Qiskit</th><th class="num">Best against TKET</th></tr></thead>
    <tbody>${modelRows.join("")}</tbody></table></div>
    <div class="card-footer">Latest and Best are total two-qubit gates over all cases of the suite. New models are added in <code>src/quebit/models.py</code>.</div></div>`;

  const recorder = model.missing
    ? ""
    : `<div class="card"><div class="card-header"><div class="card-title">Record an iteration of “${esc(model.name)}”</div></div>
    <div class="card-content stack"><div class="row">
      <label class="label" style="flex:1 1 12rem">Label<input class="field" data-bind="label" value="${esc(state.label)}" placeholder="v1: look-ahead router"></label>
      <label class="label" style="flex:2 1 16rem">What changed (optional)<input class="field" data-bind="notes" value="${esc(state.notes)}" placeholder="Scores each SWAP against the next 5 gates"></label>
      <button class="button" data-action="record" ${state.recording ? "disabled" : ""}>${state.recording ? "Running the suite…" : "Record run"}</button>
    </div>${state.recordError ? `<div class="error">${esc(state.recordError)}</div>` : ""}</div>
    <div class="card-footer">Runs this model’s code as it is on disk and appends the result to <code>benchmarks/runs.json</code>. From a terminal: <code>uv run quebit-bench --model ${esc(model.key)} --label "…"</code></div></div>`;

  const chart = state.bench.runs.length
    ? `<div class="card"><div class="card-header"><div class="card-title">Total two-qubit gates after compiling, by iteration</div>${legend([...models.filter((m) => runsOf(m.key).length), ...TOOLS.filter((t) => tool(t.key))])}</div>
      <div class="chart" id="trend-chart"></div>
      <div class="card-footer">Lower is better. Runs are in the order they were recorded, one line per model. The Qiskit and TKET lines are their totals on the same cases.</div></div>`
    : "";

  const runs = runsOf(model.key);
  if (!runs.length) return `${head}${notices}${modelsCard}${recorder}${chart}<div class="card"><div class="empty">No runs recorded for “${esc(model.name)}” yet. Record the first one to set its baseline.</div></div>`;

  const latest = runs[runs.length - 1], previous = runs[runs.length - 2];
  const selected = runs.find((r) => r.id === state.runId) || latest;
  const stats = `<div class="stat-grid">
    ${statCard({ label: "Two-qubit gates", value: fmt(latest.totals.two_qubit_out), badge: deltaBadge(latest.totals.two_qubit_out, previous && previous.totals.two_qubit_out), hint: `Latest run of this model, all ${latest.cases.length} cases. ${fmt(latest.totals.two_qubit_in)} before compiling` })}
    ${statCard({ label: "SWAPs added", value: fmt(latest.totals.swaps_added), badge: deltaBadge(latest.totals.swaps_added, previous && previous.totals.swaps_added), hint: `Latest run of this model, all ${latest.cases.length} cases` })}
    ${statCard({ label: "Against Qiskit", value: qiskit ? ratio(latest.totals.two_qubit_out, qiskit.totals.two_qubit_out) : "–", hint: qiskit ? `Qiskit needs ${fmt(qiskit.totals.two_qubit_out)}. Below 1.00× means we win` : "No baseline measured" })}
    ${statCard({ label: "Against TKET", value: tket ? ratio(latest.totals.two_qubit_out, tket.totals.two_qubit_out) : "–", hint: tket ? `TKET needs ${fmt(tket.totals.two_qubit_out)}. Below 1.00× means we win` : "No baseline measured" })}
  </div>`;

  const runRows = [...runs].reverse().map((run) => {
    const v = run.verified;
    const check = !run.all_legal
      ? '<span class="badge danger">Illegal output</span>'
      : v.failed
        ? `<span class="badge danger">${v.failed} wrong</span>`
        : v.passed
          ? `<span class="badge success">${v.passed} verified</span>`
          : '<span class="badge outline">Fits chip, not simulated</span>';
    return `<tr class="selectable" data-action="run" data-id="${run.id}" aria-selected="${run.id === selected.id}">
      <td class="wrap"><b style="font-weight:500">${esc(run.label)}</b>${run.notes ? `<div class="card-note">${esc(run.notes)}</div>` : ""}</td>
      <td>${when(run.recorded_at)}</td><td class="mono">${codeCell(run)}</td>
      <td class="num">${fmt(run.totals.two_qubit_out)}</td><td class="num">${fmt(run.totals.swaps_added)}</td>
      <td class="num">${fmt(run.totals.depth_out)}</td><td class="num">${fmt(run.totals.time_ms.toFixed(1))} ms</td>
      <td class="num">${qiskit ? ratio(run.totals.two_qubit_out, qiskit.totals.two_qubit_out) : "–"}</td><td>${check}</td></tr>`;
  });

  const caseRows = selected.cases.map((c) => {
    const q = qiskit && qiskit.cases[c.id], t = tket && tket.cases[c.id];
    const others = [q, t].filter(Boolean).map((o) => o.two_qubit_out);
    const best = Math.min(c.two_qubit_out, ...others);
    const mark = (value) => (value === best ? ' class="num best"' : ' class="num"');
    const verdict = !others.length
      ? ""
      : c.two_qubit_out <= Math.min(...others)
        ? '<span class="badge success">Best or equal</span>'
        : `<span class="badge outline">${ratio(c.two_qubit_out, Math.min(...others))} the best</span>`;
    return `<tr><td>${esc(c.family_label)}</td><td class="num">${c.qubits}</td><td>${chipName(c.chip)}</td><td class="num">${fmt(c.two_qubit_in)}</td>
      <td${mark(c.two_qubit_out)}>${fmt(c.two_qubit_out)}</td><td${q ? mark(q.two_qubit_out) : ' class="num"'}>${q ? fmt(q.two_qubit_out) : "–"}</td>
      <td${t ? mark(t.two_qubit_out) : ' class="num"'}>${t ? fmt(t.two_qubit_out) : "–"}</td><td>${verdict}</td></tr>`;
  });

  return `${head}${notices}${modelsCard}${recorder}${stats}${chart}
    <div class="card"><div class="card-header"><div class="card-title">Iterations of “${esc(model.name)}”</div><div class="card-note">Newest first. Select a run to see its cases below</div></div>
      <div class="table-wrap"><table><thead><tr><th>Iteration</th><th>Recorded</th><th>Code</th><th class="num">Two-qubit gates</th><th class="num">SWAPs added</th><th class="num">Two-qubit depth</th><th class="num">Compile time</th><th class="num">Against Qiskit</th><th>Checks</th></tr></thead>
      <tbody>${runRows.join("")}</tbody></table></div></div>
    <div class="card"><div class="card-header"><div class="card-title">Cases in “${esc(selected.label)}”</div><div class="card-note">Two-qubit gates after compiling. The lowest in each row is bold</div></div>
      <div class="table-wrap"><table><thead><tr><th>Circuit</th><th class="num">Qubits</th><th>Chip</th><th class="num">Before</th><th class="num">${esc(model.name)}</th><th class="num">Qiskit</th><th class="num">TKET</th><th>Result</th></tr></thead>
      <tbody>${caseRows.join("")}</tbody></table></div></div>`;
}

function drawTrend(el) {
  const runs = state.bench.runs;
  const models = allModels().filter((m) => runsOf(m.key).length);
  const byKey = Object.fromEntries(models.map((m) => [m.key, m]));
  const refs = TOOLS.map((series) => ({ series, tool: tool(series.key) })).filter((r) => r.tool);
  // Each line is named at its right-hand end, so leave room for the longest name.
  const ends = [
    ...models.map((m) => ({ series: m, value: runsOf(m.key).at(-1).totals.two_qubit_out })),
    ...refs.map((r) => ({ series: r.series, value: r.tool.totals.two_qubit_out })),
  ];
  const W = el.clientWidth - 32, H = 250, L = 46, T = 10, B = 30;
  const R = Math.min(W / 3, Math.max(92, 26 + 6.6 * Math.max(...ends.map((e) => `${e.series.name} ${fmt(e.value)}`.length))));
  const top = niceMax(Math.max(...runs.map((r) => r.totals.two_qubit_out), ...refs.map((r) => r.tool.totals.two_qubit_out)));
  const y = (v) => T + (H - T - B) * (1 - v / top);
  const x = (i) => (runs.length === 1 ? (L + W - R) / 2 : L + 16 + ((W - R - L - 32) * i) / (runs.length - 1));
  let svg = "";
  for (let k = 0; k <= 4; k++) {
    const v = (top * k) / 4;
    svg += `<line class="grid" x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}"/><text class="axis-text" x="${L - 8}" y="${y(v) + 4}" text-anchor="end">${fmt(v)}</text>`;
  }
  const every = Math.ceil(runs.length / Math.max(1, Math.floor((W - R - L) / 90)));
  runs.forEach((run, i) => {
    if (i % every === 0 || i === runs.length - 1) {
      const text = run.label.length > 16 ? run.label.slice(0, 15) + "…" : run.label;
      svg += `<text class="axis-text" x="${x(i)}" y="${H - 8}" text-anchor="middle">${esc(text)}</text>`;
    }
  });
  refs.forEach((r) => {
    const v = r.tool.totals.two_qubit_out;
    svg += `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="${r.series.color}" stroke-width="2"/>`;
  });
  models.forEach((m) => {
    const points = runs.map((run, i) => (run.model === m.key ? `${x(i)},${y(run.totals.two_qubit_out)}` : null)).filter(Boolean);
    svg += `<polyline fill="none" stroke="${m.color}" stroke-width="2" stroke-linejoin="round" points="${points.join(" ")}"/>`;
  });
  runs.forEach((run, i) => {
    svg += `<circle cx="${x(i)}" cy="${y(run.totals.two_qubit_out)}" r="5" fill="${byKey[run.model].color}" stroke="var(--card)" stroke-width="2"/>`;
  });
  // Nudge the end labels apart if they would overlap.
  const labels = ends.map((l) => ({ ...l, at: y(l.value) })).sort((a, b) => a.at - b.at);
  for (let i = 1; i < labels.length; i++) labels[i].at = Math.max(labels[i].at, labels[i - 1].at + 14);
  const overflow = labels.length ? Math.max(0, labels[labels.length - 1].at - (H - B)) : 0;
  labels.forEach((l) => {
    const at = l.at - overflow;
    svg += `<circle cx="${W - R + 10}" cy="${at}" r="3.5" fill="${l.series.color}"/><text class="end-label" x="${W - R + 18}" y="${at + 4}">${esc(l.series.name)} ${fmt(l.value)}</text>`;
  });
  const band = runs.length === 1 ? W - R - L : (W - R - L - 32) / (runs.length - 1);
  runs.forEach((run, i) => {
    const html = `<b>${esc(run.label)}</b>${tipLine(byKey[run.model], run.totals.two_qubit_out)}${refs.map((r) => tipLine(r.series, r.tool.totals.two_qubit_out)).join("")}`;
    svg += `<rect class="hit" x="${x(i) - band / 2}" y="${T}" width="${band}" height="${H - T - B}" ${tip(html)}/>`;
  });
  el.innerHTML = `<svg height="${H}" viewBox="0 0 ${W} ${H}" role="img" aria-label="Line chart of total two-qubit gates for each recorded run, one line per model, with Qiskit and TKET totals as reference lines">${svg}</svg>`;
}

// --- page: industry ----------------------------------------------------------------

const chipName = (name) => ({ line: "Line", grid: "Grid", heavyhex: "Heavy-hex" })[name] || esc(name);
const familyOf = (id) => id.replace(/-\d+-\w+$/, "");

// Everything the industry page compares: each of our models at its best
// recorded run, then the outside tools. `count(id)` is two-qubit gates for a case.
function contenders() {
  const ours = allModels()
    .map((m) => ({ ...m, run: bestOf(runsOf(m.key)) }))
    .filter((m) => m.run)
    .map((m) => {
      const cases = Object.fromEntries(m.run.cases.map((c) => [c.id, c]));
      return { key: m.key, name: m.name, color: m.color, run: m.run, totals: m.run.totals, count: (id, field = "two_qubit_out") => (cases[id] ? cases[id][field] : null), cases };
    });
  const tools = TOOLS.map((series) => ({ ...series, tool: tool(series.key) }))
    .filter((t) => t.tool)
    .map((t) => ({ key: t.key, name: t.name, color: t.color, tool: t.tool, totals: t.tool.totals, count: (id, field = "two_qubit_out") => (t.tool.cases[id] ? t.tool.cases[id][field] : null) }));
  return { ours, tools, all: [...ours, ...tools] };
}

function familyTotals(all, ids, field = "two_qubit_out") {
  const families = [...new Set(ids.map(familyOf))];
  const short = { "ghz-chain": "GHZ chain", "ghz-fanout": "GHZ fan-out", bv: "Bernstein-Vazirani", "all-pairs": "All pairs", qaoa: "QAOA", random: "Random" };
  return families.map((family) => {
    const mine = ids.filter((id) => familyOf(id) === family);
    const values = {};
    all.forEach((c) => {
      const counts = mine.map((id) => c.count(id, field));
      values[c.key] = counts.some((v) => v == null) ? null : counts.reduce((a, b) => a + b, 0);
    });
    return { label: short[family] || family, values };
  });
}

function industryPage() {
  const head = `<div class="page-head"><div><h1>Industry baselines</h1>
    <p>The two main production compilers, run on this machine on exactly the same cases as our own models. These are measurements, not figures quoted from papers. Each of our models is shown at its best recorded run.</p></div></div>`;
  if (state.benchError) return `${head}<div class="error">${esc(state.benchError)}</div>`;
  if (!state.bench) return `${head}<div class="card"><div class="empty">Loading…</div></div>`;
  const base = state.bench.baselines;
  if (!base) return `${head}<div class="card"><div class="empty">${state.bench.stale ? "The baselines on disk were measured on an older version of the suite." : "No baselines measured yet."} Run <code>uv run --group baselines quebit-baselines</code> in the project folder.</div></div>`;
  const { ours, tools, all } = contenders();
  const best = Math.min(...all.map((c) => c.totals.two_qubit_out));
  const card = (c, tag, settings) => `<div class="card tool">
      <h3>${dot(c.color)}${esc(c.name)} <span class="badge">${esc(tag)}</span>${c.totals.two_qubit_out === best ? '<span class="badge success">Fewest gates</span>' : ""}</h3>
      <dl><dt>Two-qubit gates, all cases</dt><dd><b>${fmt(c.totals.two_qubit_out)}</b></dd>
        <dt>Two-qubit depth, all cases</dt><dd>${fmt(c.totals.depth_out)}</dd>
        <dt>Compile time, all cases</dt><dd>${fmt(Math.round(c.totals.time_ms))} ms</dd></dl>
      <p class="settings">${esc(settings)}</p></div>`;
  const cards = [
    ...ours.map((c) => card(c, c.run.label, `QueBit model “${c.key}”. Its best of ${runsOf(c.key).length} recorded ${runsOf(c.key).length === 1 ? "run" : "runs"}, ${when(c.run.recorded_at)}.`)),
    ...tools.map((c) => card(c, `${c.tool.vendor} · ${c.tool.version}`, c.tool.settings)),
  ];

  const ids = Object.keys(base.tools[0].cases);
  const rows = ids.map((id) => {
    const values = all.map((c) => c.count(id));
    const low = Math.min(...values.filter((v) => v != null));
    const [qubits, chip] = id.match(/-(\d+)-(\w+)$/).slice(1);
    const known = ours.map((c) => c.cases[id]).find(Boolean);
    return `<tr><td>${esc(known ? known.family_label : familyOf(id))}</td><td class="num">${qubits}</td><td>${chipName(chip)}</td><td class="num">${known ? fmt(known.two_qubit_in) : "–"}</td>
      ${values.map((v) => `<td class="num ${v === low ? "best" : ""}">${v == null ? "–" : fmt(v)}</td>`).join("")}
      ${tools.map((c) => `<td class="num">${fmt(c.tool.cases[id].depth_out)}</td>`).join("")}</tr>`;
  });

  return `${head}<div class="tool-grid">${cards.join("")}</div>
    <div class="card"><div class="card-header"><div class="card-title">Two-qubit gates after compiling, by circuit family</div>${legend(all)}</div>
      <div class="chart" id="family-chart"></div>
      <div class="card-footer">Each bar sums every case of a family (8 to 64 qubits, all chip shapes), so the 64-qubit cases dominate. Lower is better.</div></div>
    <div class="card"><div class="card-header"><div class="card-title">Two-qubit depth after compiling, by circuit family</div>${legend(all)}</div>
      <div class="chart" id="depth-chart"></div>
      <div class="card-footer">Depth is the number of layers of two-qubit gates, which sets how long the circuit takes to run on the chip. Each bar sums every case of a family. Lower is better.</div></div>
    <div class="card"><div class="card-header"><div class="card-title">Compile time for the whole suite</div><div class="card-note">Seconds, on this machine</div></div>
      <div class="chart" id="time-chart"></div>
      <div class="card-footer">The axis is logarithmic: each gridline is ten times the one before, because the times span several orders of magnitude. Lower is better. Qiskit’s time is for one seed; its gate counts are the best of 5 seeds, which costs five times as long.</div></div>
    <div class="card"><div class="card-header"><div class="card-title">Every case</div><div class="card-note">Baselines measured ${when(base.measured_at)}. The lowest gate count in each row is bold</div></div>
      <div class="table-wrap"><table><thead><tr><th>Circuit</th><th class="num">Qubits</th><th>Chip</th><th class="num">Before</th>
        ${all.map((c) => `<th class="num">${esc(c.name)}</th>`).join("")}${tools.map((c) => `<th class="num">${esc(c.name)} depth</th>`).join("")}</tr></thead>
      <tbody>${rows.join("")}</tbody></table></div></div>
    <div class="card"><div class="card-header"><div class="card-title">How far to trust these numbers</div></div>
      <div class="card-content prose"><ul>
        <li><b>Each tool is run in one reasonable configuration</b>, shown on its card. Either may do better with different settings, TKET in particular, whose result depends heavily on the pass sequence chosen.</li>
        <li><b>Qiskit’s routing is randomised</b>, so its figure is the best of 5 seeds. Our models are deterministic unless a model says otherwise.</li>
        <li><b>The suite is small and home-made.</b> The standard public suites (QASMBench, MQT Bench, QUEKO) are not loaded yet, so nothing here can be compared with figures in published papers.</li>
        <li><b>To refresh</b> after upgrading a tool or changing the suite: <code>uv run --group baselines quebit-baselines</code></li>
      </ul></div></div>`;
}

function drawFamilies(el, field = "two_qubit_out", what = "two-qubit gates") {
  const { all } = contenders();
  const data = familyTotals(all, Object.keys(state.bench.baselines.tools[0].cases), field);
  const series = all.filter((s) => data.some((d) => d.values[s.key] != null));
  const W = el.clientWidth - 32, H = 260, L = 46, R = 8, T = 10, B = 30;
  const top = niceMax(Math.max(...data.flatMap((d) => series.map((s) => d.values[s.key] || 0))));
  const y = (v) => T + (H - T - B) * (1 - v / top);
  const group = (W - L - R) / data.length;
  const bar = Math.max(4, Math.min(26, (group - 16) / series.length - 2));
  let svg = "";
  for (let k = 0; k <= 4; k++) {
    const v = (top * k) / 4;
    svg += `<line class="grid" x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}"/><text class="axis-text" x="${L - 8}" y="${y(v) + 4}" text-anchor="end">${fmt(v)}</text>`;
  }
  data.forEach((d, i) => {
    const centre = L + group * i + group / 2;
    const start = centre - (series.length * (bar + 2) - 2) / 2;
    const label = group < 84 ? d.label.replace("Bernstein-Vazirani", "BV").replace("GHZ ", "") : d.label;
    svg += `<text class="axis-text" x="${centre}" y="${H - 8}" text-anchor="middle">${label}</text>`;
    const html = `<b>${d.label}</b>${series.map((s) => tipLine(s, d.values[s.key])).join("")}`;
    series.forEach((s, k) => {
      if (d.values[s.key] == null) return;
      const bx = start + k * (bar + 2), by = y(d.values[s.key]), base = y(0), r = Math.min(4, bar / 2, base - by);
      svg += `<path fill="${s.color}" d="M${bx},${base}V${by + r}Q${bx},${by} ${bx + r},${by}H${bx + bar - r}Q${bx + bar},${by} ${bx + bar},${by + r}V${base}Z"/>`;
    });
    svg += `<rect class="hit" x="${L + group * i}" y="${T}" width="${group}" height="${H - T - B}" ${tip(html)}/>`;
  });
  el.innerHTML = `<svg height="${H}" viewBox="0 0 ${W} ${H}" role="img" aria-label="Grouped bar chart of ${what} by circuit family for each QueBit model, Qiskit and TKET">${svg}</svg>`;
}

// One dot per compiler on a logarithmic axis. Dots, not bars: a bar's length
// only means something when the axis starts at zero, and a log axis cannot.
function drawTimes(el) {
  const { all } = contenders();
  const rows = all.map((c) => ({ ...c, seconds: c.totals.time_ms / 1000 })).filter((r) => r.seconds > 0);
  const seconds = (v) => (v >= 100 ? fmt(Math.round(v)) : v >= 10 ? v.toFixed(1) : v.toFixed(2)) + " s";
  const longest = Math.max(...rows.map((r) => r.name.length));
  const W = el.clientWidth - 32, ROW = 30, T = 8, B = 28, L = Math.min(W / 2.5, 16 + longest * 6.6), R = 72;
  const H = T + rows.length * ROW + B;
  const lo = Math.floor(Math.log10(Math.min(...rows.map((r) => r.seconds)))), hi = Math.ceil(Math.log10(Math.max(...rows.map((r) => r.seconds))));
  const x = (v) => L + ((W - L - R) * (Math.log10(v) - lo)) / Math.max(1, hi - lo);
  let svg = "";
  for (let e = lo; e <= hi; e++) {
    const v = 10 ** e;
    svg += `<line class="grid" x1="${x(v)}" x2="${x(v)}" y1="${T}" y2="${H - B}"/><text class="axis-text" x="${x(v)}" y="${H - 8}" text-anchor="middle">${v >= 1 ? fmt(v) : v} s</text>`;
  }
  rows.forEach((r, i) => {
    const cy = T + i * ROW + ROW / 2;
    const html = `<b>${esc(r.name)}</b><div class="line"><span>Whole suite</span><i>${seconds(r.seconds)}</i></div><div class="line"><span>Two-qubit gates</span><i>${fmt(r.totals.two_qubit_out)}</i></div>`;
    svg += `<text class="axis-text" x="${L - 12}" y="${cy + 4}" text-anchor="end" style="fill:var(--foreground)">${esc(r.name)}</text>
      <line x1="${L}" x2="${x(r.seconds)}" y1="${cy}" y2="${cy}" stroke="var(--border)" stroke-width="2"/>
      <circle cx="${x(r.seconds)}" cy="${cy}" r="6" fill="${r.color}" stroke="var(--card)" stroke-width="2"/>
      <text class="end-label" x="${x(r.seconds) + 12}" y="${cy + 4}">${seconds(r.seconds)}</text>
      <rect class="hit" x="0" y="${cy - ROW / 2}" width="${W}" height="${ROW}" ${tip(html)}/>`;
  });
  el.innerHTML = `<svg height="${H}" viewBox="0 0 ${W} ${H}" role="img" aria-label="Dot plot of total compile time in seconds for each QueBit model, TKET and Qiskit, on a logarithmic axis">${svg}</svg>`;
}

function drawCharts() {
  if ($("#trend-chart")) drawTrend($("#trend-chart"));
  if ($("#family-chart")) drawFamilies($("#family-chart"));
  if ($("#depth-chart")) drawFamilies($("#depth-chart"), "depth_out", "two-qubit depth");
  if ($("#time-chart")) drawTimes($("#time-chart"));
}

// --- events ------------------------------------------------------------------------

const page = $("#page");

page.addEventListener("click", (event) => {
  const el = event.target.closest("[data-action]");
  if (!el) return;
  const action = el.dataset.action;
  if (action === "compile") compile();
  else if (action === "stage") { state.stage = Number(el.dataset.i); render(); }
  else if (action === "record") recordRun();
  else if (action === "run") { state.runId = el.dataset.id; render(); }
  else if (action === "model") { selectBenchModel(el.dataset.key); state.recordError = null; render(); }
  else if (action === "play") togglePlaying();
  else if (action === "step" || action === "prev" || action === "next") {
    stopPlaying();
    state.step = action === "step" ? Number(el.dataset.i) : state.step + (action === "next" ? 1 : -1);
    updateRouting();
  }
});

page.addEventListener("input", (event) => {
  const bind = event.target.dataset.bind, value = event.target.value;
  if (bind === "text") { state.text = value; state.preset = ""; }
  else if (bind === "label") state.label = value;
  else if (bind === "notes") state.notes = value;
  else if (bind === "step") { stopPlaying(); state.step = Number(value); updateRouting(); }
});

page.addEventListener("change", (event) => {
  const bind = event.target.dataset.bind, value = event.target.value;
  if (bind === "model") {
    state.model = value;
    compile();
  } else if (bind === "preset") {
    const preset = PRESETS.find((p) => p.key === value);
    if (!preset) return;
    Object.assign(state, { preset: preset.key, text: preset.text, chip: { ...preset.chip } });
    compile();
  } else if (bind === "shape") {
    const n = (state.result && !state.error && state.result.chip.n) || state.chip.n || state.chip.rows * state.chip.cols;
    const side = Math.max(1, Math.round(Math.sqrt(n)));
    if (value === "grid") state.chip = { shape: "grid", rows: n > 16 ? side : 2, cols: n > 16 ? Math.ceil(n / side) : Math.max(1, Math.ceil(n / 2)) };
    else if (value === "heavyhex") state.chip = heavyHexFor(n);
    else state.chip = { shape: value, n: Math.max(2, n) };
    compile();
  } else if (bind === "n" || bind === "rows" || bind === "cols") {
    const number = Math.round(Number(value));
    if (!Number.isFinite(number) || number < 1) return;
    state.chip = { ...state.chip, [bind]: number };
    compile();
  }
});

page.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && (event.ctrlKey || event.metaKey) && event.target.dataset.bind === "text") compile();
  if (event.key === "Enter" && (event.target.dataset.bind === "label" || event.target.dataset.bind === "notes")) recordRun();
});

const tooltip = $("#tooltip");
page.addEventListener("mousemove", (event) => {
  const el = event.target.closest("[data-tip]");
  if (!el) { tooltip.hidden = true; return; }
  tooltip.innerHTML = tips[Number(el.dataset.tip)];
  tooltip.hidden = false;
  const box = tooltip.getBoundingClientRect();
  tooltip.style.left = Math.min(event.clientX + 14, innerWidth - box.width - 8) + "px";
  tooltip.style.top = Math.max(8, event.clientY - box.height - 12) + "px";
});
page.addEventListener("mouseleave", () => { tooltip.hidden = true; });

$("#sidebar-toggle").addEventListener("click", () => {
  $("#shell").classList.toggle(matchMedia("(max-width: 767px)").matches ? "open" : "collapsed");
  setTimeout(drawCharts, 220);
});
$("#scrim").addEventListener("click", () => $("#shell").classList.remove("open"));
$("#theme-toggle").addEventListener("click", () => {
  const dark = document.documentElement.classList.toggle("dark");
  try { localStorage.setItem("quebit-theme", dark ? "dark" : "light"); } catch (e) {}
  renderShell();
});

let resizeTimer;
addEventListener("resize", () => { clearTimeout(resizeTimer); resizeTimer = setTimeout(drawCharts, 120); });

function onRoute() {
  stopPlaying();
  $("#shell").classList.remove("open");
  tooltip.hidden = true;
  const key = currentPage().key;
  render();
  if (key === "benchmarks" || key === "industry") loadBench();
  else {
    if (!state.result && !state.busy) compile();
    // If the saved model has been removed from the code, fall back and recompile.
    loadModels().then((replaced) => (replaced ? compile() : render()));
  }
}
addEventListener("hashchange", onRoute);
onRoute();
