let currentJobId = null;

const $ = (id) => document.getElementById(id);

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

function badgeClass(status) {
  if (status === "Converted") return "badge badge-ok";
  if (status === "Partially converted" || status === "Requires review") return "badge badge-partial";
  if (status === "Failed validation") return "badge badge-err";
  return "badge badge-muted";
}

function renderAnalysis(data) {
  const a = data.analysis;
  const info = $("activeAddonInfo");
  info.classList.remove("hidden");
  info.innerHTML = `<strong>${escapeHtml(a.display_name)}</strong> · <code>${escapeHtml(a.mod_id)}</code> v${escapeHtml(a.version)} · Source: <code>${escapeHtml(data.source_name)}</code>`;

  const container = $("detectedFeatures");
  const activeCats = (a.categories || []).filter((c) => c.count > 0);
  if (!activeCats.length) {
    container.innerHTML = '<div class="empty-state">No Bedrock addon features detected.</div>';
  } else {
    container.innerHTML = `<div class="feature-grid">${activeCats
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
  $("buildBtn").disabled = true;
  $("downloadJarBtn").disabled = true;
  setProgress(25, "Addon analyzed. Ready to convert.");
  appendLog(`[analyze] Loaded ${data.source_name} (${a.total_assets} assets across ${activeCats.length} categories).`);
}

function renderConversionResult(res) {
  // Summary table
  const tbody = $("summaryBody");
  tbody.innerHTML = (res.summary || [])
    .map(
      (r) => `<tr>
        <td><strong>${escapeHtml(r.feature)}</strong></td>
        <td><span class="${badgeClass(r.status)}">${escapeHtml(r.status)}</span></td>
        <td>${escapeHtml(r.details || "")}</td>
      </tr>`
    )
    .join("");

  // Validation checks
  const valEl = $("validationChecks");
  if (res.validation && res.validation.checks) {
    valEl.innerHTML = res.validation.checks
      .map((c) => {
        const icon = c.passed ? "✓" : "✗";
        const cls = c.passed ? "badge-ok" : "badge-err";
        const msgs = [...(c.errors || []), ...(c.warnings || [])]
          .slice(0, 4)
          .map((m) => `<div style="margin-top:4px;color:#cbd5e1;font-size:0.78rem;">• ${escapeHtml(m)}</div>`)
          .join("");
        return `<div class="check-item">
          <span class="badge ${cls}">${icon} ${escapeHtml(c.name)}</span>
          ${msgs}
        </div>`;
      })
      .join("");
  }

  // Issues & AI suggestions
  const issuesEl = $("issuesList");
  const issues = res.issues || [];
  if (!issues.length) {
    issuesEl.innerHTML = '<div class="empty-state">No warnings or unsupported components found.</div>';
  } else {
    issuesEl.innerHTML = issues
      .slice(0, 30)
      .map(
        (i) => `<div class="issue-item">
          <div><span class="badge ${i.severity === "error" ? "badge-err" : i.severity === "warning" ? "badge-partial" : "badge-muted"}">${escapeHtml(i.severity)}</span>
          <strong>${escapeHtml(i.category)}</strong> · <code>${escapeHtml(i.feature_id)}</code></div>
          <div style="margin-top:4px;">${escapeHtml(i.message)}</div>
          ${i.suggestion ? `<div style="margin-top:4px;color:#93c5fd;font-size:0.78rem;">💡 ${escapeHtml(i.suggestion)}</div>` : ""}
          ${i.ai_snippet ? `<pre class="issue-snippet">${escapeHtml(i.ai_snippet)}</pre>` : ""}
        </div>`
      )
      .join("");
  }

  (res.logs || []).forEach((l) => appendLog(`[convert] ${l}`));
  if (res.build_log) {
    appendLog("--- Gradle Build Output ---\n" + res.build_log.slice(-4000));
  }

  $("exportZipBtn").disabled = false;
  $("buildBtn").disabled = !(res.validation && res.validation.passed);
  $("downloadJarBtn").disabled = !(res.compiled && res.jar_path);
}

async function refreshFileTree() {
  if (!currentJobId) return;
  const resp = await fetch(`/api/jobs/${currentJobId}/files`);
  if (!resp.ok) return;
  const data = await resp.json();
  const tree = $("fileTree");
  tree.innerHTML = (data.files || [])
    .map((f) => `<button class="file-btn" data-path="${escapeAttr(f.path)}">${escapeHtml(f.path)}</button>`)
    .join("");
  tree.querySelectorAll(".file-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      tree.querySelectorAll(".file-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      const p = btn.getAttribute("data-path");
      $("selectedFilePath").textContent = p;
      const fr = await fetch(`/api/jobs/${currentJobId}/file?path=${encodeURIComponent(p)}`);
      if (fr.ok) {
        const fd = await fr.json();
        $("codeViewer").textContent = fd.content;
      }
    });
  });
  const firstJava = tree.querySelector('.file-btn[data-path$=".java"]');
  if (firstJava) firstJava.click();
}

function escapeHtml(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}
function escapeAttr(s) { return escapeHtml(s); }

async function uploadFile(file) {
  setProgress(10, `Uploading ${file.name}…`);
  const fd = new FormData();
  fd.append("file", file);
  const resp = await fetch("/api/addons/upload", { method: "POST", body: fd });
  const data = await resp.json();
  if (!resp.ok) {
    setProgress(0, `Error: ${data.detail}`);
    appendLog(`[error] ${data.detail}`);
    return;
  }
  currentJobId = data.job_id;
  renderAnalysis(data);
}

// Dropzone wiring
const dz = $("dropzone");
const fi = $("fileInput");
dz.addEventListener("click", () => fi.click());
fi.addEventListener("change", (e) => { if (e.target.files[0]) uploadFile(e.target.files[0]); });
dz.addEventListener("dragover", (e) => { e.preventDefault(); dz.classList.add("dragover"); });
dz.addEventListener("dragleave", () => dz.classList.remove("dragover"));
dz.addEventListener("drop", (e) => {
  e.preventDefault();
  dz.classList.remove("dragover");
  if (e.dataTransfer.files[0]) uploadFile(e.dataTransfer.files[0]);
});

$("loadSampleBtn").addEventListener("click", async () => {
  setProgress(15, "Loading bundled sample addon…");
  const resp = await fetch("/api/samples/load", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ sample_name: "sample_adventure.mcaddon" }),
  });
  const data = await resp.json();
  if (!resp.ok) {
    setProgress(0, `Error: ${data.detail}`);
    appendLog(`[error] ${data.detail}`);
    return;
  }
  currentJobId = data.job_id;
  renderAnalysis(data);
});

$("importFolderBtn").addEventListener("click", async () => {
  const folder = $("folderPath").value.trim();
  if (!folder) return;
  setProgress(15, "Importing local folder…");
  const resp = await fetch("/api/addons/import-folder", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ folder_path: folder }),
  });
  const data = await resp.json();
  if (!resp.ok) {
    setProgress(0, `Error: ${data.detail}`);
    appendLog(`[error] ${data.detail}`);
    return;
  }
  currentJobId = data.job_id;
  renderAnalysis(data);
});

$("convertBtn").addEventListener("click", async () => {
  if (!currentJobId) return;
  const loader = $("loaderSelect").value;
  const mcVersion = $("mcVersionSelect").value;
  const aiAssist = $("aiAssistCheck").checked;
  setProgress(50, `Converting to ${loader.toUpperCase()} ${mcVersion}…`);
  $("convertBtn").disabled = true;
  const resp = await fetch(`/api/jobs/${currentJobId}/convert`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ loader, mc_version: mcVersion, ai_assist: aiAssist }),
  });
  const data = await resp.json();
  $("convertBtn").disabled = false;
  if (!resp.ok) {
    setProgress(25, `Conversion error: ${data.detail}`);
    appendLog(`[error] ${data.detail}`);
    return;
  }
  renderConversionResult(data);
  await refreshFileTree();
  setProgress(75, "Conversion complete & validated. Ready to export or build JAR.");
});

$("exportZipBtn").addEventListener("click", () => {
  if (!currentJobId) return;
  window.location.href = `/api/jobs/${currentJobId}/export-zip`;
});

$("buildBtn").addEventListener("click", async () => {
  if (!currentJobId) return;
  setProgress(85, "Running Gradle build (this may take 1–2 minutes on first run)…");
  $("buildBtn").disabled = true;
  appendLog("[gradle] Starting real Gradle mod compilation...");
  const resp = await fetch(`/api/jobs/${currentJobId}/build`, { method: "POST" });
  const data = await resp.json();
  if (!resp.ok) {
    setProgress(75, `Build blocked: ${data.detail}`);
    appendLog(`[gradle-error] ${data.detail}`);
    $("buildBtn").disabled = false;
    return;
  }
  renderConversionResult(data);
  if (data.compiled && data.jar_path) {
    setProgress(100, "Gradle build succeeded! Distributable .jar ready for download.");
  } else {
    setProgress(75, "Gradle build failed. Inspect logs below.");
  }
});

$("downloadJarBtn").addEventListener("click", () => {
  if (!currentJobId) return;
  window.location.href = `/api/jobs/${currentJobId}/download-jar`;
});
