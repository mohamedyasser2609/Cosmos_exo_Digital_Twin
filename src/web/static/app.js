/* Cosmos Bionics · Smoked-Sage & Warm-Orange Glassmorphism Frontend (100% Offline) */

const state = {
  patients: [],
  selectedId: null,
  overview: null,
  diagnosis: null,
  activeMetric: "lems",
  scenarioKey: "normal",
  replayData: null,
  hwData: null,
  latestCitations: [],
  selectedPlanName: "",
  ragLoadedOnce: false,
  liveSource: null,
  liveSafety: null,
  isSynthesizing: false,
  liveSamples: new Map(),
  liveMinK: 0,
  liveMaxK: -1,
  liveHeadK: 0,
  liveRafId: null,
  liveLastNow: 0,
  lastFocusedBeforeDrawer: null,
};

const activeTweens = new WeakMap();

function prefersReducedMotion() {
  return Boolean(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
}

/* Smooth CountUp-style numeric tweening (cancels prior frame on rapid 4 Hz updates) */
function tweenNumber(el, targetVal, opts = {}) {
  if (!el) return;
  const { decimals = 0, suffix = "", duration = 210 } = opts;
  const target = Number(targetVal);
  if (Number.isNaN(target)) {
    el.textContent = `${targetVal}${suffix}`;
    return;
  }
  const prevRaf = activeTweens.get(el);
  if (prevRaf) cancelAnimationFrame(prevRaf);

  const prevNum = el.dataset.numVal !== undefined ? Number(el.dataset.numVal) : Number.NaN;
  const formatVal = (v) => `${decimals === 0 ? Math.round(v) : v.toFixed(decimals)}${suffix}`;

  if (prefersReducedMotion() || Number.isNaN(prevNum) || Math.abs(prevNum - target) < 0.05) {
    el.dataset.numVal = String(target);
    el.textContent = formatVal(target);
    return;
  }

  const startVal = prevNum;
  const t0 = performance.now();
  const stepFrame = (now) => {
    const p = Math.min(1, (now - t0) / duration);
    const eased = 1 - (1 - p) ** 3;
    const cur = startVal + (target - startVal) * eased;
    el.dataset.numVal = String(cur);
    el.textContent = formatVal(cur);
    if (p < 1) {
      activeTweens.set(el, requestAnimationFrame(stepFrame));
    } else {
      el.dataset.numVal = String(target);
      el.textContent = formatVal(target);
      activeTweens.delete(el);
    }
  };
  activeTweens.set(el, requestAnimationFrame(stepFrame));
}

function updateSignalOrbState() {
  const orb = document.getElementById("clinical-signal-orb");
  if (!orb) return;
  const ov = state.overview || {};
  const alerts = getActiveAlerts();
  const jh = (state.replayData && state.replayData.joint_health) || {};
  const minMotor = Object.values(jh)
    .filter((v) => v && typeof v === "object" && (v.score != null || v.health_score_pct != null))
    .reduce((acc, v) => Math.min(acc, Number(v.score ?? v.health_score_pct)), 100);

  let nextState = "idle";
  if (alerts.some((a) => a.blocks_exoskeleton) || minMotor < 40) {
    nextState = "hold";
  } else if (state.isSynthesizing) {
    nextState = "synthesizing";
  } else if (state.liveSource) {
    nextState = alerts.length || minMotor < 75 ? "caution" : "live";
  } else if (alerts.length || ov.t6_vigil || minMotor < 75) {
    nextState = "caution";
  }
  orb.setAttribute("data-orb-state", nextState);
}

const METRIC_META = {
  lems: { label: "Leg Muscle Strength (LEMS)", shortLabel: "Leg Strength", maxLabel: "/ 50", unit: "pts", mcid: 4.0, dec: 0 },
  walk_10m_speed_ms: { label: "10m Walking Speed", shortLabel: "10m Walk Speed", maxLabel: "m/s", unit: "m/s", mcid: 0.1, dec: 2 },
  walk_6m_dist_m: { label: "6-Minute Walk Endurance", shortLabel: "6-Min Walk", maxLabel: "m", unit: "m", mcid: 45.8, dec: 1 },
  wisci_ii: { label: "Walking Independence (WISCI-II)", shortLabel: "Walking Level", maxLabel: "/ 20", unit: "lvl", mcid: 2.0, dec: 0 },
  scim_iii: { label: "Daily Independence (SCIM-III)", shortLabel: "Daily Function", maxLabel: "/ 100", unit: "pts", mcid: 4.0, dec: 0 },
  mas_score: { label: "Muscle Tone / Spasticity (MAS)", shortLabel: "Spasticity (MAS)", maxLabel: "/ 4", unit: "grade", mcid: null, dec: 1 },
};

const DRAWER_TITLES = {
  assessments: { eyebrow: "Progress & Scales", title: "All 6 Clinical Scales & Visit History" },
  gait: { eyebrow: "AI 3 & AI 1", title: "Joint Motor Health & Stepping Biomechanics" },
  evidence: { eyebrow: "AI 4 & AI 5", title: "Rehabilitation Evidence & Clinical Q&A" },
  history: { eyebrow: "Documentation", title: "Physiotherapist Sign-Off Log & Cited Studies" },
};

const WALKING_ZERO_KEYS = new Set(["walk_10m_speed_ms", "walk_6m_dist_m"]);

function isNonCompletion(key, val) {
  if (val === null || val === undefined || val === "") return false;
  const num = Number(val);
  if (Number.isNaN(num)) return false;
  if (WALKING_ZERO_KEYS.has(key)) return num <= 0.0;
  if (key === "tug_sec") return Math.abs(num - 152.4) < 0.05;
  return false;
}

function formatClinicalOutcome(key, val, dec, unit) {
  if (isNonCompletion(key, val)) return "Unable to complete";
  return `${fmt(val, dec)}${unit ? " " + unit : ""}`;
}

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
  const drawer = document.getElementById("detail-drawer");
  if (drawer.classList.contains("hidden") && document.activeElement instanceof HTMLElement) {
    state.lastFocusedBeforeDrawer = document.activeElement;
  }
  const key = DRAWER_TITLES[tabKey] ? tabKey : "assessments";
  const meta = DRAWER_TITLES[key];
  document.getElementById("drawer-eyebrow").textContent = meta.eyebrow;
  document.getElementById("drawer-title").textContent = meta.title;

  document.querySelectorAll("[data-drawer-tab]").forEach((b) => {
    const isActive = b.getAttribute("data-drawer-tab") === key;
    b.classList.toggle("active", isActive);
    b.setAttribute("aria-selected", isActive ? "true" : "false");
  });
  document.querySelectorAll(".drawer-pane").forEach((p) => {
    p.classList.toggle("active", p.id === `drawer-pane-${key}`);
  });

  document.getElementById("drawer-backdrop").classList.remove("hidden");
  drawer.classList.remove("hidden");
  document.getElementById("drawer-close-btn").focus();

  if (key === "gait" && state.replayData) renderGaitDrawer(state.replayData);
  if (key === "gait" && !state.hwData) loadHardwareDiagnostics();
  if (key === "evidence" && !state.ragLoadedOnce) {
    state.ragLoadedOnce = true;
    runRagSearch();
  }
}

function closeDrawer() {
  document.getElementById("drawer-backdrop").classList.add("hidden");
  document.getElementById("detail-drawer").classList.add("hidden");
  if (state.lastFocusedBeforeDrawer && typeof state.lastFocusedBeforeDrawer.focus === "function") {
    state.lastFocusedBeforeDrawer.focus();
    state.lastFocusedBeforeDrawer = null;
  }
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
  stopLiveStream();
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
    loadClinicalReport(true);

    if (overview.has_patient_telemetry && overview.patient_telemetry_session_id) {
      await loadScenarioReplay(overview.patient_telemetry_session_id, { isPatientRecording: true });
    } else {
      const demoKey = ["normal", "asymmetry", "fatigue", "thermal"].includes(state.scenarioKey)
        ? state.scenarioKey
        : "normal";
      await loadScenarioReplay(demoKey, { isPatientRecording: false });
    }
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

  const cl = (state.liveSafety && state.liveSafety.clearance) || ov.clearance || { level: "clear" };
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
      val: isNonCompletion("walk_10m_speed_ms", latest.walk_10m_speed_ms)
        ? "Unable"
        : fmt(latest.walk_10m_speed_ms, 2),
      unit: isNonCompletion("walk_10m_speed_ms", latest.walk_10m_speed_ms) ? "" : "m/s",
    },
    { key: "wisci_ii", label: "Walking Level", val: fmt(latest.wisci_ii, 0), unit: "/20" },
    { key: "scim_iii", label: "Daily Function", val: fmt(latest.scim_iii, 0), unit: "/100" },
  ];

  document.getElementById("headline-metrics").innerHTML = items
    .map((it) => {
      const active = it.key === state.activeMetric ? "active" : "";
      const m = mcidMap[it.key];
      let pill = `<span class="pill pill-soft">Base</span>`;
      if (m && m.non_completion_state === "became_able") {
        pill = `<span class="pill pill-sage">Became able</span>`;
      } else if (m && m.non_completion_state === "unable") {
        pill = `<span class="pill pill-amber">Unable</span>`;
      } else if (m && m.delta != null) {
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
  const walk6Text = isNonCompletion("walk_6m_dist_m", latest.walk_6m_dist_m)
    ? "Unable to complete"
    : `${fmt(latest.walk_6m_dist_m, 0)} m`;
  document.getElementById("secondary-outcomes-pills").innerHTML = `
    <button type="button" class="pill pill-soft" style="cursor:pointer" data-plot-metric="walk_6m_dist_m">
      6-Min Walk: ${esc(walk6Text)}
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

function getActiveAlerts() {
  if (state.liveSafety && Array.isArray(state.liveSafety.alerts)) {
    return state.liveSafety.alerts;
  }
  return (state.overview && state.overview.alerts) || [];
}

function getActivePlanGate() {
  if (state.liveSafety && state.liveSafety.plan_gate) {
    return state.liveSafety.plan_gate;
  }
  return (state.overview && state.overview.plan_gate) || { allowed_plans: [], blocked_plans: [] };
}

function syncClearanceBanner() {
  const ov = state.overview || {};
  const cl = (state.liveSafety && state.liveSafety.clearance) || ov.clearance || { level: "clear" };
  const clEl = document.getElementById("hero-clearance");
  if (!clEl) return;
  clEl.className = `clearance-badge clearance-${cl.level}`;
  document.getElementById("hero-clearance-text").textContent =
    cl.level === "hold"
      ? "Exoskeleton on Hold"
      : cl.level === "caution"
      ? "Proceed with Precautions"
      : "Ready for Exoskeleton";
}

function renderAiInsightCard() {
  const ov = state.overview || {};
  const mcidRows = ov.mcid_deltas || [];
  const met = mcidRows.filter((r) => r.meets_mcid);
  const alerts = getActiveAlerts();
  const el = document.getElementById("ai-insight-snippet");

  if (alerts.some((a) => a.blocks_exoskeleton)) {
    const blocker = alerts.find((a) => a.blocks_exoskeleton) || alerts[0];
    el.textContent = `Session on hold: ${blocker.title.toLowerCase()}. Focus on seated exercises until cleared.`;
  } else if (ov.t6_vigil && alerts.length) {
    el.textContent = `Monitor upright BP (<= T6) and manage ${alerts[0].title.toLowerCase()} before assisted walking.`;
  } else if (alerts.length) {
    el.textContent = `Active precaution: ${alerts[0].title.toLowerCase()}. Supervise gait symmetry and comfort.`;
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
    .filter((v) => v && typeof v === "object" && (v.score != null || v.health_score_pct != null))
    .map((v) => Number(v.score ?? v.health_score_pct));
  let motorScore = scores.length ? Math.round(Math.min(...scores)) : 93;

  const ov = state.overview;
  const activeAlerts = getActiveAlerts();
  const hasHold = activeAlerts.some((a) => a.blocks_exoskeleton) || motorScore < 40;
  const hasCaution = activeAlerts.length > 0 || Boolean(ov && ov.t6_vigil) || motorScore < 75;

  let displayScore = motorScore;
  let label = "Excellent";
  let pillCls = "pill-sage";

  if (hasHold) {
    if (motorScore >= 40) displayScore = Math.min(motorScore, 35);
    label = "Hold";
    pillCls = "pill-red";
  } else if (hasCaution) {
    label = "Precaution";
    pillCls = "pill-amber";
  }

  tweenNumber(document.getElementById("hero-score-num"), displayScore, { decimals: 0 });
  const pill = document.getElementById("hero-score-pill");
  pill.className = `pill ${pillCls}`;
  pill.textContent = label;
  updateSignalOrbState();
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
    ? `${meta.shortLabel} & 8-Week Prototype`
    : `${meta.shortLabel} Trend`;
  document.getElementById("overview-chart-sub").textContent = fcPts.length
    ? `Prototype (assumption-based, zero-drift — not clinically validated)`
    : `Observed visits across assessments`;

  drawSmoothTrajectorySvg("overview-trajectory-chart", state.activeMetric, {
    height: 175,
  });

  const assessments = (state.overview && state.overview.assessments) || [];
  const pts = assessments
    .map((a) => (a[state.activeMetric] != null ? Number(a[state.activeMetric]) : null))
    .filter((v) => v !== null && !Number.isNaN(v));
  const latestRaw = pts.length ? pts[pts.length - 1] : null;
  const latestStr =
    latestRaw === null
      ? "—"
      : isNonCompletion(state.activeMetric, latestRaw)
      ? "Unable to complete"
      : `${fmt(latestRaw, meta.dec)} ${meta.unit}`;
  const proj8 = fcPts.find((p) => p.weeks === 8) || fcPts[fcPts.length - 1];
  const projStr = proj8 ? `${fmt(proj8.val, meta.dec)} ${meta.unit}` : "—";
  const mcidRow = ((state.overview && state.overview.mcid_deltas) || []).find((r) => r.metric_key === state.activeMetric);
  const statusStr = mcidRow
    ? mcidRow.status_label || (mcidRow.meets_mcid ? "Goal Met" : "In Progress")
    : "Tracked";

  document.getElementById("trajectory-chips").innerHTML = `
    <div class="frosted-stat-chip">
      <div class="frosted-stat-label">Latest</div>
      <div class="frosted-stat-val">${esc(latestStr)}</div>
    </div>
    <div class="frosted-stat-chip">
      <div class="frosted-stat-label">8w Prototype (Zero-Drift)</div>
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

  const { height = 185 } = opts || {};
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

  const allVals = allPts.map((p) => p.val);
  fcPts.forEach((p) => allVals.push(p.lo, p.hi));
  const firstValid = !isNonCompletion(metricKey, obsPts[0].val);
  const mcidTarget = meta.mcid && firstValid ? obsPts[0].val + meta.mcid : null;
  if (mcidTarget !== null) allVals.push(mcidTarget);

  const minV = Math.min(...allVals);
  const maxV = Math.max(...allVals);
  const pad = Math.max((maxV - minV) * 0.22, (meta.mcid || 1) * 0.4, 0.5);
  const yMin = Math.max(0, minV - pad);
  const yMax = maxV + pad;

  const W = 500, H = height, ML = 42, MR = 24, MT = 24, MB = 28;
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
    svg += `<text x="${ML - 8}" y="${y + 4}" text-anchor="end" fill="var(--text-muted)" font-size="12">${val.toFixed(meta.dec)}</text>`;
  }

  if (mcidTarget !== null) {
    const yMcid = yOf(mcidTarget);
    svg += `<line x1="${ML}" y1="${yMcid}" x2="${W - MR}" y2="${yMcid}" stroke="var(--green-ok)" stroke-opacity="0.55" stroke-width="1.2" stroke-dasharray="4,4"/>`;
    svg += `<text x="${W - MR}" y="${yMcid - 4}" text-anchor="end" fill="var(--green-ok)" font-size="12" font-weight="600">MCID ${fmt(mcidTarget, meta.dec)}</text>`;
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
    svg += `<text x="${p.x}" y="${H - 6}" text-anchor="middle" fill="${p.isForecast ? "var(--accent-orange)" : "var(--text-muted)"}" font-size="12" font-weight="500">${esc(p.stage)}</text>`;
  });

  svg += `</svg>`;
  wrap.innerHTML = svg;
}

/* ---------- Chart 2 & AI 3 Ring Gauges ---------- */
async function loadScenarioReplay(scenarioKey, opts = {}) {
  stopLiveStream();
  const isPatientRecording = Boolean(opts.isPatientRecording);
  state.scenarioKey = scenarioKey;
  const cSel = document.getElementById("cockpit-scenario-select");
  const dSel = document.getElementById("drawer-scenario-select");
  if (cSel && [...cSel.options].some((o) => o.value === scenarioKey)) cSel.value = scenarioKey;
  if (dSel && dSel.value !== scenarioKey && [...dSel.options].some((o) => o.value === scenarioKey)) {
    dSel.value = scenarioKey;
  }

  const gaitPill = document.getElementById("gait-source-pill");
  const motorPill = document.getElementById("motor-source-pill");
  if (gaitPill) {
    gaitPill.className = `pill ${isPatientRecording ? "pill-sage" : "pill-amber"}`;
    gaitPill.textContent = isPatientRecording ? "Patient Recording" : "Simulated Demo";
  }
  if (motorPill) {
    motorPill.className = `pill ${isPatientRecording ? "pill-sage" : "pill-amber"}`;
    motorPill.textContent = isPatientRecording ? "Patient Recording" : "Simulated Demo (No Patient Log)";
  }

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

function ensureSteppingSvgMounted() {
  const wrap = document.getElementById("gait-waveform-wrap");
  const W = 500, H = 176, ML = 28, MR = 16;
  let svgEl = wrap.querySelector("svg[data-gait-svg='1']");
  if (!svgEl) {
    wrap.innerHTML = `
      <svg data-gait-svg="1" viewBox="0 0 ${W} ${H}" width="100%" height="${H}" role="img" aria-label="Left and right knee stepping curves">
        <defs>
          <linearGradient id="gaitWarmGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="rgba(251, 146, 60, 0.34)"/>
            <stop offset="100%" stop-color="rgba(251, 146, 60, 0.01)"/>
          </linearGradient>
        </defs>
        <line data-role="ref40" x1="${ML}" x2="${W - MR}" stroke="var(--ring-track)" stroke-dasharray="3,4"/>
        <path data-role="areaL" fill="url(#gaitWarmGrad)"/>
        <path data-role="lineR" fill="none" stroke="var(--accent-sage)" stroke-width="2" stroke-dasharray="5,4" stroke-linecap="round" stroke-linejoin="round"/>
        <path data-role="lineL" fill="none" stroke="var(--accent-orange)" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>
        <circle data-role="peakDot" r="4.5" fill="var(--bg-base)" stroke="var(--accent-orange)" stroke-width="2.4" style="cursor:pointer"/>
        <text x="${ML}" y="14" fill="var(--text-secondary)" font-size="12" font-weight="500">Left Knee (orange)  ·  Right Knee (sage dashed)</text>
      </svg>
    `;
    svgEl = wrap.querySelector("svg[data-gait-svg='1']");
  }
  return svgEl;
}

function updateSteppingHeaderAndChips(data) {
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

  const chipsEl = document.getElementById("gait-chips");
  if (!chipsEl.querySelector("[data-gait-chip='cadence']")) {
    chipsEl.innerHTML = `
      <div class="frosted-stat-chip">
        <div class="frosted-stat-label">Cadence</div>
        <div class="frosted-stat-val" data-gait-chip="cadence"></div>
      </div>
      <div class="frosted-stat-chip">
        <div class="frosted-stat-label">Symmetry</div>
        <div class="frosted-stat-val" data-gait-chip="symmetry"></div>
      </div>
      <div class="frosted-stat-chip">
        <div class="frosted-stat-label">Pattern</div>
        <div class="frosted-stat-val" data-gait-chip="pattern"></div>
      </div>
    `;
  }
  chipsEl.querySelector("[data-gait-chip='cadence']").textContent = `${fmt(gs.cadence_steps_min, 0)} /min`;
  chipsEl.querySelector("[data-gait-chip='symmetry']").textContent = `${fmt(asym, 1)}%`;
  chipsEl.querySelector("[data-gait-chip='pattern']").textContent = statusWord;
}

function renderSmoothSteppingCard(data) {
  updateSteppingHeaderAndChips(data);
  const frames = (data && data.frames) || [];
  if (!frames.length) return;

  const windowFrames = frames.slice(-180);
  const step = Math.max(1, Math.floor(windowFrames.length / 60));
  const sampled = [];
  for (let i = 0; i < windowFrames.length; i += step) sampled.push(windowFrames[i]);

  const W = 500, H = 176, ML = 28, MR = 16, MT = 20, MB = 20;
  const cw = W - ML - MR, ch = H - MT - MB;
  const vals = sampled.flatMap((f) => [Number(f.knee_l || 0), Number(f.knee_r || 0)]);
  const minV = Math.min(...vals, -4);
  const maxV = Math.max(...vals, 64);
  const xOf = (i) => ML + (i / Math.max(sampled.length - 1, 1)) * cw;
  const yOf = (v) => MT + ch - ((v - minV) / Math.max(maxV - minV, 1e-6)) * ch;

  const ptsL = sampled.map((f, i) => ({ x: xOf(i), y: yOf(Number(f.knee_l || 0)), v: Number(f.knee_l || 0) }));
  const ptsR = sampled.map((f, i) => ({ x: xOf(i), y: yOf(Number(f.knee_r || 0)), v: Number(f.knee_r || 0) }));
  const bezL = buildSmoothBezier(ptsL, MT + ch, MT);
  const bezR = buildSmoothBezier(ptsR, MT + ch, MT);
  const peakPt = ptsL.reduce((best, p) => (p.v > best.v ? p : best), ptsL[0]);

  const svgEl = ensureSteppingSvgMounted();
  const refLine = svgEl.querySelector("[data-role='ref40']");
  const y40 = yOf(40).toFixed(1);
  refLine.setAttribute("y1", y40);
  refLine.setAttribute("y2", y40);
  svgEl.querySelector("[data-role='areaL']").setAttribute("d", bezL.area);
  svgEl.querySelector("[data-role='lineR']").setAttribute("d", bezR.line);
  svgEl.querySelector("[data-role='lineL']").setAttribute("d", bezL.line);

  const dot = svgEl.querySelector("[data-role='peakDot']");
  dot.setAttribute("cx", peakPt.x.toFixed(1));
  dot.setAttribute("cy", peakPt.y.toFixed(1));
  dot.setAttribute("data-tip", `Peak Left Knee: ${fmt(peakPt.v, 1)}°`);
}

/* ---------- 60 FPS Continuous Sliding Strip-Chart Renderer for Live Stream ---------- */
function sampleAtFractionalK(kFloat) {
  const k0 = Math.floor(kFloat);
  const k1 = k0 + 1;
  const frac = kFloat - k0;
  const s0 = state.liveSamples.get(k0) || state.liveSamples.get(state.liveMinK);
  const s1 = state.liveSamples.get(k1) || s0;
  if (!s0) return null;
  const lerp = (a, b) => a + (b - a) * frac;
  return {
    knee_l: lerp(Number(s0.knee_l || 0), Number(s1.knee_l || 0)),
    knee_r: lerp(Number(s0.knee_r || 0), Number(s1.knee_r || 0)),
    motor_temp_c: lerp(Number(s0.motor_temp_c || 40), Number(s1.motor_temp_c || 40)),
    motor_current_a: lerp(Number(s0.motor_current_a || 4), Number(s1.motor_current_a || 4)),
  };
}

function drawContinuousLiveWaveforms(headK) {
  const spanSamples = 160; // 3.2 seconds @ 50 Hz sliding window
  const startK = headK - spanSamples;
  if (state.liveMaxK < 10) return;

  const W = 500, H = 176, ML = 28, MR = 16, MT = 20, MB = 20;
  const cw = W - ML - MR, ch = H - MT - MB;
  const minV = -5, maxV = 65; // Locked Y-axis eliminates vertical bounce while scrolling
  const xOfK = (k) => ML + ((k - startK) / spanSamples) * cw;
  const yOf = (v) => MT + ch - ((Math.max(minV, Math.min(maxV, v)) - minV) / (maxV - minV)) * ch;

  const leftEdge = sampleAtFractionalK(startK);
  const rightEdge = sampleAtFractionalK(headK);
  if (!leftEdge || !rightEdge) return;

  const ptsL = [{ x: ML, y: yOf(leftEdge.knee_l), v: leftEdge.knee_l }];
  const ptsR = [{ x: ML, y: yOf(leftEdge.knee_r), v: leftEdge.knee_r }];

  const firstInt = Math.ceil(startK + 0.001);
  const lastInt = Math.floor(headK - 0.001);
  for (let k = firstInt; k <= lastInt; k++) {
    const s = state.liveSamples.get(k);
    if (!s) continue;
    const x = xOfK(k);
    ptsL.push({ x, y: yOf(Number(s.knee_l || 0)), v: Number(s.knee_l || 0) });
    ptsR.push({ x, y: yOf(Number(s.knee_r || 0)), v: Number(s.knee_r || 0) });
  }

  ptsL.push({ x: W - MR, y: yOf(rightEdge.knee_l), v: rightEdge.knee_l });
  ptsR.push({ x: W - MR, y: yOf(rightEdge.knee_r), v: rightEdge.knee_r });

  const buildPolyline = (pts) =>
    pts.map((p, idx) => `${idx === 0 ? "M" : "L"}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");

  const lineL = buildPolyline(ptsL);
  const lineR = buildPolyline(ptsR);
  const yFloor = (MT + ch).toFixed(1);
  const areaL = `${lineL} L${(W - MR).toFixed(1)},${yFloor} L${ML.toFixed(1)},${yFloor} Z`;

  const svgEl = ensureSteppingSvgMounted();
  const refLine = svgEl.querySelector("[data-role='ref40']");
  const y40 = yOf(40).toFixed(1);
  refLine.setAttribute("y1", y40);
  refLine.setAttribute("y2", y40);
  svgEl.querySelector("[data-role='areaL']").setAttribute("d", areaL);
  svgEl.querySelector("[data-role='lineR']").setAttribute("d", lineR);
  svgEl.querySelector("[data-role='lineL']").setAttribute("d", lineL);

  // Live leading playhead dot riding the right-edge tip of Left Knee
  const dot = svgEl.querySelector("[data-role='peakDot']");
  dot.setAttribute("cx", (W - MR).toFixed(1));
  dot.setAttribute("cy", yOf(rightEdge.knee_l).toFixed(1));
  dot.setAttribute("data-tip", `Live Left Knee: ${fmt(rightEdge.knee_l, 1)}°`);

  // Also glide drawer temperature & current traces at 60fps when drawer is open
  if (!document.getElementById("detail-drawer").classList.contains("hidden")) {
    const hwSvg = document.querySelector("#hw-waveform-wrap svg[data-hw-svg='1']");
    if (hwSvg) {
      const HW = 580, HML = 42, HMR = 24, HMT = 16;
      const hcw = HW - HML - HMR;
      const hxOfK = (k) => HML + ((k - startK) / spanSamples) * hcw;
      const yTemp = (v) => HMT + 78 - ((Math.min(82, Math.max(25, v)) - 25) / 57) * 72;
      const yCurr = (v) => 128 + 72 - (Math.min(16, Math.max(0, v)) / 16) * 68;
      const tPts = [`M${HML},${yTemp(leftEdge.motor_temp_c).toFixed(1)}`];
      const cPts = [`M${HML},${yCurr(leftEdge.motor_current_a).toFixed(1)}`];
      for (let k = firstInt; k <= lastInt; k += 2) {
        const s = state.liveSamples.get(k);
        if (!s) continue;
        const x = hxOfK(k).toFixed(1);
        tPts.push(`L${x},${yTemp(Number(s.motor_temp_c || 40)).toFixed(1)}`);
        cPts.push(`L${x},${yCurr(Number(s.motor_current_a || 4)).toFixed(1)}`);
      }
      tPts.push(`L${(HW - HMR).toFixed(1)},${yTemp(rightEdge.motor_temp_c).toFixed(1)}`);
      cPts.push(`L${(HW - HMR).toFixed(1)},${yCurr(rightEdge.motor_current_a).toFixed(1)}`);
      hwSvg.querySelector("[data-role='tempPath']").setAttribute("d", tPts.join(" "));
      hwSvg.querySelector("[data-role='currPath']").setAttribute("d", cPts.join(" "));
    }
  }
}

function startLiveRafLoop() {
  if (state.liveRafId || prefersReducedMotion()) return;
  state.liveLastNow = performance.now();
  const fs = 50.0;
  const targetLagSamples = 11.0; // ~220ms jitter cushion inside zero-phase Butterworth interior

  const tickRaf = (now) => {
    if (!state.liveSource) {
      state.liveRafId = null;
      return;
    }
    const dt = Math.min(0.05, Math.max(0, (now - state.liveLastNow) / 1000));
    state.liveLastNow = now;

    if (state.liveMaxK > 0) {
      const lag = state.liveMaxK - state.liveHeadK;
      // Soft PLL rate lock (0.85x..1.20x) keeps playhead gliding smoothly without sudden jumps
      const rate = 1.0 + Math.max(-0.15, Math.min(0.20, (lag - targetLagSamples) * 0.04));
      state.liveHeadK = Math.min(state.liveMaxK, state.liveHeadK + dt * fs * rate);
      drawContinuousLiveWaveforms(state.liveHeadK);
    }
    state.liveRafId = requestAnimationFrame(tickRaf);
  };
  state.liveRafId = requestAnimationFrame(tickRaf);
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
  const container = document.getElementById("overview-ring-gauges");

  // Mount persistent SVG rings once so stroke-dashoffset & numbers animate in-place without tooltip loss
  if (!container.querySelector("[data-joint='hip_l']")) {
    container.innerHTML = joints
      .map(
        ([jk, label]) => `
        <div class="ring-gauge-item" data-joint="${jk}" data-open-drawer="gait" data-tip="">
          <div class="ring-label">${esc(label)}</div>
          <svg width="72" height="72" viewBox="0 0 72 72">
            <circle cx="36" cy="36" r="${r}" fill="none" stroke="var(--ring-track)" stroke-width="5"/>
            <circle class="ring-progress-arc" data-role="arc" cx="36" cy="36" r="${r}" fill="none" stroke="var(--green-ok)" stroke-width="5" stroke-linecap="round"
              stroke-dasharray="${circ.toFixed(2)}" stroke-dashoffset="0" transform="rotate(-90 36 36)"/>
            <text data-role="pct" x="36" y="40" text-anchor="middle" fill="var(--text-main)" font-size="14" font-weight="600">93%</text>
          </svg>
          <span class="ring-sub" data-role="status">Healthy</span>
        </div>
      `
      )
      .join("");
  }

  joints.forEach(([jk, label]) => {
    const info = jh[jk] || {};
    const rawScore = info.score ?? info.health_score_pct ?? info.health_score ?? 93;
    const pct = Math.max(0, Math.min(100, Number(rawScore) || 0));
    const errActive = (info.unsafe_error_codes || []).length > 0;
    const status = String(info.status || (pct >= 75 ? "Healthy" : pct >= 40 ? "Inspect" : "Critical"));

    let strokeColor = "var(--green-ok)";
    if (errActive || pct < 40 || status === "Critical") strokeColor = "var(--red-hold)";
    else if (pct < 75 || status === "Inspect") strokeColor = "var(--accent-orange)";

    const offset = circ * (1 - pct / 100);
    const tip = `${label}: ${fmt(pct, 0)}% (${status}) · Peak ${fmt(info.peak_temp_c ?? 41, 1)} °C, ${fmt(info.peak_current_a ?? 4.5, 1)} A`;

    const card = container.querySelector(`[data-joint='${jk}']`);
    if (!card) return;
    card.setAttribute("data-tip", tip);
    const arc = card.querySelector("[data-role='arc']");
    arc.setAttribute("stroke", strokeColor);
    arc.setAttribute("stroke-dashoffset", offset.toFixed(2));
    tweenNumber(card.querySelector("[data-role='pct']"), Math.round(pct), { decimals: 0, suffix: "%" });
    card.querySelector("[data-role='status']").textContent = status;
  });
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
  const cachedBtn = document.getElementById("run-cached-report-btn");
  const liveBtn = document.getElementById("run-live-report-btn");
  const activeBtn = useCache ? cachedBtn : liveBtn;
  const origLabel = activeBtn ? activeBtn.textContent : "";

  state.isSynthesizing = true;
  updateSignalOrbState();
  [cachedBtn, liveBtn].forEach((b) => {
    if (!b) return;
    b.disabled = true;
    b.setAttribute("aria-busy", "true");
  });
  if (activeBtn) activeBtn.textContent = useCache ? "Loading..." : "Synthesizing...";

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
  } finally {
    state.isSynthesizing = false;
    [cachedBtn, liveBtn].forEach((b) => {
      if (!b) return;
      b.disabled = false;
      b.removeAttribute("aria-busy");
    });
    if (activeBtn) activeBtn.textContent = origLabel;
    updateSignalOrbState();
  }
}

/* ---------- Drawer & Shared Handlers ---------- */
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

  drawSmoothTrajectorySvg("drawer-trajectory-chart", state.activeMetric, { height: 220 });

  const assessments = state.overview.assessments || [];
  const first = assessments[0] || {};
  const latest = assessments[assessments.length - 1] || {};
  const mcidMap = Object.fromEntries((state.overview.mcid_deltas || []).map((r) => [r.metric_key, r]));

  document.getElementById("all-scales-grid").innerHTML = Object.entries(METRIC_META)
    .map(([k, meta]) => {
      const m = mcidMap[k];
      let pill = `<span class="pill pill-soft">Recorded</span>`;
      let sub = `Baseline: ${formatClinicalOutcome(k, first[k], meta.dec, meta.unit)}`;
      if (m && m.non_completion_state === "became_able") {
        pill = `<span class="pill pill-sage">Became able to complete</span>`;
        sub = `Unable to complete → ${fmt(m.latest, meta.dec)} ${meta.unit}`;
      } else if (m && m.non_completion_state === "unable") {
        pill = `<span class="pill pill-amber">Unable to complete</span>`;
        sub = `Could not complete walking test (0.0 placeholder)`;
      } else if (m && m.delta != null) {
        pill = m.meets_mcid ? `<span class="pill pill-green">Goal Met</span>` : `<span class="pill pill-soft">Goal +${meta.mcid}</span>`;
        sub = `${fmt(m.baseline, meta.dec)} → ${fmt(m.latest, meta.dec)} (${m.delta >= 0 ? "+" : ""}${fmt(m.delta, meta.dec)} ${meta.unit})`;
      }
      const valDisplay = isNonCompletion(k, latest[k])
        ? "Unable to complete"
        : `${esc(fmt(latest[k], meta.dec))} <small style="font-size:12px;color:var(--text-muted)">${esc(meta.maxLabel)}</small>`;
      return `
        <div class="detail-box">
          <div class="detail-box-top"><span>${esc(meta.label)}</span>${pill}</div>
          <div class="detail-box-val">${valDisplay}</div>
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
              <td>${esc(formatClinicalOutcome("walk_10m_speed_ms", a.walk_10m_speed_ms, 2, "m/s"))}</td>
              <td>${esc(formatClinicalOutcome("walk_6m_dist_m", a.walk_6m_dist_m, 1, "m"))}</td>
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
    <div class="detail-box"><div class="detail-box-top"><span>Stepping Cadence</span></div><div class="detail-box-val">${fmt(gs.cadence_steps_min, 1)} <small style="font-size:12px;color:var(--text-muted)">steps/min</small></div><div class="detail-box-sub">Filtered 8 Hz pace</div></div>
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

  const hwWrap = document.getElementById("hw-waveform-wrap");
  let hwSvg = hwWrap.querySelector("svg[data-hw-svg='1']");
  if (!hwSvg) {
    hwWrap.innerHTML = `
      <svg data-hw-svg="1" viewBox="0 0 ${W} ${H}" width="100%" height="${H}" role="img" aria-label="Motor temperature and electrical current traces">
        <line x1="${ML}" y1="${yTemp(65)}" x2="${W - MR}" y2="${yTemp(65)}" stroke="var(--red-hold)" stroke-dasharray="5,4" stroke-width="1.3"/>
        <text x="${W - MR}" y="${yTemp(65) - 4}" text-anchor="end" fill="var(--red-hold)" font-size="12" font-weight="500">Temp Limit 65 °C</text>
        <path data-role="tempPath" fill="none" stroke="var(--accent-sage)" stroke-width="2.4" stroke-linecap="round"/>
        <text x="${ML}" y="${MT + 12}" fill="var(--text-secondary)" font-size="12" font-weight="600">Motor Temperature (°C)</text>
        <line x1="${ML}" y1="${yCurr(12)}" x2="${W - MR}" y2="${yCurr(12)}" stroke="var(--accent-orange)" stroke-dasharray="5,4" stroke-width="1.3"/>
        <text x="${W - MR}" y="${yCurr(12) - 4}" text-anchor="end" fill="var(--accent-orange)" font-size="12" font-weight="500">Current Limit 12 A</text>
        <path data-role="currPath" fill="none" stroke="var(--accent-orange)" stroke-width="2.2" stroke-linecap="round"/>
        <text x="${ML}" y="140" fill="var(--text-secondary)" font-size="12" font-weight="600">Motor Current (A)</text>
      </svg>
    `;
    hwSvg = hwWrap.querySelector("svg[data-hw-svg='1']");
  }
  if (state.liveSource && !prefersReducedMotion()) return;
  hwSvg.querySelector("[data-role='tempPath']").setAttribute("d", tBez.line);
  hwSvg.querySelector("[data-role='currPath']").setAttribute("d", cBez.line);
}

async function loadHardwareDiagnostics() {
  try {
    const hw = await apiJson("/api/hardware/overview");
    state.hwData = hw;
    const splitA = (hw.cwru_metrics && hw.cwru_metrics.split_a) || hw.cwru_metrics || {};
    const splitB = (hw.cwru_metrics && hw.cwru_metrics.split_b) || {};
    const macroF1A = splitA.macro_f1 ?? splitA.Macro_F1 ?? 0.9039;
    const macroF1B = splitB.macro_f1 ?? 0.5368;
    const irF1B = (splitB.per_class && splitB.per_class.IR && splitB.per_class.IR.f1) ?? 0.0;
    document.getElementById("cwru-benchmark-box").innerHTML = `
      <div class="precaution-card">
        <div class="precaution-head"><span>Offline industrial bearing benchmark (CWRU) — does not transfer to exoskeleton hardware</span><span class="pill pill-soft">Split (a) ${fmt(macroF1A, 4)} · Split (b) ${fmt(macroF1B, 4)}</span></div>
        <div class="precaution-body">Split (a) file-split Macro-F1: ${fmt(macroF1A, 4)} · Split (b) unseen fault-size Macro-F1: ${fmt(macroF1B, 4)} (inner-race IR F1: ${fmt(irF1B, 2)}). Separate from clinical patient records.</div>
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
  if (!state.overview) return;
  const alerts = getActiveAlerts();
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

  const gate = getActivePlanGate();
  const allowed = gate.allowed_plans || [];
  const blocked = gate.blocked_plans || [];
  if (allowed.length && (!state.selectedPlanName || !allowed.some((p) => p.name === state.selectedPlanName))) {
    state.selectedPlanName = allowed[0].name;
    document.getElementById("signoff-plan").value = allowed[0].name;
  }
  const allowedHtml = allowed.map((p) => `<button type="button" class="plan-option ${p.name === state.selectedPlanName ? "selected" : ""}" data-plan-name="${esc(p.name)}"><div class="plan-option-top"><span>${esc(p.name)}</span><span class="pill pill-green">Eligible</span></div><div class="plan-option-sub">${esc(p.fitt || p.evidence_note || "")}</div></button>`).join("");
  const blockedHtml = blocked.length ? `<div class="muted-state" style="font-size:12px;padding-top:4px;"><strong>On hold (${blocked.length}):</strong> ${esc(blocked.map((b) => b.name).join(" · "))}</div>` : "";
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
    return `<div class="precaution-card"><div class="precaution-head"><span>${esc(f.title)}</span><span class="pill pill-soft">${esc(f.threshold_reference || "")}</span></div><div class="precaution-body"><div><strong>Hypothesis:</strong> ${esc((f.clinical_hypotheses || [])[0] || "—")}</div><div style="margin-top:4px;"><strong>Physio Focus:</strong> ${esc((f.physiotherapy_focus_options || [])[0] || "—")}</div>${papers ? `<ul style="margin:8px 0 0;padding-left:16px;font-size:12px;color:var(--text-secondary)">${papers}</ul>` : ""}</div></div>`;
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
    return `<div class="precaution-card"><div class="precaution-head"><span>${esc(r.recommended_plan || "Therapy Plan")}</span><span class="pill ${pillCls}">${label}</span></div><div class="precaution-body">${r.clinician_notes ? `<div>${esc(r.clinician_notes)}</div>` : ""}<div class="muted-state" style="font-size:12px;margin-top:4px;">${esc(String(r.created_at || "").slice(0, 16).replace("T", " "))}</div></div></div>`;
  }).join("");
}

async function saveSignoff() {
  const btn = document.getElementById("save-signoff-btn");
  const feedback = document.getElementById("signoff-feedback");
  if (!state.selectedId || btn.disabled) return;
  const origLabel = btn.textContent;
  btn.disabled = true;
  btn.setAttribute("aria-busy", "true");
  btn.textContent = "Saving Sign-Off...";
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
  } finally {
    btn.disabled = false;
    btn.removeAttribute("aria-busy");
    btn.textContent = origLabel;
  }
}

async function runRagSearch() {
  const q = document.getElementById("rag-query-input").value.trim();
  const box = document.getElementById("rag-results-box");
  const btn = document.getElementById("rag-search-btn");
  if (!q || btn.disabled) return;
  const origLabel = btn.textContent;
  btn.disabled = true;
  btn.setAttribute("aria-busy", "true");
  btn.textContent = "Searching...";
  box.innerHTML = `<div class="muted-state">Searching peer-reviewed SCI studies...</div>`;
  try {
    const res = await apiJson(`/api/rag/search?q=${encodeURIComponent(q)}&k=4`);
    box.innerHTML = (res.hits || []).map((h) => `<div class="precaution-card"><div class="precaution-head"><span>${esc(h.title)}</span><span class="pill pill-sage">${esc(h.journal_quartile)} · ${esc(h.year)}</span></div><div class="precaution-body"><div style="font-size:12px;color:var(--text-muted);margin-bottom:4px;">DOI: ${esc(h.doi)} · ${esc(h.section)}</div>${esc(String(h.text || "").slice(0, 260))}...</div></div>`).join("");
  } catch (err) {
    box.innerHTML = `<div class="muted-state">Search unavailable: ${esc(err.message)}</div>`;
  } finally {
    btn.disabled = false;
    btn.removeAttribute("aria-busy");
    btn.textContent = origLabel;
  }
}

async function runQaCopilot() {
  const q = document.getElementById("qa-question-input").value.trim();
  const box = document.getElementById("qa-answer-box");
  const btn = document.getElementById("qa-ask-btn");
  if (!q || !state.selectedId || btn.disabled) return;
  const origLabel = btn.textContent;
  btn.disabled = true;
  btn.setAttribute("aria-busy", "true");
  btn.textContent = "Thinking...";
  state.isSynthesizing = true;
  updateSignalOrbState();
  box.innerHTML = `<div class="muted-state">Reviewing ${esc(state.selectedId)}'s chart and verified studies...</div>`;
  try {
    const res = await apiJson(`/api/patients/${encodeURIComponent(state.selectedId)}/copilot`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: q, use_cache: true }),
    });
    const txt = String(res.answer_markdown || res.report_markdown || "");
    box.innerHTML = txt.split("\n").map((l) => (l.startsWith("### ") ? `<h4 style="margin:8px 0 4px;color:var(--accent-orange)">${esc(l.slice(4))}</h4>` : `<div>${esc(l)}</div>`)).join("");
  } catch (err) {
    box.innerHTML = `<div class="muted-state">Assistant unavailable: ${esc(err.message)}</div>`;
  } finally {
    btn.disabled = false;
    btn.removeAttribute("aria-busy");
    btn.textContent = origLabel;
    state.isSynthesizing = false;
    updateSignalOrbState();
  }
}

function stopLiveStream() {
  const wasLive = Boolean(state.liveSource || state.liveSafety);
  if (state.liveRafId) {
    cancelAnimationFrame(state.liveRafId);
    state.liveRafId = null;
  }
  if (state.liveSource) {
    state.liveSource.close();
    state.liveSource = null;
  }
  state.liveSamples.clear();
  state.liveMaxK = -1;
  state.liveHeadK = 0;
  state.liveSafety = null;
  const btn = document.getElementById("live-stream-btn");
  if (btn) {
    btn.classList.remove("btn-live-active");
    btn.textContent = "Live Stream";
  }
  const banner = document.getElementById("live-stream-banner");
  if (banner) banner.classList.add("hidden");
  updateSignalOrbState();
}

function toggleLiveStream() {
  if (state.liveSource) {
    stopLiveStream();
    loadScenarioReplay(state.scenarioKey || "normal", {
      isPatientRecording: Boolean(state.overview && state.overview.has_patient_telemetry),
    });
    return;
  }
  if (!state.selectedId) return;

  const btn = document.getElementById("live-stream-btn");
  btn.classList.add("btn-live-active");
  btn.textContent = "Stop Live";

  const banner = document.getElementById("live-stream-banner");
  if (banner) {
    banner.textContent = "Simulated bench demo (DEMO_LIVE_SIM) — not linked to the selected patient";
    banner.classList.remove("hidden");
  }

  const gaitPill = document.getElementById("gait-source-pill");
  const motorPill = document.getElementById("motor-source-pill");
  if (gaitPill) {
    gaitPill.className = "pill pill-amber";
    gaitPill.textContent = "DEMO_LIVE_SIM (BENCH)";
  }
  if (motorPill) {
    motorPill.className = "pill pill-amber";
    motorPill.textContent = "DEMO_LIVE_SIM (BENCH)";
  }

  state.liveSamples.clear();
  state.liveMaxK = -1;
  state.liveHeadK = 0;
  const es = new EventSource("/api/telemetry/live-stream?patient_id=DEMO_LIVE_SIM");
  state.liveSource = es;
  updateSignalOrbState();
  es.onmessage = (ev) => {
    try {
      const data = JSON.parse(ev.data);
      state.replayData = data;
      const incoming = data.frames || [];
      // Upsert interior settled Butterworth frames (skip last 2 edge-settling samples unless initializing)
      const usableEnd = state.liveMaxK < 0 ? incoming.length : Math.max(0, incoming.length - 2);
      for (let i = 0; i < usableEnd; i++) {
        const f = incoming[i];
        const k = f.k !== undefined ? Number(f.k) : i;
        state.liveSamples.set(k, f);
        if (k > state.liveMaxK) state.liveMaxK = k;
      }
      if (state.liveSamples.size > 480) {
        const cutoff = state.liveMaxK - 450;
        for (const k of state.liveSamples.keys()) {
          if (k < cutoff) state.liveSamples.delete(k);
        }
        state.liveMinK = cutoff;
      }
      if (state.liveHeadK <= 0 || state.liveMaxK - state.liveHeadK > 80) {
        state.liveHeadK = Math.max(0, state.liveMaxK - 11);
      }

      if (prefersReducedMotion()) {
        renderSmoothSteppingCard(data);
      } else {
        updateSteppingHeaderAndChips(data);
        startLiveRafLoop();
      }
      renderAi3RingGauges(data.joint_health || {});
      if (!document.getElementById("detail-drawer").classList.contains("hidden")) {
        renderGaitDrawer(data);
      }
    } catch (_err) {
      // Ignore malformed tick
    }
  };
  es.onerror = () => {
    stopLiveStream();
  };
}

async function boot() {
  setupThemeAndActions();
  setupDrawer();
  setupTooltip();
  setupSignoffSegmented();

  document.getElementById("showcase-only-toggle").addEventListener("change", renderPatientList);
  document.getElementById("patient-search").addEventListener("input", renderPatientList);
  document.getElementById("live-stream-btn").addEventListener("click", toggleLiveStream);
  document.getElementById("cockpit-scenario-select").addEventListener("change", (e) => loadScenarioReplay(e.target.value, { isPatientRecording: false }));
  document.getElementById("drawer-scenario-select").addEventListener("change", (e) => loadScenarioReplay(e.target.value, { isPatientRecording: false }));
  document.getElementById("run-cached-report-btn").addEventListener("click", () => loadClinicalReport(true));
  document.getElementById("run-live-report-btn").addEventListener("click", () => loadClinicalReport(false));
  document.getElementById("save-signoff-btn").addEventListener("click", saveSignoff);
  document.getElementById("rag-search-btn").addEventListener("click", runRagSearch);
  document.getElementById("qa-ask-btn").addEventListener("click", runQaCopilot);

  const pData = await apiJson("/api/patients");
  state.patients = pData.patients || [];
  const defaultPid = (state.patients.find((p) => p.patient_id === "EXOSTIM_S01") || state.patients[0])?.patient_id;
  if (defaultPid) await selectPatient(defaultPid);
}

boot();
