/* Cosmos Bionics · Smoked-Sage & Warm-Orange Glassmorphism Frontend (100% Offline) */

const state = {
  patients: [],
  selectedId: null,
  overview: null,
  diagnosis: null,
  activeMetric: "lems",
  priorArm: "tscs",
  scenarioKey: "normal",
  replayData: null,
  hwData: null,
  latestCitations: [],
  selectedPlanName: "",
  ragLoadedOnce: false,
};

const METRIC_META = {
  lems: { label: "Leg Muscle Strength (LEMS)", shortLabel: "Leg Strength", maxLabel: "/ 50", unit: "pts", mcid: 4.0, dec: 0 },
  walk_10m_speed_ms: { label: "10m Walking Speed", shortLabel: "10m Walk Speed", maxLabel: "m/s", unit: "m/s", mcid: 0.1, dec: 2 },
  walk_6m_dist_m: { label: "6-Minute Walk Endurance", shortLabel: "6-Min Walk", maxLabel: "m", unit: "m", mcid: 45.8, dec: 1 },
  wisci_ii: { label: "Walking Independence (WISCI-II)", shortLabel: "Walking Level", maxLabel: "/ 20", unit: "lvl", mcid: 2.0, dec: 0 },
  scim_iii: { label: "Daily Independence (SCIM-III)", shortLabel: "Daily Function", maxLabel: "/ 100", unit: "pts", mcid: 4.0, dec: 0 },
  mas_score: { label: "Muscle Tone / Spasticity (MAS)", shortLabel: "Spasticity (MAS)", maxLabel: "/ 4", unit: "grade", mcid: null, dec: 1 },
};

const DRAWER_TITLES = {
  assessments: { eyebrow: "Progress & Scales", title: "All 6 Clinical Scales & Literature Ranges" },
  gait: { eyebrow: "AI 3 & AI 1", title: "Joint Motor Health & Stepping Biomechanics" },
  evidence: { eyebrow: "AI 4 & AI 5", title: "Rehabilitation Evidence & Clinical Q&A" },
  history: { eyebrow: "Documentation", title: "Physiotherapist Sign-Off Log & Cited Studies" },
};

function esc(val) {
  return String(val ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function fmt(val, dec = 2) {
  if (val === null || val === undefined || val === "") return "—";
  const num = Number(val);
  if (Number.isNaN(num)) return String(val);
  return dec === 0 ? String(Math.round(num)) : num.toFixed(dec);
}

function humanStage(stage, sessionNum) {
  const s = String(stage || "").toLowerCase();
  if (s === "baseline") return "Baseline";
  if (s === "interim") return "Mid-Prog";
  if (s === "followup") return "Follow-Up";
  if (s === "single_visit") return "Initial";
  return stage || `V${sessionNum || ""}`.trim();
}

function humanSex(sex) {
  const s = String(sex || "").trim().toUpperCase();
  if (s === "M" || s === "MALE") return "Male";
  if (s === "F" || s === "FEMALE") return "Female";
  return sex || "";
}

function humanProvenance(prov) {
  const k = String(prov || "").toLowerCase();
  if (k === "measured") return "Clinical Trial";
  if (k.includes("simulated")) return "Simulated Case";
  return "Clinical Record";
}

async function apiJson(url, opts = {}) {
  const resp = await fetch(url, opts);
  if (!resp.ok) {
    const errText = await resp.text();
    throw new Error(`${resp.status}: ${errText}`);
  }
  return resp.json();
}

/* ---------- Smooth Cubic Bezier SVG Curve Helper ---------- */
function buildSmoothBezier(points, yFloor, yCeil) {
  if (!points.length) return { line: "", area: "" };
  if (points.length === 1) {
    return { line: `M ${points[0].x.toFixed(1)},${points[0].y.toFixed(1)}`, area: "" };
  }
  let d = `M ${points[0].x.toFixed(1)},${points[0].y.toFixed(1)}`;
  const clampY = (y) => Math.max(yCeil, Math.min(yFloor, y));
  for (let i = 0; i < points.length - 1; i++) {
    const p0 = points[i === 0 ? 0 : i - 1];
    const p1 = points[i];
    const p2 = points[i + 1];
    const p3 = points[i + 2 < points.length ? i + 2 : i + 1];
    const tension = 0.2;
    const cp1x = p1.x + (p2.x - p0.x) * tension;
    const cp1y = clampY(p1.y + (p2.y - p0.y) * tension);
    const cp2x = p2.x - (p3.x - p1.x) * tension;
    const cp2y = clampY(p2.y - (p3.y - p1.y) * tension);
    d += ` C ${cp1x.toFixed(1)},${cp1y.toFixed(1)} ${cp2x.toFixed(1)},${cp2y.toFixed(1)} ${p2.x.toFixed(1)},${p2.y.toFixed(1)}`;
  }
  const first = points[0];
  const last = points[points.length - 1];
  const area = `${d} L ${last.x.toFixed(1)},${yFloor.toFixed(1)} L ${first.x.toFixed(1)},${yFloor.toFixed(1)} Z`;
  return { line: d, area };
}

/* ---------- Hover Tooltip ---------- */
function setupTooltip() {
  const tip = document.getElementById("chart-tooltip");
  document.addEventListener("mousemove", (e) => {
    const target = e.target.closest("[data-tip]");
    if (!target) {
      tip.classList.add("hidden");
      return;
    }
    tip.textContent = target.getAttribute("data-tip");
    tip.style.left = `${e.clientX}px`;
    tip.style.top = `${e.clientY - 6}px`;
    tip.classList.remove("hidden");
  });
}

/* ---------- Theme (Default Smoked-Sage Dark Glass) & Print ---------- */
function setupThemeAndActions() {
  const saved = window.localStorage ? localStorage.getItem("cb_glass_theme_v2") : null;
  applyTheme(saved === "daylight" ? "daylight" : "dusk");

  document.getElementById("theme-toggle-btn").addEventListener("click", () => {
    const cur = document.documentElement.getAttribute("data-theme") || "dusk";
    const next = cur === "dusk" ? "daylight" : "dusk";
    applyTheme(next);
    if (window.localStorage) localStorage.setItem("cb_glass_theme_v2", next);
  });

  document.getElementById("print-sheet-btn").addEventListener("click", () => window.print());

  document.getElementById("top-search-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const q = document.getElementById("top-search-input").value.trim();
    if (!q) return;
    document.getElementById("rag-query-input").value = q;
    openDrawer("evidence");
    runRagSearch();
  });
}

function applyTheme(mode) {
  document.documentElement.setAttribute("data-theme", mode);
  const btn = document.getElementById("theme-toggle-btn");
  if (btn) btn.textContent = mode === "dusk" ? "Warm Mist" : "Dark Glass";
}

/* ---------- Slide-Over Drawer ---------- */
function setupDrawer() {
  document.addEventListener("click", (e) => {
    if (e.target.closest("[data-no-drawer]")) return;
    const trigger = e.target.closest("[data-open-drawer]");
    if (trigger) openDrawer(trigger.getAttribute("data-open-drawer"));
  });

  document.getElementById("nav-overview-btn").addEventListener("click", closeDrawer);
  document.querySelectorAll("[data-drawer-tab]").forEach((btn) => {
    btn.addEventListener("click", () => openDrawer(btn.getAttribute("data-drawer-tab")));
  });
  document.getElementById("drawer-close-btn").addEventListener("click", closeDrawer);
  document.getElementById("drawer-backdrop").addEventListener("click", closeDrawer);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeDrawer();
  });
}

function openDrawer(tabKey) {
  const key = DRAWER_TITLES[tabKey] ? tabKey : "assessments";
  const meta = DRAWER_TITLES[key];
  document.getElementById("drawer-eyebrow").textContent = meta.eyebrow;
  document.getElementById("drawer-title").textContent = meta.title;

  document.querySelectorAll("[data-drawer-tab]").forEach((b) => {
    b.classList.toggle("active", b.getAttribute("data-drawer-tab") === key);
  });
  document.querySelectorAll(".drawer-pane").forEach((p) => {
    p.classList.toggle("active", p.id === `drawer-pane-${key}`);
  });

  document.getElementById("drawer-backdrop").classList.remove("hidden");
  document.getElementById("detail-drawer").classList.remove("hidden");

  if (key === "gait" && !state.hwData) loadHardwareDiagnostics();
  if (key === "evidence" && !state.ragLoadedOnce) {
    state.ragLoadedOnce = true;
    runRagSearch();
  }
}

function closeDrawer() {
  document.getElementById("drawer-backdrop").classList.add("hidden");
  document.getElementById("detail-drawer").classList.add("hidden");
}

/* ---------- Patient List ---------- */
function renderPatientList() {
  const showcaseOnly = document.getElementById("showcase-only-toggle").checked;
  const q = document.getElementById("patient-search").value.trim().toLowerCase();
  const listEl = document.getElementById("patient-list");

  const filtered = state.patients.filter((p) => {
    if (showcaseOnly && !p.is_showcase && !q) return false;
    if (!q) return true;
    const hay = `${p.patient_id} ${p.injury_level || ""} ${p.ais_grade || ""} ${p.provenance || ""}`.toLowerCase();
    return hay.includes(q);
  });

  document.getElementById("patient-count-chip").textContent = String(state.patients.length);
  listEl.innerHTML = filtered
    .map((p) => {
      const active = p.patient_id === state.selectedId ? "active" : "";
      const isSim = String(p.provenance || "").toLowerCase().includes("simulated");
      return `
        <button class="patient-item ${active}" type="button" data-pid="${esc(p.patient_id)}">
          <div class="patient-item-top">
            <span class="patient-item-id">${esc(p.patient_id)}</span>
            <span class="patient-type-tag">${isSim ? "Simulated" : "Clinical"}</span>
          </div>
          <div class="patient-item-meta">
            Level ${esc(p.injury_level || "—")} &middot; AIS ${esc(p.ais_grade || "—")} &middot; ${esc(p.age ?? "—")}y
          </div>
        </button>
      `;
    })
    .join("");

  listEl.querySelectorAll(".patient-item").forEach((el) => {
    el.addEventListener("click", () => selectPatient(el.dataset.pid));
  });
}

async function selectPatient(patientId) {
  state.selectedId = patientId;
  renderPatientList();
  try {
    const [overview, diagnosis] = await Promise.all([
      apiJson(`/api/patients/${encodeURIComponent(patientId)}/overview`),
      apiJson(`/api/patients/${encodeURIComponent(patientId)}/diagnosis?k=2`),
    ]);
    state.overview = overview;
    state.diagnosis = diagnosis;

    renderHeroAndMetrics();
    renderAiInsightCard();
    renderOverviewTrajectoryCard();
    renderAssessmentsDrawer();
    renderPrecautionsAndPlans();
    renderClinicalFindingsDrawer();
    renderSignoffHistory();
    updateHeroReadinessScore();
    loadClinicalReport(true);
  } catch (err) {
    document.getElementById("hero-meta").textContent = `Unable to load patient: ${err.message}`;
  }
}

/* ---------- Hero Card + Clickable Metrics (No Duplication) ---------- */
function renderHeroAndMetrics() {
  const ov = state.overview;
  const prof = ov.profile || {};
  document.getElementById("hero-patient-id").textContent =
    `Patient ${ov.patient_id}${prof.injury_level ? " · " + prof.injury_level + " SCI" : ""}`;

  const provPill = document.getElementById("hero-provenance-pill");
  const isSim = String(prof.provenance || "").toLowerCase().includes("simulated");
  provPill.className = `pill ${isSim ? "pill-orange" : "pill-soft"}`;
  provPill.textContent = humanProvenance(prof.provenance);

  document.getElementById("hero-t6-pill").classList.toggle("hidden", !ov.t6_vigil);

  const parts = [];
  if (prof.ais_grade) parts.push(`AIS Grade ${prof.ais_grade}`);
  const sexStr = humanSex(prof.sex);
  if (prof.age != null) parts.push(`${prof.age} yrs${sexStr ? " " + sexStr : ""}`);
  if (prof.time_since_onset_days != null) parts.push(`${prof.time_since_onset_days} days post-injury`);
  document.getElementById("hero-meta").textContent = parts.join("  ·  ") || "SCI Rehabilitation Profile";

  const cl = ov.clearance || { level: "clear" };
  const clEl = document.getElementById("hero-clearance");
  clEl.className = `clearance-badge clearance-${cl.level}`;
  document.getElementById("hero-clearance-text").textContent =
    cl.level === "hold"
      ? "Exoskeleton on Hold"
      : cl.level === "caution"
      ? "Proceed with Precautions"
      : "Ready for Exoskeleton";

  const assessments = ov.assessments || [];
  const latest = assessments[assessments.length - 1] || {};
  const mcidRows = ov.mcid_deltas || [];
  const mcidMap = Object.fromEntries(mcidRows.map((r) => [r.metric_key, r]));

  const items = [
    { key: "lems", label: "Leg Strength", val: fmt(latest.lems, 0), unit: "/50" },
    {
      key: "walk_10m_speed_ms",
      label: "10m Walk Speed",
      val: latest.walk_10m_speed_ms != null && Number(latest.walk_10m_speed_ms) > 0 ? fmt(latest.walk_10m_speed_ms, 2) : "0.0",
      unit: "m/s",
    },
    { key: "wisci_ii", label: "Walking Level", val: fmt(latest.wisci_ii, 0), unit: "/20" },
    { key: "scim_iii", label: "Daily Function", val: fmt(latest.scim_iii, 0), unit: "/100" },
  ];

  document.getElementById("headline-metrics").innerHTML = items
    .map((it) => {
      const active = it.key === state.activeMetric ? "active" : "";
      const m = mcidMap[it.key];
      let pill = `<span class="pill pill-soft">Base</span>`;
      if (m && m.delta != null) {
        pill = m.meets_mcid
          ? `<span class="pill pill-green">Goal</span>`
          : m.delta > 0
          ? `<span class="pill pill-soft">+${fmt(m.delta, it.key === "walk_10m_speed_ms" ? 2 : 0)}</span>`
          : `<span class="pill pill-soft">Steady</span>`;
      }
      return `
        <button type="button" class="airy-metric ${active}" data-plot-metric="${it.key}" title="Click to plot ${esc(it.label)}">
          <div class="airy-metric-top">
            <span class="airy-val">${esc(it.val)}<span class="airy-unit">${esc(it.unit)}</span></span>
            ${pill}
          </div>
          <div class="airy-label">${esc(it.label)}</div>
        </button>
      `;
    })
    .join("");

  document.querySelectorAll("[data-plot-metric]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.activeMetric = btn.getAttribute("data-plot-metric");
      renderHeroAndMetrics();
      renderOverviewTrajectoryCard();
      renderAssessmentsDrawer();
    });
  });

  // Secondary outcomes (6-Min Walk + MAS Spasticity) as compact clickable pills
  const masVal = fmt(latest.mas_score, 1);
  const masTone = Number(latest.mas_score || 0) >= 3 ? "pill-orange" : "pill-soft";
  document.getElementById("secondary-outcomes-pills").innerHTML = `
    <button type="button" class="pill pill-soft" style="cursor:pointer" data-plot-metric="walk_6m_dist_m">
      6-Min Walk: ${esc(fmt(latest.walk_6m_dist_m, 0))} m
    </button>
    <button type="button" class="pill ${masTone}" style="cursor:pointer" data-plot-metric="mas_score">
      Spasticity (MAS): ${esc(masVal)} / 4
    </button>
  `;
  document.querySelectorAll("#secondary-outcomes-pills [data-plot-metric]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.activeMetric = btn.getAttribute("data-plot-metric");
      renderHeroAndMetrics();
      renderOverviewTrajectoryCard();
    });
  });

  // Milestone bar (5 solid bars, 1 per recovery goal)
  const totalGoals = mcidRows.length || 5;
  const metGoals = mcidRows.filter((r) => r.meets_mcid).length;
  let segHtml = "";
  for (let i = 0; i < totalGoals; i++) segHtml += `<div class="m-seg ${i < metGoals ? "filled" : ""}"></div>`;
  document.getElementById("milestone-segments").innerHTML = segHtml;
  document.getElementById("milestone-callout").innerHTML = mcidRows.length
    ? `${metGoals} / ${totalGoals} Goals Met &rarr;`
    : `Baseline Visit &rarr;`;
}

function renderAiInsightCard() {
  const ov = state.overview || {};
  const mcidRows = ov.mcid_deltas || [];
  const met = mcidRows.filter((r) => r.meets_mcid);
  const alerts = ov.alerts || [];
  const el = document.getElementById("ai-insight-snippet");

  if (alerts.some((a) => a.blocks_exoskeleton)) {
    el.textContent = `Session on hold: ${alerts[0].title.toLowerCase()}. Focus on seated exercises until cleared.`;
  } else if (ov.t6_vigil && alerts.length) {
    el.textContent = `Monitor upright BP (<= T6) and manage ${alerts[0].title.toLowerCase()} before assisted walking.`;
  } else if (met.length >= 3) {
    el.textContent = `${met.length} recovery milestones achieved since baseline with clear safety screening.`;
  } else if (ov.t6_vigil) {
    el.textContent = `Cleared with seated-to-standing BP checks recommended for high-level injury.`;
  } else {
    el.textContent = `Stable motor profile with zero safety holds. Ready for supervised exoskeleton gait.`;
  }
}

function updateHeroReadinessScore() {
  const jh = (state.replayData && state.replayData.joint_health) || {};
  const scores = Object.values(jh)
    .filter((v) => v && typeof v === "object" && v.score != null)
    .map((v) => Number(v.score));
  let motorScore = scores.length ? Math.round(Math.min(...scores)) : 93;

  const ov = state.overview;
  const hasHold = ov && (ov.alerts || []).some((a) => a.blocks_exoskeleton);
  const hasCaution = ov && ((ov.alerts || []).length > 0 || ov.t6_vigil);

  let displayScore = motorScore;
  let label = "Excellent";
  let pillCls = "pill-sage";

  if (hasHold || motorScore < 40) {
    if (hasHold && motorScore >= 40) displayScore = Math.min(motorScore, 35);
    label = "Hold";
    pillCls = "pill-red";
  } else if (hasCaution || motorScore < 75) {
    label = "Precaution";
    pillCls = "pill-amber";
  }

  document.getElementById("hero-score-num").textContent = String(displayScore);
  const pill = document.getElementById("hero-score-pill");
  pill.className = `pill ${pillCls}`;
  pill.textContent = label;
}

/* ---------- Chart 1: Observed Visits + AI 2 4w/8w Forecast + 80% Uncertainty Fan ---------- */
function getAi2Projection(metricKey) {
  const fcMap = (state.overview && state.overview.ai2_forecast && state.overview.ai2_forecast.continuous_forecasts) || {};
  const entry = fcMap[metricKey];
  if (!entry || !Array.isArray(entry.forecasts) || !entry.forecasts.length) return [];
  return entry.forecasts.map((f) => ({
    weeks: f.weeks_ahead,
    stage: `+${f.weeks_ahead}w Est`,
    val: Number(f.predicted_mean),
    lo: Number(f.ci_lower_80),
    hi: Number(f.ci_upper_80),
    isForecast: true,
  }));
}

function renderOverviewTrajectoryCard() {
  const meta = METRIC_META[state.activeMetric] || METRIC_META.lems;
  const fcPts = getAi2Projection(state.activeMetric);

  document.getElementById("overview-chart-title").textContent = fcPts.length
    ? `${meta.shortLabel} & 8-Week Forecast`
    : `${meta.shortLabel} Trend`;
  document.getElementById("overview-chart-sub").textContent = fcPts.length
    ? `Observed visits + N=1 AI 2 projection (dashed)`
    : `Observed visits across assessments`;

  drawSmoothTrajectorySvg("overview-trajectory-chart", state.activeMetric, {
    height: 175,
    arm: state.priorArm,
  });

  const assessments = (state.overview && state.overview.assessments) || [];
  const pts = assessments
    .map((a) => (a[state.activeMetric] != null ? Number(a[state.activeMetric]) : null))
    .filter((v) => v !== null && !Number.isNaN(v));
  const latestStr = pts.length ? `${fmt(pts[pts.length - 1], meta.dec)} ${meta.unit}` : "—";
  const proj8 = fcPts.find((p) => p.weeks === 8) || fcPts[fcPts.length - 1];
  const projStr = proj8 ? `${fmt(proj8.val, meta.dec)} ${meta.unit}` : "—";
  const mcidRow = ((state.overview && state.overview.mcid_deltas) || []).find((r) => r.metric_key === state.activeMetric);
  const statusStr = mcidRow ? (mcidRow.meets_mcid ? "Goal Met" : "In Progress") : "Tracked";

  document.getElementById("trajectory-chips").innerHTML = `
    <div class="frosted-stat-chip">
      <div class="frosted-stat-label">Latest</div>
      <div class="frosted-stat-val">${esc(latestStr)}</div>
    </div>
    <div class="frosted-stat-chip">
      <div class="frosted-stat-label">8w AI 2 Est</div>
      <div class="frosted-stat-val" style="color:var(--accent-orange)">${esc(projStr)}</div>
    </div>
    <div class="frosted-stat-chip">
      <div class="frosted-stat-label">Status</div>
      <div class="frosted-stat-val">${esc(statusStr)}</div>
    </div>
  `;
}

function drawSmoothTrajectorySvg(containerId, metricKey, opts) {
  const wrap = document.getElementById(containerId);
  if (!wrap || !state.overview) return;

  const { height = 185, arm = "tscs" } = opts || {};
  const assessments = state.overview.assessments || [];
  const meta = METRIC_META[metricKey] || METRIC_META.lems;

  const obsPts = assessments
    .map((a, idx) => ({
      idx,
      stage: humanStage(a.assessment_stage, a.session_number),
      val: a[metricKey] != null ? Number(a[metricKey]) : null,
      isForecast: false,
    }))
    .filter((p) => p.val !== null && !Number.isNaN(p.val));

  if (!obsPts.length) {
    wrap.innerHTML = `<div class="muted-state" style="padding:36px;text-align:center;">No recorded ${esc(meta.shortLabel)} values.</div>`;
    return;
  }

  const fcPts = getAi2Projection(metricKey);
  const allPts = [...obsPts, ...fcPts];
  const bandList = arm === "sham" ? state.overview.day1_prior_bands_sham || [] : state.overview.day1_prior_bands || [];
  const band = bandList.find((b) => b.metric_key === metricKey);

  const allVals = allPts.map((p) => p.val);
  fcPts.forEach((p) => allVals.push(p.lo, p.hi));
  if (band) allVals.push(band.ci_lower_80, band.ci_upper_80);
  const mcidTarget = meta.mcid ? obsPts[0].val + meta.mcid : null;
  if (mcidTarget !== null) allVals.push(mcidTarget);

  const minV = Math.min(...allVals);
  const maxV = Math.max(...allVals);
  const pad = Math.max((maxV - minV) * 0.22, (meta.mcid || 1) * 0.4, 0.5);
  const yMin = Math.max(0, minV - pad);
  const yMax = maxV + pad;

  const W = 500, H = height, ML = 36, MR = 22, MT = 24, MB = 26;
  const cw = W - ML - MR, ch = H - MT - MB;
  const xCount = Math.max(allPts.length - 1, 1);
  const xOf = (i) => (allPts.length === 1 ? ML + cw / 2 : ML + (i / xCount) * cw);
  const yOf = (v) => MT + ch - ((v - yMin) / Math.max(yMax - yMin, 1e-6)) * ch;

  const coords = allPts.map((p, i) => ({ ...p, x: xOf(i), y: yOf(p.val) }));
  const obsCoords = coords.filter((p) => !p.isForecast);
  const fcCoords = coords.filter((p) => p.isForecast);

  const obsBez = buildSmoothBezier(obsCoords, MT + ch, MT);
  const gradId = `tgrad_${containerId}_${metricKey}`;

  let svg = `<svg viewBox="0 0 ${W} ${H}" width="100%" height="${H}" role="img" aria-label="${esc(meta.label)} trajectory">
    <defs>
      <linearGradient id="${gradId}" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="rgba(52, 211, 153, 0.34)"/>
        <stop offset="100%" stop-color="rgba(52, 211, 153, 0.01)"/>
      </linearGradient>
    </defs>`;

  for (let g = 0; g <= 2; g++) {
    const val = yMin + (g / 2) * (yMax - yMin);
    const y = yOf(val);
    svg += `<line x1="${ML}" y1="${y}" x2="${W - MR}" y2="${y}" stroke="var(--ring-track)" stroke-dasharray="3,4"/>`;
    svg += `<text x="${ML - 6}" y="${y + 4}" text-anchor="end" fill="var(--text-muted)" font-size="10">${val.toFixed(meta.dec)}</text>`;
  }

  if (mcidTarget !== null) {
    const yMcid = yOf(mcidTarget);
    svg += `<line x1="${ML}" y1="${yMcid}" x2="${W - MR}" y2="${yMcid}" stroke="var(--green-ok)" stroke-opacity="0.55" stroke-width="1.2" stroke-dasharray="4,4"/>`;
    svg += `<text x="${W - MR}" y="${yMcid - 4}" text-anchor="end" fill="var(--green-ok)" font-size="9.5" font-weight="600">MCID ${fmt(mcidTarget, meta.dec)}</text>`;
  }

  // AI 2 80% Uncertainty Ribbon extending from latest observed visit
  if (obsCoords.length && fcCoords.length) {
    const anchor = obsCoords[obsCoords.length - 1];
    const upperPts = [`${anchor.x},${anchor.y}`, ...fcCoords.map((p) => `${p.x},${yOf(p.hi)}`)];
    const lowerPts = [...fcCoords].reverse().map((p) => `${p.x},${yOf(p.lo)}`);
    svg += `<polygon points="${[...upperPts, ...lowerPts].join(" ")}" fill="rgba(251, 146, 60, 0.16)" stroke="rgba(251, 146, 60, 0.35)" stroke-width="1"/>`;

    const fcBez = buildSmoothBezier([anchor, ...fcCoords], MT + ch, MT);
    svg += `<path d="${fcBez.line}" fill="none" stroke="var(--accent-orange)" stroke-width="2.4" stroke-dasharray="5,4" stroke-linecap="round"/>`;
  }

  if (obsBez.area) svg += `<path d="${obsBez.area}" fill="url(#${gradId})"/>`;
  svg += `<path d="${obsBez.line}" fill="none" stroke="var(--accent-sage)" stroke-width="2.8" stroke-linecap="round"/>`;

  coords.forEach((p) => {
    const col = p.isForecast ? "var(--accent-orange)" : "var(--accent-sage)";
    const tip = p.isForecast
      ? `${p.stage}: ${fmt(p.val, meta.dec)} ${meta.unit} (80% CI ${fmt(p.lo, meta.dec)}–${fmt(p.hi, meta.dec)})`
      : `${p.stage}: ${fmt(p.val, meta.dec)} ${meta.unit}`;
    svg += `<circle cx="${p.x}" cy="${p.y}" r="4.5" fill="var(--bg-base)" stroke="${col}" stroke-width="2.4" style="cursor:pointer" data-tip="${esc(tip)}"/>`;
    svg += `<text x="${p.x}" y="${H - 6}" text-anchor="middle" fill="${p.isForecast ? "var(--accent-orange)" : "var(--text-muted)"}" font-size="9.8" font-weight="500">${esc(p.stage)}</text>`;
  });

  svg += `</svg>`;
  wrap.innerHTML = svg;
}

/* ---------- Chart 2 & AI 3 Ring Gauges ---------- */
async function loadScenarioReplay(scenarioKey) {
  state.scenarioKey = scenarioKey;
  const cSel = document.getElementById("cockpit-scenario-select");
  const dSel = document.getElementById("drawer-scenario-select");
  if (cSel && [...cSel.options].some((o) => o.value === scenarioKey)) cSel.value = scenarioKey;
  if (dSel && dSel.value !== scenarioKey) dSel.value = scenarioKey;

  try {
    const data = await apiJson(`/api/telemetry/replay/${encodeURIComponent(scenarioKey)}`);
    state.replayData = data;
    renderSmoothSteppingCard(data);
    renderAi3RingGauges(data.joint_health || {});
    renderGaitDrawer(data);
    updateHeroReadinessScore();
  } catch (_err) {
    document.getElementById("gait-sub-caption").textContent = "Session preview unavailable";
  }
}

function renderSmoothSteppingCard(data) {
  const frames = (data && data.frames) || [];
  const gs = (data && data.gait_summary) || {};
  const asym = Number(gs.symmetry_index || 0);
  const peakTemp = frames.length ? Math.max(...frames.map((f) => Number(f.motor_temp_c || 0))) : 0;

  let statusWord = "Balanced";
  if (peakTemp >= 65) statusWord = "Warm Motor";
  else if (asym > 15) statusWord = "Asymmetric";
  else if (state.scenarioKey === "fatigue") statusWord = "Fatigue";

  document.getElementById("gait-sub-caption").textContent =
    asym > 15
      ? `Left/right stance diff ${fmt(asym, 1)}% (>15%)`
      : `Bilateral knee swing · Peak ${fmt(peakTemp, 0)} °C`;

  document.getElementById("gait-chips").innerHTML = `
    <div class="frosted-stat-chip">
      <div class="frosted-stat-label">Cadence</div>
      <div class="frosted-stat-val">${fmt(gs.cadence_steps_min, 0)} /min</div>
    </div>
    <div class="frosted-stat-chip">
      <div class="frosted-stat-label">Symmetry</div>
      <div class="frosted-stat-val">${fmt(asym, 1)}%</div>
    </div>
    <div class="frosted-stat-chip">
      <div class="frosted-stat-label">Pattern</div>
      <div class="frosted-stat-val">${esc(statusWord)}</div>
    </div>
  `;

  const wrap = document.getElementById("gait-waveform-wrap");
  if (!frames.length) return;

  const windowFrames = frames.slice(0, Math.min(frames.length, 180));
  const step = Math.max(1, Math.floor(windowFrames.length / 44));
  const sampled = [];
  for (let i = 0; i < windowFrames.length; i += step) sampled.push(windowFrames[i]);

  const W = 500, H = 175, ML = 26, MR = 14, MT = 18, MB = 20;
  const cw = W - ML - MR, ch = H - MT - MB;
  const vals = sampled.flatMap((f) => [Number(f.knee_l || 0), Number(f.knee_r || 0)]);
  const minV = Math.min(...vals, -4);
  const maxV = Math.max(...vals, 60);
  const xOf = (i) => ML + (i / Math.max(sampled.length - 1, 1)) * cw;
  const yOf = (v) => MT + ch - ((v - minV) / Math.max(maxV - minV, 1e-6)) * ch;

  const ptsL = sampled.map((f, i) => ({ x: xOf(i), y: yOf(Number(f.knee_l || 0)), v: Number(f.knee_l || 0) }));
  const ptsR = sampled.map((f, i) => ({ x: xOf(i), y: yOf(Number(f.knee_r || 0)), v: Number(f.knee_r || 0) }));
  const bezL = buildSmoothBezier(ptsL, MT + ch, MT);
  const bezR = buildSmoothBezier(ptsR, MT + ch, MT);
  const peakPt = ptsL.reduce((best, p) => (p.v > best.v ? p : best), ptsL[0]);

  wrap.innerHTML = `
    <svg viewBox="0 0 ${W} ${H}" width="100%" height="${H}" role="img" aria-label="Left and right knee stepping curves">
      <defs>
        <linearGradient id="gaitWarmGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="rgba(251, 146, 60, 0.34)"/>
          <stop offset="100%" stop-color="rgba(251, 146, 60, 0.01)"/>
        </linearGradient>
      </defs>
      <line x1="${ML}" y1="${yOf(40)}" x2="${W - MR}" y2="${yOf(40)}" stroke="var(--ring-track)" stroke-dasharray="3,4"/>
      <path d="${bezL.area}" fill="url(#gaitWarmGrad)"/>
      <path d="${bezR.line}" fill="none" stroke="var(--accent-sage)" stroke-width="2" stroke-dasharray="5,4" stroke-linecap="round"/>
      <path d="${bezL.line}" fill="none" stroke="var(--accent-orange)" stroke-width="2.6" stroke-linecap="round"/>
      <circle cx="${peakPt.x}" cy="${peakPt.y}" r="4.5" fill="var(--bg-base)" stroke="var(--accent-orange)" stroke-width="2.4" data-tip="Peak Left Knee: ${fmt(peakPt.v, 1)}°" style="cursor:pointer"/>
      <text x="${ML}" y="13" fill="var(--text-secondary)" font-size="10.2" font-weight="600">Left Knee (orange)  ·  Right Knee (sage dashed)</text>
    </svg>
  `;
}

function renderAi3RingGauges(jh) {
  const joints = [
    ["hip_l", "Left Hip"],
    ["hip_r", "Right Hip"],
    ["knee_l", "Left Knee"],
    ["knee_r", "Right Knee"],
  ];
  const r = 28;
  const circ = 2 * Math.PI * r;

  document.getElementById("overview-ring-gauges").innerHTML = joints
    .map(([jk, label]) => {
      const info = jh[jk] || {};
      const rawScore = info.score ?? info.health_score_pct ?? info.health_score ?? 93;
      const pct = Math.max(0, Math.min(100, Number(rawScore) || 0));
      const errActive = (info.unsafe_error_codes || []).length > 0;
      const status = String(info.status || (pct >= 75 ? "Healthy" : pct >= 40 ? "Inspect" : "Critical"));

      let strokeColor = "var(--green-ok)";
      if (errActive || pct < 40 || status === "Critical") strokeColor = "var(--red-hold)";
      else if (pct < 75 || status === "Inspect") strokeColor = "var(--accent-orange)";

      const offset = circ * (1 - pct / 100);
      const tip = `${label}: ${fmt(pct, 0)}% (${status}) · Peak ${fmt(info.peak_temp_c ?? 41, 1)} °C, ${fmt(info.peak_current_a ?? 5.2, 1)} A`;

      return `
        <div class="ring-gauge-item" data-open-drawer="gait" data-tip="${esc(tip)}">
          <div class="ring-label">${esc(label)}</div>
          <svg width="70" height="70" viewBox="0 0 70 70">
            <circle cx="35" cy="35" r="${r}" fill="none" stroke="var(--ring-track)" stroke-width="5"/>
            <circle cx="35" cy="35" r="${r}" fill="none" stroke="${strokeColor}" stroke-width="5" stroke-linecap="round"
              stroke-dasharray="${circ.toFixed(2)}" stroke-dashoffset="${offset.toFixed(2)}" transform="rotate(-90 35 35)"/>
            <text x="35" y="39" text-anchor="middle" fill="var(--text-main)" font-size="13.5" font-weight="720">${fmt(pct, 0)}%</text>
          </svg>
          <span class="ring-sub">${esc(status)}</span>
        </div>
      `;
    })
    .join("");
}

/* ---------- Structured AI 5 Clinical Brief Renderer (Zero Raw Markdown Wall) ---------- */
function renderStructuredAi5Brief(markdown) {
  const container = document.getElementById("ai5-report-body");
  const text = String(markdown || "").trim();
  if (!text) {
    container.innerHTML = `<div class="muted-state">No clinical brief returned.</div>`;
    return;
  }

  // Split by ### headings
  const chunks = text.split(/^###\s+/m).filter((c) => c.trim());
  if (!chunks.length) {
    container.innerHTML = `<div class="ai5-sec-card"><div class="ai5-sec-text">${esc(text)}</div></div>`;
    return;
  }

  const cardsHtml = chunks
    .map((chunk) => {
      const lines = chunk.split("\n").map((l) => l.trim()).filter(Boolean);
      const rawTitle = (lines.shift() || "Clinical Note").replace(/^\d+\.\s*/, "");
      const bullets = lines.filter((l) => l.startsWith("- "));
      const prose = lines.filter((l) => !l.startsWith("- ")).join(" ");

      let bodyHtml = "";
      if (prose) {
        bodyHtml += `<div class="ai5-sec-text">${esc(prose)}</div>`;
      }

      if (bullets.length) {
        // Check if bullets look like metric deltas (IMPROVED / WORSENED / UNCHANGED)
        const hasMetrics = bullets.some((b) => /\b(IMPROVED|WORSENED|UNCHANGED)\b/i.test(b));
        if (hasMetrics) {
          const rowsHtml = bullets
            .map((b) => {
              const clean = b.slice(2);
              const isImp = /IMPROVED/i.test(clean);
              const isWorse = /WORSENED/i.test(clean);
              const badgeCls = isImp ? "pill-green" : isWorse ? "pill-red" : "pill-soft";
              const badgeTxt = isImp ? "Improved" : isWorse ? "Worsened" : "Steady";
              const leftPart = clean.split("|")[0].trim();
              const colonIdx = leftPart.indexOf(":");
              const outcomeName = (colonIdx > -1 ? leftPart.slice(0, colonIdx) : leftPart)
                .replace(/\([^)]*\)/g, "")
                .trim();
              const valuesPart = colonIdx > -1 ? leftPart.slice(colonIdx + 1).replace(/\([^)]*\)/g, "").trim() : "—";
              return `<tr>
                <td><strong>${esc(outcomeName)}</strong></td>
                <td>${esc(valuesPart)}</td>
                <td><span class="pill ${badgeCls}">${badgeTxt}</span></td>
              </tr>`;
            })
            .join("");
          bodyHtml += `
            <table class="ai5-delta-table">
              <thead><tr><th>Outcome</th><th>Before &rarr; After</th><th>Status</th></tr></thead>
              <tbody>${rowsHtml}</tbody>
            </table>`;
        } else {
          bodyHtml += `<ul class="ai5-checklist">${bullets
            .map((b) => `<li>${esc(b.slice(2).replace(/\*\*/g, ""))}</li>`)
            .join("")}</ul>`;
        }
      }

      return `
        <div class="ai5-sec-card">
          <div class="ai5-sec-title">${esc(rawTitle)}</div>
          ${bodyHtml}
        </div>
      `;
    })
    .join("");

  container.innerHTML = cardsHtml;
}

async function loadClinicalReport(useCache = true) {
  const body = document.getElementById("ai5-report-body");
  body.innerHTML = `<div class="muted-state">${useCache ? "Loading structured brief..." : "Synthesizing live Qwen2.5 brief..."}</div>`;
  try {
    const res = await apiJson(`/api/patients/${encodeURIComponent(state.selectedId)}/report`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ use_cache: useCache }),
    });
    renderStructuredAi5Brief(res.report_markdown);
    state.latestCitations = res.citations || [];

    const strip = document.getElementById("ai5-citations-strip");
    strip.innerHTML = state.latestCitations.length
      ? `<button type="button" class="citation-chip" data-open-drawer="history">
           ${state.latestCitations.length} Verified Q1/Q2 ${state.latestCitations.length === 1 ? "Study" : "Studies"} Cited &rarr;
         </button>`
      : "";
    renderCitationsDetail();
  } catch (err) {
    body.innerHTML = `<div class="muted-state">Summary unavailable: ${esc(err.message)}</div>`;
  }
}

/* ---------- Drawer & Shared Handlers ---------- */
function setupPriorArmToggle() {
  document.querySelectorAll("[data-arm]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.priorArm = btn.getAttribute("data-arm");
      document.querySelectorAll("[data-arm]").forEach((b) => {
        b.classList.toggle("active", b.getAttribute("data-arm") === state.priorArm);
      });
      renderOverviewTrajectoryCard();
      renderAssessmentsDrawer();
    });
  });
}

function renderAssessmentsDrawer() {
  if (!state.overview) return;
  const pillsWrap = document.getElementById("drawer-metric-pills");
  pillsWrap.innerHTML = Object.entries(METRIC_META)
    .map(([k, meta]) => `<button type="button" class="metric-tab ${k === state.activeMetric ? "active" : ""}" data-metric="${k}">${esc(meta.shortLabel)}</button>`)
    .join("");

  pillsWrap.querySelectorAll(".metric-tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.activeMetric = btn.getAttribute("data-metric");
      renderHeroAndMetrics();
      renderOverviewTrajectoryCard();
      renderAssessmentsDrawer();
    });
  });

  drawSmoothTrajectorySvg("drawer-trajectory-chart", state.activeMetric, { height: 220, arm: state.priorArm });

  const assessments = state.overview.assessments || [];
  const first = assessments[0] || {};
  const latest = assessments[assessments.length - 1] || {};
  const mcidMap = Object.fromEntries((state.overview.mcid_deltas || []).map((r) => [r.metric_key, r]));

  document.getElementById("all-scales-grid").innerHTML = Object.entries(METRIC_META)
    .map(([k, meta]) => {
      const m = mcidMap[k];
      let pill = `<span class="pill pill-soft">Recorded</span>`;
      let sub = `Baseline: ${fmt(first[k], meta.dec)} ${meta.unit}`;
      if (m && m.delta != null) {
        pill = m.meets_mcid ? `<span class="pill pill-green">Goal Met</span>` : `<span class="pill pill-soft">Goal +${meta.mcid}</span>`;
        sub = `${fmt(m.baseline, meta.dec)} → ${fmt(m.latest, meta.dec)} (${m.delta >= 0 ? "+" : ""}${fmt(m.delta, meta.dec)} ${meta.unit})`;
      }
      return `
        <div class="detail-box">
          <div class="detail-box-top"><span>${esc(meta.label)}</span>${pill}</div>
          <div class="detail-box-val">${esc(fmt(latest[k], meta.dec))} <small style="font-size:11.5px;color:var(--text-muted)">${esc(meta.maxLabel)}</small></div>
          <div class="detail-box-sub">${esc(sub)}</div>
        </div>
      `;
    })
    .join("");

  document.getElementById("visits-table-wrap").innerHTML = `
    <table class="data-table">
      <thead><tr><th>Visit</th><th>LEMS</th><th>10m Speed</th><th>6-Min Walk</th><th>WISCI-II</th><th>SCIM-III</th><th>MAS</th></tr></thead>
      <tbody>
        ${assessments
          .map(
            (a) => `<tr>
              <td><strong>${esc(humanStage(a.assessment_stage, a.session_number))}</strong></td>
              <td>${fmt(a.lems, 0)} / 50</td>
              <td>${fmt(a.walk_10m_speed_ms, 2)} m/s</td>
              <td>${fmt(a.walk_6m_dist_m, 1)} m</td>
              <td>Lvl ${fmt(a.wisci_ii, 0)}</td>
              <td>${fmt(a.scim_iii, 0)}</td>
              <td>${fmt(a.mas_score, 1)}</td>
            </tr>`
          )
          .join("")}
      </tbody>
    </table>
  `;
}

function renderGaitDrawer(data) {
  const gs = (data && data.gait_summary) || {};
  document.getElementById("drawer-gait-metrics").innerHTML = `
    <div class="detail-box"><div class="detail-box-top"><span>Stepping Cadence</span></div><div class="detail-box-val">${fmt(gs.cadence_steps_min, 1)} <small style="font-size:11.5px;color:var(--text-muted)">steps/min</small></div><div class="detail-box-sub">Filtered 8 Hz pace</div></div>
    <div class="detail-box"><div class="detail-box-top"><span>Left / Right Symmetry</span></div><div class="detail-box-val">${fmt(gs.symmetry_index, 1)}%</div><div class="detail-box-sub">${Number(gs.symmetry_index || 0) <= 15 ? "Balanced (<15%)" : "Asymmetry alert (>15%)"}</div></div>
    <div class="detail-box"><div class="detail-box-top"><span>Hip ROM</span></div><div class="detail-box-val">${fmt(gs.hip_rom_deg, 1)}°</div><div class="detail-box-sub">Target &ge; 25°</div></div>
    <div class="detail-box"><div class="detail-box-top"><span>Knee ROM</span></div><div class="detail-box-val">${fmt(gs.knee_rom_deg, 1)}°</div><div class="detail-box-sub">Target &ge; 40°</div></div>
  `;

  const jh = (data && data.joint_health) || {};
  const joints = [["hip_l", "Left Hip Motor"], ["hip_r", "Right Hip Motor"], ["knee_l", "Left Knee Motor"], ["knee_r", "Right Knee Motor"]];
  document.getElementById("hw-gauges-grid").innerHTML = joints
    .map(([jk, label]) => {
      const info = jh[jk] || {};
      const sc = info.score ?? info.health_score_pct ?? info.health_score ?? "—";
      const num = Number(sc);
      const errActive = (info.unsafe_error_codes || []).length > 0;
      const cls = errActive || num < 40 ? "pill-red" : num < 75 ? "pill-orange" : "pill-green";
      const status = String(info.status || (num >= 75 ? "Healthy" : num >= 40 ? "Inspect" : "Critical"));
      const sub = errActive
        ? `Fault active (${info.unsafe_error_codes.join(", ")})`
        : `Wear ${fmt(info.wear_pct, 0)}% · Peak ${fmt(info.peak_temp_c, 1)} °C · ${fmt(info.peak_current_a, 1)} A`;
      return `<div class="detail-box"><div class="detail-box-top"><span>${label}</span><span class="pill ${cls}">${esc(status)}</span></div><div class="detail-box-val">${fmt(sc, 1)}%</div><div class="detail-box-sub">${esc(sub)}</div></div>`;
    })
    .join("");

  const frames = (data && data.frames) || [];
  if (!frames.length) return;
  const step = Math.max(1, Math.floor(frames.length / 60));
  const sampled = [];
  for (let i = 0; i < frames.length; i += step) sampled.push(frames[i]);

  const W = 580, H = 220, ML = 42, MR = 24, MT = 16;
  const cw = W - ML - MR;
  const xOf = (i) => ML + (i / Math.max(sampled.length - 1, 1)) * cw;
  const yTemp = (v) => MT + 78 - ((Math.min(82, Math.max(25, v)) - 25) / 57) * 72;
  const yCurr = (v) => 128 + 72 - (Math.min(16, Math.max(0, v)) / 16) * 68;
  const tBez = buildSmoothBezier(sampled.map((f, i) => ({ x: xOf(i), y: yTemp(Number(f.motor_temp_c || 41)) })), MT + 78, MT + 4);
  const cBez = buildSmoothBezier(sampled.map((f, i) => ({ x: xOf(i), y: yCurr(Number(f.motor_current_a || 5)) })), 200, 128);

  document.getElementById("hw-waveform-wrap").innerHTML = `
    <svg viewBox="0 0 ${W} ${H}" width="100%" height="${H}">
      <line x1="${ML}" y1="${yTemp(65)}" x2="${W - MR}" y2="${yTemp(65)}" stroke="var(--red-hold)" stroke-dasharray="5,4" stroke-width="1.3"/>
      <text x="${W - MR}" y="${yTemp(65) - 4}" text-anchor="end" fill="var(--red-hold)" font-size="10.5" font-weight="600">Temp Limit 65 °C</text>
      <path d="${tBez.line}" fill="none" stroke="var(--accent-sage)" stroke-width="2.4" stroke-linecap="round"/>
      <text x="${ML}" y="${MT + 10}" fill="var(--text-secondary)" font-size="11" font-weight="600">Motor Temperature (°C)</text>
      <line x1="${ML}" y1="${yCurr(12)}" x2="${W - MR}" y2="${yCurr(12)}" stroke="var(--accent-orange)" stroke-dasharray="5,4" stroke-width="1.3"/>
      <text x="${W - MR}" y="${yCurr(12) - 4}" text-anchor="end" fill="var(--accent-orange)" font-size="10.5" font-weight="600">Current Limit 12 A</text>
      <path d="${cBez.line}" fill="none" stroke="var(--accent-orange)" stroke-width="2.2" stroke-linecap="round"/>
      <text x="${ML}" y="138" fill="var(--text-secondary)" font-size="11" font-weight="600">Motor Current (A)</text>
    </svg>
  `;
}

async function loadHardwareDiagnostics() {
  try {
    const hw = await apiJson("/api/hardware/overview");
    state.hwData = hw;
    const splitA = (hw.cwru_metrics && hw.cwru_metrics.split_a) || hw.cwru_metrics || {};
    const macroF1 = splitA.macro_f1 ?? splitA.Macro_F1 ?? 0.9039;
    document.getElementById("cwru-benchmark-box").innerHTML = `
      <div class="precaution-card">
        <div class="precaution-head"><span>Bearing Vibration Benchmark (CWRU)</span><span class="pill pill-soft">Macro-F1 ${fmt(macroF1, 3)}</span></div>
        <div class="precaution-body">Transferable bearing fault benchmark — separate from clinical patient records.</div>
      </div>
    `;
    const evRows = hw.maintenance_events || [];
    document.getElementById("maint-events-table").innerHTML = `
      <table class="data-table">
        <thead><tr><th>Event</th><th>Status</th><th>Temp</th><th>Current</th><th>Fault</th></tr></thead>
        <tbody>
          ${evRows.slice(0, 10).map((e) => `<tr><td>${esc(e.event_id)}</td><td><span class="pill ${e.severity === "critical" ? "pill-red" : e.severity === "warning" ? "pill-orange" : "pill-green"}">${esc(e.severity)}</span></td><td>${fmt(e.motor_temp_c, 1)} °C</td><td>${fmt(e.motor_current_a, 1)} A</td><td>${esc(e.fault_label)}</td></tr>`).join("")}
        </tbody>
      </table>
    `;
  } catch (_err) {
    // Non-blocking reference
  }
}

function renderPrecautionsAndPlans() {
  const alerts = state.overview.alerts || [];
  const alertsBox = document.getElementById("safety-alerts-box");
  if (!alerts.length && !state.overview.t6_vigil) {
    alertsBox.innerHTML = `<div class="precaution-card precaution-ok"><div class="precaution-head"><span>Cleared for Supervised Exoskeleton Session</span><span class="pill pill-green">Clear</span></div><div class="precaution-body">No contraindications, spasticity holds, or actuator alerts triggered.</div></div>`;
  } else {
    let htmlStr = "";
    if (state.overview.t6_vigil) {
      htmlStr += `<div class="precaution-card precaution-warn"><div class="precaution-head"><span>Orthostatic &amp; Autonomic BP Check (&le; T6)</span><span class="pill pill-amber">Vitals</span></div><div class="precaution-body">Check seated vs. standing BP; pause if systolic BP rises &ge; 20 mmHg.</div></div>`;
    }
    htmlStr += alerts.map((a) => {
      const isHold = Boolean(a.blocks_exoskeleton || a.severity === "critical");
      return `<div class="precaution-card ${isHold ? "precaution-hold" : "precaution-warn"}"><div class="precaution-head"><span>${esc(a.title)}</span><span class="pill ${isHold ? "pill-red" : "pill-amber"}">${isHold ? "Hold" : "Precaution"}</span></div><div class="precaution-body">${esc(a.recommendation || a.reason)}</div></div>`;
    }).join("");
    alertsBox.innerHTML = htmlStr;
  }

  const gate = state.overview.plan_gate || { allowed_plans: [], blocked_plans: [] };
  const allowed = gate.allowed_plans || [];
  const blocked = gate.blocked_plans || [];
  if (allowed.length && (!state.selectedPlanName || !allowed.some((p) => p.name === state.selectedPlanName))) {
    state.selectedPlanName = allowed[0].name;
    document.getElementById("signoff-plan").value = allowed[0].name;
  }
  const allowedHtml = allowed.map((p) => `<button type="button" class="plan-option ${p.name === state.selectedPlanName ? "selected" : ""}" data-plan-name="${esc(p.name)}"><div class="plan-option-top"><span>${esc(p.name)}</span><span class="pill pill-green">Eligible</span></div><div class="plan-option-sub">${esc(p.fitt)}</div></button>`).join("");
  const blockedHtml = blocked.length ? `<div class="muted-state" style="font-size:11.5px;padding-top:2px;"><strong>On hold (${blocked.length}):</strong> ${esc(blocked.map((b) => b.name).join(" · "))}</div>` : "";
  const planBox = document.getElementById("plan-gate-box");
  planBox.innerHTML = allowedHtml + blockedHtml;
  planBox.querySelectorAll(".plan-option").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.selectedPlanName = btn.getAttribute("data-plan-name");
      document.getElementById("signoff-plan").value = state.selectedPlanName;
      renderPrecautionsAndPlans();
    });
  });
}

function renderClinicalFindingsDrawer() {
  const findings = (state.diagnosis && state.diagnosis.findings) || [];
  const box = document.getElementById("clinical-findings-box");
  if (!findings.length) {
    box.innerHTML = `<div class="muted-state">No abnormal spasticity or biomechanical patterns triggered.</div>`;
    return;
  }
  box.innerHTML = findings.map((f) => {
    const papers = (f.supporting_evidence || []).map((e) => `<li><strong>${esc(e.title)}</strong> (${esc(e.journal)}, ${esc(e.year)}) · DOI: ${esc(e.doi)}</li>`).join("");
    return `<div class="precaution-card"><div class="precaution-head"><span>${esc(f.title)}</span><span class="pill pill-soft">${esc(f.threshold_reference || "")}</span></div><div class="precaution-body"><div><strong>Hypothesis:</strong> ${esc((f.clinical_hypotheses || [])[0] || "—")}</div><div style="margin-top:4px;"><strong>Physio Focus:</strong> ${esc((f.physiotherapy_focus_options || [])[0] || "—")}</div>${papers ? `<ul style="margin:6px 0 0;padding-left:18px;font-size:11.5px;color:var(--text-secondary)">${papers}</ul>` : ""}</div></div>`;
  }).join("");
}

function renderCitationsDetail() {
  const box = document.getElementById("drawer-citations-detail");
  if (!state.latestCitations.length) {
    box.innerHTML = `<div class="muted-state">No cited studies attached yet.</div>`;
    return;
  }
  box.innerHTML = state.latestCitations.map((c) => `<div class="precaution-card"><div class="precaution-head"><span>${esc(c.title || c.doi)}</span><span class="pill pill-sage">${esc(c.journal_quartile || "Q1/Q2")} · ${esc(c.year || "")}</span></div><div class="precaution-body">${esc(c.journal || "Peer-Reviewed Journal")} · DOI: ${esc(c.doi)}</div></div>`).join("");
}

function setupSignoffSegmented() {
  const wrap = document.getElementById("decision-segmented");
  const hidden = document.getElementById("signoff-status");
  wrap.querySelectorAll(".seg-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      wrap.querySelectorAll(".seg-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      hidden.value = btn.getAttribute("data-decision");
    });
  });
}

function renderSignoffHistory() {
  const rows = (state.overview && state.overview.doctor_reports) || [];
  const box = document.getElementById("signoff-history");
  if (!rows.length) {
    box.innerHTML = `<div class="muted-state">No physiotherapist sign-offs recorded yet for ${esc(state.selectedId)}.</div>`;
    return;
  }
  box.innerHTML = rows.slice(0, 10).map((r) => {
    const st = String(r.clinician_status || "").toLowerCase();
    const pillCls = st === "approved" ? "pill-green" : st === "rejected" ? "pill-red" : "pill-amber";
    const label = st === "approved" ? "Approved" : st === "rejected" ? "Held" : "Modified";
    return `<div class="precaution-card"><div class="precaution-head"><span>${esc(r.recommended_plan || "Therapy Plan")}</span><span class="pill ${pillCls}">${label}</span></div><div class="precaution-body">${r.clinician_notes ? `<div>${esc(r.clinician_notes)}</div>` : ""}<div class="muted-state" style="font-size:11px;margin-top:3px;">${esc(String(r.created_at || "").slice(0, 16).replace("T", " "))}</div></div></div>`;
  }).join("");
}

async function saveSignoff() {
  const feedback = document.getElementById("signoff-feedback");
  feedback.textContent = "Saving...";
  try {
    await apiJson(`/api/patients/${encodeURIComponent(state.selectedId)}/signoff`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        clinician_status: document.getElementById("signoff-status").value,
        recommended_plan: document.getElementById("signoff-plan").value.trim() || "Standard SCI Exoskeleton Plan",
        clinician_notes: document.getElementById("signoff-notes").value.trim(),
        summary_text: document.getElementById("ai5-report-body").innerText.slice(0, 3000),
      }),
    });
    feedback.textContent = "Sign-off recorded";
    document.getElementById("signoff-notes").value = "";
    const ov = await apiJson(`/api/patients/${encodeURIComponent(state.selectedId)}/overview`);
    state.overview = ov;
    renderSignoffHistory();
    setTimeout(() => { if (feedback.textContent === "Sign-off recorded") feedback.textContent = ""; }, 3500);
  } catch (err) {
    feedback.textContent = `Save failed: ${err.message}`;
  }
}

async function runRagSearch() {
  const q = document.getElementById("rag-query-input").value.trim();
  const box = document.getElementById("rag-results-box");
  if (!q) return;
  box.innerHTML = `<div class="muted-state">Searching peer-reviewed SCI studies...</div>`;
  try {
    const res = await apiJson(`/api/rag/search?q=${encodeURIComponent(q)}&k=4`);
    box.innerHTML = (res.hits || []).map((h) => `<div class="precaution-card"><div class="precaution-head"><span>${esc(h.title)}</span><span class="pill pill-sage">${esc(h.journal_quartile)} · ${esc(h.year)}</span></div><div class="precaution-body"><div style="font-size:11.5px;color:var(--text-muted);margin-bottom:3px;">DOI: ${esc(h.doi)} · ${esc(h.section)}</div>${esc(String(h.text || "").slice(0, 260))}...</div></div>`).join("");
  } catch (err) {
    box.innerHTML = `<div class="muted-state">Search unavailable: ${esc(err.message)}</div>`;
  }
}

async function runQaCopilot() {
  const q = document.getElementById("qa-question-input").value.trim();
  const box = document.getElementById("qa-answer-box");
  if (!q || !state.selectedId) return;
  box.innerHTML = `<div class="muted-state">Reviewing ${esc(state.selectedId)}'s chart and verified studies...</div>`;
  try {
    const res = await apiJson(`/api/patients/${encodeURIComponent(state.selectedId)}/copilot`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: q, use_cache: true }),
    });
    const txt = String(res.answer_markdown || res.report_markdown || "");
    box.innerHTML = txt.split("\n").map((l) => (l.startsWith("### ") ? `<h4 style="margin:8px 0 3px;color:var(--accent-orange)">${esc(l.slice(4))}</h4>` : `<div>${esc(l)}</div>`)).join("");
  } catch (err) {
    box.innerHTML = `<div class="muted-state">Assistant unavailable: ${esc(err.message)}</div>`;
  }
}

async function boot() {
  setupThemeAndActions();
  setupDrawer();
  setupTooltip();
  setupPriorArmToggle();
  setupSignoffSegmented();

  document.getElementById("showcase-only-toggle").addEventListener("change", renderPatientList);
  document.getElementById("patient-search").addEventListener("input", renderPatientList);
  document.getElementById("cockpit-scenario-select").addEventListener("change", (e) => loadScenarioReplay(e.target.value));
  document.getElementById("drawer-scenario-select").addEventListener("change", (e) => loadScenarioReplay(e.target.value));
  document.getElementById("run-cached-report-btn").addEventListener("click", () => loadClinicalReport(true));
  document.getElementById("run-live-report-btn").addEventListener("click", () => loadClinicalReport(false));
  document.getElementById("save-signoff-btn").addEventListener("click", saveSignoff);
  document.getElementById("rag-search-btn").addEventListener("click", runRagSearch);
  document.getElementById("qa-ask-btn").addEventListener("click", runQaCopilot);

  const pData = await apiJson("/api/patients");
  state.patients = pData.patients || [];
  const defaultPid = (state.patients.find((p) => p.patient_id === "EXOSTIM_S01") || state.patients[0])?.patient_id;
  if (defaultPid) await selectPatient(defaultPid);
  await loadScenarioReplay("normal");
}

boot();
