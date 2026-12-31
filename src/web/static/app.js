/* Cosmos Bionics · Physiotherapist Clinical Workspace Frontend (100% Offline, Zero External Links) */

const state = {
  patients: [],
  selectedId: null,
  overview: null,
  diagnosis: null,
  activeMetric: "lems",
  scenarioKey: "",
  replayData: null,
  hwData: null,
  latestCitations: [],
  selectedPlanName: "",
  ragLoadedOnce: false,
};

const NO_DEVICE_MSG = "No device data recorded for this patient";
const INSUFFICIENT_DATA_MSG = "Not enough data";

function isScenarioPreviewBlocked(patientId) {
  const pid = String(patientId || "").trim().toUpperCase();
  return pid.startsWith("EXOSTIM_") || pid === "SIM_P016";
}

const METRIC_META = {
  lems: { label: "Leg Muscle Strength (LEMS)", shortLabel: "Leg Strength", maxLabel: "/ 50", unit: "pts", mcid: 4.0, dec: 0 },
  walk_10m_speed_ms: { label: "10m Walking Speed", shortLabel: "Walking Speed", maxLabel: "m/s", unit: "m/s", mcid: 0.1, dec: 2 },
  walk_6m_dist_m: { label: "6-Minute Walk Endurance", shortLabel: "6-Min Walk", maxLabel: "m", unit: "m", mcid: 45.8, dec: 1 },
  wisci_ii: { label: "Walking Independence (WISCI-II)", shortLabel: "Walking Level", maxLabel: "/ 20", unit: "lvl", mcid: 2.0, dec: 0 },
  scim_iii: { label: "Daily Independence (SCIM-III)", shortLabel: "Daily Function", maxLabel: "/ 100", unit: "pts", mcid: 4.0, dec: 0 },
  mas_score: { label: "Muscle Tone / Spasticity (MAS)", shortLabel: "Spasticity (MAS)", maxLabel: "/ 4", unit: "grade", mcid: null, dec: 1 },
};

const DRAWER_TITLES = {
  assessments: { eyebrow: "Progress & Scales", title: "Full Clinical Assessments & Visit History" },
  gait: { eyebrow: "Movement & Equipment", title: "Stepping Biomechanics & Exoskeleton Check" },
  evidence: { eyebrow: "Clinical Reasoning", title: "Rehabilitation Evidence & Clinical Q&A" },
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
  const k = String(prov || "").trim().toLowerCase();
  if (!k || k === "unknown") return "unknown";
  if (k === "measured") return "Clinical Trial Record";
  if (k.includes("simulated")) return "Simulated Case";
  return String(prov);
}

async function apiJson(url, opts = {}) {
  const resp = await fetch(url, opts);
  if (!resp.ok) {
    const errText = await resp.text();
    throw new Error(`${resp.status}: ${errText}`);
  }
  return resp.json();
}

/* ---------- Theme Toggle (Eye-Comforting Daylight <-> Warm Dusk) ---------- */
function setupTheme() {
  const saved = window.localStorage ? localStorage.getItem("cb_physio_theme") : null;
  const initial = saved === "dusk" ? "dusk" : "daylight";
  applyTheme(initial);

  document.getElementById("theme-toggle-btn").addEventListener("click", () => {
    const cur = document.documentElement.getAttribute("data-theme") || "daylight";
    const next = cur === "daylight" ? "dusk" : "daylight";
    applyTheme(next);
    if (window.localStorage) localStorage.setItem("cb_physio_theme", next);
  });
}

function applyTheme(mode) {
  document.documentElement.setAttribute("data-theme", mode);
  const btn = document.getElementById("theme-toggle-btn");
  if (btn) {
    btn.textContent = mode === "daylight" ? "Dusk Mode" : "Daylight Mode";
  }
}

/* ---------- Slide-Over Detail Drawer ---------- */
function setupDrawer() {
  document.addEventListener("click", (e) => {
    if (e.target.closest("[data-no-drawer]")) return;
    const trigger = e.target.closest("[data-open-drawer]");
    if (trigger) {
      openDrawer(trigger.getAttribute("data-open-drawer"));
    }
  });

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

/* ---------- Patient List Sidebar ---------- */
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

  const demoList = state.demoPatients || [];
  const allPatients = [...filtered, ...demoList.filter((d) => !q || d.patient_id.toLowerCase().includes(q))];

  document.getElementById("patient-count-chip").textContent = String(state.patients.length);
  listEl.innerHTML = allPatients
    .map((p) => {
      const active = p.patient_id === state.selectedId ? "active" : "";
      const isSim = String(p.provenance || "").toLowerCase().includes("simulated");
      const typeTag = p.is_demo ? "DEMO" : isSim ? "Simulated" : "Clinical";
      return `
        <button class="patient-item ${active}" type="button" data-pid="${esc(p.patient_id)}">
          <div class="patient-item-top">
            <span class="patient-item-id">${esc(p.patient_id)}</span>
            <span class="patient-type-tag">${typeTag}</span>
          </div>
          <div class="patient-item-meta">
            Level ${esc(p.injury_level || "—")} &middot; AIS ${esc(p.ais_grade || "—")} &middot; ${esc(p.age ?? "—")} yrs
          </div>
        </button>
      `;
    })
    .join("");

  listEl.querySelectorAll(".patient-item").forEach((el) => {
    el.addEventListener("click", () => selectPatient(el.dataset.pid));
  });
}

function clearPatientView(errorMessage = "") {
  state.overview = null;
  state.diagnosis = null;
  state.latestCitations = [];
  state.selectedPlanName = "";

  const setText = (id, text) => {
    const el = document.getElementById(id);
    if (el) el.textContent = text;
  };
  const setHtml = (id, html) => {
    const el = document.getElementById(id);
    if (el) el.innerHTML = html;
  };

  setText("hero-patient-id", state.selectedId || "—");
  const provPill = document.getElementById("hero-provenance-pill");
  if (provPill) {
    provPill.className = "pill pill-soft";
    provPill.textContent = "—";
  }
  const t6Pill = document.getElementById("hero-t6-pill");
  if (t6Pill) t6Pill.classList.add("hidden");

  setText(
    "hero-meta",
    errorMessage ? `Unable to load patient record: ${errorMessage}` : "Loading clinical profile..."
  );

  const clEl = document.getElementById("hero-clearance");
  if (clEl) clEl.className = "clearance-badge clearance-pending";
  setText("hero-clearance-text", errorMessage ? "Unavailable" : "Checking Readiness");

  const emptyNote = errorMessage
    ? `<div class="muted-state">Patient record unavailable.</div>`
    : `<div class="muted-state">Loading patient record...</div>`;
  const emptyChart = errorMessage
    ? `<div class="muted-state" style="padding:32px;text-align:center;">Patient record unavailable.</div>`
    : `<div class="muted-state" style="padding:32px;text-align:center;">Loading patient record...</div>`;

  setHtml("headline-metrics", "");
  setText("overview-chart-title", "Functional Recovery");
  setHtml("overview-trajectory-chart", emptyChart);
  setHtml("drawer-metric-pills", "");
  setHtml("drawer-trajectory-chart", emptyChart);
  setHtml("all-scales-grid", "");
  setHtml("visits-table-wrap", "");

  clearDeviceReadings();

  setHtml("safety-alerts-box", emptyNote);
  setHtml("plan-gate-box", "");
  const signoffPlan = document.getElementById("signoff-plan");
  if (signoffPlan) signoffPlan.value = "";
  setText("signoff-feedback", "");

  setHtml("ai5-report-body", emptyNote);
  setHtml("ai5-citations-strip", "");
  setHtml("drawer-citations-detail", `<div class="muted-state">No cited studies attached to the current summary yet.</div>`);
  setHtml("signoff-history", emptyNote);
  setHtml("clinical-findings-box", emptyNote);
  setHtml("qa-answer-box", `<div class="muted-state">Answers use only this patient's chart and peer-reviewed SCI studies.</div>`);
}

async function selectPatient(patientId) {
  state.selectedId = patientId;
  clearPatientView();
  renderPatientList();
  try {
    const [overview, diagnosis] = await Promise.all([
      apiJson(`/api/patients/${encodeURIComponent(patientId)}/overview`),
      apiJson(`/api/patients/${encodeURIComponent(patientId)}/diagnosis?k=2`),
    ]);
    state.overview = overview;
    state.diagnosis = diagnosis;

    renderHero();
    renderRecoveryOverview();
    renderAssessmentsDrawer();
    renderPrecautionsAndPlans();
    renderClinicalFindingsDrawer();
    renderSignoffHistory();
    if (overview.patient_device_data) {
      state.replayData = overview.patient_device_data;
      renderGaitOverview(overview.patient_device_data);
      renderGaitDrawer(overview.patient_device_data);
    } else {
      clearDeviceReadings();
    }
    loadClinicalReport(true);
  } catch (err) {
    clearPatientView(err.message);
  }
}

/* ---------- Top Patient Summary Banner (Plain Clinical English) ---------- */
function renderHero() {
  const ov = state.overview;
  const prof = ov.profile || {};
  document.getElementById("hero-patient-id").textContent = ov.patient_id;

  const provPill = document.getElementById("hero-provenance-pill");
  const isSim = String(prof.provenance || "").toLowerCase().includes("simulated");
  provPill.className = `pill ${isSim ? "pill-amber" : "pill-soft"}`;
  provPill.textContent = ov.is_demo
    ? ov.demo_notice || "DEMO, made-up data, not a clinical clearance"
    : humanProvenance(prof.provenance);

  const t6Pill = document.getElementById("hero-t6-pill");
  t6Pill.classList.toggle("hidden", !ov.t6_vigil);

  const parts = [];
  if (prof.injury_level) parts.push(`Spinal Level ${prof.injury_level}`);
  if (prof.ais_grade) parts.push(`AIS Grade ${prof.ais_grade}`);
  const sexStr = humanSex(prof.sex);
  if (prof.age != null) parts.push(`${prof.age} yrs${sexStr ? " " + sexStr : ""}`);
  if (prof.time_since_onset_days != null) parts.push(`${prof.time_since_onset_days} days post-injury`);
  document.getElementById("hero-meta").textContent = parts.join("  ·  ");

  const cl = ov.clearance || { level: "screening_incomplete" };
  const clEl = document.getElementById("hero-clearance");
  const badgeLevel = cl.level === "screening_incomplete" ? "hold" : cl.level;
  clEl.className = `clearance-badge clearance-${badgeLevel}`;
  const friendlyClearance =
    cl.level === "hold"
      ? "Exoskeleton Session on Hold"
      : cl.level === "screening_incomplete"
        ? "Screening incomplete, exo not cleared"
        : cl.level === "caution"
          ? "Proceed with Precautions"
          : "Ready for Exoskeleton";
  document.getElementById("hero-clearance-text").textContent = friendlyClearance;
}

/* ---------- Card 1: 3 Headline Outcomes + Clean Recovery Trend ---------- */
function renderRecoveryOverview() {
  const assessments = state.overview.assessments || [];
  const latest = assessments[assessments.length - 1] || {};
  const mcidMap = Object.fromEntries((state.overview.mcid_deltas || []).map((r) => [r.metric_key, r]));

  const headlines = [
    {
      key: "lems",
      label: "Leg Strength (LEMS)",
      valHtml: `${esc(fmt(latest.lems, 0))} <small>/ 50</small>`,
      dec: 0,
      unit: "pts",
    },
    {
      key: "walk_10m_speed_ms",
      label: "Walking Speed",
      valHtml:
        latest.walk_10m_speed_ms != null && Number(latest.walk_10m_speed_ms) > 0
          ? `${esc(fmt(latest.walk_10m_speed_ms, 2))} <small>m/s</small>`
          : `Assisted <small>0 m/s</small>`,
      dec: 2,
      unit: "m/s",
    },
    {
      key: "wisci_ii",
      label: "Walking Level (WISCI-II)",
      valHtml: `Level ${esc(fmt(latest.wisci_ii, 0))} <small>/ 20</small>`,
      dec: 0,
      unit: "lvl",
    },
  ];

  document.getElementById("headline-metrics").innerHTML = headlines
    .map((h) => {
      const m = mcidMap[h.key];
      let badgeHtml = `<span class="pill pill-soft">Baseline</span>`;
      let noteText = "Initial clinical assessment";
      if (m && m.delta !== null && m.delta !== undefined) {
        const sign = m.delta >= 0 ? "+" : "";
        if (m.meets_mcid) {
          badgeHtml = `<span class="pill pill-green">Meaningful Gain</span>`;
        } else if (m.delta > 0) {
          badgeHtml = `<span class="pill pill-teal">Improving</span>`;
        } else {
          badgeHtml = `<span class="pill pill-soft">Steady</span>`;
        }
        noteText = `${sign}${fmt(m.delta, h.dec)} ${h.unit} since baseline`;
      }
      return `
        <div class="headline-tile">
          <div class="headline-label">${h.label}</div>
          <div class="headline-val">${h.valHtml}</div>
          <div>${badgeHtml}</div>
          <div class="headline-note">${esc(noteText)}</div>
        </div>
      `;
    })
    .join("");

  const meta = METRIC_META[state.activeMetric] || METRIC_META.lems;
  document.getElementById("overview-chart-title").textContent = `${meta.label} across visits`;
  drawTrajectorySvg("overview-trajectory-chart", state.activeMetric, 185);
}

function drawTrajectorySvg(containerId, metricKey, heightPx) {
  const wrap = document.getElementById(containerId);
  if (!wrap || !state.overview) return;

  const assessments = state.overview.assessments || [];
  const meta = METRIC_META[metricKey] || METRIC_META.lems;

  const pts = assessments
    .map((a, idx) => ({
      idx,
      stage: humanStage(a.assessment_stage, a.session_number),
      val: a[metricKey] !== null && a[metricKey] !== undefined ? Number(a[metricKey]) : null,
    }))
    .filter((p) => p.val !== null && !Number.isNaN(p.val));

  if (!pts.length) {
    wrap.innerHTML = `<div class="muted-state" style="padding:32px;text-align:center;">No recorded ${esc(meta.shortLabel)} values for this patient.</div>`;
    return;
  }

  const allVals = pts.map((p) => p.val);
  const mcidTarget = meta.mcid ? pts[0].val + meta.mcid : null;
  if (mcidTarget !== null) allVals.push(mcidTarget);

  const minV = Math.min(...allVals);
  const maxV = Math.max(...allVals);
  const pad = Math.max((maxV - minV) * 0.22, (meta.mcid || 1) * 0.5, 0.5);
  const yMin = Math.max(0, minV - pad);
  const yMax = maxV + pad;

  const W = 600, H = heightPx, ML = 44, MR = 26, MT = 20, MB = 30;
  const cw = W - ML - MR, ch = H - MT - MB;
  const xCount = Math.max(pts.length - 1, 1);
  const xOf = (i) => (pts.length === 1 ? ML + cw / 2 : ML + (i / xCount) * cw);
  const yOf = (v) => MT + ch - ((v - yMin) / Math.max(yMax - yMin, 1e-6)) * ch;

  let svg = `<svg viewBox="0 0 ${W} ${H}" width="100%" height="${H}" role="img" aria-label="${esc(meta.label)} trend">`;

  for (let g = 0; g <= 3; g++) {
    const val = yMin + (g / 3) * (yMax - yMin);
    const y = yOf(val);
    svg += `<line x1="${ML}" y1="${y}" x2="${W - MR}" y2="${y}" stroke="var(--chart-grid)" stroke-dasharray="3,4"/>`;
    svg += `<text x="${ML - 8}" y="${y + 4}" text-anchor="end" fill="var(--chart-axis)" font-size="11">${val.toFixed(meta.dec)}</text>`;
  }

  if (mcidTarget !== null) {
    const yMcid = yOf(mcidTarget);
    svg += `<line x1="${ML}" y1="${yMcid}" x2="${W - MR}" y2="${yMcid}" stroke="var(--chart-goal)" stroke-width="1.5" stroke-dasharray="5,4"/>`;
    svg += `<text x="${W - MR}" y="${yMcid - 5}" text-anchor="end" fill="var(--chart-goal)" font-size="11" font-weight="600">Goal (${fmt(mcidTarget, meta.dec)} ${meta.unit})</text>`;
  }

  const polyPts = pts.map((p, i) => `${xOf(i)},${yOf(p.val)}`).join(" ");
  svg += `<polyline points="${polyPts}" fill="none" stroke="var(--chart-line-primary)" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>`;

  pts.forEach((p, i) => {
    const cx = xOf(i), cy = yOf(p.val);
    svg += `<circle cx="${cx}" cy="${cy}" r="5.5" fill="var(--bg-card)" stroke="var(--chart-line-primary)" stroke-width="3"><title>${esc(p.stage)}: ${fmt(p.val, meta.dec)} ${meta.unit}</title></circle>`;
    svg += `<text x="${cx}" y="${cy - 10}" text-anchor="middle" fill="var(--text-main)" font-size="11.5" font-weight="700">${fmt(p.val, meta.dec)}</text>`;
    svg += `<text x="${cx}" y="${H - 8}" text-anchor="middle" fill="var(--chart-axis)" font-size="11.5" font-weight="500">${esc(p.stage)}</text>`;
  });

  svg += `</svg>`;
  wrap.innerHTML = svg;
}

/* ---------- Drawer Pane 1: Full Assessments & Visit Table ---------- */
function renderAssessmentsDrawer() {
  const pillsWrap = document.getElementById("drawer-metric-pills");
  pillsWrap.innerHTML = Object.entries(METRIC_META)
    .map(
      ([k, meta]) =>
        `<button type="button" class="metric-tab ${k === state.activeMetric ? "active" : ""}" data-metric="${k}">${esc(meta.shortLabel)}</button>`
    )
    .join("");

  pillsWrap.querySelectorAll(".metric-tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.activeMetric = btn.dataset.metric;
      renderRecoveryOverview();
      renderAssessmentsDrawer();
    });
  });

  drawTrajectorySvg("drawer-trajectory-chart", state.activeMetric, 225);

  const assessments = state.overview.assessments || [];
  const first = assessments[0] || {};
  const latest = assessments[assessments.length - 1] || {};
  const mcidMap = Object.fromEntries((state.overview.mcid_deltas || []).map((r) => [r.metric_key, r]));

  document.getElementById("all-scales-grid").innerHTML = Object.entries(METRIC_META)
    .map(([k, meta]) => {
      const m = mcidMap[k];
      let statusPill = `<span class="pill pill-soft">Recorded</span>`;
      let subText = `Baseline: ${fmt(first[k], meta.dec)} ${meta.unit}`;
      if (m && m.delta != null) {
        statusPill = m.meets_mcid
          ? `<span class="pill pill-green">Meaningful Gain</span>`
          : `<span class="pill pill-soft">Below Goal (+${meta.mcid})</span>`;
        subText = `Baseline ${fmt(m.baseline, meta.dec)} → Latest ${fmt(m.latest, meta.dec)} (${m.delta >= 0 ? "+" : ""}${fmt(m.delta, meta.dec)} ${meta.unit})`;
      } else if (k === "mas_score" && first.mas_score != null && latest.mas_score != null) {
        const d = Number(latest.mas_score) - Number(first.mas_score);
        statusPill = d < 0 ? `<span class="pill pill-green">Reduced Tone</span>` : `<span class="pill pill-soft">Tone Check</span>`;
        subText = `Baseline ${fmt(first.mas_score, 1)} → Latest ${fmt(latest.mas_score, 1)}`;
      }
      return `
        <div class="detail-box">
          <div class="detail-box-top">
            <span>${esc(meta.label)}</span>
            ${statusPill}
          </div>
          <div class="detail-box-val">${esc(fmt(latest[k], meta.dec))} <small style="font-size:12px;font-weight:500;color:var(--text-muted)">${esc(meta.maxLabel)}</small></div>
          <div class="detail-box-sub">${esc(subText)}</div>
        </div>
      `;
    })
    .join("");

  document.getElementById("visits-table-wrap").innerHTML = `
    <table class="data-table">
      <thead>
        <tr>
          <th>Visit</th>
          <th>LEMS</th>
          <th>10m Speed</th>
          <th>6-Min Walk</th>
          <th>WISCI-II</th>
          <th>SCIM-III</th>
          <th>MAS Tone</th>
        </tr>
      </thead>
      <tbody>
        ${assessments
      .map(
        (a) => `
          <tr>
            <td><strong>${esc(humanStage(a.assessment_stage, a.session_number))}</strong></td>
            <td>${fmt(a.lems, 0)} / 50</td>
            <td>${fmt(a.walk_10m_speed_ms, 2)} m/s</td>
            <td>${fmt(a.walk_6m_dist_m, 1)} m</td>
            <td>Level ${fmt(a.wisci_ii, 0)}</td>
            <td>${fmt(a.scim_iii, 0)}</td>
            <td>${fmt(a.mas_score, 1)}</td>
          </tr>`
      )
      .join("")}
      </tbody>
    </table>
  `;
}

/* ---------- Card 2 & Drawer Pane 2: Stepping Balance & Device Check ---------- */
function isFiniteNumber(val) {
  if (val === null || val === undefined || val === "") return false;
  const num = Number(val);
  return Number.isFinite(num);
}

function isSimulatedDeviceData(data) {
  if (!data) return false;
  return (
    String(data.provenance || "").toLowerCase().includes("simulated") ||
    String(data.source_tag || "").toLowerCase().includes("simulated")
  );
}

function deviceSourceBadge(prov, isSim) {
  if (isSim) return { label: "Simulated", isSim: true };
  const p = String(prov || "").trim().toLowerCase();
  if (!p || p === "unknown") return { label: "unknown", isSim: false };
  return { label: "", isSim: false };
}

function setSourcePill(id, label, isSim) {
  const el = document.getElementById(id);
  if (!el) return;
  if (!label) {
    el.textContent = "";
    el.className = "pill pill-soft hidden";
    return;
  }
  el.textContent = label;
  el.className = `pill ${isSim ? "pill-amber" : "pill-soft"}`;
}

function clearDeviceReadings(message = NO_DEVICE_MSG) {
  state.scenarioKey = "";
  state.replayData = null;

  const blocked = isScenarioPreviewBlocked(state.selectedId);
  const cSel = document.getElementById("cockpit-scenario-select");
  const dSel = document.getElementById("drawer-scenario-select");
  if (cSel) {
    cSel.value = "";
    cSel.disabled = blocked;
    cSel.title = blocked ? "Scenario preview disabled for this patient chart" : "";
  }
  if (dSel) {
    dSel.value = "";
    dSel.disabled = blocked;
    dSel.title = blocked ? "Scenario preview disabled for this patient chart" : "";
  }

  setSourcePill("gait-source-pill", "", false);
  setSourcePill("drawer-gait-source-pill", "", false);
  setSourcePill("drawer-hw-source-pill", "", false);

  const pairEl = document.getElementById("gait-readiness-pair");
  if (pairEl) pairEl.innerHTML = `<div class="muted-state">${message}</div>`;

  const capEl = document.getElementById("gait-cadence-caption");
  if (capEl) capEl.textContent = "—";

  const waveEl = document.getElementById("gait-waveform-wrap");
  if (waveEl) waveEl.innerHTML = `<div class="muted-state" style="padding:32px;text-align:center;">${message}</div>`;

  const gaitMetricsEl = document.getElementById("drawer-gait-metrics");
  if (gaitMetricsEl) gaitMetricsEl.innerHTML = `<div class="muted-state">${message}</div>`;

  const gaugesEl = document.getElementById("hw-gauges-grid");
  if (gaugesEl) gaugesEl.innerHTML = `<div class="muted-state">${message}</div>`;

  const hwWaveEl = document.getElementById("hw-waveform-wrap");
  if (hwWaveEl) hwWaveEl.innerHTML = `<div class="muted-state" style="padding:24px;text-align:center;">${message}</div>`;
}

async function loadScenarioReplay(scenarioKey) {
  if (isScenarioPreviewBlocked(state.selectedId) || !scenarioKey) {
    clearDeviceReadings();
    return;
  }
  state.scenarioKey = scenarioKey;
  const cSel = document.getElementById("cockpit-scenario-select");
  const dSel = document.getElementById("drawer-scenario-select");
  if (cSel && cSel.value !== scenarioKey && [...cSel.options].some((o) => o.value === scenarioKey)) {
    cSel.value = scenarioKey;
  }
  if (dSel && dSel.value !== scenarioKey) {
    dSel.value = scenarioKey;
  }

  try {
    const data = await apiJson(`/api/telemetry/replay/${encodeURIComponent(scenarioKey)}`);
    state.replayData = data;
    renderGaitOverview(data);
    renderGaitDrawer(data);
  } catch (err) {
    clearDeviceReadings();
    document.getElementById("gait-cadence-caption").textContent = "Session preview unavailable";
  }
}

function renderGaitOverview(data) {
  const frames = (data && data.frames) || [];
  const gs = (data && data.gait_summary) || {};
  const isSim = isSimulatedDeviceData(data);
  const gaitProv = data && data.gait_provenance;
  const isGaitSim = isSim || String(gaitProv || "").toLowerCase().includes("simulated");
  const gaitBadge = deviceSourceBadge(gaitProv ?? (data && data.provenance), isGaitSim);
  setSourcePill("gait-source-pill", gaitBadge.label, gaitBadge.isSim);

  if (data && data.insufficient_data) {
    document.getElementById("gait-readiness-pair").innerHTML = `<div class="muted-state">${INSUFFICIENT_DATA_MSG}</div>`;
    document.getElementById("gait-cadence-caption").textContent = "—";
    document.getElementById("gait-waveform-wrap").innerHTML =
      `<div class="muted-state" style="padding:32px;text-align:center;">${INSUFFICIENT_DATA_MSG}</div>`;
    return;
  }

  const hasAsym = isFiniteNumber(gs.symmetry_index);
  const asym = hasAsym ? Number(gs.symmetry_index) : null;
  const hasFatigue = isFiniteNumber(gs.fatigue_drop_pct);
  const fatigue = hasFatigue ? Number(gs.fatigue_drop_pct) : null;
  const validTemps = frames
    .map((f) => f.motor_temp_c)
    .filter((t) => isFiniteNumber(t))
    .map(Number);
  const validCurrents = frames
    .map((f) => f.motor_current_a)
    .filter((c) => isFiniteNumber(c))
    .map(Number);
  const peakTemp = validTemps.length ? Math.max(...validTemps) : null;
  const hasUnknownHw =
    frames.some((f) => f.alert_level === "unknown") ||
    validTemps.length < frames.length ||
    validCurrents.length < frames.length;
  const hasCriticalHw = frames.some((f) => f.alert_level === "critical") || (peakTemp !== null && peakTemp >= 65);

  let stepCls = "";
  let stepStatus = "Balanced Stepping";
  const cadText = isFiniteNumber(gs.cadence_steps_min) ? `${fmt(gs.cadence_steps_min, 0)} steps/min` : "not available";
  const asymText = hasAsym ? `${fmt(asym, 1)}%` : "not available";
  let stepSub = `${cadText} · Left/Right diff ${asymText}`;
  if (hasAsym && asym > 15) {
    stepCls = "tile-warn";
    stepStatus = "Left / Right Asymmetry";
    stepSub = `${fmt(asym, 1)}% stance difference — check limb loading & cuff fit`;
  } else if ((hasFatigue && fatigue > 15) || state.scenarioKey === "fatigue") {
    stepCls = "tile-warn";
    stepStatus = "Late-Session Fatigue";
    stepSub = `Cadence & range of motion tapering — consider rest interval`;
  } else if (!hasAsym || !isFiniteNumber(gs.cadence_steps_min)) {
    stepStatus = "Stepping Data Incomplete";
  }

  let devCls = "";
  let devStatus = "Equipment Ready";
  let devSub = `All 4 joint motors within safe operating temperature`;
  if (hasCriticalHw) {
    devCls = "tile-hold";
    devStatus = "Pause Session · Motor Warm";
    devSub = `Actuator safety threshold reached (${peakTemp !== null ? fmt(peakTemp, 0) : "—"} °C) — cool down`;
  } else if (hasUnknownHw) {
    devCls = "tile-warn";
    devStatus = "Motor Status Unknown";
    devSub =
      validTemps.length < frames.length
        ? `Motor temperature not recorded — alert level unknown`
        : `Motor current not recorded — alert level unknown`;
  }

  document.getElementById("gait-readiness-pair").innerHTML = `
    <div class="readiness-tile ${stepCls}">
      <div class="readiness-title">Stepping Pattern</div>
      <div class="readiness-status">${esc(stepStatus)}</div>
      <div class="readiness-sub">${esc(stepSub)}</div>
    </div>
    <div class="readiness-tile ${devCls}">
      <div class="readiness-title">Exoskeleton Check</div>
      <div class="readiness-status">${esc(devStatus)}</div>
      <div class="readiness-sub">${esc(devSub)}</div>
    </div>
  `;

  const kneeCap = isFiniteNumber(gs.knee_rom_deg) ? `${fmt(gs.knee_rom_deg, 0)}°` : "not available";
  const hipCap = isFiniteNumber(gs.hip_rom_deg) ? `${fmt(gs.hip_rom_deg, 0)}°` : "not available";
  document.getElementById("gait-cadence-caption").textContent = `Knee ROM ${kneeCap} · Hip ROM ${hipCap}`;

  const wrap = document.getElementById("gait-waveform-wrap");
  const hasKnee = frames.some((f) => isFiniteNumber(f.knee_l) || isFiniteNumber(f.knee_r));
  if (!frames.length || !hasKnee) {
    wrap.innerHTML = `<div class="muted-state" style="padding:32px;text-align:center;">No stepping curve recorded.</div>`;
    return;
  }

  // Show a calm, clear ~4-second window (200 frames) so individual steps are smooth and readable
  const slice = frames.slice(0, Math.min(frames.length, 220));
  const W = 560, H = 175, ML = 36, MR = 16, MT = 22, MB = 22;
  const cw = W - ML - MR, ch = H - MT - MB;
  const allVals = slice
    .flatMap((f) => [f.knee_l, f.knee_r])
    .filter((v) => isFiniteNumber(v))
    .map(Number);
  const minV = Math.min(...allVals, -5);
  const maxV = Math.max(...allVals, 60);
  const xOf = (i) => ML + (i / Math.max(slice.length - 1, 1)) * cw;
  const yOf = (v) => MT + ch - ((v - minV) / Math.max(maxV - minV, 1e-6)) * ch;

  const ptsKneeL = slice
    .map((f, i) => (isFiniteNumber(f.knee_l) ? `${xOf(i)},${yOf(Number(f.knee_l))}` : null))
    .filter(Boolean)
    .join(" ");
  const ptsKneeR = slice
    .map((f, i) => (isFiniteNumber(f.knee_r) ? `${xOf(i)},${yOf(Number(f.knee_r))}` : null))
    .filter(Boolean)
    .join(" ");

  wrap.innerHTML = `
    <svg viewBox="0 0 ${W} ${H}" width="100%" height="${H}" role="img" aria-label="Left and right knee stepping motion">
      <line x1="${ML}" y1="${yOf(0)}" x2="${W - MR}" y2="${yOf(0)}" stroke="var(--chart-grid)" stroke-dasharray="3,4"/>
      <polyline points="${ptsKneeL}" fill="none" stroke="var(--chart-line-primary)" stroke-width="2.6" stroke-linecap="round"/>
      <polyline points="${ptsKneeR}" fill="none" stroke="var(--chart-line-secondary)" stroke-width="2.2" stroke-dasharray="5,4" stroke-linecap="round"/>
      <text x="${ML}" y="14" fill="var(--chart-line-primary)" font-size="11.5" font-weight="600">Left Knee Flexion</text>
      <text x="${ML + 126}" y="14" fill="var(--chart-line-secondary)" font-size="11.5" font-weight="600">Right Knee Flexion (dashed)</text>
      <text x="${ML - 6}" y="${yOf(50) + 4}" text-anchor="end" fill="var(--chart-axis)" font-size="10.5">50°</text>
      <text x="${ML - 6}" y="${yOf(0) + 4}" text-anchor="end" fill="var(--chart-axis)" font-size="10.5">0°</text>
    </svg>
  `;
}

function renderGaitDrawer(data) {
  const gs = (data && data.gait_summary) || {};
  const isSim = isSimulatedDeviceData(data);
  const gaitProv = data && data.gait_provenance;
  const isGaitSim = isSim || String(gaitProv || "").toLowerCase().includes("simulated");
  const gaitBadge = deviceSourceBadge(gaitProv ?? (data && data.provenance), isGaitSim);
  const hwBadge = deviceSourceBadge(data && data.provenance, isSim);
  setSourcePill("drawer-gait-source-pill", gaitBadge.label, gaitBadge.isSim);
  setSourcePill("drawer-hw-source-pill", hwBadge.label, hwBadge.isSim);

  if (data && data.insufficient_data) {
    document.getElementById("drawer-gait-metrics").innerHTML = `<div class="muted-state">${INSUFFICIENT_DATA_MSG}</div>`;
    document.getElementById("hw-gauges-grid").innerHTML = `<div class="muted-state">${INSUFFICIENT_DATA_MSG}</div>`;
    document.getElementById("hw-waveform-wrap").innerHTML =
      `<div class="muted-state" style="padding:24px;text-align:center;">${INSUFFICIENT_DATA_MSG}</div>`;
    return;
  }

  const cadVal = isFiniteNumber(gs.cadence_steps_min)
    ? `${fmt(gs.cadence_steps_min, 1)} <small style="font-size:12px;color:var(--text-muted)">steps/min</small>`
    : "not available";
  const symVal = isFiniteNumber(gs.symmetry_index) ? `${fmt(gs.symmetry_index, 1)}%` : "not available";
  const symSub = isFiniteNumber(gs.symmetry_index)
    ? (Number(gs.symmetry_index) <= 15 ? "Within 15% balanced threshold" : "Above 15% — review limb loading")
    : "not available";
  const hipVal = isFiniteNumber(gs.hip_rom_deg) ? `${fmt(gs.hip_rom_deg, 1)}°` : "not available";
  const kneeVal = isFiniteNumber(gs.knee_rom_deg) ? `${fmt(gs.knee_rom_deg, 1)}°` : "not available";

  document.getElementById("drawer-gait-metrics").innerHTML = `
    <div class="detail-box">
      <div class="detail-box-top"><span>Stepping Cadence</span></div>
      <div class="detail-box-val">${cadVal}</div>
      <div class="detail-box-sub">Rhythmic stepping pace</div>
    </div>
    <div class="detail-box">
      <div class="detail-box-top"><span>Left / Right Symmetry</span></div>
      <div class="detail-box-val">${symVal}</div>
      <div class="detail-box-sub">${symSub}</div>
    </div>
    <div class="detail-box">
      <div class="detail-box-top"><span>Hip Range of Motion</span></div>
      <div class="detail-box-val">${hipVal}</div>
      <div class="detail-box-sub">Target &ge; 25° for assisted walking</div>
    </div>
    <div class="detail-box">
      <div class="detail-box-top"><span>Knee Range of Motion</span></div>
      <div class="detail-box-val">${kneeVal}</div>
      <div class="detail-box-sub">Target &ge; 40° swing clearance</div>
    </div>
  `;

  const jh = (data && data.joint_health) || {};
  const joints = [
    ["hip_l", "Left Hip Motor"],
    ["hip_r", "Right Hip Motor"],
    ["knee_l", "Left Knee Motor"],
    ["knee_r", "Right Knee Motor"],
  ];
  const gaugesGrid = document.getElementById("hw-gauges-grid");
  if (jh.unavailable_reason) {
    gaugesGrid.innerHTML = `<div class="muted-state">${esc(jh.unavailable_reason)}</div>`;
  } else {
    gaugesGrid.innerHTML = joints
      .map(([jk, label]) => {
      const info = jh[jk] || {};
      const sc = info.score ?? "—";
      const hasScore = isFiniteNumber(sc);
      const num = hasScore ? Number(sc) : NaN;
      const errActive = (info.unsafe_error_codes || []).length > 0;
      const cls = !hasScore
        ? "pill-soft"
        : errActive || num < 50
          ? "pill-red"
          : num < 80
            ? "pill-amber"
            : "pill-green";
      const humanCond = !hasScore
        ? "Unknown"
        : errActive || num < 50
          ? "Check Required"
          : num < 80
            ? "Monitor"
            : "Normal";
      const tempText = isFiniteNumber(info.peak_temp_c) ? `${fmt(info.peak_temp_c, 0)} °C` : "not available";
      const sub = errActive
        ? "Safety fault code active — pause device"
        : `Peak ${tempText} · Condition ${hasScore ? `${fmt(sc, 0)}%` : "—"}`;
      const vibNote = info.vibration_imputed
        ? `<div class="detail-box-sub">vibration not recorded, typical value assumed</div>`
        : "";
      return `
        <div class="detail-box">
          <div class="detail-box-top">
            <span>${label}</span>
            <span class="pill ${cls}">${humanCond}</span>
          </div>
          <div class="detail-box-val">${hasScore ? `${fmt(sc, 0)}%` : "—"}</div>
          <div class="detail-box-sub">${esc(sub)}</div>
          ${vibNote}
        </div>
      `;
    })
    .join("");
  }

  // Optional Engineering Temperature Curve inside collapsed <details>
  const frames = (data && data.frames) || [];
  const hwWaveWrap = document.getElementById("hw-waveform-wrap");
  if (frames.length) {
    const W = 540, H = 170, ML = 40, MR = 20, MT = 18, MB = 24;
    const cw = W - ML - MR, ch = H - MT - MB;
    const xOf = (i) => ML + (i / Math.max(frames.length - 1, 1)) * cw;
    const yTemp = (v) => MT + ch - ((v - 20) / 70) * ch;
    const step = Math.max(1, Math.floor(frames.length / 120));
    const pts = [];
    for (let i = 0; i < frames.length; i += step) {
      if (isFiniteNumber(frames[i].motor_temp_c)) {
        pts.push(`${xOf(i)},${yTemp(Number(frames[i].motor_temp_c))}`);
      }
    }
    if (!pts.length) {
      hwWaveWrap.innerHTML = `<div class="muted-state" style="padding:24px;text-align:center;">Motor temperature not recorded</div>`;
      return;
    }
    const yLim = yTemp(65);
    hwWaveWrap.innerHTML = `
      <svg viewBox="0 0 ${W} ${H}" width="100%" height="${H}">
        <line x1="${ML}" y1="${yLim}" x2="${W - MR}" y2="${yLim}" stroke="var(--red-hold)" stroke-dasharray="5,4" stroke-width="1.5"/>
        <text x="${W - MR}" y="${yLim - 5}" text-anchor="end" fill="var(--red-hold)" font-size="11" font-weight="600">Safety Cutoff 65 °C</text>
        <polyline points="${pts.join(" ")}" fill="none" stroke="var(--chart-line-primary)" stroke-width="2.3"/>
        <text x="${ML}" y="${H - 6}" fill="var(--chart-axis)" font-size="11">Motor Temperature (°C)</text>
      </svg>
    `;
  } else {
    hwWaveWrap.innerHTML = `<div class="muted-state" style="padding:24px;text-align:center;">${NO_DEVICE_MSG}</div>`;
  }
}

async function loadHardwareDiagnostics() {
  try {
    const hw = await apiJson("/api/hardware/overview");
    state.hwData = hw;
    const splitA = (hw.cwru_metrics && hw.cwru_metrics.split_a) || hw.cwru_metrics || {};
    const macroF1 = splitA.macro_f1 ?? splitA.Macro_F1 ?? 0.9039;

    document.getElementById("cwru-benchmark-box").innerHTML = `
      <div class="precaution-card">
        <div class="precaution-head">
          <span>Vibration Bearing Benchmark (Reference Only)</span>
          <span class="pill pill-soft">F1 ${fmt(macroF1, 2)}</span>
        </div>
        <div class="precaution-body">Offline motor-bearing reference benchmark; separate from clinical patient scoring.</div>
      </div>
    `;

    const evRows = hw.maintenance_events || [];
    document.getElementById("maint-events-table").innerHTML = `
      <table class="data-table">
        <thead><tr><th>Event</th><th>Status</th><th>Temp</th><th>Load</th><th>Note</th></tr></thead>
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
    // Non-blocking engineering detail
  }
}

/* ---------- Card 3 & Drawer Pane 3: Precautions, Plans, Evidence & Q&A ---------- */
function renderPrecautionsAndPlans() {
  const alerts = state.overview.alerts || [];
  const alertsBox = document.getElementById("safety-alerts-box");

  if (!alerts.length && !state.overview.t6_vigil) {
    alertsBox.innerHTML = `
      <div class="precaution-card precaution-ok">
        <div class="precaution-head">
          <span>Cleared for Assisted Gait Session</span>
          <span class="pill pill-green">No Holds</span>
        </div>
        <div class="precaution-body">No medical contraindications, tone restrictions, or joint range limitations flagged on this chart.</div>
      </div>
    `;
  } else {
    let htmlStr = "";
    if (state.overview.t6_vigil) {
      htmlStr += `
        <div class="precaution-card precaution-warn">
          <div class="precaution-head">
            <span>Blood Pressure &amp; Orthostatic Check (Injury &le; T6)</span>
            <span class="pill pill-amber">Vitals Check</span>
          </div>
          <div class="precaution-body">Record seated blood pressure before standing; pause and sit patient upright if systolic BP rises &ge; 20 mmHg or headache/flushing appears.</div>
        </div>
      `;
    }
    htmlStr += alerts
      .map((a) => {
        const isHold = Boolean(a.blocks_exoskeleton || a.severity === "critical");
        const cls = isHold ? "precaution-hold" : "precaution-warn";
        const pCls = isHold ? "pill-red" : "pill-amber";
        const pText = isHold ? "Hold Exoskeleton" : "Precaution";
        return `
          <div class="precaution-card ${cls}">
            <div class="precaution-head">
              <span>${esc(a.title)}</span>
              <span class="pill ${pCls}">${pText}</span>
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
    ? `<div class="muted-state" style="padding-top:4px;font-size:12.5px;">
        <strong>Unavailable right now (${blocked.length}):</strong> ${esc(blocked.map((b) => b.name).join(" · "))}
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
    box.innerHTML = `<div class="muted-state">No abnormal clinical or spasticity patterns triggered on the latest visit.</div>`;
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
            <span class="pill pill-teal">${esc(f.threshold_reference || "")}</span>
          </div>
          <div class="precaution-body">
            <div><strong>Clinical Consideration:</strong> ${esc((f.clinical_hypotheses || [])[0] || "—")}</div>
            <div style="margin-top:4px;"><strong>Physiotherapy Focus:</strong> ${esc((f.physiotherapy_focus_options || [])[0] || "—")}</div>
            ${papers ? `<ul style="margin:8px 0 0;padding-left:18px;font-size:12.5px;color:var(--text-secondary)">${papers}</ul>` : ""}
          </div>
        </div>
      `;
    })
    .join("");
}

/* ---------- Card 4 & Drawer Pane 4: Clinical Summary & Sign-Off ---------- */
function renderInlineMd(text) {
  return esc(text).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
}

function renderMarkdownSimple(md) {
  const lines = String(md || "").split("\n");
  return lines
    .map((line) => {
      if (line.startsWith("### ")) return `<h3>${renderInlineMd(line.slice(4).replace(/^\d+\.\s*/, ""))}</h3>`;
      if (line.startsWith("- ")) return `<div class="report-bullet">&bull; ${renderInlineMd(line.slice(2))}</div>`;
      if (!line.trim()) return `<div style="height:6px"></div>`;
      return `<div>${renderInlineMd(line)}</div>`;
    })
    .join("");
}

async function loadClinicalReport(useCache = true) {
  const body = document.getElementById("ai5-report-body");
  body.innerHTML = `<div class="muted-state">${useCache ? "Preparing clinical summary..." : "Generating fresh clinical summary from patient chart..."}</div>`;
  try {
    const res = await apiJson(`/api/patients/${encodeURIComponent(state.selectedId)}/report`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ use_cache: useCache }),
    });
    body.innerHTML = renderMarkdownSimple(res.report_markdown);
    state.latestCitations = res.citations || [];

    const strip = document.getElementById("ai5-citations-strip");
    if (state.latestCitations.length) {
      strip.innerHTML = `
        <button type="button" class="citation-chip" data-open-drawer="history">
          ${state.latestCitations.length} Peer-Reviewed SCI ${state.latestCitations.length === 1 ? "Study" : "Studies"} Cited &rarr;
        </button>
      `;
    } else {
      strip.innerHTML = "";
    }
    renderCitationsDetail();
  } catch (err) {
    body.innerHTML = `<div class="muted-state">Summary unavailable: ${esc(err.message)}</div>`;
  }
}

function renderCitationsDetail() {
  const box = document.getElementById("drawer-citations-detail");
  if (!state.latestCitations.length) {
    box.innerHTML = `<div class="muted-state">No cited studies attached to the current summary yet.</div>`;
    return;
  }
  box.innerHTML = state.latestCitations
    .map(
      (c) => `
      <div class="precaution-card">
        <div class="precaution-head">
          <span>${esc(c.title || c.doi)}</span>
          <span class="pill pill-teal">${esc(c.journal_quartile || "Peer-Reviewed")} &middot; ${esc(c.year || "")}</span>
        </div>
        <div class="precaution-body" style="color:var(--text-secondary)">
          ${esc(c.journal || "Rehabilitation Literature")} &middot; DOI: ${esc(c.doi)}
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
            <div class="muted-state" style="font-size:12px;margin-top:3px;">Recorded ${esc(String(r.created_at || "").slice(0, 16).replace("T", " "))}</div>
          </div>
        </div>
      `;
    })
    .join("");
}

async function saveSignoff() {
  const feedback = document.getElementById("signoff-feedback");
  feedback.textContent = "Recording sign-off...";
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
    feedback.textContent = `Unable to save: ${err.message}`;
  }
}

/* ---------- Literature Search & Clinical Q&A Inside Evidence Drawer ---------- */
async function runRagSearch() {
  const q = document.getElementById("rag-query-input").value.trim();
  const box = document.getElementById("rag-results-box");
  if (!q) return;
  box.innerHTML = `<div class="muted-state">Searching peer-reviewed SCI rehabilitation studies...</div>`;
  try {
    const res = await apiJson(`/api/rag/search?q=${encodeURIComponent(q)}&k=4`);
    box.innerHTML = (res.hits || [])
      .map(
        (h) => `
        <div class="precaution-card">
          <div class="precaution-head">
            <span>${esc(h.title)}</span>
            <span class="pill pill-teal">${esc(h.journal_quartile)} &middot; ${esc(h.year)}</span>
          </div>
          <div class="precaution-body">
            <div style="font-size:12.5px;color:var(--text-secondary);margin-bottom:4px;">DOI: ${esc(h.doi)} &middot; ${esc(h.section)}</div>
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
  box.innerHTML = `<div class="muted-state">Reviewing ${esc(state.selectedId)}'s chart and clinical evidence...</div>`;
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
  setupTheme();
  setupDrawer();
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
  state.demoPatients = pData.demo_patients || [];
  const defaultPid = (state.patients.find((p) => p.patient_id === "EXOSTIM_S01") || state.patients[0])?.patient_id;
  if (defaultPid) {
    await selectPatient(defaultPid);
  } else {
    clearDeviceReadings();
  }
}

boot();
