"use strict";

/* Firm PDF Workspace — vanilla JS, no build step.
   Flow: pick a tool → upload files (stored server-side so thumbnails work) →
   set options → run a job → poll/advance it → download the outputs. */

const state = {
  tools: [],
  groups: [],
  tool: null,
  batch: null,
  job: null,
  files: [],
  pages: new Set(),
  pagesByDoc: {},
  orderByDoc: {},
  rotations: {},
  dragFrom: null,
  gridDoc: null,
  pageOrder: [],
  preview: null,
  totalPages: 0,
  library: [],
  stats: {},
  health: null,
  openBatches: new Set(),
  timer: null,
  running: false,
  unlockPassword: "",
  passwordRetry: null,
};

const $ = (id) => document.getElementById(id);

/* ------------------------------------------------------------------ helpers */
async function api(path, options = {}) {
  if (options.method && options.method !== "GET") {
    const client = await workspaceReady;
    if (client === undefined) throw new Error("Refresh the page to confirm workspace access.");
    const headers = new Headers(options.headers);
    headers.set("X-SAC-Client", encodeURIComponent(client));
    options = {...options, headers};
  }
  let response;
  try {
    response = await fetch(path, options);
  } catch (_error) {
    const dropped = new Error(
      "The connection dropped before the server answered, so nothing was saved. Try again."
    );
    dropped.network = true;
    throw dropped;
  }
  let payload = {};
  try {
    payload = await response.json();
  } catch (_error) {
    payload = {};
  }
  if (!response.ok) {
    const failure = new Error(payload.error || fallbackMessage(response.status));
    failure.status = response.status;
    failure.code = payload.code || "";
    throw failure;
  }
  return payload;
}

/* A host can answer with a plain-text error page, so give those a real meaning
   instead of a bare status code. */
function fallbackMessage(status) {
  const limitMb = state.health && state.health.limits ? state.health.limits.upload_mb : 4;
  if (status === 413) {
    return `That upload is bigger than this deployment accepts (${limitMb} MB per request). Send fewer files at a time.`;
  }
  if (status === 502 || status === 503 || status === 504) {
    return "The server is not answering yet (a new version may be deploying). Wait a few seconds and try again.";
  }
  return `Request failed (${status})`;
}

function el(tag, attrs = {}, children = []) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value === undefined || value === null || value === false) continue;
    if (key === "class") node.className = value;
    else if (key === "text") node.textContent = value;
    else if (key === "html") node.innerHTML = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else node.setAttribute(key, value);
  }
  for (const child of [].concat(children)) {
    if (child === null || child === undefined) continue;
    node.appendChild(typeof child === "string" ? document.createTextNode(child) : child);
  }
  return node;
}

function bytes(value) {
  const size = Number(value || 0);
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(0)} KB`;
  return `${(size / (1024 * 1024)).toFixed(1)} MB`;
}

function setStatus(message, tone) {
  const node = $("status");
  node.textContent = message || "";
  node.className = `status${tone ? ` is-${tone}` : ""}`;
}

function toolLabel(id) {
  const found = state.tools.find((tool) => tool.id === id);
  return found ? found.label : id;
}

function isImage(name) {
  return /\.(png|jpe?g|jfif|gif|webp|bmp|tiff?)$/i.test(name || "");
}

/* Phones name their pictures whatever they like (and send HEIC), so the file
   type decides as much as the extension. */
function acceptsImage(file) {
  return isImage(file.name) || (file.type || "").startsWith("image/");
}

function compressRanges(pages) {
  const numbers = [...pages].sort((a, b) => a - b);
  if (!numbers.length) return "";
  const parts = [];
  let start = numbers[0];
  let previous = numbers[0];
  for (const page of numbers.slice(1)) {
    if (page === previous + 1) {
      previous = page;
      continue;
    }
    parts.push(start === previous ? `${start}` : `${start}-${previous}`);
    start = page;
    previous = page;
  }
  parts.push(start === previous ? `${start}` : `${start}-${previous}`);
  return parts.join(",");
}

function filePagesSpec(docId) {
  const set = state.pagesByDoc[docId];
  return set && set.size ? compressRanges(set) : "";
}

/* The order the thumbnails are shown in, which is the order the pages come out
   in. It starts as 1..N and only exists once a page has been moved. */
function pageOrderFor(docId, total) {
  const saved = docId ? state.orderByDoc[docId] : null;
  if (Array.isArray(saved) && saved.length === total) return saved;
  return Array.from({ length: total }, (_value, index) => index + 1);
}

function movePage(docId, total, from, to) {
  if (!docId || !total || from === null || from === undefined) return false;
  const order = [...pageOrderFor(docId, total)];
  if (from < 0 || from >= order.length) return false;
  const [page] = order.splice(from, 1);
  order.splice(Math.max(0, Math.min(to, order.length)), 0, page);
  const identity = order.every((value, index) => value === index + 1);
  if (identity) delete state.orderByDoc[docId];
  else state.orderByDoc[docId] = order;
  return true;
}

/* Options are remembered per tool, so a repeated run does not start over. */
function savedOptions(toolId) {
  try {
    return JSON.parse(window.localStorage.getItem(`firmpdf.options.${toolId}`) || "{}") || {};
  } catch (_error) {
    return {};
  }
}

function rememberOptions(toolId, options) {
  const keep = {};
  for (const [key, value] of Object.entries(options || {})) {
    if (key === "password" || key === "owner_password") continue;
    keep[key] = value;
  }
  try {
    window.localStorage.setItem(`firmpdf.options.${toolId}`, JSON.stringify(keep));
  } catch (_error) {
    /* storage blocked or full */
  }
}

/* --------------------------------------------------------------------- boot */
document.addEventListener("DOMContentLoaded", boot);

async function boot() {
  bindShell();
  try {
    const [toolsPayload, health, library] = await Promise.all([
      api("/api/tools"),
      api("/api/health"),
      api("/api/library"),
    ]);
    state.tools = toolsPayload.tools;
    state.groups = toolsPayload.groups;
    state.health = health;
    state.library = library.batches;
    state.stats = library.stats;
    $("lookup-panel").hidden = !health.exa;
    renderLibrary();
    renderHealth();
    // Nothing is chosen up front: the toolbox appears once a file has been added.
    resetTool();
  } catch (error) {
    setStatus(error.message, "error");
  }
}

function renderHealth() {
  const health = state.health;
  if (!health) return;
  const bits = [health.database, `${health.storage} storage`, `${health.jobs} jobs`];
  if (!health.ocr) bits.push("OCR unavailable");
  setStatus(bits.join(" · "), health.ocr ? "ok" : "");
}

function bindShell() {
  document.querySelectorAll(".tab").forEach((tab) => {
    tab.addEventListener("click", () => switchView(tab.dataset.view));
  });

  const dropzone = $("dropzone");
  const input = $("file-input");
  dropzone.addEventListener("click", () => input.click());
  dropzone.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      input.click();
    }
  });
  ["dragenter", "dragover"].forEach((type) =>
    dropzone.addEventListener(type, (event) => {
      event.preventDefault();
      dropzone.classList.add("is-dragging");
    })
  );
  ["dragleave", "drop"].forEach((type) =>
    dropzone.addEventListener(type, (event) => {
      event.preventDefault();
      dropzone.classList.remove("is-dragging");
    })
  );
  dropzone.addEventListener("drop", (event) => {
    if (event.dataTransfer && event.dataTransfer.files) handleFiles(event.dataTransfer.files);
  });
  input.addEventListener("change", () => {
    handleFiles(input.files);
    input.value = "";
  });

  $("clear-files").addEventListener("click", resetUpload);
  $("change-tool").addEventListener("click", resetTool);
  $("start-over").addEventListener("click", () => {
    resetUpload();
    hideResults();
  });
  $("run").addEventListener("click", startRun);
  $("refresh-library").addEventListener("click", refreshLibrary);

  document.querySelectorAll("[data-pages]").forEach((button) => {
    button.addEventListener("click", () => pageAction(button.dataset.pages));
  });

  // Turn a whole file at once, next to the page-selection helpers.
  const gridActions = document.querySelector(".pagegrid-actions");
  if (gridActions && !gridActions.dataset.turns) {
    gridActions.dataset.turns = "1";
    [
      ["-90", "Rotate all ↺", "Turn every page in this file to the left"],
      ["90", "Rotate all ↻", "Turn every page in this file to the right"],
    ].forEach(([step, label, title]) =>
      gridActions.appendChild(
        el("button", { class: "chip", type: "button", title, text: label, onclick: () => rotateAll(Number(step)) })
      )
    );
  }

  $("lookup-form").addEventListener("submit", runLookup);
  $("password-form").addEventListener("submit", usePassword);
  $("password-cancel").addEventListener("click", () => {
    state.unlockPassword = "";
    closePassword();
    setStatus("Password cleared.");
  });
}

function switchView(view) {
  document.querySelectorAll(".tab").forEach((tab) => tab.classList.toggle("is-active", tab.dataset.view === view));
  document.querySelectorAll(".view").forEach((section) =>
    section.classList.toggle("is-active", section.id === `view-${view}`)
  );
  if (view === "library") refreshLibrary();
}

/* ---------------------------------------------------------------- tool rail */
/* The rail is the toolbox, and it follows the files: out of the way until
   something is uploaded, listing every tool that can read it, then folded down to
   just the tool chosen — with "Choose another tool" to open it again. */
function toolsForFiles() {
  const hasPdf = state.files.some((file) => /\.pdf$/i.test(file.filename));
  const hasImage = state.files.some((file) => isImage(file.filename));
  return state.tools.filter((tool) => (tool.accepts === "images" ? hasImage : hasPdf));
}

function toolButton(tool) {
  return el("button", {
    class: "tool",
    type: "button",
    "data-tool": tool.id,
    text: tool.label,
    onclick: () => selectTool(tool.id),
  });
}

function renderToolrail() {
  const rail = $("toolrail");
  rail.innerHTML = "";
  rail.classList.remove("is-choosing");
  if (!state.files.length) {
    rail.hidden = true;
    return;
  }
  rail.hidden = false;
  if (state.tool) {
    rail.appendChild(el("div", { class: "group-label", text: state.tool.group }));
    rail.appendChild(toolButton(state.tool));
    markActiveTool();
    return;
  }
  const available = toolsForFiles();
  const search = el("input", {type: "search", placeholder: "Find a tool", "aria-label": "Find a tool"});
  rail.append(search);
  search.oninput = () => {
    const query = search.value.trim().toLowerCase();
    rail.querySelectorAll(".tool").forEach(node => {
      node.hidden = !node.textContent.toLowerCase().includes(query);
    });
    rail.querySelectorAll(".group-label").forEach(node => node.hidden = !!query);
  };
  rail.classList.add("is-choosing");
  rail.appendChild(el("p", { class: "group-label chooser-hint", text: "Choose a tool for these files" }));
  for (const group of state.groups) {
    const tools = available.filter((tool) => tool.group === group);
    if (!tools.length) continue;
    rail.appendChild(el("div", { class: "group-label", text: group }));
    for (const tool of tools) rail.appendChild(toolButton(tool));
  }
  markActiveTool();
}

function markActiveTool() {
  document.querySelectorAll(".tool").forEach((button) =>
    button.classList.toggle("is-active", state.tool && button.dataset.tool === state.tool.id)
  );
}

// The one action a run has: files in, results out. It is labelled with what the
// tool does, so the workspace never offers a vague "Run" next to a Convert.
const ACTION_LABELS = {
  "pdf-to-excel": "Convert to Excel",
  "images-to-pdf": "Convert to PDF",
  "pdf-to-images": "Convert to images",
  "ocr-pdf": "Make searchable",
  "pdf-to-word": "Convert to Word",
  "pdf-to-powerpoint": "Convert to PowerPoint",
  "extract-images": "Extract images",
  "optimize-scans": "Clean up scan",
  "merge-pdf": "Merge PDFs",
  "split-pdf": "Split pages",
  "reorder-pages": "Reorder pages",
  "rotate-pages": "Rotate pages",
  "compress-pdf": "Compress PDF",
  "pages-per-sheet": "Build sheets",
  "change-page-size": "Change page size",
  "split-sheets": "Split sheets",
  "crop-margins": "Crop margins",
  "header-footer": "Add header / footer",
  "watermark": "Add watermark",
  "protect-pdf": "Add protection",
};

function actionLabel(tool) {
  return ACTION_LABELS[tool.id] || tool.label;
}

async function selectTool(id) {
  if (!id) return;
  const tool = state.tools.find((item) => item.id === id);
  if (!tool) return;
  if (state.tool && state.tool.id === id) {
    markActiveTool();
    return;
  }
  // The chooser only offers tools that match the uploaded types. This guard
  // covers a mixed upload: what the tool cannot read is left out, not converted.
  const wantsImages = tool.accepts === "images";
  const keep = state.files.filter((file) =>
    wantsImages ? isImage(file.filename) : /\.pdf$/i.test(file.filename)
  );
  if (state.files.length && !keep.length) {
    setStatus(
      `${tool.label} needs ${wantsImages ? "pictures" : "PDFs"}. Add ${wantsImages ? "an image" : "a PDF"} first.`,
      "error"
    );
    return;
  }
  const dropped = state.files.filter((file) => !keep.includes(file));
  for (const file of dropped) {
    delete state.pagesByDoc[file.id];
    delete state.rotations[file.id];
    api(`/api/documents/${file.id}`, { method: "DELETE" }).catch(() => {});
  }
  if (dropped.length) {
    const names = dropped.map((file) => file.filename).slice(0, 3).join(", ");
    setStatus(
      `Left out ${names}: ${tool.label} works on ${wantsImages ? "pictures" : "PDFs"}.`,
      "error"
    );
  }
  state.files = keep;
  state.tool = tool;
  state.job = null;
  state.pages = new Set();
  state.pageOrder = [];
  state.gridDoc = null;
  state.preview = null;
  state.totalPages = 0;
  state.unlockPassword = "";
  state.passwordRetry = null;
  $("password-panel").hidden = true;

  $("tool-group").textContent = tool.group;
  $("tool-title").textContent = tool.label;
  $("tool-summary").textContent = tool.summary;
  $("tool-badge").hidden = false;
  $("tool-badge").textContent = tool.accepts === "images" ? "Images" : "PDF";
  $("change-tool").hidden = false;
  state.dropHint =
    tool.accepts === "images"
      ? `PNG, JPG or WebP up to ${state.health ? state.health.limits.upload_mb : 40} MB each.`
      : `PDF files up to ${state.health ? state.health.limits.upload_mb : 40} MB each, ${state.health ? state.health.limits.pages : 150} pages max per file.`;
  $("drop-hint").textContent = state.dropHint;
  $("file-input").accept = tool.accepts === "images" ? "image/*" : ".pdf,application/pdf";

  const runButton = $("run");
  runButton.textContent = actionLabel(tool);
  runButton.disabled = true;

  renderOptions();
  renderFiles();
  renderToolrail();
  hideProgress();
  hideResults();
  markActiveTool();
  updatePanels();
  if (state.files.length) await loadPageGrid();
}

/* The reset: forget the tool, keep the files, and open the whole toolbox again so
   a different tool can be tried on the same upload. */
function resetTool() {
  state.tool = null;
  state.pages = new Set();
  state.pageOrder = [];
  state.gridDoc = null;
  state.preview = null;
  state.totalPages = 0;
  $("pagedrill").hidden = true;
  $("pagedrill").open = false;
  $("pagegrid-body").innerHTML = "";
  $("tool-group").textContent = state.files.length ? "Step 2" : "Step 1";
  $("tool-title").textContent = state.files.length ? "Choose what to do with these files" : "Drop a file to begin";
  $("tool-summary").textContent = state.files.length
    ? "Pick a tool on the left — only the one you choose stays on screen."
    : "PDFs and pictures both work. The toolbox appears as soon as a file is in.";
  $("tool-badge").hidden = true;
  $("change-tool").hidden = true;
  const limitMb = state.health && state.health.limits ? state.health.limits.upload_mb : 40;
  state.dropHint = `PDFs or pictures up to ${limitMb} MB each.`;
  $("drop-hint").textContent = state.dropHint;
  $("file-input").accept = ".pdf,image/*";
  const runButton = $("run");
  runButton.textContent = "Convert";
  runButton.disabled = true;
  hideProgress();
  renderOptions();
  renderFiles();
  renderToolrail();
  updatePanels();
  markActiveTool();
}

function updatePanels() {
  const hasFiles = state.files.length > 0;
  // The drop area stays at the top of the workspace, so the convert button,
  // the progress and the download all sit below the place files arrive and the
  // next statement can be dropped without scrolling past the results.
  $("dropzone").hidden = false;
  $("dropzone").classList.toggle("is-compact", hasFiles);
  $("drop-hint").textContent = hasFiles
    ? "Drop files here to replace this set, or browse."
    : state.dropHint || "";
  $("files-panel").hidden = !hasFiles;
  $("options-panel").hidden = !state.tool || !state.tool.options.length;
  $("runbar").hidden = !hasFiles || !state.tool;
  $("run").disabled = !hasFiles || !state.tool || state.running;
  $("change-tool").hidden = !state.tool;
  const picked = Object.values(state.pagesByDoc).filter((set) => set && set.size).length;
  const turned = Object.values(state.rotations).reduce(
    (sum, map) => sum + Object.keys(map || {}).length,
    0
  );
  const rangeNote = picked && state.tool && state.tool.page_ranges && !state.tool.multiple
    ? " · pages chosen apply to the run"
    : "";
  const turnNote = turned ? ` · ${turned} page(s) turned` : "";
  if (!hasFiles) $("run-meta").textContent = "";
  else if (!state.tool) $("run-meta").textContent = `${state.files.length} file(s) ready · choose a tool on the left`;
  else
    $("run-meta").textContent = `${state.files.length} file(s) ready${picked ? ` · pages chosen for ${picked} file(s)` : ""}${rangeNote}${turnNote}`;
}

/* ------------------------------------------------------------------ uploads */
async function handleFiles(fileList) {
  const files = Array.from(fileList || []).filter((file) => file.size > 0);
  if (!files.length) return;
  const tool = state.tool;

  // Before a tool is chosen the upload takes PDFs and pictures together; the rail
  // then lists only the tools that can read what actually arrived.
  const accepted = tool
    ? tool.accepts === "images"
      ? files.filter(acceptsImage)
      : files.filter((file) => /\.pdf$/i.test(file.name))
    : files.filter((file) => /\.pdf$/i.test(file.name) || acceptsImage(file));
  const skipped = files.filter((file) => !accepted.includes(file)).map((file) => file.name);
  if (skipped.length) {
    const needs = tool ? `${tool.label} needs ${tool.accepts === "images" ? "images" : "PDFs"}` : "upload PDFs or pictures (PNG, JPG, WebP)";
    setStatus(`Skipped ${skipped.slice(0, 3).join(", ") || "some files"}: ${needs}.`, "error");
  }
  if (!accepted.length) return;
  if (tool && !tool.multiple && accepted.length > 1) {
    setStatus(`${tool.label} works on one file at a time.`, "error");
    return;
  }

  const limitMb = state.health && state.health.limits ? state.health.limits.upload_mb : 40;
  let ready = accepted;
  const pictures = ready.filter(acceptsImage);
  if (pictures.length) {
    const budget = limitMb * 1024 * 1024 * 0.7;
    if (pictures.some((file) => file.size > budget / 2 || !IMAGE_SAFE_EXTENSION.test(file.name))) {
      setStatus("Preparing pictures…");
      const prepared = await prepareImages(pictures, budget);
      let index = 0;
      ready = ready.map((file) => (acceptsImage(file) ? prepared[index++] : file));
    }
  }
  const totalMb = ready.reduce((sum, file) => sum + file.size, 0) / (1024 * 1024);
  if (totalMb > limitMb) {
    setStatus(
      `Those files total ${totalMb.toFixed(1)} MB and this deployment accepts ${limitMb} MB per upload. Send them in smaller groups.`,
      "error"
    );
    return;
  }

  discardDraft();
  setStatus("Uploading…");
  const form = new FormData();
  ready.forEach((file) => form.append("files", file));
  try {
    const payload = await uploadWithRetry(form);
    state.batch = payload.batch;
    state.files = payload.batch.documents || [];
    state.pages = new Set();
    state.pagesByDoc = {};
    state.orderByDoc = {};
    state.rotations = {};
    state.gridDoc = null;
    state.pageOrder = [];
    renderFiles();
    renderToolrail();
    updatePanels();
    if (tool) {
      setStatus("Uploaded. Check the options, then press the button below.", "ok");
      // Every PDF gets the optional pages/rotation drill-down, whatever the tool.
      await loadPageGrid();
    } else {
      setStatus("Uploaded. Choose a tool on the left to continue.", "ok");
    }
  } catch (error) {
    setStatus(error.message, "error");
  }
}

/* Nothing is committed server-side until the 201 comes back, so a dropped
   connection (cold start, deploy swap, a flaky link) is worth exactly one retry
   with an explanation rather than a bare browser error. */
async function uploadWithRetry(form) {
  try {
    return await api("/api/uploads", { method: "POST", body: form });
  } catch (error) {
    if (!error.network) throw error;
    setStatus("The upload was interrupted — trying once more…");
    await new Promise((resolve) => setTimeout(resolve, 1500));
    return api("/api/uploads", { method: "POST", body: form });
  }
}

function renderFiles() {
  const list = $("file-list");
  list.innerHTML = "";
  state.files.forEach((file) => {
    const pages = file.meta && file.meta.pages ? `${file.meta.pages} page(s) · ` : "";
    const perFile = Boolean(state.tool && state.tool.multiple && /\.pdf$/i.test(file.filename));
    const spec = filePagesSpec(file.id);
    const children = [
      el("span", { class: "file-icon", text: isImage(file.filename) ? "IMG" : "PDF" }),
      el("div", { class: "file-main" }, [
        el("div", { class: "file-name", text: file.filename }),
        el("div", { class: "file-meta", text: `${pages}${bytes(file.size)}${spec ? ` · pages ${spec}` : ""}` }),
      ]),
    ];
    if (perFile) {
      children.push(
        el("button", {
          class: `chip${spec ? " is-on" : ""}`,
          type: "button",
          title: "Choose pages for this file",
          text: spec ? `Pages ${spec}` : "Pages",
          onclick: () => openPageGrid(file.id),
        })
      );
    }
    children.push(
      el("button", {
        class: "icon-button",
        type: "button",
        title: "Remove file",
        text: "✕",
        onclick: () => removeFile(file.id),
      })
    );
    list.appendChild(el("div", { class: "file" }, children));
  });
}

async function removeFile(id) {
  try {
    await api(`/api/documents/${id}`, { method: "DELETE" });
  } catch (_error) {
    /* already gone */
  }
  state.files = state.files.filter((file) => file.id !== id);
  delete state.pagesByDoc[id];
  delete state.orderByDoc[id];
  delete state.rotations[id];
  if (state.gridDoc === id) {
    state.gridDoc = null;
    state.totalPages = 0;
    state.pages = new Set();
    $("pagedrill").hidden = true;
    $("pagedrill").open = false;
    $("pagegrid-body").innerHTML = "";
  }
  if (!state.files.length) {
    resetUpload();
    return;
  }
  renderFiles();
  renderToolrail();
  updatePanels();
  if (state.tool) await loadPageGrid();
}

async function resetUpload() {
  const batch = state.batch;
  state.files = [];
  state.batch = null;
  state.pages = new Set();
  state.pagesByDoc = {};
  state.orderByDoc = {};
  state.rotations = {};
  state.gridDoc = null;
  state.pageOrder = [];
  state.preview = null;
  state.totalPages = 0;
  $("pagedrill").hidden = true;
  $("pagedrill").open = false;
  $("pagegrid-body").innerHTML = "";
  renderFiles();
  resetTool();
  if (batch && !state.job) {
    try {
      await api(`/api/batches/${batch.id}`, { method: "DELETE" });
      refreshLibrary();
    } catch (_error) {
      /* ignore */
    }
  }
}

function discardDraft() {
  if (state.batch && !state.job) {
    api(`/api/batches/${state.batch.id}`, { method: "DELETE" }).catch(() => {});
  }
}

/* ---------------------------------------------------------------- page grid */
async function loadPageGrid(docId) {
  const pdf = docId
    ? state.files.find((file) => file.id === docId)
    : state.files.find((file) => /\.pdf$/i.test(file.filename));
  if (!pdf) {
    $("pagedrill").hidden = true;
    return;
  }
  if (!docId && state.gridDoc === pdf.id && state.totalPages) return;
  try {
    const payload = await api(`/api/documents/${pdf.id}/pages`);
    state.preview = pdf.id;
    state.gridDoc = pdf.id;
    state.totalPages = payload.pages;
    state.pageOrder = [];
    state.pages = new Set(state.pagesByDoc[pdf.id] || []);
    $("pagegrid-title").textContent = `Pages · ${pdf.filename}`;
    renderPageGrid();
    $("pagedrill").hidden = false;
    // The panel is folded by default and left to the user to open, except for
    // the tools whose whole job is choosing pages.
    if (state.tool && state.tool.page_ranges) $("pagedrill").open = true;
    paintSelection();
    syncPageField();
  } catch (error) {
    $("pagedrill").hidden = true;
    if (error.code === "password_required") {
      askPassword(error.message, () => loadPageGrid(docId));
      return;
    }
    setStatus(error.message, "error");
  }
}

function openPageGrid(docId) {
  $("pagedrill").open = true;
  loadPageGrid(docId);
}

function pageAngle(page) {
  const map = state.gridDoc ? state.rotations[state.gridDoc] : null;
  return (map && Number(map[page])) || 0;
}

function renderPageGrid() {
  if (!state.preview) return;
  const body = $("pagegrid-body");
  body.innerHTML = "";
  const angle = Number((state.options && state.options.angle) || 0);
  const order = pageOrderFor(state.gridDoc, state.totalPages);
  // Dragging is how every tool without its own page field replaces that field;
  // Reorder pages has the same order, and the other page tools must keep theirs.
  const canDrag = !state.tool || !state.tool.page_ranges || state.tool.id === "reorder-pages";
  order.forEach((page, position) => {
    const turned = pageAngle(page);
    const thumb = el("img", {
      src: `/api/documents/${state.preview}/thumb/${page}${passwordQuery()}`,
      alt: `Page ${page}`,
      loading: "lazy",
    });
    if (state.tool && state.tool.id === "rotate-pages" && angle) {
      thumb.style.transform = `rotate(${angle}deg)`;
    } else if (turned) {
      thumb.style.transform = `rotate(${turned}deg)`;
    }
    const button = el("button", { class: "page", type: "button", "data-page": page }, [thumb, el("span", { text: `Page ${page}` })]);
    button.addEventListener("click", () => togglePage(page));
    const controls = el("div", { class: "page-rotate" }, [
      el("button", {
        class: "rotate",
        type: "button",
        title: `Rotate page ${page} left`,
        "data-rotate": "left",
        text: "↺",
        onclick: (event) => {
          event.stopPropagation();
          rotatePage(page, -90);
        },
      }),
      el("button", {
        class: "rotate",
        type: "button",
        title: `Rotate page ${page} right`,
        "data-rotate": "right",
        text: "↻",
        onclick: (event) => {
          event.stopPropagation();
          rotatePage(page, 90);
        },
      }),
    ]);
    const cell = el("div", { class: `page-cell${turned ? " is-rotated" : ""}` }, [button, controls]);
    if (canDrag) enablePageDrag(cell, position);
    body.appendChild(cell);
  });
  paintSelection();
}

/* Hold a page and drop it where it belongs: the grid order is the output order, so
   a statement can be reassembled before it is converted. */
function enablePageDrag(cell, position) {
  cell.draggable = true;
  cell.classList.add("is-draggable");
  cell.addEventListener("dragstart", (event) => {
    state.dragFrom = position;
    cell.classList.add("is-dragging");
    if (event.dataTransfer) {
      event.dataTransfer.effectAllowed = "move";
      event.dataTransfer.setData("text/plain", String(position));
    }
  });
  cell.addEventListener("dragend", () => {
    state.dragFrom = null;
    cell.classList.remove("is-dragging");
    document.querySelectorAll(".page-cell.is-drop").forEach((node) => node.classList.remove("is-drop"));
  });
  cell.addEventListener("dragover", (event) => {
    if (state.dragFrom === null) return;
    event.preventDefault();
    if (event.dataTransfer) event.dataTransfer.dropEffect = "move";
    cell.classList.add("is-drop");
  });
  cell.addEventListener("dragleave", () => cell.classList.remove("is-drop"));
  cell.addEventListener("drop", (event) => {
    event.preventDefault();
    cell.classList.remove("is-drop");
    const from = state.dragFrom;
    state.dragFrom = null;
    if (from === null || from === position) return;
    applyPageMove(from, position);
  });
}

function applyPageMove(from, to) {
  const doc = state.gridDoc;
  if (!doc || !state.totalPages) return;
  if (!movePage(doc, state.totalPages, from, to)) return;
  if (state.tool && state.tool.id === "reorder-pages") {
    state.pageOrder = pageOrderFor(doc, state.totalPages).filter((page) => state.pageOrder.includes(page));
    syncPageField();
  }
  renderPageGrid();
  renderFiles();
  updatePanels();
  setStatus(`Page moved to position ${to + 1}.`);
}

/* Per-page rotation: the thumbnail turns immediately, and the angles travel
   with the run, so the converted output matches what the grid shows. */
function rotatePage(page, delta) {
  const doc = state.gridDoc;
  if (!doc) return;
  const map = { ...(state.rotations[doc] || {}) };
  const next = ((Number(map[page]) || 0) + delta + 360) % 360;
  if (next) map[page] = next;
  else delete map[page];
  if (Object.keys(map).length) state.rotations[doc] = map;
  else delete state.rotations[doc];
  renderPageGrid();
  const count = Object.keys(map).length;
  setStatus(count ? `${count} page(s) turned in this file.` : "Rotation cleared for this file.");
}

function rotateAll(delta) {
  const doc = state.gridDoc;
  if (!doc || !state.totalPages) return;
  const map = { ...(state.rotations[doc] || {}) };
  for (let page = 1; page <= state.totalPages; page += 1) {
    const next = ((Number(map[page]) || 0) + delta + 360) % 360;
    if (next) map[page] = next;
    else delete map[page];
  }
  if (Object.keys(map).length) state.rotations[doc] = map;
  else delete state.rotations[doc];
  renderPageGrid();
  setStatus(delta > 0 ? "Every page turned right." : "Every page turned left.");
}

function togglePage(page) {
  if (!state.tool) return;
  if (state.tool.id === "reorder-pages") {
    const index = state.pageOrder.indexOf(page);
    if (index === -1) state.pageOrder.push(page);
    else state.pageOrder.splice(index, 1);
    paintSelection();
    syncPageField();
    return;
  }
  if (!state.gridDoc) return;
  const set = new Set(state.pagesByDoc[state.gridDoc] || []);
  if (set.has(page)) set.delete(page);
  else set.add(page);
  if (set.size) state.pagesByDoc[state.gridDoc] = set;
  else delete state.pagesByDoc[state.gridDoc];
  state.pages = set;
  paintSelection();
  syncPageField();
  renderFiles();
  updatePanels();
}

function paintSelection() {
  document.querySelectorAll(".page").forEach((button) => {
    const page = Number(button.dataset.page);
    const order = state.tool && state.tool.id === "reorder-pages" ? state.pageOrder.indexOf(page) + 1 : 0;
    const selected = order > 0 || state.pages.has(page);
    button.classList.toggle("is-selected", selected);
    const badge = button.querySelector(".order");
    if (badge) badge.remove();
    if (order > 0) button.appendChild(el("span", { class: "order", text: String(order) }));
  });
  const count = state.tool && state.tool.id === "reorder-pages" ? state.pageOrder.length : state.pages.size;
  $("page-selection").textContent = count
    ? `${count} page(s) selected`
    : state.gridDoc && state.tool && state.tool.multiple
      ? "Nothing selected — this file is used in full"
      : "Nothing selected — the whole file is used";
  updateDrillSummary();
}

/* The folded header has to say what the drill-down currently does, so nobody has
   to open it to find out whether their pages or turns are still in play. */
function updateDrillSummary() {
  const node = $("pagegrid-summary");
  if (!node) return;
  const doc = state.gridDoc;
  if (!doc || !state.totalPages) {
    node.textContent = "Optional — the whole file is used";
    return;
  }
  const spec = filePagesSpec(doc);
  const turned = Object.keys(state.rotations[doc] || {}).length;
  const moved = state.orderByDoc[doc];
  const parts = [spec ? `pages ${spec} of ${state.totalPages}` : `all ${state.totalPages} page(s)`];
  if (moved) parts.push(`order ${moved.join(",")}`);
  parts.push(turned ? `${turned} turned` : "no rotation");
  node.textContent = `Optional · ${parts.join(" · ")}`;
}

function pageAction(action) {
  if (!state.totalPages || !state.tool) return;
  if (action === "order") {
    if (state.gridDoc) delete state.orderByDoc[state.gridDoc];
    state.pageOrder = [];
    renderPageGrid();
    renderFiles();
    updatePanels();
    setStatus("Pages are back in their original order.");
    return;
  }
  if (state.tool.id === "reorder-pages") {
    if (action === "all") state.pageOrder = Array.from({ length: state.totalPages }, (_value, index) => index + 1);
    else if (action === "invert") {
      const current = new Set(state.pageOrder);
      state.pageOrder = Array.from({ length: state.totalPages }, (_value, index) => index + 1).filter((page) => !current.has(page));
    } else state.pageOrder = [];
  } else if (action === "all") {
    state.pages = new Set(Array.from({ length: state.totalPages }, (_value, index) => index + 1));
  } else if (action === "invert") {
    const next = new Set();
    for (let page = 1; page <= state.totalPages; page += 1) if (!state.pages.has(page)) next.add(page);
    state.pages = next;
  } else {
    state.pages = new Set();
  }
  if (state.tool.id !== "reorder-pages" && state.gridDoc) {
    if (state.pages.size) state.pagesByDoc[state.gridDoc] = state.pages;
    else delete state.pagesByDoc[state.gridDoc];
  }
  paintSelection();
  syncPageField();
  if (state.tool.id !== "reorder-pages") {
    renderFiles();
    updatePanels();
  }
}

function syncPageField() {
  if (!state.tool) return;
  if (state.tool.multiple) return;  // per-file pages travel separately
  const name = state.tool.id === "reorder-pages" ? "order" : "pages";
  const input = document.querySelector(`[data-option="${name}"]`);
  if (!input) return;
  input.value = state.tool.id === "reorder-pages" ? state.pageOrder.join(",") : compressRanges(state.pages);
  if (state.options) state.options[name] = input.value;
}

/* ----------------------------------------------------------------- options */
function renderOptions() {
  const body = $("options-body");
  body.innerHTML = "";
  state.options = {};
  const tool = state.tool;
  if (!tool) {
    $("options-note").textContent = "";
    return;
  }
  const saved = savedOptions(tool.id);
  $("options-note").textContent = tool.page_ranges
    ? "Choose pages in the panel above, or type a range here."
    : tool.multiple
      ? "Optional: “Pages & rotation” above picks pages and turns per file."
      : "Optional: “Pages & rotation” above picks pages and turns.";
  for (const option of tool.options || []) {
    const initial = Object.prototype.hasOwnProperty.call(saved, option.name) ? saved[option.name] : option.default;
    state.options[option.name] = initial;
    if (option.type === "bool") {
      const input = el("input", { type: "checkbox", "data-option": option.name });
      input.checked = Boolean(initial);
      input.addEventListener("change", () => {
        state.options[option.name] = input.checked;
        rememberOptions(tool.id, state.options);
        if (option.name === "angle") renderPageGrid();
      });
      body.appendChild(el("label", { class: "option switch" }, [input, el("label", { text: option.label })]));
      continue;
    }

    let input;
    if (option.type === "select") {
      input = el("select", { "data-option": option.name });
      for (const choice of option.choices || []) {
        const node = el("option", { value: choice, text: choice });
        if (String(choice) === String(initial)) node.selected = true;
        input.appendChild(node);
      }
    } else {
      const type = option.type === "number" ? "number" : option.type === "password" ? "password" : "text";
      input = el("input", {
        type,
        "data-option": option.name,
        value: initial === undefined || initial === null ? "" : String(initial),
      });
      if (option.min !== undefined && option.min !== null) input.min = option.min;
      if (option.max !== undefined && option.max !== null) input.max = option.max;
    }
    input.addEventListener("change", () => {
      state.options[option.name] = option.type === "number" ? Number(input.value) : input.value;
      rememberOptions(tool.id, state.options);
      if (option.name === "angle") renderPageGrid();
      if (option.name === "pages" && input.value.trim() === "") {
        state.pages = new Set();
        paintSelection();
      }
    });
    body.appendChild(
      el("div", { class: "option" }, [
        el("label", { for: `opt-${option.name}`, text: option.label }),
        input,
        option.help ? el("span", { class: "help", text: option.help }) : null,
      ])
    );
    input.id = `opt-${option.name}`;
  }
}

function collectOptions() {
  const options = {};
  if (!state.tool) return options;
  for (const option of state.tool.options || []) {
    const node = document.querySelector(`[data-option="${option.name}"]`);
    if (!node) continue;
    if (option.type === "bool") options[option.name] = node.checked;
    else if (option.type === "number") options[option.name] = Number(node.value || option.default || 0);
    else options[option.name] = node.value;
  }
  if (state.tool.page_ranges) {
    if (state.tool.id === "reorder-pages") options.order = state.pageOrder.join(",");
    else if (state.pages.size) options.pages = compressRanges(state.pages);
  }
  for (const key of ["pages", "order"]) {
    if (options[key] !== undefined) options[key] = String(options[key] || "").trim();
  }
  // Per-file page ranges: the drill-down works for every tool. Tools that read
  // their own "pages" field already carry the selection above, so sending ranges
  // here as well would trim the file twice.
  if (!state.tool.page_ranges) {
    const byDoc = {};
    for (const file of state.files) {
      if (!/\.pdf$/i.test(file.filename)) continue;
      const total = Number((file.meta && file.meta.pages) || state.totalPages || 0);
      if (!total) continue;
      const order = pageOrderFor(file.id, total);
      const chosen = state.pagesByDoc[file.id];
      const pages = chosen && chosen.size ? order.filter((page) => chosen.has(page)) : order;
      if (!pages.length) continue;
      const untouched = pages.length === total && pages.every((page, index) => page === index + 1);
      if (untouched) continue;  // the whole file in its own order needs no trimming
      byDoc[file.id] = pages.join(",");
    }
    if (Object.keys(byDoc).length) options.pages_by_doc = byDoc;
  }
  const turns = {};
  for (const [docId, pages] of Object.entries(state.rotations)) {
    if (pages && Object.keys(pages).length) turns[docId] = { ...pages };
  }
  if (Object.keys(turns).length) options.rotate_by_doc = turns;
  if (state.unlockPassword) options.unlock_password = state.unlockPassword;
  return options;
}

/* ----------------------------------------------------------------- pictures */
const IMAGE_SAFE_EXTENSION = /\.(png|jpe?g|jfif|webp|bmp|tiff?)$/i;
const IMAGE_MAX_SIDE = 2600;

/* A phone photo is 4–12 MB and often HEIC, which this server cannot decode. The
   browser decodes it, fits it to a sensible resolution and hands back a JPEG
   inside the upload limit — so “Images → PDF” works with camera pictures. */
async function decodeImage(file) {
  if (typeof createImageBitmap === "function") {
    try {
      return await createImageBitmap(file);
    } catch (_error) {
      /* fall back to an <img> below */
    }
  }
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const image = new Image();
    image.onload = () => {
      URL.revokeObjectURL(url);
      resolve(image);
    };
    image.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error(`could not read ${file.name}`));
    };
    image.src = url;
  });
}

async function shrinkImage(file, budget) {
  const bitmap = await decodeImage(file);
  const sourceWidth = bitmap.width || bitmap.naturalWidth || 0;
  const sourceHeight = bitmap.height || bitmap.naturalHeight || 0;
  if (!sourceWidth || !sourceHeight) throw new Error(`could not read ${file.name}`);
  const scale = Math.min(1, IMAGE_MAX_SIDE / Math.max(sourceWidth, sourceHeight));
  let width = Math.max(1, Math.round(sourceWidth * scale));
  let height = Math.max(1, Math.round(sourceHeight * scale));
  let quality = 0.9;
  let blob = null;
  for (let attempt = 0; attempt < 5; attempt += 1) {
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const context = canvas.getContext("2d");
    context.fillStyle = "#ffffff";
    context.fillRect(0, 0, width, height);
    context.drawImage(bitmap, 0, 0, width, height);
    blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", quality));
    if (blob && blob.size <= budget) break;
    quality = Math.max(0.55, quality - 0.12);
    if (attempt >= 1) {
      width = Math.max(1, Math.round(width * 0.85));
      height = Math.max(1, Math.round(height * 0.85));
    }
  }
  if (typeof bitmap.close === "function") bitmap.close();
  if (!blob) throw new Error(`could not prepare ${file.name}`);
  const stem = file.name.replace(/\.[^.]+$/, "") || "picture";
  return new File([blob], `${stem}.jpg`, { type: "image/jpeg", lastModified: Date.now() });
}

async function prepareImages(files, budget) {
  const needsWork = (file) => file.size > budget / 2 || !IMAGE_SAFE_EXTENSION.test(file.name);
  if (!files.some(needsWork)) return files;
  const prepared = [];
  let converted = 0;
  for (const file of files) {
    if (!needsWork(file)) {
      prepared.push(file);
      continue;
    }
    try {
      prepared.push(await shrinkImage(file, budget));
      converted += 1;
    } catch (_error) {
      prepared.push(file); // the server reports the precise reason
    }
  }
  if (converted) setStatus(`Prepared ${converted} picture(s) for upload.`);
  return prepared;
}

/* ---------------------------------------------------------------- passwords */
function passwordQuery() {
  return state.unlockPassword ? `?password=${encodeURIComponent(state.unlockPassword)}` : "";
}

function askPassword(message, retry) {
  state.passwordRetry = typeof retry === "function" ? retry : null;
  $("password-note").textContent = message || "Enter the PDF password to continue.";
  $("password-panel").hidden = false;
  $("password-input").value = "";
  $("password-input").focus();
}

function closePassword() {
  state.passwordRetry = null;
  $("password-panel").hidden = true;
}

async function usePassword(event) {
  event.preventDefault();
  const value = $("password-input").value.trim();
  if (!value) {
    $("password-input").focus();
    return;
  }
  state.unlockPassword = value;
  const retry = state.passwordRetry;
  closePassword();
  setStatus("Password set for this run.");
  if (retry) await retry();
  else startRun();
}

/* --------------------------------------------------------------------- run */
async function startRun() {
  if (!state.batch || !state.tool || state.running) return;
  state.running = true;
  $("run").disabled = true;
  hideResults();
  showProgress(0, "Starting…");
  try {
    const payload = await api(`/api/batches/${state.batch.id}/run`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tool: state.tool.id, options: collectOptions() }),
    });
    state.batch = payload.batch;
    state.job = payload.job;
    setStatus("Working…");
    watchJob();
  } catch (error) {
    state.running = false;
    $("run").disabled = false;
    hideProgress();
    setStatus(error.message, "error");
  }
}

async function watchJob() {
  clearTimeout(state.timer);
  try {
    let job = state.job;
    if (!job) return;
    if (job.mode === "poll" && (job.status === "queued" || job.status === "running")) {
      const payload = await api(`/api/jobs/${job.id}/advance`, { method: "POST" });
      job = payload.job;
      if (payload.batch) state.batch = payload.batch;
    } else {
      const payload = await api(`/api/jobs/${job.id}`);
      job = payload.job;
    }
    state.job = job;
    showProgress(job.progress, job.message || job.status);
    if (job.status === "done" || job.status === "failed") {
      finishJob(job);
      return;
    }
    state.timer = setTimeout(watchJob, 700);
  } catch (error) {
    state.running = false;
    $("run").disabled = false;
    setStatus(error.message, "error");
  }
}

async function finishJob(job) {
  state.running = false;
  $("run").disabled = false;
  clearTimeout(state.timer);
  showProgress(100, job.message || job.status);
  try {
    const payload = await api(`/api/batches/${job.batch_id}`);
    state.batch = payload.batch;
    renderResults(payload.batch, job);
  } catch (error) {
    setStatus(error.message, "error");
  }
  if (job.password_required) {
    setStatus("That PDF is locked — enter its password.", "error");
    askPassword(job.password_message || "This PDF is password protected.", () => startRun());
  } else {
    const success = job.status === "done" && !job.errors?.length;
    setStatus(success ? "Done." : "Finished with problems. Check the file errors below.", success ? "ok" : "error");
  }
  refreshLibrary();
}

function showProgress(percent, message) {
  $("progress-panel").hidden = false;
  $("progress-panel").setAttribute("aria-valuenow", Math.max(0, Math.min(percent, 100)));
  $("progress-label").textContent = Math.round(percent) + "% · " + (message || "Processing");
  $("progress-label").hidden = false;
  $("progress-fill").style.width = `${Math.max(0, Math.min(percent, 100))}%`;
  $("progress-percent").textContent = `${Math.max(0, Math.min(percent, 100))}%`;
  $("progress-message").textContent = message || "";
}

function hideProgress() {
  $("progress-panel").hidden = true;
  $("progress-label").hidden = true;
  $("progress-fill").style.width = "0%";
}

/* ----------------------------------------------------------------- results */
function renderResults(batch, job) {
  $("results-panel").hidden = false;
  const body = $("results-body");
  body.innerHTML = "";
  const outputs = (batch.documents || []).filter((doc) => doc.kind === "output");
  const inputs = (batch.documents || []).filter((doc) => doc.kind === "input");

  if (!outputs.length) {
    body.appendChild(el("p", { class: "muted", text: "No files were produced." }));
  }

  for (const doc of outputs) {
    const meta = doc.meta || {};
    const stats = el("div", { class: "result-stats" });
    if (meta.rows !== undefined) stats.appendChild(el("span", { class: "tag", text: `${meta.rows} rows` }));
    if (meta.pages !== undefined) stats.appendChild(el("span", { class: "tag", text: `${meta.pages} pages` }));
    if (meta.doc_label) stats.appendChild(el("span", { class: "tag", text: meta.doc_label }));
    if (meta.words !== undefined) stats.appendChild(el("span", { class: "tag", text: `${meta.words} words` }));
    if (["workbook", "combined"].includes(meta.kind)) {
      stats.append(el("a", {href: doc.download_url.replace("/download", "/export/csv"), text: "Download CSV"}));
      if (meta.review) stats.append(el("button", {type: "button", class: "secondary", text: "Review balances", onclick: () => reviewStatement(doc)}));
    }
    if (meta.checks) {
      const checks = meta.checks;
      if (checks.Error) stats.appendChild(el("span", { class: "tag bad", text: `${checks.Error} error` }));
      if (checks.Warning) stats.appendChild(el("span", { class: "tag warn", text: `${checks.Warning} warning` }));
      if (checks.Passed) stats.appendChild(el("span", { class: "tag ok", text: `${checks.Passed} passed` }));
    }

    body.appendChild(
      el("div", { class: "result" }, [
        el("span", { class: "file-icon", text: (doc.filename.split(".").pop() || "FILE").slice(0, 3).toUpperCase() }),
        el("div", { class: "file-main" }, [
          el("div", { class: "file-name", text: doc.filename }),
          el("div", { class: "file-meta", text: bytes(doc.size) }),
          stats,
        ]),
        el("a", {
          class: "secondary download",
          href: `${doc.download_url}`,
          text: "Download",
          download: doc.filename,
        }),
      ])
    );
  }

  if (outputs.length > 1) {
    body.appendChild(
      el("div", { class: "zip-row" }, [
        el("a", {
          class: "primary download",
          href: `/api/batches/${batch.id}/download.zip`,
          text: `Download all ${outputs.length} as one ZIP`,
          download: `${batch.tool || "results"}.zip`,
        }),
      ])
    );
  }

  const inputsNote = el("p", {
    class: "muted",
    text: `${inputs.length} source file(s) kept in the library · ${batch.title}`,
  });
  body.appendChild(inputsNote);

  const errors = (job && job.errors) || [];
  if (errors.length) {
    const box = el("div", { class: "errors" });
    for (const error of errors) {
      box.appendChild(el("div", { class: "error-row", text: error.message || String(error) }));
    }
    body.appendChild(box);
  }
}

function hideResults() {
  $("results-panel").hidden = true;
  $("results-body").innerHTML = "";
}

/* ----------------------------------------------------------------- library */
async function refreshLibrary() {
  try {
    const payload = await api("/api/library");
    state.library = payload.batches;
    state.stats = payload.stats;
    $("lib-count").textContent = String(payload.batches.length);
    renderLibrary();
  } catch (error) {
    setStatus(error.message, "error");
  }
}

function renderLibrary() {
  $("lib-count").textContent = String(state.library.length);
  const stats = $("library-stats");
  stats.innerHTML = "";
  const items = [
    ["Batches", state.stats.batches || 0],
    ["Documents", state.stats.documents || 0],
    ["Outputs", state.stats.outputs || 0],
    ["Stored", bytes(state.stats.bytes || 0)],
  ];
  for (const [label, value] of items) {
    stats.appendChild(el("div", { class: "stat" }, [el("strong", { text: String(value) }), el("span", { text: label })]));
  }

  const list = $("library-list");
  list.innerHTML = "";
  if (!state.library.length) {
    list.appendChild(el("p", { class: "muted", text: "Nothing here yet. Convert or organise a file and it will appear." }));
    return;
  }

  for (const batch of state.library) {
    const counts = batch.counts || {};
    const inputs = counts.input || 0;
    const outputs = counts.output || 0;
    const head = el("div", { class: "batch-head" }, [
      el("div", { class: "file-main" }, [
        el("div", { class: "batch-title", text: batch.title }),
        el("div", { class: "batch-meta", text: `${toolLabel(batch.tool)} · ${batch.created_at.replace("T", " ").replace("Z", "")} · ${inputs} in / ${outputs} out` }),
      ]),
      el("div", { class: "batch-actions" }, [
        outputs > 1
          ? el("a", {
              class: "chip",
              href: `/api/batches/${batch.id}/download.zip`,
              text: "ZIP",
              title: "Download every result in this batch as a ZIP",
              download: `${batch.tool || "results"}.zip`,
            })
          : null,
        el("button", {
          class: "chip",
          type: "button",
          text: state.openBatches.has(batch.id) ? "Hide" : "Open",
          onclick: () => toggleBatch(batch.id),
        }),
        el("button", {
          class: "chip",
          type: "button",
          text: "Delete",
          onclick: () => deleteBatch(batch.id),
        }),
      ]),
    ]);
    const holder = el("div", { class: "batch" }, [head]);
    if (state.openBatches.has(batch.id) && batch.documents) {
      const body = el("div", { class: "batch-body" });
      for (const doc of batch.documents) {
        body.appendChild(
          el("div", { class: "doc-row" }, [
            el("span", { class: "kind", text: doc.kind }),
            el("span", { text: doc.filename }),
            el("span", { class: "muted", text: bytes(doc.size) }),
            el("a", { href: doc.download_url, text: "Download", download: doc.filename }),
          ])
        );
      }
      holder.appendChild(body);
    }
    list.appendChild(holder);
  }
}

async function toggleBatch(id) {
  if (state.openBatches.has(id)) {
    state.openBatches.delete(id);
    renderLibrary();
    return;
  }
  try {
    const payload = await api(`/api/batches/${id}`);
    state.openBatches.add(id);
    const index = state.library.findIndex((batch) => batch.id === id);
    if (index >= 0) state.library[index] = payload.batch;
    renderLibrary();
  } catch (error) {
    setStatus(error.message, "error");
  }
}

async function deleteBatch(id) {
  if (!window.confirm("Delete this batch and every file in it?")) return;
  try {
    await api(`/api/batches/${id}`, { method: "DELETE" });
    state.openBatches.delete(id);
    if (state.batch && state.batch.id === id) {
      state.batch = null;
      state.files = [];
      state.job = null;
      hideResults();
      resetTool();
    }
    refreshLibrary();
  } catch (error) {
    setStatus(error.message, "error");
  }
}

/* ------------------------------------------------------------------ lookup */
async function runLookup(event) {
  event.preventDefault();
  const query = $("lookup-query").value.trim();
  if (!query) return;
  const results = $("lookup-results");
  results.innerHTML = "";
  results.appendChild(el("p", { class: "muted", text: "Searching…" }));
  try {
    const payload = await api(`/api/search?q=${encodeURIComponent(query)}`);
    results.innerHTML = "";
    if (!payload.results || !payload.results.length) {
      results.appendChild(el("p", { class: "muted", text: payload.error || "No results." }));
      return;
    }
    for (const item of payload.results) {
      results.appendChild(
        el("article", {}, [
          el("h4", {}, [el("a", { href: item.url, target: "_blank", rel: "noopener", text: item.title || item.url })]),
          el("p", { class: "muted", text: item.summary || "" }),
        ])
      );
    }
  } catch (error) {
    results.innerHTML = "";
    results.appendChild(el("p", { class: "muted", text: error.message }));
  }
}
