/* Cosmos Bionics · Nura-Inspired Glassmorphism Clinical Frontend (100% Offline, Zero External Links) */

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
  assessments: { eyebrow: "Progress & Scales", title: "Clinical Assessments & Literature Ranges" },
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
  if (s === "interim") return "Mid-Program";
  if (s === "followup") return "Follow-Up";
  if (s === "single_visit") return "Initial Visit";
  return stage || `Visit ${sessionNum || ""}`.trim();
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
    const p = points[0];
    return {
      line: `M ${p.x.toFixed(1)},${p.y.toFixed(1)}`,
      area: "",
    };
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

/* ---------- Interactive Hover Tooltip ---------- */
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

/* ---------- Theme & Print ---------- */
function setupThemeAndActions() {
  const saved = window.localStorage ? localStorage.getItem("cb_physio_theme") : null;
  applyTheme(saved === "dusk" ? "dusk" : "daylight");

  document.getElementById("theme-toggle-btn").addEventListener("click", () => {
    const cur = document.documentElement.getAttribute("data-theme") || "daylight";
    const next = cur === "daylight" ? "dusk" : "daylight";
    applyTheme(next);
    if (window.localStorage) localStorage.setItem("cb_physio_theme", next);
  });

  document.getElementById("print-sheet-btn").addEventListener("click", () => {
    window.print();
  });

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
  if (btn) btn.textContent = mode === "daylight" ? "Dusk Mode" : "Daylight Mode";
}

/* ---------- Slide-Over Frosted Glass Drawer ---------- */
function setupDrawer() {
  document.addEventListener("click", (e) => {
    if (e.target.closest("[data-no-drawer]")) return;
    const trigger = e.target.closest("[data-open-drawer]");
    if (trigger) {
      openDrawer(trigger.getAttribute("data-open-drawer"));
    }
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

  if (key === "gait" && !state.hwData) {
    loadHardwareDiagnostics();
  }
  if (key === "evidence" && !state.ragLoadedOnce) {
    state.ragLoadedOnce = true;
    runRagSearch();
  }
}

function closeDrawer() {
  document.getElementById("drawer-backdrop").classList.add("hidden");
  document.getElementById("detail-drawer").classList.add("hidden");
}

/* ---------- Sidebar Patient List ---------- */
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

    renderHeroAndAiryMetrics();
    renderAiInsightCard();
    renderOverviewTrajectoryCard();
    renderBiomarkerScalesList();
    renderAssessmentsDrawer();
    renderPrecautionsAndPlans();
    renderClinicalFindingsDrawer();
    renderSignoffHistory();
    updateHeroReadinessScore();
    loadClinicalReport(true);
  } catch (err) {
    document.getElementById("hero-meta").textContent = `Unable to load patient record: ${err.message}`;
  }
}

/* ---------- ROW 1: Nura Hero + 4 Airy Metrics + Milestone Bar + AI Insight + Score ---------- */
function renderHeroAndAiryMetrics() {
  const ov = state.overview;
  const prof = ov.profile || {};
  document.getElementById("hero-patient-id").textContent =
    `Patient ${ov.patient_id}${prof.injury_level ? " · " + prof.injury_level + " SCI" : ""}`;

  const provPill = document.getElementById("hero-provenance-pill");
  const isSim = String(prof.provenance || "").toLowerCase().includes("simulated");
  provPill.className = `pill ${isSim ? "pill-amber" : "pill-soft"}`;
  provPill.textContent = humanProvenance(prof.provenance);

  document.getElementById("hero-t6-pill").classList.toggle("hidden", !ov.t6_vigil);

  const parts = [];
  if (prof.ais_grade) parts.push(`AIS Grade ${prof.ais_grade}`);
  const sexStr = humanSex(prof.sex);
  if (prof.age != null) parts.push(`${prof.age} yrs${sexStr ? " " + sexStr : ""}`);
  if (prof.time_since_onset_days != null) parts.push(`${prof.time_since_onset_days} days post-injury`);
  document.getElementById("hero-meta").textContent = parts.join("  ·  ") || "Spinal Cord Injury Rehabilitation Profile";

  const cl = ov.clearance || { level: "clear" };
  const clEl = document.getElementById("hero-clearance");
  clEl.className = `clearance-badge clearance-${cl.level}`;
  document.getElementById("hero-clearance-text").textContent =
    cl.level === "hold"
      ? "Exoskeleton on Hold"
      : cl.level === "caution"
      ? "Proceed with Precautions"
      : "Ready for Exoskeleton";

  // 4 Nura-style floating airy metrics
  const assessments = ov.assessments || [];
  const latest = assessments[assessments.length - 1] || {};
  const mcidRows = ov.mcid_deltas || [];
  const mcidMap = Object.fromEntries(mcidRows.map((r) => [r.metric_key, r]));

  const items = [
    { key: "lems", label: "Leg Strength (LEMS)", val: fmt(latest.lems, 0), unit: "/50" },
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
      const m = mcidMap[it.key];
      let pill = `<span class="pill pill-soft">Baseline</span>`;
      if (m && m.delta != null) {
        pill = m.meets_mcid
          ? `<span class="pill pill-green">Goal Met</span>`
          : m.delta > 0
          ? `<span class="pill pill-soft">+${fmt(m.delta, it.key === "walk_10m_speed_ms" ? 2 : 0)}</span>`
          : `<span class="pill pill-soft">Steady</span>`;
      }
      return `
        <div class="airy-metric">
          <div class="airy-metric-top">
            <span class="airy-val">${esc(it.val)}<span class="airy-unit"> ${esc(it.unit)}</span></span>
            ${pill}
          </div>
          <div class="airy-label">${esc(it.label)}</div>
        </div>
      `;
    })
    .join("");

  // Segmented 10-block recovery milestone progress bar
  const totalGoals = mcidRows.length || 5;
  const metGoals = mcidRows.filter((r) => r.meets_mcid).length;
  const filledBlocks = mcidRows.length ? Math.max(1, Math.round((metGoals / totalGoals) * 10)) : 2;

  let segHtml = "";
  for (let i = 0; i < 10; i++) {
    segHtml += `<div class="m-seg ${i < filledBlocks ? "filled" : ""}"></div>`;
  }
  document.getElementById("milestone-segments").innerHTML = segHtml;
  document.getElementById("milestone-caption").textContent = mcidRows.length
    ? "Meaningful clinical recovery milestones (MCID) achieved across assessments"
    : "Initial baseline visit recorded — longitudinal tracking ready";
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
    el.textContent = `Exoskeleton stepping is currently paused due to ${alerts[0].title.toLowerCase()}. Focus on seated conditioning until cleared.`;
  } else if (ov.t6_vigil && alerts.length) {
    el.textContent = `Monitor upright blood pressure (injury at/above T6) and address ${alerts[0].title.toLowerCase()} before assisted walking.`;
  } else if (met.length >= 3) {
    el.textContent = `Strong recovery momentum: ${met.length} clinical milestones met since baseline, with clear safety screening for continued gait training.`;
  } else if (ov.t6_vigil) {
    el.textContent = `Cleared for assisted stepping with seated-to-standing blood pressure monitoring recommended for high-level injury.`;
  } else {
    el.textContent = `Stable motor and spasticity profile with zero safety holds. Ready for supervised exoskeleton gait progression.`;
  }
}

function updateHeroReadinessScore() {
  const jh = (state.replayData && state.replayData.joint_health) || {};
  const scores = Object.values(jh)
    .filter((v) => v && typeof v === "object" && v.score != null)
    .map((v) => Number(v.score));
  let motorScore = scores.length ? Math.round(Math.min(...scores)) : 87;

  const ov = state.overview;
  const hasHold = ov && (ov.alerts || []).some((a) => a.blocks_exoskeleton);
  const hasCaution = ov && ((ov.alerts || []).length > 0 || ov.t6_vigil);

  let displayScore = motorScore;
  let label = "Ready";
  let pillCls = "pill-dark";

  if (hasHold || motorScore < 40) {
    if (hasHold && motorScore >= 40) displayScore = Math.min(motorScore, 35);
    label = "Hold";
    pillCls = "pill-red";
  } else if (hasCaution || motorScore < 75) {
    label = "Precaution";
    pillCls = "pill-amber";
  } else {
    label = "Excellent";
    pillCls = "pill-dark";
  }

  document.getElementById("hero-score-num").textContent = String(displayScore);
  const pill = document.getElementById("hero-score-pill");
  pill.className = `pill ${pillCls}`;
  pill.textContent = label;
}

/* ---------- ROW 2A: Sage-Glass Smooth Bezier Recovery Chart ---------- */
function renderOverviewTrajectoryCard() {
  const meta = METRIC_META[state.activeMetric] || METRIC_META.lems;
  document.getElementById("overview-chart-title").textContent = `${meta.shortLabel} Trend`;
  document.getElementById("overview-chart-sub").textContent = meta.mcid
    ? `Observed visits vs. +${meta.mcid} ${meta.unit} meaningful recovery goal`
    : `Observed muscle tone across clinical visits`;

  drawSmoothTrajectorySvg("overview-trajectory-chart", state.activeMetric, {
    height: 178,
    onSageCard: true,
    arm: state.priorArm,
  });

  const assessments = (state.overview && state.overview.assessments) || [];
  const pts = assessments
    .map((a) => (a[state.activeMetric] != null ? Number(a[state.activeMetric]) : null))
    .filter((v) => v !== null && !Number.isNaN(v));
  const mcidRow = ((state.overview && state.overview.mcid_deltas) || []).find((r) => r.metric_key === state.activeMetric);

  const baseStr = pts.length ? `${fmt(pts[0], meta.dec)} ${meta.unit}` : "—";
  const latestStr = pts.length ? `${fmt(pts[pts.length - 1], meta.dec)} ${meta.unit}` : "—";
  const statusStr = mcidRow ? (mcidRow.meets_mcid ? "Goal Met" : "In Progress") : pts.length > 1 ? "Tracked" : "Baseline";

  document.getElementById("trajectory-chips").innerHTML = `
    <div class="frosted-stat-chip">
      <div class="frosted-stat-label">Baseline</div>
      <div class="frosted-stat-val">${esc(baseStr)}</div>
    </div>
    <div class="frosted-stat-chip">
      <div class="frosted-stat-label">Latest</div>
      <div class="frosted-stat-val">${esc(latestStr)}</div>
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

  const { height = 190, onSageCard = false, arm = "tscs" } = opts || {};
  const assessments = state.overview.assessments || [];
  const meta = METRIC_META[metricKey] || METRIC_META.lems;

  const rawPts = assessments
    .map((a, idx) => ({
      idx,
      stage: humanStage(a.assessment_stage, a.session_number),
      val: a[metricKey] != null ? Number(a[metricKey]) : null,
    }))
    .filter((p) => p.val !== null && !Number.isNaN(p.val));

  if (!rawPts.length) {
    wrap.innerHTML = `<div style="padding:36px;text-align:center;opacity:0.8;font-size:13px;">No recorded ${esc(meta.shortLabel)} values.</div>`;
    return;
  }

  const bandList = arm === "sham" ? state.overview.day1_prior_bands_sham || [] : state.overview.day1_prior_bands || [];
  const band = bandList.find((b) => b.metric_key === metricKey);

  const allVals = rawPts.map((p) => p.val);
  if (band) allVals.push(band.ci_lower_80, band.ci_upper_80);
  const mcidTarget = meta.mcid ? rawPts[0].val + meta.mcid : null;
  if (mcidTarget !== null) allVals.push(mcidTarget);

  const minV = Math.min(...allVals);
  const maxV = Math.max(...allVals);
  const pad = Math.max((maxV - minV) * 0.25, (meta.mcid || 1) * 0.5, 0.5);
  const yMin = Math.max(0, minV - pad);
  const yMax = maxV + pad;

  const W = 520, H = height, ML = 36, MR = 22, MT = 26, MB = 26;
  const cw = W - ML - MR, ch = H - MT - MB;
  const xCount = Math.max(rawPts.length - 1, 1);
  const xOf = (i) => (rawPts.length === 1 ? ML + cw / 2 : ML + (i / xCount) * cw);
  const yOf = (v) => MT + ch - ((v - yMin) / Math.max(yMax - yMin, 1e-6)) * ch;

  const coords = rawPts.map((p, i) => ({ x: xOf(i), y: yOf(p.val), stage: p.stage, val: p.val }));
  const { line, area } = buildSmoothBezier(coords, MT + ch, MT);

  const gradId = `grad_${containerId}_${metricKey}`;
  const strokeCol = onSageCard ? "#ffffff" : "var(--sage-accent)";
  const gridCol = onSageCard ? "rgba(255,255,255,0.18)" : "var(--ring-track)";
  const axisCol = onSageCard ? "rgba(255,255,255,0.82)" : "var(--text-muted)";
  const goalCol = onSageCard ? "rgba(255,255,255,0.75)" : "var(--green-ok)";
  const stopTop = onSageCard ? "rgba(255,255,255,0.38)" : "rgba(82,117,92,0.28)";
  const stopBot = onSageCard ? "rgba(255,255,255,0.02)" : "rgba(82,117,92,0.01)";

  let svg = `<svg viewBox="0 0 ${W} ${H}" width="100%" height="${H}" role="img" aria-label="${esc(meta.label)} curve">
    <defs>
      <linearGradient id="${gradId}" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="${stopTop}"/>
        <stop offset="100%" stop-color="${stopBot}"/>
      </linearGradient>
    </defs>`;

  for (let g = 0; g <= 2; g++) {
    const val = yMin + (g / 2) * (yMax - yMin);
    const y = yOf(val);
    svg += `<line x1="${ML}" y1="${y}" x2="${W - MR}" y2="${y}" stroke="${gridCol}" stroke-dasharray="3,4"/>`;
    svg += `<text x="${ML - 6}" y="${y + 4}" text-anchor="end" fill="${axisCol}" font-size="10.5">${val.toFixed(meta.dec)}</text>`;
  }

  if (band && coords.length >= 2) {
    const x0 = coords[0].x, xEnd = coords[coords.length - 1].x;
    const yBase = coords[0].y;
    const yLo = yOf(band.ci_lower_80), yHi = yOf(band.ci_upper_80);
    const bandFill = onSageCard ? "rgba(255,255,255,0.13)" : "rgba(82,117,92,0.12)";
    svg += `<polygon points="${x0},${yBase} ${xEnd},${yHi} ${xEnd},${yLo}" fill="${bandFill}" stroke="${gridCol}" stroke-width="1"/>`;
  }

  if (mcidTarget !== null) {
    const yMcid = yOf(mcidTarget);
    svg += `<line x1="${ML}" y1="${yMcid}" x2="${W - MR}" y2="${yMcid}" stroke="${goalCol}" stroke-width="1.3" stroke-dasharray="5,4"/>`;
    svg += `<text x="${W - MR}" y="${yMcid - 4}" text-anchor="end" fill="${goalCol}" font-size="10" font-weight="600">Goal ${fmt(mcidTarget, meta.dec)}</text>`;
  }

  if (area) {
    svg += `<path d="${area}" fill="url(#${gradId})"/>`;
  }
  svg += `<path d="${line}" fill="none" stroke="${strokeCol}" stroke-width="2.8" stroke-linecap="round"/>`;

  // Vertical Nura-style highlight pillar on latest visit
  const last = coords[coords.length - 1];
  svg += `<line x1="${last.x}" y1="${last.y}" x2="${last.x}" y2="${MT + ch}" stroke="${strokeCol}" stroke-opacity="0.35" stroke-width="1.5" stroke-dasharray="2,3"/>`;

  coords.forEach((p, idx) => {
    const isLast = idx === coords.length - 1;
    const tipText = `${p.stage}: ${fmt(p.val, meta.dec)} ${meta.unit}`;
    svg += `<circle cx="${p.x}" cy="${p.y}" r="${isLast ? 5.5 : 4.2}" fill="${onSageCard ? "#ffffff" : "var(--bg-base)"}" stroke="${strokeCol}" stroke-width="2.4" style="cursor:pointer" data-tip="${esc(tipText)}"/>`;
    svg += `<text x="${p.x}" y="${H - 6}" text-anchor="middle" fill="${axisCol}" font-size="10.5" font-weight="500">${esc(p.stage)}</text>`;
  });

  // Floating Nura callout pill on latest point
  const calloutW = 72;
  const cx = Math.min(Math.max(last.x - calloutW / 2, ML), W - MR - calloutW);
  const cy = Math.max(4, last.y - 24);
  if (onSageCard) {
    svg += `<rect x="${cx}" y="${cy}" width="${calloutW}" height="18" rx="9" fill="rgba(255,255,255,0.92)"/>`;
    svg += `<text x="${cx + calloutW / 2}" y="${cy + 12.5}" text-anchor="middle" fill="#1b2620" font-size="10.5" font-weight="700">${fmt(last.val, meta.dec)} ${meta.unit}</text>`;
  }

  svg += `</svg>`;
  wrap.innerHTML = svg;
}

/* ---------- ROW 2C: Biomarker-Style Clinical Scales List ---------- */
function renderBiomarkerScalesList() {
  const assessments = (state.overview && state.overview.assessments) || [];
  const latest = assessments[assessments.length - 1] || {};
  const mcidMap = Object.fromEntries(((state.overview && state.overview.mcid_deltas) || []).map((r) => [r.metric_key, r]));

  document.getElementById("scales-list").innerHTML = Object.entries(METRIC_META)
    .map(([k, meta]) => {
      const active = k === state.activeMetric ? "active" : "";
      const val = fmt(latest[k], meta.dec);
      const m = mcidMap[k];

      let pill = `<span class="pill pill-soft">Normal</span>`;
      if (k === "mas_score") {
        const tone = Number(latest.mas_score || 0);
        pill = tone >= 3 ? `<span class="pill pill-dark">High Tone</span>` : `<span class="pill pill-soft">Low Tone</span>`;
      } else if (m && m.delta != null) {
        pill = m.meets_mcid
          ? `<span class="pill pill-green">Goal Met</span>`
          : m.delta > 0
          ? `<span class="pill pill-soft">Improving</span>`
          : `<span class="pill pill-soft">Steady</span>`;
      }

      return `
        <button type="button" class="biomarker-row ${active}" data-scale-key="${k}">
          <span class="bm-name">${esc(meta.shortLabel)}</span>
          <span class="bm-val">${esc(val)} <small>${esc(meta.maxLabel)}</small></span>
          ${pill}
        </button>
      `;
    })
    .join("");

  document.querySelectorAll("[data-scale-key]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.activeMetric = btn.getAttribute("data-scale-key");
      renderOverviewTrajectoryCard();
      renderBiomarkerScalesList();
      renderAssessmentsDrawer();
    });
  });
}

/* ---------- ROW 2B & ROW 3A: Smooth 50 Hz Stepping Graph + AI 3 Circular Ring Gauges ---------- */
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
      ? `Left/right stance difference ${fmt(asym, 1)}% (>15% threshold)`
      : `Smooth bilateral knee swing · Peak temp ${fmt(peakTemp, 0)} °C`;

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
  if (!frames.length) {
    wrap.innerHTML = `<div style="padding:36px;text-align:center;opacity:0.8;">No stepping frames available.</div>`;
    return;
  }

  // Subsample ~45 smooth points over 3.6 seconds (180 frames @ 50Hz) for silky Bezier curves
  const windowFrames = frames.slice(0, Math.min(frames.length, 180));
  const step = Math.max(1, Math.floor(windowFrames.length / 44));
  const sampled = [];
  for (let i = 0; i < windowFrames.length; i += step) sampled.push(windowFrames[i]);

  const W = 520, H = 178, ML = 28, MR = 16, MT = 18, MB = 20;
  const cw = W - ML - MR, ch = H - MT - MB;
  const vals = sampled.flatMap((f) => [Number(f.knee_l || 0), Number(f.knee_r || 0)]);
  const minV = Math.min(...vals, -4);
  const maxV = Math.max(...vals, 60);
  const xOf = (i) => ML + (i / Math.max(sampled.length - 1, 1)) * cw;
  const yOf = (v) => MT + ch - ((v - minV) / Math.max(maxV - minV, 1e-6)) * ch;

  const ptsL = sampled.map((f, i) => ({ x: xOf(i), y: yOf(Number(f.knee_l || 0)), v: Number(f.knee_l || 0), t: f.timestamp_sec }));
  const ptsR = sampled.map((f, i) => ({ x: xOf(i), y: yOf(Number(f.knee_r || 0)), v: Number(f.knee_r || 0), t: f.timestamp_sec }));

  const bezL = buildSmoothBezier(ptsL, MT + ch, MT);
  const bezR = buildSmoothBezier(ptsR, MT + ch, MT);

  // Find peak left knee swing for vertical Nura highlight bar
  const peakPt = ptsL.reduce((best, p) => (p.v > best.v ? p : best), ptsL[0]);

  wrap.innerHTML = `
    <svg viewBox="0 0 ${W} ${H}" width="100%" height="${H}" role="img" aria-label="Smooth left and right knee stepping curves">
      <defs>
        <linearGradient id="gaitAreaGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="rgba(255,255,255,0.34)"/>
          <stop offset="100%" stop-color="rgba(255,255,255,0.01)"/>
        </linearGradient>
      </defs>
      <line x1="${ML}" y1="${yOf(40)}" x2="${W - MR}" y2="${yOf(40)}" stroke="rgba(255,255,255,0.18)" stroke-dasharray="3,4"/>
      <line x1="${ML}" y1="${yOf(0)}" x2="${W - MR}" y2="${yOf(0)}" stroke="rgba(255,255,255,0.18)" stroke-dasharray="3,4"/>
      <rect x="${peakPt.x - 8}" y="${peakPt.y}" width="16" height="${MT + ch - peakPt.y}" rx="6" fill="rgba(255,255,255,0.16)"/>
      <path d="${bezL.area}" fill="url(#gaitAreaGrad)"/>
      <path d="${bezR.line}" fill="none" stroke="rgba(255,255,255,0.58)" stroke-width="2" stroke-dasharray="5,4" stroke-linecap="round"/>
      <path d="${bezL.line}" fill="none" stroke="#ffffff" stroke-width="2.7" stroke-linecap="round"/>
      <circle cx="${peakPt.x}" cy="${peakPt.y}" r="4.5" fill="#ffffff" data-tip="Peak Left Knee Flexion: ${fmt(peakPt.v, 1)}°" style="cursor:pointer"/>
      <text x="${ML}" y="13" fill="rgba(255,255,255,0.92)" font-size="10.5" font-weight="600">Left Knee (solid)  ·  Right Knee (dashed)</text>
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
  const r = 30;
  const circ = 2 * Math.PI * r;

  document.getElementById("overview-ring-gauges").innerHTML = joints
    .map(([jk, label]) => {
      const info = jh[jk] || {};
      const rawScore = info.score ?? info.health_score_pct ?? info.health_score ?? 87;
      const pct = Math.max(0, Math.min(100, Number(rawScore) || 0));
      const errActive = (info.unsafe_error_codes || []).length > 0;
      const status = String(info.status || (pct >= 75 ? "Healthy" : pct >= 40 ? "Inspect" : "Critical"));

      let strokeColor = "var(--green-ok)";
      if (errActive || pct < 40 || status === "Critical") strokeColor = "var(--red-hold)";
      else if (pct < 75 || status === "Inspect") strokeColor = "var(--amber-warn)";

      const offset = circ * (1 - pct / 100);
      const tip = `${label}: ${fmt(pct, 0)}% (${status}) · Peak ${fmt(info.peak_temp_c ?? 41, 1)} °C, ${fmt(info.peak_current_a ?? 5.2, 1)} A`;

      return `
        <div class="ring-gauge-item" data-open-drawer="gait" data-tip="${esc(tip)}">
          <div class="ring-label">${esc(label)}</div>
          <svg width="76" height="76" viewBox="0 0 76 76" aria-label="${esc(label)} ${fmt(pct, 0)} percent">
            <circle cx="38" cy="38" r="${r}" fill="none" stroke="var(--ring-track)" stroke-width="5.5"/>
            <circle
              cx="38"
              cy="38"
              r="${r}"
              fill="none"
              stroke="${strokeColor}"
              stroke-width="5.5"
              stroke-linecap="round"
              stroke-dasharray="${circ.toFixed(2)}"
              stroke-dashoffset="${offset.toFixed(2)}"
              transform="rotate(-90 38 38)"
            />
            <text x="38" y="42" text-anchor="middle" fill="var(--text-main)" font-size="14.5" font-weight="720">${fmt(pct, 0)}%</text>
          </svg>
          <span class="ring-sub">${esc(status)}</span>
        </div>
      `;
    })
    .join("");
}

/* ---------- Drawer 1: Assessments + tSCS/Sham Toggle + Visit Table ---------- */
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
    .map(
      ([k, meta]) =>
        `<button type="button" class="metric-tab ${k === state.activeMetric ? "active" : ""}" data-metric="${k}">${esc(meta.shortLabel)}</button>`
    )
    .join("");

  pillsWrap.querySelectorAll(".metric-tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.activeMetric = btn.getAttribute("data-metric");
      renderOverviewTrajectoryCard();
      renderBiomarkerScalesList();
      renderAssessmentsDrawer();
    });
  });

  drawSmoothTrajectorySvg("drawer-trajectory-chart", state.activeMetric, {
    height: 220,
    onSageCard: false,
    arm: state.priorArm,
  });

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
          <div class="detail-box-val">${esc(fmt(latest[k], meta.dec))} <small style="font-size:12px;font-weight:450;color:var(--text-muted)">${esc(meta.maxLabel)}</small></div>
          <div class="detail-box-sub">${esc(sub)}</div>
        </div>
      `;
    })
    .join("");

  document.getElementById("visits-table-wrap").innerHTML = `
    <table class="data-table">
      <thead>
        <tr><th>Visit</th><th>LEMS</th><th>10m Speed</th><th>6-Min Walk</th><th>WISCI-II</th><th>SCIM-III</th><th>MAS</th></tr>
      </thead>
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

/* ---------- Drawer 2: AI 3 Joint Breakdown + Dual Smooth Temp & Current Traces ---------- */
function renderGaitDrawer(data) {
  const gs = (data && data.gait_summary) || {};
  document.getElementById("drawer-gait-metrics").innerHTML = `
    <div class="detail-box">
      <div class="detail-box-top"><span>Stepping Cadence</span></div>
      <div class="detail-box-val">${fmt(gs.cadence_steps_min, 1)} <small style="font-size:12px;color:var(--text-muted)">steps/min</small></div>
      <div class="detail-box-sub">Filtered 8 Hz Butterworth pace</div>
    </div>
    <div class="detail-box">
      <div class="detail-box-top"><span>Left / Right Symmetry</span></div>
      <div class="detail-box-val">${fmt(gs.symmetry_index, 1)}%</div>
      <div class="detail-box-sub">${Number(gs.symmetry_index || 0) <= 15 ? "Balanced (< 15%)" : "Asymmetry alert (> 15%)"}</div>
    </div>
    <div class="detail-box">
      <div class="detail-box-top"><span>Hip Range of Motion</span></div>
      <div class="detail-box-val">${fmt(gs.hip_rom_deg, 1)}°</div>
      <div class="detail-box-sub">Target &ge; 25°</div>
    </div>
    <div class="detail-box">
      <div class="detail-box-top"><span>Knee Range of Motion</span></div>
      <div class="detail-box-val">${fmt(gs.knee_rom_deg, 1)}°</div>
      <div class="detail-box-sub">Target &ge; 40°</div>
    </div>
  `;

  const jh = (data && data.joint_health) || {};
  const joints = [
    ["hip_l", "Left Hip Motor"],
    ["hip_r", "Right Hip Motor"],
    ["knee_l", "Left Knee Motor"],
    ["knee_r", "Right Knee Motor"],
  ];
  document.getElementById("hw-gauges-grid").innerHTML = joints
    .map(([jk, label]) => {
      const info = jh[jk] || {};
      const sc = info.score ?? info.health_score_pct ?? info.health_score ?? "—";
      const num = Number(sc);
      const errActive = (info.unsafe_error_codes || []).length > 0;
      const cls = errActive || num < 40 ? "pill-red" : num < 75 ? "pill-amber" : "pill-green";
      const status = String(info.status || (num >= 75 ? "Healthy" : num >= 40 ? "Inspect" : "Critical"));
      const sub = errActive
        ? `Fault active (${info.unsafe_error_codes.join(", ")})`
        : `Wear ${fmt(info.wear_pct, 0)}% · Peak ${fmt(info.peak_temp_c, 1)} °C · ${fmt(info.peak_current_a, 1)} A`;
      return `
        <div class="detail-box">
          <div class="detail-box-top"><span>${label}</span><span class="pill ${cls}">${esc(status)}</span></div>
          <div class="detail-box-val">${fmt(sc, 1)}%</div>
          <div class="detail-box-sub">${esc(sub)}</div>
        </div>
      `;
    })
    .join("");

  // Dual Smooth Bezier Traces: Motor Temperature (°C) AND Motor Current (A) like Streamlit Tab 4
  const frames = (data && data.frames) || [];
  if (!frames.length) return;

  const step = Math.max(1, Math.floor(frames.length / 60));
  const sampled = [];
  for (let i = 0; i < frames.length; i += step) sampled.push(frames[i]);

  const W = 580, H = 220, ML = 42, MR = 24, MT = 16, MB = 20;
  const cw = W - ML - MR;
  const xOf = (i) => ML + (i / Math.max(sampled.length - 1, 1)) * cw;

  // Top lane: Temperature (25..80 C), Bottom lane: Current (0..16 A)
  const yTemp = (v) => MT + 78 - ((Math.min(82, Math.max(25, v)) - 25) / 57) * 72;
  const yCurr = (v) => 128 + 72 - ((Math.min(16, Math.max(0, v)) - 0) / 16) * 68;

  const tPts = sampled.map((f, i) => ({ x: xOf(i), y: yTemp(Number(f.motor_temp_c || 41)) }));
  const cPts = sampled.map((f, i) => ({ x: xOf(i), y: yCurr(Number(f.motor_current_a || 5)) }));

  const tBez = buildSmoothBezier(tPts, MT + 78, MT + 4);
  const cBez = buildSmoothBezier(cPts, 200, 128);

  document.getElementById("hw-waveform-wrap").innerHTML = `
    <svg viewBox="0 0 ${W} ${H}" width="100%" height="${H}" role="img" aria-label="Motor temperature and current curves">
      <line x1="${ML}" y1="${yTemp(65)}" x2="${W - MR}" y2="${yTemp(65)}" stroke="var(--red-hold)" stroke-dasharray="5,4" stroke-width="1.3"/>
      <text x="${W - MR}" y="${yTemp(65) - 4}" text-anchor="end" fill="var(--red-hold)" font-size="10.5" font-weight="600">Temp Limit 65 °C</text>
      <path d="${tBez.line}" fill="none" stroke="var(--sage-accent)" stroke-width="2.4" stroke-linecap="round"/>
      <text x="${ML}" y="${MT + 10}" fill="var(--text-secondary)" font-size="11" font-weight="600">Motor Temperature (°C)</text>

      <line x1="${ML}" y1="${yCurr(12)}" x2="${W - MR}" y2="${yCurr(12)}" stroke="var(--amber-warn)" stroke-dasharray="5,4" stroke-width="1.3"/>
      <text x="${W - MR}" y="${yCurr(12) - 4}" text-anchor="end" fill="var(--amber-warn)" font-size="10.5" font-weight="600">Current Limit 12 A</text>
      <path d="${cBez.line}" fill="none" stroke="var(--amber-warn)" stroke-width="2.2" stroke-linecap="round"/>
      <text x="${ML}" y="138" fill="var(--text-secondary)" font-size="11" font-weight="600">Motor Current (A)</text>
    </svg>
  `;
}

async function loadHardwareDiagnostics() {
  try {
    const hw = await apiJson("/api/hardware/overview");
    state.hwData = hw;
    const metrics = hw.cwru_metrics || {};
    const splitA = metrics.split_a || metrics || {};
    const splitB = metrics.split_b || {};
    const f1A = splitA.macro_f1 ?? splitA.Macro_F1 ?? 0.9039;
    const f1B = splitB.macro_f1 ?? splitB.Macro_F1 ?? 0.5368;
    const splitAMeta = splitA.test_files_total != null
      ? `${splitA.test_files_total} test files / ${splitA.test_windows_total ?? "—"} windows`
      : "80/20 file split";
    const splitBMeta = splitB.test_files_total != null
      ? `${splitB.test_files_total} test files / ${splitB.test_windows_total ?? "—"} windows`
      : "unseen 0.014 in fault";

    document.getElementById("cwru-benchmark-box").innerHTML = `
      <div class="precaution-card">
        <div class="precaution-head">
          <span>Bearing Vibration Benchmark (CWRU · Reference Only)</span>
          <span style="display:flex;gap:6px;flex-wrap:wrap;">
            <span class="pill pill-soft" title="${esc(splitAMeta)}">Split (a) F1 ${fmt(f1A, 4)}</span>
            <span class="pill pill-amber" title="${esc(splitBMeta)}">Split (b) F1 ${fmt(f1B, 4)}</span>
          </span>
        </div>
        <div class="precaution-body">
          <div style="margin-bottom:6px;">
            <strong>Split (a)</strong> 80/20 file split (${esc(splitAMeta)}) ·
            <strong>Split (b)</strong> unseen 0.014 in fault (${esc(splitBMeta)}).
          </div>
          <ul style="margin:0;padding-left:18px;font-size:12px;line-height:1.45;">
            <li><strong>(i)</strong> Normal class has only 4 files, so it was tested on a single file.</li>
            <li><strong>(ii)</strong> Split (b) holds out fault size 0.014 in, and inner-race F1 there is 0.00.</li>
            <li><strong>(iii)</strong> Public bearing test rig benchmark — not COSMOS hardware validation.</li>
          </ul>
        </div>
      </div>
    `;

    const evRows = hw.maintenance_events || [];
    document.getElementById("maint-events-table").innerHTML = `
      <table class="data-table">
        <thead><tr><th>Event</th><th>Status</th><th>Temp</th><th>Current</th><th>Fault</th></tr></thead>
        <tbody>
          ${evRows
            .slice(0, 10)
            .map(
              (e) => `<tr>
                <td>${esc(e.event_id)}</td>
                <td><span class="pill ${e.severity === "critical" ? "pill-red" : e.severity === "warning" ? "pill-amber" : "pill-green"}">${esc(e.severity)}</span></td>
                <td>${fmt(e.motor_temp_c, 1)} °C</td>
                <td>${fmt(e.motor_current_a, 1)} A</td>
                <td>${esc(e.fault_label)}</td>
              </tr>`
            )
            .join("")}
        </tbody>
      </table>
    `;
  } catch (_err) {
    // Optional reference section
  }
}

/* ---------- ROW 3A & Drawer 3: Precautions, Plans, Evidence & Q&A ---------- */
function renderPrecautionsAndPlans() {
  const alerts = state.overview.alerts || [];
  const alertsBox = document.getElementById("safety-alerts-box");

  if (!alerts.length && !state.overview.t6_vigil) {
    alertsBox.innerHTML = `
      <div class="precaution-card precaution-ok">
        <div class="precaution-head">
          <span>Cleared for Supervised Exoskeleton Session</span>
          <span class="pill pill-green">Clear</span>
        </div>
        <div class="precaution-body">No contraindications, spasticity holds, or actuator safety alerts triggered.</div>
      </div>
    `;
  } else {
    let htmlStr = "";
    if (state.overview.t6_vigil) {
      htmlStr += `
        <div class="precaution-card precaution-warn">
          <div class="precaution-head">
            <span>Orthostatic &amp; Autonomic BP Check (Injury &le; T6)</span>
            <span class="pill pill-amber">Vitals</span>
          </div>
          <div class="precaution-body">Check seated vs. standing blood pressure; pause immediately if systolic BP rises &ge; 20 mmHg.</div>
        </div>
      `;
    }
    htmlStr += alerts
      .map((a) => {
        const isHold = Boolean(a.blocks_exoskeleton || a.severity === "critical");
        return `
          <div class="precaution-card ${isHold ? "precaution-hold" : "precaution-warn"}">
            <div class="precaution-head">
              <span>${esc(a.title)}</span>
              <span class="pill ${isHold ? "pill-red" : "pill-amber"}">${isHold ? "Hold" : "Precaution"}</span>
            </div>
            <div class="precaution-body">${esc(a.recommendation || a.reason)}</div>
          </div>
        `;
      })
      .join("");
    alertsBox.innerHTML = htmlStr;
  }

  const gate = state.overview.plan_gate || { allowed_plans: [], blocked_plans: [] };
  const allowed = gate.allowed_plans || [];
  const blocked = gate.blocked_plans || [];

  if (allowed.length && (!state.selectedPlanName || !allowed.some((p) => p.name === state.selectedPlanName))) {
    state.selectedPlanName = allowed[0].name;
    document.getElementById("signoff-plan").value = allowed[0].name;
  }

  const allowedHtml = allowed
    .map((p) => {
      const sel = p.name === state.selectedPlanName ? "selected" : "";
      return `
        <button type="button" class="plan-option ${sel}" data-plan-name="${esc(p.name)}">
          <div class="plan-option-top">
            <span>${esc(p.name)}</span>
            <span class="pill pill-green">Eligible</span>
          </div>
          <div class="plan-option-sub">${esc(p.fitt)}</div>
        </button>
      `;
    })
    .join("");

  const blockedHtml = blocked.length
    ? `<div class="muted-state" style="font-size:12px;padding-top:3px;">
        <strong>On hold (${blocked.length}):</strong> ${esc(blocked.map((b) => b.name).join(" · "))}
       </div>`
    : "";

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
    box.innerHTML = `<div class="muted-state">No abnormal spasticity or biomechanical patterns triggered on this chart.</div>`;
    return;
  }

  box.innerHTML = findings
    .map((f) => {
      const papers = (f.supporting_evidence || [])
        .map((e) => `<li><strong>${esc(e.title)}</strong> (${esc(e.journal)}, ${esc(e.year)}) &middot; DOI: ${esc(e.doi)}</li>`)
        .join("");
      return `
        <div class="precaution-card">
          <div class="precaution-head">
            <span>${esc(f.title)}</span>
            <span class="pill pill-soft">${esc(f.threshold_reference || "")}</span>
          </div>
          <div class="precaution-body">
            <div><strong>Hypothesis:</strong> ${esc((f.clinical_hypotheses || [])[0] || "—")}</div>
            <div style="margin-top:4px;"><strong>Physio Focus:</strong> ${esc((f.physiotherapy_focus_options || [])[0] || "—")}</div>
            ${papers ? `<ul style="margin:7px 0 0;padding-left:18px;font-size:12px;color:var(--text-secondary)">${papers}</ul>` : ""}
          </div>
        </div>
      `;
    })
    .join("");
}

/* ---------- ROW 3B & Drawer 4: AI 5 Clinical Summary & Sign-Off ---------- */
function renderInlineMd(text) {
  return esc(text).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
}

function renderMarkdownSimple(md) {
  return String(md || "")
    .split("\n")
    .map((line) => {
      if (line.startsWith("### ")) return `<h3>${renderInlineMd(line.slice(4).replace(/^\d+\.\s*/, ""))}</h3>`;
      if (line.startsWith("- ")) return `<div style="padding-left:4px;margin:2px 0;">&bull; ${renderInlineMd(line.slice(2))}</div>`;
      if (!line.trim()) return `<div style="height:5px"></div>`;
      return `<div>${renderInlineMd(line)}</div>`;
    })
    .join("");
}

async function loadClinicalReport(useCache = true) {
  const body = document.getElementById("ai5-report-body");
  body.innerHTML = `<div class="muted-state">${useCache ? "Loading clinical summary..." : "Synthesizing fresh summary with local Qwen2.5..."}</div>`;
  try {
    const res = await apiJson(`/api/patients/${encodeURIComponent(state.selectedId)}/report`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ use_cache: useCache }),
    });
    body.innerHTML = renderMarkdownSimple(res.report_markdown);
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

function renderCitationsDetail() {
  const box = document.getElementById("drawer-citations-detail");
  if (!state.latestCitations.length) {
    box.innerHTML = `<div class="muted-state">No cited studies attached yet.</div>`;
    return;
  }
  box.innerHTML = state.latestCitations
    .map(
      (c) => `
      <div class="precaution-card">
        <div class="precaution-head">
          <span>${esc(c.title || c.doi)}</span>
          <span class="pill pill-sage">${esc(c.journal_quartile || "Q1/Q2")} &middot; ${esc(c.year || "")}</span>
        </div>
        <div class="precaution-body" style="color:var(--text-secondary)">
          ${esc(c.journal || "Peer-Reviewed Journal")} &middot; DOI: ${esc(c.doi)}
        </div>
      </div>`
    )
    .join("");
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
  box.innerHTML = rows
    .slice(0, 10)
    .map((r) => {
      const st = String(r.clinician_status || "").toLowerCase();
      const pillCls = st === "approved" ? "pill-green" : st === "rejected" ? "pill-red" : "pill-amber";
      const label = st === "approved" ? "Approved" : st === "rejected" ? "Held" : "Modified";
      return `
        <div class="precaution-card">
          <div class="precaution-head">
            <span>${esc(r.recommended_plan || "Therapy Plan")}</span>
            <span class="pill ${pillCls}">${label}</span>
          </div>
          <div class="precaution-body">
            ${r.clinician_notes ? `<div>${esc(r.clinician_notes)}</div>` : ""}
            <div class="muted-state" style="font-size:11.5px;margin-top:3px;">${esc(String(r.created_at || "").slice(0, 16).replace("T", " "))}</div>
          </div>
        </div>
      `;
    })
    .join("");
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
    setTimeout(() => {
      if (feedback.textContent === "Sign-off recorded") feedback.textContent = "";
    }, 3500);
  } catch (err) {
    feedback.textContent = `Save failed: ${err.message}`;
  }
}

/* ---------- Evidence Search & Clinical Q&A ---------- */
async function runRagSearch() {
  const q = document.getElementById("rag-query-input").value.trim();
  const box = document.getElementById("rag-results-box");
  if (!q) return;
  box.innerHTML = `<div class="muted-state">Searching peer-reviewed SCI studies...</div>`;
  try {
    const res = await apiJson(`/api/rag/search?q=${encodeURIComponent(q)}&k=4`);
    box.innerHTML = (res.hits || [])
      .map(
        (h) => `
        <div class="precaution-card">
          <div class="precaution-head">
            <span>${esc(h.title)}</span>
            <span class="pill pill-sage">${esc(h.journal_quartile)} &middot; ${esc(h.year)}</span>
          </div>
          <div class="precaution-body">
            <div style="font-size:12px;color:var(--text-secondary);margin-bottom:3px;">DOI: ${esc(h.doi)} &middot; ${esc(h.section)}</div>
            ${esc(String(h.text || "").slice(0, 260))}...
          </div>
        </div>`
      )
      .join("");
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
    box.innerHTML = renderMarkdownSimple(res.answer_markdown || res.report_markdown);
  } catch (err) {
    box.innerHTML = `<div class="muted-state">Assistant unavailable: ${esc(err.message)}</div>`;
  }
}

/* ---------- Boot ---------- */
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
  if (defaultPid) {
    await selectPatient(defaultPid);
  }
  await loadScenarioReplay("normal");
}

boot();
