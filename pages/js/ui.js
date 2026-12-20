import { analyzeAddon, buildProjectZip, convertAddon } from "./engine.js";

const ALLOWED_EXTS = [".mcaddon", ".mcpack", ".zip"];
const $ = (id) => document.getElementById(id);

let activeBuffer = null;
let activeFileName = null;
let lastResult = null;
let currentPreviewText = "";

function setProgress(pct, label) {
  $("progressBar").style.width = `${pct}%`;
  $("progressPct").textContent = `${pct}%`;
  $("statusLabel").textContent = label;
}

function appendLog(line) {
  const el = $("logConsole");
  el.textContent += `\n${line}`;
  el.scrollTop = el.scrollHeight;
}

function escapeHtml(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function badgeClass(status) {
  if (status === "Converted") return "badge badge-ok";
  if (status === "Partially converted" || status === "Requires review") return "badge badge-partial";
  if (status === "Failed validation") return "badge badge-err";
  return "badge badge-muted";
}

function showBanner(html, isError = false) {
  const info = $("activeAddonInfo");
  info.classList.remove("hidden", "error");
  if (isError) info.classList.add("error");
  info.innerHTML = html;
}

function renderAnalysis(report, fileName) {
  showBanner(
    `<strong>${escapeHtml(report.displayName)}</strong> · <code>${escapeHtml(report.modId)}</code> v${escapeHtml(report.version)} · <code>${escapeHtml(fileName)}</code>`
  );
  const active = report.categories.filter((c) => c.count > 0);
  const container = $("detectedFeatures");
  if (!active.length) {
    container.innerHTML = '<div class="empty-state">No Bedrock addon features detected.</div>';
  } else {
    container.innerHTML = `<div class="feature-grid">${active
      .map(
        (c) => `<div class="feature-tile">
          <div class="f-name">${escapeHtml(c.category)}</div>
          <div class="f-count">${c.count}</div>
          <div class="f-name">✓ ${c.supported} · ~ ${c.partial} · ✗ ${c.unsupported}</div>
        </div>`
      )
      .join("")}</div>`;
  }
  $("convertBtn").disabled = false;
  $("exportZipBtn").disabled = true;
  setProgress(30, "Addon analyzed. Ready to convert.");
  appendLog(`[analyze] ${fileName}: ${report.totalAssets} assets across ${active.length} categories.`);
}

function renderFileBrowser(filesMap) {
  const paths = [...filesMap.keys()].sort();
  const tree = $("fileTree");
  const select = $("mobileFileSelect");

  const binaryCheck = (p) => /\.(png|ogg|wav|jpg|jpeg|jar|zip)$/i.test(p);

  function showFile(p) {
    const val = filesMap.get(p);
    $("selectedFilePath").textContent = p;
    select.value = p;
    tree.querySelectorAll(".file-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.path === p);
    });
    if (binaryCheck(p) || val instanceof Uint8Array) {
      const len = val instanceof Uint8Array ? val.byteLength : 0;
      currentPreviewText = "";
      $("copyFileBtn").disabled = true;
      $("codeViewer").textContent = `[Binary asset: ${p} (${len} bytes)]`;
    } else {
      currentPreviewText = String(val ?? "");
      $("copyFileBtn").disabled = false;
      $("codeViewer").textContent = currentPreviewText;
    }
  }

  tree.innerHTML = paths
    .map((p) => `<button type="button" class="file-btn" data-path="${escapeHtml(p)}">${escapeHtml(p)}</button>`)
    .join("");
  tree.querySelectorAll(".file-btn").forEach((btn) => {
    btn.addEventListener("click", () => showFile(btn.dataset.path));
  });

  select.innerHTML = paths.map((p) => `<option value="${escapeHtml(p)}">${escapeHtml(p)}</option>`).join("");
  select.classList.remove("hidden");
  select.classList.add("ready");
  select.onchange = () => showFile(select.value);

  const firstInteresting = paths.find((p) => p.endsWith("Mod.java")) || paths.find((p) => p.endsWith(".java")) || paths[0];
  if (firstInteresting) showFile(firstInteresting);
}

function renderResult(res) {
  $("summaryBody").innerHTML = res.summary
    .map(
      (r) => `<tr>
        <td><strong>${escapeHtml(r.feature)}</strong></td>
        <td><span class="${badgeClass(r.status)}">${escapeHtml(r.status)}</span></td>
        <td>${escapeHtml(r.details)}</td>
      </tr>`
    )
    .join("");

  $("validationChecks").innerHTML = res.validation.checks
    .map((c) => {
      const icon = c.passed ? "✓" : "✗";
      const cls = c.passed ? "badge-ok" : "badge-err";
      const msgs = [...c.errors, ...c.warnings]
        .slice(0, 4)
        .map((m) => `<div style="margin-top:4px;color:#cbd5e1;font-size:0.78rem;">• ${escapeHtml(m)}</div>`)
        .join("");
      return `<div class="check-item"><span class="badge ${cls}">${icon} ${escapeHtml(c.name)}</span>${msgs}</div>`;
    })
    .join("");

  const issuesEl = $("issuesList");
  if (!res.issues.length) {
    issuesEl.innerHTML = '<div class="empty-state">No warnings or unsupported components found.</div>';
  } else {
    issuesEl.innerHTML = res.issues
      .slice(0, 30)
      .map(
        (i) => `<div class="issue-item">
          <div><span class="badge ${i.severity === "error" ? "badge-err" : "badge-partial"}">${escapeHtml(i.severity)}</span>
          <strong>${escapeHtml(i.category)}</strong> · <code>${escapeHtml(i.featureId)}</code></div>
          <div style="margin-top:4px;">${escapeHtml(i.message)}</div>
          ${i.suggestion ? `<div style="margin-top:4px;color:#93c5fd;font-size:0.78rem;">💡 ${escapeHtml(i.suggestion)}</div>` : ""}
          ${i.aiSnippet ? `<pre class="issue-snippet">${escapeHtml(i.aiSnippet)}</pre>` : ""}
        </div>`
      )
      .join("");
  }

  res.logs.forEach((l) => appendLog(`[convert] ${l}`));
  renderFileBrowser(res.files);
  $("exportZipBtn").disabled = false;
}

async function handleAddonBuffer(buffer, fileName) {
  const low = fileName.toLowerCase();
  if (!ALLOWED_EXTS.some((ext) => low.endsWith(ext))) {
    showBanner(`Unsupported file <code>${escapeHtml(fileName)}</code>. Please select a <code>.mcaddon</code>, <code>.mcpack</code>, or <code>.zip</code> file.`, true);
    setProgress(0, "Unsupported file format.");
    return;
  }
  try {
    setProgress(15, `Analyzing ${fileName}…`);
    const { report } = await analyzeAddon(buffer, fileName, globalThis.JSZip);
    activeBuffer = buffer;
    activeFileName = fileName;
    lastResult = null;
    renderAnalysis(report, fileName);
  } catch (err) {
    showBanner(`Could not read addon: ${escapeHtml(err.message)}`, true);
    setProgress(0, "Failed to read addon.");
    appendLog(`[error] ${err.message}`);
  }
}

async function loadBundledSample(sampleName) {
  setProgress(10, `Loading ${sampleName}…`);
  try {
    const resp = await fetch(`./samples/${sampleName}`);
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    const buf = await resp.arrayBuffer();
    await handleAddonBuffer(buf, sampleName);
  } catch (err) {
    showBanner(`Failed to load sample: ${escapeHtml(err.message)}`, true);
    appendLog(`[error] Sample load failed: ${err.message}`);
  }
}

// Wire controls
const dropzone = $("dropzone");
const fileInput = $("fileInput");

function openPicker() { fileInput.value = ""; fileInput.click(); }
$("pickFileBtn").addEventListener("click", openPicker);
dropzone.addEventListener("click", openPicker);
dropzone.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openPicker(); } });
fileInput.addEventListener("change", async (e) => {
  const file = e.target.files?.[0];
  if (file) await handleAddonBuffer(await file.arrayBuffer(), file.name);
});
dropzone.addEventListener("dragover", (e) => { e.preventDefault(); dropzone.classList.add("dragover"); });
dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
dropzone.addEventListener("drop", async (e) => {
  e.preventDefault();
  dropzone.classList.remove("dragover");
  const file = e.dataTransfer?.files?.[0];
  if (file) await handleAddonBuffer(await file.arrayBuffer(), file.name);
});

$("sampleAdventureBtn").addEventListener("click", () => loadBundledSample("sample_adventure.mcaddon"));
$("sampleMiniBtn").addEventListener("click", () => loadBundledSample("minimal_items.mcpack"));

$("convertBtn").addEventListener("click", async () => {
  if (!activeBuffer) return;
  const loader = $("loaderSelect").value;
  const mcVersion = $("mcVersionSelect").value;
  const aiAssist = $("aiAssistCheck").checked;
  setProgress(55, `Converting to ${loader.toUpperCase()} ${mcVersion}…`);
  $("convertBtn").disabled = true;
  try {
    lastResult = await convertAddon(activeBuffer, activeFileName, { loader, mcVersion, aiAssist }, globalThis.JSZip);
    renderResult(lastResult);
    setProgress(100, `Done! Validated ${lastResult.files.size} generated files.`);
  } catch (err) {
    showBanner(`Conversion failed: ${escapeHtml(err.message)}`, true);
    setProgress(30, "Conversion failed.");
    appendLog(`[error] ${err.message}`);
  } finally {
    $("convertBtn").disabled = false;
  }
});

$("exportZipBtn").addEventListener("click", async () => {
  if (!lastResult) return;
  setProgress(90, "Packaging Java mod project ZIP…");
  const blob = await buildProjectZip(lastResult.files, lastResult.modId, globalThis.JSZip, "blob");
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `${lastResult.modId}-${lastResult.loader}-${lastResult.mcVersion}-src.zip`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
  setProgress(100, `Downloaded ${a.download}`);
  appendLog(`[export] Downloaded ${a.download} (includes .github/workflows/build-mod.yml).`);
});

$("copyFileBtn").addEventListener("click", async () => {
  if (!currentPreviewText) return;
  try {
    await navigator.clipboard.writeText(currentPreviewText);
    const btn = $("copyFileBtn");
    const prev = btn.textContent;
    btn.textContent = "Copied!";
    setTimeout(() => { btn.textContent = prev; }, 1500);
  } catch {
    appendLog("[warn] Clipboard permission denied; select text manually.");
  }
});

// Register PWA service worker when served over HTTPS or localhost
if ("serviceWorker" in navigator && (location.protocol === "https:" || location.hostname === "localhost" || location.hostname === "127.0.0.1")) {
  navigator.serviceWorker.register("./sw.js").catch(() => {});
}
