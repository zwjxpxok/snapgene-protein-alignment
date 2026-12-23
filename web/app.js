const AA_SET = new Set("ACDEFGHIKLMNPQRSTVWY".split(""));
const DNA_SET = new Set("ACGT".split(""));

const state = {
  result: null,
  activeMethod: null,
  colsPerRow: 60,
  fileA: null,
  fileB: null,
};

const $ = (id) => document.getElementById(id);

const els = {
  envBadge: $("envBadge"),
  detectedFontHint: $("detectedFontHint"),
  fontFooterHint: $("fontFooterHint"),
  loadDemoBtn: $("loadDemoBtn"),
  swapBtn: $("swapBtn"),
  alignForm: $("alignForm"),
  textA: $("textA"),
  textB: $("textB"),
  fileA: $("fileA"),
  fileB: $("fileB"),
  dropZoneA: $("dropZoneA"),
  dropZoneB: $("dropZoneB"),
  statusA: $("statusA"),
  statusB: $("statusB"),
  clearA: $("clearA"),
  clearB: $("clearB"),
  sitesInput: $("sitesInput"),
  shuffleInput: $("shuffleInput"),
  seedInput: $("seedInput"),
  noteInput: $("noteInput"),
  noteCounter: $("noteCounter"),
  pralnFile: $("pralnFile"),
  alignedFile: $("alignedFile"),
  muscleExe: $("muscleExe"),
  fontPath: $("fontPath"),
  autoFont: $("autoFont"),
  errorBanner: $("errorBanner"),
  runBtn: $("runBtn"),
  runSpinner: $("runSpinner"),
  runBtnText: $("runBtnText"),
  resultsSection: $("resultsSection"),
  methodTabs: $("methodTabs"),
  runMetaBadge: $("runMetaBadge"),
  downloadActions: $("downloadActions"),
  kpiGrid: $("kpiGrid"),
  viewerSub: $("viewerSub"),
  motifSearch: $("motifSearch"),
  motifSearchBtn: $("motifSearchBtn"),
  widthGroup: $("widthGroup"),
  colInspector: $("colInspector"),
  alignmentCanvas: $("alignmentCanvas"),
  sitesTableWrap: $("sitesTableWrap"),
  permDesc: $("permDesc"),
  permChartWrap: $("permChartWrap"),
  comparisonCard: $("comparisonCard"),
  comparisonTableWrap: $("comparisonTableWrap"),
};

function escapeHtml(str) {
  return String(str)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function fmtPct(val) {
  return `${(val * 100).toFixed(2)}%`;
}

function validateSequenceText(text) {
  const trimmed = text.trim();
  if (!trimmed) return { state: "empty", message: "未输入" };
  const lines = trimmed.split(/\r?\n/).map((s) => s.trim()).filter(Boolean);
  let name = "未命名";
  let seqLines = lines;
  if (lines[0].startsWith(">")) {
    name = lines[0].slice(1).trim().split(/\s+/)[0] || "未命名";
    seqLines = lines.slice(1);
    if (seqLines.some((l) => l.startsWith(">"))) {
      return { state: "invalid", message: "仅支持单条序列" };
    }
  }
  const seq = seqLines.join("").replace(/\s+/g, "").toUpperCase();
  if (!seq) return { state: "invalid", message: "缺少序列内容" };
  const bad = [...new Set([...seq].filter((c) => !AA_SET.has(c)))];
  if (bad.length > 0) {
    return { state: "invalid", message: `含非法字符: ${bad.slice(0, 3).join(" ")}` };
  }
  if ([...seq].every((c) => DNA_SET.has(c))) {
    return { state: "invalid", message: "疑似 DNA 序列" };
  }
  const shortName = name.length > 16 ? `${name.slice(0, 14)}…` : name;
  return { state: "valid", message: `${shortName} · ${seq.length} aa`, length: seq.length };
}

function updateSeqStatus(which) {
  const textarea = which === "A" ? els.textA : els.textB;
  const statusEl = which === "A" ? els.statusA : els.statusB;
  const res = validateSequenceText(textarea.value);
  statusEl.textContent = res.message;
  statusEl.className = `seq-status ${res.state === "valid" ? "valid" : res.state === "invalid" ? "invalid" : ""}`;
}

function updateNoteCounter() {
  const val = els.noteInput.value;
  const chars = val.length;
  const lines = val ? val.split(/\r?\n/).length : 0;
  els.noteCounter.textContent = `${chars} / 260 字 · ${lines} / 3 行`;
  els.noteCounter.style.color = chars > 260 || lines > 3 ? "var(--danger)" : "";
}

function showError(msg) {
  if (!msg) {
    els.errorBanner.classList.add("hidden");
    els.errorBanner.textContent = "";
    return;
  }
  els.errorBanner.textContent = msg;
  els.errorBanner.classList.remove("hidden");
}

function setupDropZone(zone, fileInput, textarea, which) {
  const readFileIntoBox = (file) => {
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      textarea.value = String(reader.result || "");
      if (which === "A") state.fileA = null;
      else state.fileB = null;
      updateSeqStatus(which);
      showError("");
    };
    reader.readAsText(file, "utf-8");
  };

  fileInput.addEventListener("change", () => {
    if (fileInput.files?.[0]) {
      readFileIntoBox(fileInput.files[0]);
      fileInput.value = "";
    }
  });

  ["dragenter", "dragover"].forEach((ev) => {
    zone.addEventListener(ev, (e) => {
      e.preventDefault();
      zone.classList.add("drag-over");
    });
  });

  ["dragleave", "drop"].forEach((ev) => {
    zone.addEventListener(ev, (e) => {
      e.preventDefault();
      zone.classList.remove("drag-over");
    });
  });

  zone.addEventListener("drop", (e) => {
    const file = e.dataTransfer?.files?.[0];
    if (file) readFileIntoBox(file);
  });
}

async function initEnv() {
  try {
    const resp = await fetch("/api/info");
    if (!resp.ok) throw new Error();
    const info = await resp.json();
    els.envBadge.textContent = `Biopython ${info.biopython} · NumPy ${info.numpy}`;
    if (info.detected_font) {
      const base = info.detected_font.split(/[\\/]/).pop();
      els.detectedFontHint.textContent = `已识别 ${base}`;
    } else {
      els.detectedFontHint.textContent = "将使用内置 STSong-Light";
    }
    if (!info.has_demo) {
      els.loadDemoBtn.classList.add("hidden");
    }
  } catch {
    els.envBadge.textContent = "本地服务已连接";
    els.detectedFontHint.textContent = "默认字体";
  }
}

async function loadDemo() {
  try {
    const resp = await fetch("/api/demo");
    if (!resp.ok) throw new Error("无法加载示例数据");
    const demo = await resp.json();
    els.textA.value = demo.text_a.trim();
    els.textB.value = demo.text_b.trim();
    els.sitesInput.value = demo.sites || "";
    els.shuffleInput.value = String(demo.shuffle ?? 199);
    els.seedInput.value = String(demo.seed ?? 103);
    els.noteInput.value = demo.note || "";
    syncShuffleChips(Number(els.shuffleInput.value));
    updateSeqStatus("A");
    updateSeqStatus("B");
    updateNoteCounter();
    showError("");
  } catch (err) {
    showError(err.message);
  }
}

function syncShuffleChips(val) {
  document.querySelectorAll("[data-shuffle]").forEach((btn) => {
    btn.classList.toggle("active", Number(btn.dataset.shuffle) === val);
  });
}

function setRunning(running) {
  els.runBtn.disabled = running;
  els.runSpinner.classList.toggle("hidden", !running);
  els.runBtnText.textContent = running ? "正在计算比对与随机对照…" : "开始全局比对";
}

async function submitAlignment(e) {
  e.preventDefault();
  showError("");

  const fd = new FormData();
  fd.append("text_a", els.textA.value);
  fd.append("text_b", els.textB.value);
  fd.append("sites", els.sitesInput.value);
  fd.append("shuffle", els.shuffleInput.value || "0");
  fd.append("seed", els.seedInput.value || "103");
  fd.append("note", els.noteInput.value || "");
  fd.append("auto_font", els.autoFont.checked ? "true" : "false");
  fd.append("font_path", els.fontPath.value || "");
  fd.append("muscle_exe", els.muscleExe.value || "");
  if (els.pralnFile.files?.[0]) fd.append("praln_file", els.pralnFile.files[0]);
  if (els.alignedFile.files?.[0]) fd.append("aligned_file", els.alignedFile.files[0]);

  setRunning(true);
  try {
    const resp = await fetch("/api/align", { method: "POST", body: fd });
    const data = await resp.json();
    if (!resp.ok) {
      throw new Error(data.detail || "比对失败，请检查输入参数");
    }
    state.result = data;
    const methods = Object.keys(data.meta.stats);
    state.activeMethod = methods[methods.length - 1];
    renderResults();
    els.resultsSection.classList.remove("hidden");
    els.resultsSection.scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (err) {
    showError(err.message || "请求失败");
  } finally {
    setRunning(false);
  }
}

function renderResults() {
  const { job_id, elapsed_ms, meta, files, font_used } = state.result;
  const methods = Object.keys(meta.stats);

  // Method tabs
  els.methodTabs.innerHTML = methods
    .map(
      (m) =>
        `<button type="button" class="method-tab ${m === state.activeMethod ? "active" : ""}" data-method="${escapeHtml(m)}">${escapeHtml(m)}</button>`
    )
    .join("");
  els.methodTabs.querySelectorAll(".method-tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.activeMethod = btn.dataset.method;
      renderResults();
    });
  });

  els.runMetaBadge.textContent = `${meta.names[0]} (${meta.lengths[0]} aa) vs ${meta.names[1]} (${meta.lengths[1]} aa) · ${elapsed_ms} ms`;
  els.fontFooterHint.textContent = `PDF 字体：${font_used}`;

  // Downloads
  const btns = [];
  if (files.includes("report.pdf")) {
    btns.push(`<a class="btn btn-teal btn-sm" href="/api/jobs/${job_id}/files/report.pdf?inline=1" target="_blank" rel="noopener">预览 PDF 报告</a>`);
    btns.push(`<a class="btn btn-secondary btn-sm" href="/api/jobs/${job_id}/files/report.pdf" download="report.pdf">下载 PDF</a>`);
  }
  if (files.includes("global.aln")) {
    btns.push(`<a class="btn btn-secondary btn-sm" href="/api/jobs/${job_id}/files/global.aln" download="global.aln">global.aln</a>`);
  }
  if (files.includes("muscle.aln")) {
    btns.push(`<a class="btn btn-secondary btn-sm" href="/api/jobs/${job_id}/files/muscle.aln" download="muscle.aln">muscle.aln</a>`);
  }
  if (files.includes("results.json")) {
    btns.push(`<a class="btn btn-secondary btn-sm" href="/api/jobs/${job_id}/files/results.json" download="results.json">results.json</a>`);
  }
  btns.push(`<a class="btn btn-primary btn-sm" href="/api/jobs/${job_id}/bundle.zip" download="alignment-${job_id}.zip">打包下载 (.zip)</a>`);
  els.downloadActions.innerHTML = btns.join("");

  renderKPIs();
  renderAlignmentViewer();
  renderSitesTable();
  renderPermutationChart();
  renderComparisonTable();
}

function renderKPIs() {
  const { meta } = state.result;
  const s = meta.stats[state.activeMethod];
  const p = meta.permutation;

  const longest = s.longest_match
    ? `${s.longest_match.sequence.length} aa（第 ${s.longest_match.start_column}–${s.longest_match.end_column} 列）`
    : "无连续相同";

  const pCard = p
    ? `
      <div class="kpi-card">
        <div class="kpi-label"><span>随机对照经验 P 值</span><span>${p.repeats} 次</span></div>
        <div class="kpi-value ${p.empirical_p <= 0.01 ? "accent-teal" : ""}">${p.empirical_p.toPrecision(3)}</div>
        <div class="kpi-sub">全局得分 ${p.score} · 随机最高 ${p.maximum}（命中 ${p.hits}）</div>
      </div>`
    : `
      <div class="kpi-card">
        <div class="kpi-label"><span>全局比对得分</span><span>BLOSUM62</span></div>
        <div class="kpi-value accent-blue">${meta.global_score}</div>
        <div class="kpi-sub">未运行随机打乱对照</div>
      </div>`;

  els.kpiGrid.innerHTML = `
    <div class="kpi-card">
      <div class="kpi-label"><span>全长一致性 (Identity)</span><span>${s.identical} / ${s.columns}</span></div>
      <div class="kpi-value accent-blue">${fmtPct(s.identity)}</div>
      <div class="progress-track"><div class="progress-fill progress-blue" style="width:${(s.identity * 100).toFixed(1)}%"></div></div>
      <div class="kpi-sub">不含空位一致性 ${fmtPct(s.ungapped_identity)}</div>
    </div>

    <div class="kpi-card">
      <div class="kpi-label"><span>相似性 (Similarity)</span><span>${s.positive} / ${s.columns}</span></div>
      <div class="kpi-value accent-teal">${fmtPct(s.similarity)}</div>
      <div class="progress-track"><div class="progress-fill progress-teal" style="width:${(s.similarity * 100).toFixed(1)}%"></div></div>
      <div class="kpi-sub">最长连续相同：${longest}</div>
    </div>

    <div class="kpi-card">
      <div class="kpi-label"><span>空位与覆盖率</span><span>${s.gaps} 空位列</span></div>
      <div class="kpi-value">${fmtPct(s.gap_fraction)}</div>
      <div class="progress-track"><div class="progress-fill progress-slate" style="width:${(s.gap_fraction * 100).toFixed(1)}%"></div></div>
      <div class="kpi-sub">覆盖率 A ${fmtPct(s.coverage[0])} · B ${fmtPct(s.coverage[1])}</div>
    </div>

    ${pCard}
  `;
}

function buildResiduePositions(seq) {
  const pos = new Array(seq.length).fill(null);
  let count = 0;
  for (let i = 0; i < seq.length; i++) {
    if (seq[i] !== "-") {
      count += 1;
      pos[i] = count;
    }
  }
  return pos;
}

function renderAlignmentViewer() {
  const { meta, alignments } = state.result;
  const aln = alignments[state.activeMethod];
  const s = meta.stats[state.activeMethod];
  const n = aln.a.length;
  const cols = state.colsPerRow;

  const posA = buildResiduePositions(aln.a);
  const posB = buildResiduePositions(aln.b);

  // Map 0-indexed column -> site label (e.g. "W8")
  const siteByCol = new Map();
  for (const [label, info] of Object.entries(s.sites || {})) {
    siteByCol.set(info.column - 1, label);
  }

  els.viewerSub.textContent = `${state.activeMethod} · 共 ${n} 比对列 · 悬停或点击残基查看 BLOSUM62 得分与原序列编号`;

  const blocksHtml = [];
  for (let start = 0; start < n; start += cols) {
    const end = Math.min(n, start + cols);

    // Ruler
    let rulerCells = "";
    for (let i = start; i < end; i++) {
      const tick = (i - start) % 10 === 0 ? `<span>${i + 1}</span>` : "";
      rulerCells += `<div class="ruler-cell">${tick}</div>`;
    }

    // Row A & Row B
    let rowACells = "";
    let rowBCells = "";
    let siteCells = "";
    let lastSiteCol = -10;
    let hasSiteInBlock = false;

    for (let i = start; i < end; i++) {
      const kind = aln.kinds[i];
      rowACells += `<div class="col-cell kind-${kind}" data-col="${i}" data-row="a">${aln.a[i]}</div>`;
      rowBCells += `<div class="col-cell kind-${kind}" data-col="${i}" data-row="b">${aln.b[i]}</div>`;
      if (siteByCol.has(i)) {
        hasSiteInBlock = true;
        const showLabel = i - lastSiteCol >= 4;
        if (showLabel) lastSiteCol = i;
        const badge = showLabel ? `<span class="site-badge">${escapeHtml(siteByCol.get(i))}</span>` : "";
        siteCells += `<div class="site-cell is-site">${badge}</div>`;
      } else {
        siteCells += `<div class="site-cell"></div>`;
      }
    }

    const sliceA = aln.a.slice(start, end);
    const sliceB = aln.b.slice(start, end);
    const firstA = posA.slice(start, end).find((v) => v !== null);
    const lastA = [...posA.slice(start, end)].reverse().find((v) => v !== null);
    const firstB = posB.slice(start, end).find((v) => v !== null);
    const lastB = [...posB.slice(start, end)].reverse().find((v) => v !== null);

    blocksHtml.push(`
      <div class="aln-block">
        <div class="aln-row aln-ruler-row">
          <div class="aln-prefix"></div>
          <div class="aln-cells">${rulerCells}</div>
          <div class="aln-suffix"></div>
        </div>
        <div class="aln-row">
          <div class="aln-prefix"><span class="seq-id seq-id-a">A</span><span>${firstA ?? ""}</span></div>
          <div class="aln-cells">${rowACells}</div>
          <div class="aln-suffix">${lastA ?? ""}</div>
        </div>
        <div class="aln-row">
          <div class="aln-prefix"><span class="seq-id seq-id-b">B</span><span>${firstB ?? ""}</span></div>
          <div class="aln-cells">${rowBCells}</div>
          <div class="aln-suffix">${lastB ?? ""}</div>
        </div>
        ${
          hasSiteInBlock
            ? `<div class="aln-row aln-site-row"><div class="aln-prefix"></div><div class="aln-cells">${siteCells}</div><div class="aln-suffix"></div></div>`
            : ""
        }
      </div>
    `);
  }

  els.alignmentCanvas.innerHTML = blocksHtml.join("");

  const kindLabel = {
    identical: "完全相同",
    similar: "相似替换",
    mismatch: "非保守错配",
    gap: "空位",
  };

  let hoveredCol = null;
  const setHoverCol = (col) => {
    if (hoveredCol !== null) {
      els.alignmentCanvas
        .querySelectorAll(`.col-cell[data-col="${hoveredCol}"]`)
        .forEach((el) => el.classList.remove("col-hover"));
    }
    hoveredCol = col;
    if (col === null) return;
    els.alignmentCanvas
      .querySelectorAll(`.col-cell[data-col="${col}"]`)
      .forEach((el) => el.classList.add("col-hover"));

    const aChar = aln.a[col];
    const bChar = aln.b[col];
    const aLabel = aChar === "-" ? "-" : `${aChar}${posA[col]}`;
    const bLabel = bChar === "-" ? "-" : `${bChar}${posB[col]}`;
    const sc = aln.scores[col];
    const scStr = sc === null ? "Gap" : sc > 0 ? `+${sc}` : `${sc}`;
    els.colInspector.textContent = `列 ${col + 1} | A: ${aLabel} · B: ${bLabel} | BLOSUM62: ${scStr} | ${kindLabel[aln.kinds[col]]}`;
  };

  els.alignmentCanvas.onmouseover = (e) => {
    const cell = e.target.closest(".col-cell");
    if (!cell) return;
    setHoverCol(Number(cell.dataset.col));
  };
  els.alignmentCanvas.onclick = (e) => {
    const cell = e.target.closest(".col-cell");
    if (!cell) return;
    setHoverCol(Number(cell.dataset.col));
  };
}

function jumpToColumn(colIndex) {
  const cells = els.alignmentCanvas.querySelectorAll(`.col-cell[data-col="${colIndex}"]`);
  if (!cells.length) return;
  els.alignmentCanvas.querySelectorAll(".col-pulse").forEach((el) => el.classList.remove("col-pulse"));
  cells[0].scrollIntoView({ behavior: "smooth", block: "center", inline: "center" });
  cells.forEach((el) => el.classList.add("col-pulse"));
  cells[0].click();
  setTimeout(() => cells.forEach((el) => el.classList.remove("col-pulse")), 2200);
}

function handleMotifSearch() {
  if (!state.result) return;
  const q = els.motifSearch.value.trim().toUpperCase();
  if (!q) return;
  const aln = state.result.alignments[state.activeMethod];
  if (/^\d+$/.test(q)) {
    const col = Number(q) - 1;
    if (col >= 0 && col < aln.a.length) {
      jumpToColumn(col);
      return;
    }
  }
  const idxA = aln.a.indexOf(q);
  if (idxA !== -1) {
    jumpToColumn(idxA);
    return;
  }
  const idxB = aln.b.indexOf(q);
  if (idxB !== -1) {
    jumpToColumn(idxB);
    return;
  }
  els.colInspector.textContent = `未找到匹配项：${q}`;
}

function renderSitesTable() {
  const { meta, alignments } = state.result;
  const s = meta.stats[state.activeMethod];
  const aln = alignments[state.activeMethod];
  const entries = Object.entries(s.sites || {});

  if (!entries.length) {
    els.sitesTableWrap.innerHTML = `<div class="empty-state">未指定标记位点。可在上方“标记参考位点”中输入参考序列 A 的编号（如 <code>8, 16, 28</code>）。</div>`;
    return;
  }

  const badgeMap = {
    identical: ["完全相同", "badge-identical"],
    similar: ["相似替换", "badge-similar"],
    mismatch: ["非保守错配", "badge-mismatch"],
    gap: ["空位", "badge-gap"],
  };

  const rows = entries
    .map(([label, info]) => {
      const colIdx = info.column - 1;
      const kind = aln.kinds[colIdx];
      const score = aln.scores[colIdx];
      const [text, cls] = badgeMap[kind];
      return `
        <tr class="clickable-row" data-jump-col="${colIdx}">
          <td><strong>${escapeHtml(label)}</strong></td>
          <td>#${info.column}</td>
          <td>${info.B ? `<strong>${escapeHtml(info.B)}</strong>` : `<span class="hint">空位 (-)</span>`}</td>
          <td>${score === null ? "—" : score > 0 ? `+${score}` : score}</td>
          <td><span class="badge ${cls}">${text}</span></td>
        </tr>`;
    })
    .join("");

  els.sitesTableWrap.innerHTML = `
    <table class="data-table">
      <thead>
        <tr>
          <th>参考 A 位点</th>
          <th>比对列</th>
          <th>目标 B 对应</th>
          <th>BLOSUM62</th>
          <th>状态</th>
        </tr>
      </thead>
      <tbody>${rows}</tbody>
    </table>
  `;

  els.sitesTableWrap.querySelectorAll("[data-jump-col]").forEach((tr) => {
    tr.addEventListener("click", () => jumpToColumn(Number(tr.dataset.jumpCol)));
  });
}

function renderPermutationChart() {
  const { meta, histogram } = state.result;
  const p = meta.permutation;

  if (!p || !histogram) {
    els.permDesc.textContent = "本次运行未启用随机打乱对照（shuffle = 0）";
    els.permChartWrap.innerHTML = `<div class="empty-state">如需评估得分显著性，可将随机打乱次数设为 99 或 999 后重新运行。</div>`;
    return;
  }

  els.permDesc.textContent = `固定 A，使用 NumPy PCG64（种子 ${p.seed}）打乱 B 并重比对 ${p.repeats} 次`;

  const { counts, edges, observed, mean, std, min, max } = histogram;
  const W = 520;
  const H = 200;
  const padL = 38;
  const padR = 24;
  const padT = 26;
  const padB = 34;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;

  const domainMin = Math.min(edges[0], observed);
  const domainMax = Math.max(edges[edges.length - 1], observed);
  const span = Math.max(1e-6, domainMax - domainMin);
  const maxCount = Math.max(1, ...counts);

  const xScale = (v) => padL + ((v - domainMin) / span) * plotW;
  const yScale = (c) => padT + plotH - (c / maxCount) * plotH;

  let bars = "";
  for (let i = 0; i < counts.length; i++) {
    const x0 = xScale(edges[i]);
    const x1 = xScale(edges[i + 1]);
    const bw = Math.max(2, x1 - x0 - 1.5);
    const y = yScale(counts[i]);
    const bh = padT + plotH - y;
    bars += `<rect x="${x0.toFixed(1)}" y="${y.toFixed(1)}" width="${bw.toFixed(1)}" height="${bh.toFixed(1)}" rx="2.5" fill="#BFEAE5" stroke="#08766F" stroke-opacity="0.35" stroke-width="0.8"/>`;
  }

  const obsX = xScale(observed);
  const obsAlign = obsX > W - 115 ? "end" : "start";
  const obsLabelX = obsAlign === "end" ? obsX - 6 : obsX + 6;

  const ticks = [domainMin, (domainMin + domainMax) / 2, domainMax];
  const tickSvg = ticks
    .map((t) => {
      const tx = xScale(t);
      return `
        <line x1="${tx.toFixed(1)}" y1="${padT + plotH}" x2="${tx.toFixed(1)}" y2="${padT + plotH + 4}" stroke="#94A3B8" />
        <text x="${tx.toFixed(1)}" y="${H - 12}" text-anchor="middle" font-size="10.5" fill="#64748B" font-family="var(--font-mono)">${t.toFixed(0)}</text>`;
    })
    .join("");

  els.permChartWrap.innerHTML = `
    <svg class="perm-svg" viewBox="0 0 ${W} ${H}" role="img" aria-label="随机打乱得分分布直方图">
      <line x1="${padL}" y1="${padT + plotH}" x2="${W - padR}" y2="${padT + plotH}" stroke="#CBD5E1" stroke-width="1" />
      <line x1="${padL}" y1="${padT}" x2="${padL}" y2="${padT + plotH}" stroke="#CBD5E1" stroke-width="1" />
      <text x="${padL - 6}" y="${padT + 8}" text-anchor="end" font-size="10" fill="#64748B" font-family="var(--font-mono)">${maxCount}</text>
      <text x="${padL - 6}" y="${padT + plotH}" text-anchor="end" font-size="10" fill="#64748B" font-family="var(--font-mono)">0</text>
      ${bars}
      <line x1="${obsX.toFixed(1)}" y1="${padT - 4}" x2="${obsX.toFixed(1)}" y2="${padT + plotH}" stroke="#1557AC" stroke-width="2" stroke-dasharray="4 3" />
      <circle cx="${obsX.toFixed(1)}" cy="${padT - 4}" r="3.5" fill="#1557AC" />
      <text x="${obsLabelX.toFixed(1)}" y="${padT + 2}" text-anchor="${obsAlign}" font-size="11" font-weight="700" fill="#1557AC" font-family="var(--font-mono)">观测得分 ${observed}</text>
      ${tickSvg}
    </svg>
    <div class="perm-stats-strip">
      <div class="perm-stat"><div class="perm-stat-k">随机均值 ± SD</div><div class="perm-stat-v">${mean} ± ${std}</div></div>
      <div class="perm-stat"><div class="perm-stat-k">随机区间</div><div class="perm-stat-v">${min} ~ ${max}</div></div>
      <div class="perm-stat"><div class="perm-stat-k">≥ 观测得分</div><div class="perm-stat-v">${p.hits} / ${p.repeats}</div></div>
      <div class="perm-stat"><div class="perm-stat-k">经验 P 值</div><div class="perm-stat-v">${p.empirical_p.toPrecision(3)}</div></div>
    </div>
  `;
}

function renderComparisonTable() {
  const { meta } = state.result;
  const entries = Object.entries(meta.stats);
  if (entries.length <= 1) {
    els.comparisonCard.classList.add("hidden");
    return;
  }
  els.comparisonCard.classList.remove("hidden");
  const rows = entries
    .map(([method, s]) => {
      return `
        <tr>
          <td><strong>${escapeHtml(method)}</strong></td>
          <td>${s.columns}</td>
          <td>${s.identical} (${fmtPct(s.identity)})</td>
          <td>${s.positive} (${fmtPct(s.similarity)})</td>
          <td>${s.gaps} (${fmtPct(s.gap_fraction)})</td>
          <td>${fmtPct(s.ungapped_identity)}</td>
          <td>${fmtPct(s.coverage[0])} / ${fmtPct(s.coverage[1])}</td>
        </tr>`;
    })
    .join("");
  els.comparisonTableWrap.innerHTML = `
    <table class="data-table">
      <thead>
        <tr>
          <th>方法</th>
          <th>列数</th>
          <th>一致性</th>
          <th>相似性</th>
          <th>空位</th>
          <th>不含空位一致性</th>
          <th>覆盖率 (A / B)</th>
        </tr>
      </thead>
      <tbody>${rows}</tbody>
    </table>
  `;
}

// Event bindings
setupDropZone(els.dropZoneA, els.fileA, els.textA, "A");
setupDropZone(els.dropZoneB, els.fileB, els.textB, "B");

els.textA.addEventListener("input", () => updateSeqStatus("A"));
els.textB.addEventListener("input", () => updateSeqStatus("B"));
els.clearA.addEventListener("click", () => {
  els.textA.value = "";
  updateSeqStatus("A");
});
els.clearB.addEventListener("click", () => {
  els.textB.value = "";
  updateSeqStatus("B");
});
els.swapBtn.addEventListener("click", () => {
  const tmp = els.textA.value;
  els.textA.value = els.textB.value;
  els.textB.value = tmp;
  updateSeqStatus("A");
  updateSeqStatus("B");
});

document.querySelectorAll("[data-shuffle]").forEach((btn) => {
  btn.addEventListener("click", () => {
    const val = Number(btn.dataset.shuffle);
    els.shuffleInput.value = String(val);
    syncShuffleChips(val);
  });
});
els.shuffleInput.addEventListener("input", () => {
  syncShuffleChips(Number(els.shuffleInput.value));
});

els.noteInput.addEventListener("input", updateNoteCounter);
els.loadDemoBtn.addEventListener("click", loadDemo);
els.alignForm.addEventListener("submit", submitAlignment);

els.widthGroup.querySelectorAll("[data-cols]").forEach((btn) => {
  btn.addEventListener("click", () => {
    state.colsPerRow = Number(btn.dataset.cols);
    els.widthGroup.querySelectorAll("[data-cols]").forEach((b) => b.classList.toggle("active", b === btn));
    if (state.result) renderAlignmentViewer();
  });
});

els.motifSearchBtn.addEventListener("click", handleMotifSearch);
els.motifSearch.addEventListener("keydown", (e) => {
  if (e.key === "Enter") {
    e.preventDefault();
    handleMotifSearch();
  }
});

initEnv();
updateNoteCounter();
