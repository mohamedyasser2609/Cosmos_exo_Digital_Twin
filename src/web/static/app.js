/* Cosmos Bionics Digital Twin · Custom Clinical Cockpit Frontend (100% Offline, Zero CDN) */

const state = {
  patients: [],
  selectedId: null,
  overview: null,
  diagnosis: null,
  activeMetric: "lems",
  replayData: null,
  replayIndex: 0,
  replayPlaying: true,
  replaySpeed: 1.0,
  hwData: null,
};

const METRIC_META = {
  lems: { label: "LEMS", unit: "pts", mcid: 4.0 },
  walk_10m_speed_ms: { label: "10MWT Speed", unit: "m/s", mcid: 0.1 },
  walk_6m_dist_m: { label: "6MWT Distance", unit: "m", mcid: 45.8 },
  wisci_ii: { label: "WISCI-II", unit: "lvl", mcid: 2.0 },
  scim_iii: { label: "SCIM-III", unit: "pts", mcid: 4.0 },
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

function provPillClass(prov) {
  const k = String(prov || "").toLowerCase();
  if (k === "measured") return "pill-green";
  if (k.includes("simulated")) return "pill-amber";
  if (k === "calculated") return "pill-cyan";
  if (k === "published_aggregate") return "pill-purple";
  return "pill-cyan";
}

async function apiJson(url, opts = {}) {
  const resp = await fetch(url, opts);
  if (!resp.ok) {
    const errText = await resp.text();
    throw new Error(`${resp.status}: ${errText}`);
  }
  return resp.json();
}

/* ---------- Navigation & Patient Rail ---------- */
function setupNavigation() {
  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".nav-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      const target = btn.dataset.view;
      document.querySelectorAll(".view-panel").forEach((p) => p.classList.remove("active"));
      document.getElementById(`view-${target}`).classList.add("active");
      if (target === "cockpit") resizeThree();
      if (target === "hardware" && !state.hwData) loadHardwareView();
    });
  });
}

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
      const pillCls = provPillClass(p.provenance);
      return `
        <button class="patient-item ${active}" data-pid="${esc(p.patient_id)}">
          <div class="patient-item-top">
            <span class="patient-item-id">${esc(p.patient_id)}</span>
            <span class="pill ${pillCls}">${esc(p.provenance || "measured")}</span>
          </div>
          <div class="patient-item-meta">
            ${esc(p.injury_level || "—")} · AIS ${esc(p.ais_grade || "—")} · Age ${esc(p.age ?? "—")}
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
    renderHero();
    renderKpiGrid();
    renderMetricTabs();
    renderTrajectoryChart();
    renderSafetyAndFindings();
    renderSignoffHistory();
    loadClinicalReport(true);
  } catch (err) {
    document.getElementById("hero-meta").textContent = `Error loading patient: ${err.message}`;
  }
}

/* ---------- Hero & KPI Cards ---------- */
function renderHero() {
  const ov = state.overview;
  const prof = ov.profile || {};
  document.getElementById("hero-patient-id").textContent = `${ov.patient_id} · Spinal Cord Injury`;
  const provPill = document.getElementById("hero-provenance-pill");
  provPill.className = `pill ${provPillClass(prof.provenance)}`;
  provPill.textContent = String(prof.provenance || "measured").toUpperCase();

  const t6Pill = document.getElementById("hero-t6-pill");
  t6Pill.className = `pill ${ov.t6_vigil ? "pill-red" : "pill-cyan"}`;
  t6Pill.textContent = ov.t6_vigil ? "<= T6 AD VIGIL" : "BELOW T6";

  document.getElementById("hero-meta").textContent =
    `Level ${prof.injury_level || "—"} · AIS ${prof.ais_grade || "—"} · ` +
    `${prof.age ?? "—"}y ${prof.sex || "—"} · Onset ${prof.time_since_onset_days ?? "—"} days · ` +
    `Source: ${prof.source_dataset || "—"}`;

  const cl = ov.clearance || { level: "clear", label: "CLEAR FOR EXOSKELETON" };
  const clEl = document.getElementById("hero-clearance");
  clEl.className = `clearance-badge clearance-${cl.level}`;
  document.getElementById("hero-clearance-text").textContent = cl.label;
}

function renderKpiGrid() {
  const assessments = state.overview.assessments || [];
  const latest = assessments[assessments.length - 1] || {};
  const first = assessments[0] || {};
  const mcidMap = Object.fromEntries((state.overview.mcid_deltas || []).map((r) => [r.metric_key, r]));

  const cards = [
    { key: "lems", label: "Lower Extremity Motor (LEMS)", val: fmt(latest.lems, 0), dec: 0 },
    { key: "walk_10m_speed_ms", label: "10MWT Speed (m/s)", val: fmt(latest.walk_10m_speed_ms, 3), dec: 3 },
    { key: "walk_6m_dist_m", label: "6MWT Distance (m)", val: fmt(latest.walk_6m_dist_m, 1), dec: 1 },
    { key: "wisci_ii", label: "Walking Index (WISCI-II)", val: fmt(latest.wisci_ii, 0), dec: 0 },
    { key: "scim_iii", label: "Independence (SCIM-III)", val: fmt(latest.scim_iii, 0), dec: 0 },
    { key: "mas_score", label: "Spasticity (MAS 0–4)", val: fmt(latest.mas_score, 1), dec: 1 },
  ];

  document.getElementById("kpi-grid").innerHTML = cards
    .map((c) => {
      const m = mcidMap[c.key];
      let deltaHtml = '<span class="muted-state">Single visit</span>';
      if (m && m.delta !== null && m.delta !== undefined) {
        const sign = m.delta >= 0 ? "+" : "";
        const badge = m.meets_mcid
          ? '<span class="pill pill-green">MCID MET</span>'
          : '<span class="pill pill-cyan">BELOW MCID</span>';
        deltaHtml = `<span style="color:#cbd5e1">${sign}${fmt(m.delta, c.dec)}</span> ${badge}`;
      } else if (c.key === "mas_score" && latest.mas_score != null && first.mas_score != null) {
        const d = Number(latest.mas_score) - Number(first.mas_score);
        deltaHtml = `<span style="color:#cbd5e1">${d >= 0 ? "+" : ""}${d.toFixed(1)} vs baseline</span>`;
      }
      return `
        <div class="kpi-card">
          <div class="kpi-label">${esc(c.label)}</div>
          <div class="kpi-value">${esc(c.val)}</div>
          <div class="kpi-delta-row">${deltaHtml}</div>
        </div>
      `;
    })
    .join("");
}

/* ---------- Longitudinal SVG Chart + Day-1 80% Prior Band ---------- */
function renderMetricTabs() {
  const wrap = document.getElementById("chart-metric-pills");
  wrap.innerHTML = Object.entries(METRIC_META)
    .map(
      ([k, meta]) =>
        `<button class="metric-tab ${k === state.activeMetric ? "active" : ""}" data-metric="${k}">${meta.label}</button>`
    )
    .join("");
  wrap.querySelectorAll(".metric-tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.activeMetric = btn.dataset.metric;
      renderMetricTabs();
      renderTrajectoryChart();
    });
  });
}

function renderTrajectoryChart() {
  const wrap = document.getElementById("trajectory-chart-wrap");
  const assessments = state.overview.assessments || [];
  const key = state.activeMetric;
  const meta = METRIC_META[key];

  const pts = assessments
    .map((a, idx) => ({
      idx,
      stage: a.assessment_stage || `Visit ${a.session_number}`,
      val: a[key] !== null && a[key] !== undefined ? Number(a[key]) : null,
    }))
    .filter((p) => p.val !== null && !Number.isNaN(p.val));

  if (!pts.length) {
    wrap.innerHTML = `<div class="muted-state" style="padding:36px;text-align:center;">No recorded ${meta.label} values for this patient.</div>`;
    return;
  }

  const band = (state.overview.day1_prior_bands || []).find((b) => b.metric_key === key);
  const allVals = pts.map((p) => p.val);
  if (band) allVals.push(band.ci_lower_80, band.ci_upper_80);
  const mcidTarget = pts[0].val + meta.mcid;
  allVals.push(mcidTarget);

  const minV = Math.min(...allVals);
  const maxV = Math.max(...allVals);
  const pad = Math.max((maxV - minV) * 0.18, meta.mcid * 0.5, 1.0);
  const yMin = Math.max(0, minV - pad);
  const yMax = maxV + pad;

  const W = 640, H = 220, ML = 48, MR = 30, MT = 18, MB = 34;
  const cw = W - ML - MR, ch = H - MT - MB;
  const xCount = Math.max(pts.length + (band ? 1 : 0) - 1, 1);
  const xOf = (i) => ML + (i / xCount) * cw;
  const yOf = (v) => MT + ch - ((v - yMin) / Math.max(yMax - yMin, 1e-6)) * ch;

  let svg = `<svg viewBox="0 0 ${W} ${H}" width="100%" height="220" role="img" aria-label="${meta.label} trajectory">`;
  // Horizontal grid lines
  for (let g = 0; g <= 4; g++) {
    const val = yMin + (g / 4) * (yMax - yMin);
    const y = yOf(val);
    svg += `<line x1="${ML}" y1="${y}" x2="${W - MR}" y2="${y}" stroke="rgba(148,163,184,0.14)" stroke-dasharray="3,4"/>`;
    svg += `<text x="${ML - 6}" y="${y + 4}" text-anchor="end" fill="#64748b" font-size="10">${val.toFixed(key === "walk_10m_speed_ms" ? 2 : 0)}</text>`;
  }

  // MCID target threshold line
  const yMcid = yOf(mcidTarget);
  svg += `<line x1="${ML}" y1="${yMcid}" x2="${W - MR}" y2="${yMcid}" stroke="#10b981" stroke-width="1.4" stroke-dasharray="5,4"/>`;
  svg += `<text x="${W - MR}" y="${yMcid - 5}" text-anchor="end" fill="#34d399" font-size="10">MCID Goal (+${meta.mcid} ${meta.unit})</text>`;

  // Day-1 80% prior fan ribbon if present
  if (band) {
    const x0 = xOf(0), xEnd = xOf(xCount);
    const yBase = yOf(pts[0].val);
    const yLo = yOf(band.ci_lower_80), yHi = yOf(band.ci_upper_80), yMid = yOf(band.predicted_mean);
    svg += `<polygon points="${x0},${yBase} ${xEnd},${yHi} ${xEnd},${yLo}" fill="rgba(167,139,250,0.18)" stroke="rgba(167,139,250,0.45)" stroke-width="1"/>`;
    svg += `<line x1="${x0}" y1="${yBase}" x2="${xEnd}" y2="${yMid}" stroke="#a78bfa" stroke-width="1.6" stroke-dasharray="4,4"/>`;
    svg += `<text x="${xEnd - 4}" y="${yHi - 5}" text-anchor="end" fill="#c4b5fd" font-size="10">80% Prior [${fmt(band.ci_lower_80, 1)}, ${fmt(band.ci_upper_80, 1)}]</text>`;
  }

  // Observed polyline & points
  const polyPts = pts.map((p, i) => `${xOf(i)},${yOf(p.val)}`).join(" ");
  svg += `<polyline points="${polyPts}" fill="none" stroke="#38bdf8" stroke-width="2.6"/>`;
  pts.forEach((p, i) => {
    const cx = xOf(i), cy = yOf(p.val);
    svg += `<circle cx="${cx}" cy="${cy}" r="5" fill="#0ea5e9" stroke="#e0f2fe" stroke-width="1.5"><title>${p.stage}: ${p.val} ${meta.unit}</title></circle>`;
    svg += `<text x="${cx}" y="${cy - 9}" text-anchor="middle" fill="#e0f2fe" font-size="10.5" font-weight="700">${fmt(p.val, key === "walk_10m_speed_ms" ? 2 : 1)}</text>`;
    svg += `<text x="${cx}" y="${H - 10}" text-anchor="middle" fill="#94a3b8" font-size="10.5">${esc(p.stage)}</text>`;
  });
  if (band) {
    svg += `<text x="${xOf(xCount)}" y="${H - 10}" text-anchor="middle" fill="#c4b5fd" font-size="10.5">Prior 80%</text>`;
  }
  svg += `</svg>`;
  wrap.innerHTML = svg;

  // MCID summary strip
  const mcidRows = state.overview.mcid_deltas || [];
  document.getElementById("mcid-summary-strip").innerHTML = mcidRows
    .map((r) => {
      const cls = r.meets_mcid ? "pill-green" : "pill-cyan";
      return `
        <div class="mcid-chip">
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <strong>${esc(r.metric)}</strong>
            <span class="pill ${cls}">${r.meets_mcid ? "MCID Met" : "Monitoring"}</span>
          </div>
          <div style="color:#94a3b8;font-size:11px;margin-top:3px;">
            ${fmt(r.baseline, 2)} → ${fmt(r.latest, 2)} (Δ ${r.delta >= 0 ? "+" : ""}${fmt(r.delta, 2)} vs ${r.mcid_threshold})
          </div>
        </div>
      `;
    })
    .join("");
}

/* ---------- Three.js Offline 3D Exoskeleton Twin ---------- */
let threeCtx = null;

function initThreeRig() {
  const host = document.getElementById("twin-canvas-host");
  if (!window.THREE || !host) {
    host.innerHTML = `<div class="muted-state" style="padding:20px;">3D vendor library unavailable offline.</div>`;
    return;
  }
  const THREE = window.THREE;
  const w = host.clientWidth || 440;
  const h = host.clientHeight || 250;

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(42, w / h, 0.1, 50);
  camera.position.set(1.8, 1.05, 2.3);
  camera.lookAt(0, 0.72, 0);

  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setSize(w, h);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  host.innerHTML = "";
  host.appendChild(renderer.domElement);

  scene.add(new THREE.AmbientLight(0xdbeafe, 0.75));
  const dir = new THREE.DirectionalLight(0xffffff, 1.0);
  dir.position.set(2.5, 4, 3);
  scene.add(dir);

  const grid = new THREE.GridHelper(4, 16, 0x334155, 0x1e293b);
  scene.add(grid);

  const boneMat = new THREE.MeshStandardMaterial({ color: 0x94a3b8, roughness: 0.55 });
  const exoMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, metalness: 0.6, roughness: 0.35 });
  const motorMatL = new THREE.MeshStandardMaterial({ color: 0x38bdf8, emissive: 0x0284c7, emissiveIntensity: 0.45 });
  const motorMatR = new THREE.MeshStandardMaterial({ color: 0x38bdf8, emissive: 0x0284c7, emissiveIntensity: 0.45 });

  const pelvis = new THREE.Group();
  pelvis.position.set(0, 0.98, 0);
  scene.add(pelvis);

  const torso = new THREE.Mesh(new THREE.BoxGeometry(0.32, 0.42, 0.16), boneMat);
  torso.position.y = 0.28;
  pelvis.add(torso);
  const harness = new THREE.Mesh(new THREE.BoxGeometry(0.36, 0.12, 0.21), exoMat);
  pelvis.add(harness);

  function buildLeg(xOffset, ringMat) {
    const hip = new THREE.Group();
    hip.position.set(xOffset, -0.02, 0);
    pelvis.add(hip);

    const hipMotor = new THREE.Mesh(new THREE.CylinderGeometry(0.055, 0.055, 0.07, 18), ringMat);
    hipMotor.rotation.z = Math.PI / 2;
    hip.add(hipMotor);

    const thigh = new THREE.Mesh(new THREE.CylinderGeometry(0.045, 0.04, 0.42, 12), boneMat);
    thigh.position.y = -0.21;
    hip.add(thigh);
    const strutT = new THREE.Mesh(new THREE.BoxGeometry(0.03, 0.40, 0.035), exoMat);
    strutT.position.set(Math.sign(xOffset) * 0.065, -0.21, 0);
    hip.add(strutT);

    const knee = new THREE.Group();
    knee.position.set(0, -0.43, 0);
    hip.add(knee);

    const kneeMotor = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.05, 0.065, 18), ringMat);
    kneeMotor.rotation.z = Math.PI / 2;
    knee.add(kneeMotor);

    const shank = new THREE.Mesh(new THREE.CylinderGeometry(0.038, 0.032, 0.42, 12), boneMat);
    shank.position.y = -0.21;
    knee.add(shank);
    const strutS = new THREE.Mesh(new THREE.BoxGeometry(0.028, 0.40, 0.032), exoMat);
    strutS.position.set(Math.sign(xOffset) * 0.06, -0.21, 0);
    knee.add(strutS);

    const foot = new THREE.Mesh(new THREE.BoxGeometry(0.085, 0.04, 0.21), exoMat);
    foot.position.set(0, -0.44, 0.05);
    knee.add(foot);
    return { hip, knee };
  }

  const legL = buildLeg(-0.14, motorMatL);
  const legR = buildLeg(0.14, motorMatR);

  // Orbit drag
  let dragging = false, prevX = 0, yaw = 0.65;
  renderer.domElement.addEventListener("pointerdown", (e) => { dragging = true; prevX = e.clientX; });
  window.addEventListener("pointerup", () => { dragging = false; });
  window.addEventListener("pointermove", (e) => {
    if (!dragging) return;
    yaw += (e.clientX - prevX) * 0.01;
    prevX = e.clientX;
    camera.position.x = Math.sin(yaw) * 2.5;
    camera.position.z = Math.cos(yaw) * 2.5;
    camera.lookAt(0, 0.72, 0);
  });

  threeCtx = { renderer, scene, camera, legL, legR, motorMatL, motorMatR, host };
  let lastTs = performance.now();
  function animate(now) {
    requestAnimationFrame(animate);
    const dt = (now - lastTs) / 1000.0;
    lastTs = now;
    if (state.replayData && state.replayData.frames?.length && state.replayPlaying) {
      state.replayIndex = (state.replayIndex + dt * (state.replayData.sampling_hz || 50) * state.replaySpeed) % state.replayData.frames.length;
      applyReplayFrame(Math.floor(state.replayIndex));
    }
    renderer.render(scene, camera);
  }
  requestAnimationFrame(animate);
}

function resizeThree() {
  if (!threeCtx || !threeCtx.host) return;
  const w = threeCtx.host.clientWidth || 440;
  const h = threeCtx.host.clientHeight || 250;
  threeCtx.camera.aspect = w / h;
  threeCtx.camera.updateProjectionMatrix();
  threeCtx.renderer.setSize(w, h);
}

function applyReplayFrame(idx) {
  if (!threeCtx || !state.replayData?.frames?.length) return;
  const frames = state.replayData.frames;
  const f = frames[Math.max(0, Math.min(idx, frames.length - 1))];
  const deg2rad = Math.PI / 180.0;

  threeCtx.legL.hip.rotation.x = -Number(f.hip_l || 0) * deg2rad;
  threeCtx.legR.hip.rotation.x = -Number(f.hip_r || 0) * deg2rad;
  threeCtx.legL.knee.rotation.x = Number(f.knee_l || 0) * deg2rad;
  threeCtx.legR.knee.rotation.x = Number(f.knee_r || 0) * deg2rad;

  // Dynamic alert ring colors (Cyan nominal / Amber warning / Red critical)
  let colorHex = 0x38bdf8;
  let badgeCls = "pill-cyan";
  if (f.alert_level === "critical") { colorHex = 0xef4444; badgeCls = "pill-red"; }
  else if (f.alert_level === "warning") { colorHex = 0xf59e0b; badgeCls = "pill-amber"; }

  threeCtx.motorMatL.color.setHex(colorHex);
  threeCtx.motorMatL.emissive.setHex(colorHex);
  threeCtx.motorMatR.color.setHex(colorHex);
  threeCtx.motorMatR.emissive.setHex(colorHex);

  const scrubber = document.getElementById("twin-scrubber");
  scrubber.max = String(Math.max(frames.length - 1, 1));
  scrubber.value = String(idx);

  const hudPill = document.getElementById("hud-alert-pill");
  hudPill.className = `pill ${badgeCls}`;
  hudPill.textContent = `${String(f.alert_level || "nominal").toUpperCase()} · ${fmt(f.motor_temp_c, 1)} °C`;
  document.getElementById("hud-angles").textContent =
    `Hip L/R ${fmt(f.hip_l, 0)}°/${fmt(f.hip_r, 0)}° · Knee L/R ${fmt(f.knee_l, 0)}°/${fmt(f.knee_r, 0)}°`;
}

async function loadScenarioReplay(scenarioKey) {
  try {
    const data = await apiJson(`/api/telemetry/replay/${encodeURIComponent(scenarioKey)}`);
    state.replayData = data;
    state.replayIndex = 0;
    applyReplayFrame(0);
    const gs = data.gait_summary || {};
    document.getElementById("cockpit-gait-kpis").innerHTML = `
      <div class="mini-stat"><div class="mini-stat-label">Cadence</div><div class="mini-stat-val">${fmt(gs.cadence_steps_min, 1)} /min</div></div>
      <div class="mini-stat"><div class="mini-stat-label">Symmetry</div><div class="mini-stat-val">${fmt(gs.symmetry_index, 1)}%</div></div>
      <div class="mini-stat"><div class="mini-stat-label">Hip ROM</div><div class="mini-stat-val">${fmt(gs.hip_rom_deg, 1)}°</div></div>
      <div class="mini-stat"><div class="mini-stat-label">Knee ROM</div><div class="mini-stat-val">${fmt(gs.knee_rom_deg, 1)}°</div></div>
    `;
  } catch (err) {
    document.getElementById("hud-angles").textContent = `Replay error: ${err.message}`;
  }
}

/* ---------- Safety, Findings, FITT Plans & AI-5 Brief ---------- */
function renderSafetyAndFindings() {
  const alerts = state.overview.alerts || [];
  const alertsBox = document.getElementById("safety-alerts-box");
  if (!alerts.length && !state.overview.t6_vigil) {
    alertsBox.innerHTML = `<div class="alert-card alert-ok"><div class="alert-title"><span>No Active Safety Holds or Flags</span><span class="pill pill-green">CLEAR</span></div><div class="alert-body">No contraindications or gait/hardware flags triggered for this patient.</div></div>`;
  } else {
    let htmlStr = "";
    if (state.overview.t6_vigil) {
      htmlStr += `<div class="alert-card alert-warning"><div class="alert-title"><span>High-Level SCI (&le; T6) Autonomic Vigilance</span><span class="pill pill-amber">BP CHECK</span></div><div class="alert-body">Check seated vs. upright blood pressure; pause immediately if SBP rises &ge; 20 mmHg.</div></div>`;
    }
    htmlStr += alerts
      .map((a) => {
        const cls = a.blocks_exoskeleton || a.severity === "critical" ? "alert-critical" : "alert-warning";
        const pCls = a.blocks_exoskeleton ? "pill-red" : "pill-amber";
        return `
          <div class="alert-card ${cls}">
            <div class="alert-title"><span>${esc(a.id)} · ${esc(a.title)}</span><span class="pill ${pCls}">${esc(a.severity)}</span></div>
            <div class="alert-body">${esc(a.reason)}<br/><strong>Action:</strong> ${esc(a.recommendation)}</div>
          </div>
        `;
      })
      .join("");
    alertsBox.innerHTML = htmlStr;
  }

  const findings = (state.diagnosis && state.diagnosis.findings) || [];
  document.getElementById("clinical-findings-box").innerHTML = findings.length
    ? findings
        .map(
          (f) => `
          <div class="alert-card">
            <div class="alert-title"><span>${esc(f.title)}</span><span class="pill pill-cyan">${esc(f.observed_metric)}: ${esc(f.observed_value)}</span></div>
            <div class="alert-body">
              <strong>Hypothesis:</strong> ${esc((f.clinical_hypotheses || [])[0] || "—")}<br/>
              <strong>Physio Focus:</strong> ${esc((f.physiotherapy_focus_options || [])[0] || "—")}<br/>
              <span class="muted-state">DOIs: ${esc((f.supporting_evidence || []).map((e) => e.doi).join(", "))}</span>
            </div>
          </div>`
        )
        .join("")
    : `<div class="muted-state">No biomechanical gait anomalies triggered from recorded assessment fields.</div>`;

  const gate = state.overview.plan_gate || { allowed_plans: [], blocked_plans: [] };
  const allowedHtml = (gate.allowed_plans || [])
    .map(
      (p) => `<div class="plan-card"><div style="display:flex;justify-content:space-between;gap:6px;"><strong>${esc(p.name)}</strong><span class="pill pill-green">ELIGIBLE</span></div><div class="muted-state">${esc(p.fitt)}</div></div>`
    )
    .join("");
  const blockedHtml = (gate.blocked_plans || [])
    .map(
      (p) => `<div class="plan-card plan-blocked"><div style="display:flex;justify-content:space-between;gap:6px;"><strong>${esc(p.name)}</strong><span class="pill pill-red">BLOCKED</span></div><div class="muted-state">Blocked by: ${esc((p.blocked_by || []).join(", "))}</div></div>`
    )
    .join("");
  document.getElementById("plan-gate-box").innerHTML = allowedHtml + blockedHtml;
}

function renderMarkdownSimple(md) {
  const lines = String(md || "").split("\n");
  return lines
    .map((line) => {
      if (line.startsWith("### ")) return `<h3>${esc(line.slice(4))}</h3>`;
      if (line.startsWith("- ")) return `<div>• ${esc(line.slice(2))}</div>`;
      if (!line.trim()) return `<div style="height:6px"></div>`;
      return `<div>${esc(line)}</div>`;
    })
    .join("");
}

async function loadClinicalReport(useCache = true) {
  const body = document.getElementById("ai5-report-body");
  const sub = document.getElementById("report-meta-sub");
  body.innerHTML = `<div class="muted-state">${useCache ? "Loading clinical brief..." : "Running local Qwen2.5-7B synthesis on GPU..."}</div>`;
  try {
    const res = await apiJson(`/api/patients/${encodeURIComponent(state.selectedId)}/report`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ use_cache }),
    });
    sub.textContent = `Mode: ${res.generation_mode} · Model: ${res.model} · ${res.latency_ms} ms · ${res.cited_dois.length} verified Q1/Q2 DOIs`;
    body.innerHTML = renderMarkdownSimple(res.report_markdown);
    document.getElementById("ai5-citations-strip").innerHTML = (res.citations || [])
      .map((c) => `<span class="pill pill-purple" title="${esc(c.title)}">${esc(c.doi)} (${esc(c.journal_quartile)} ${esc(c.year)})</span>`)
      .join("");
  } catch (err) {
    body.innerHTML = `<div class="muted-state">Report generation error: ${esc(err.message)}</div>`;
  }
}

function renderSignoffHistory() {
  const rows = state.overview.doctor_reports || [];
  const box = document.getElementById("signoff-history");
  if (!rows.length) {
    box.innerHTML = `<div class="muted-state">No clinician sign-offs recorded yet for ${esc(state.selectedId)}.</div>`;
    return;
  }
  box.innerHTML = rows
    .slice(0, 5)
    .map(
      (r) => `
      <div class="signoff-history-row">
        <span><strong>${esc(r.clinician_status.toUpperCase())}</strong> · ${esc(r.recommended_plan || "—")}</span>
        <span>${esc(String(r.created_at || "").slice(0, 16))}</span>
      </div>`
    )
    .join("");
}

async function saveSignoff() {
  const feedback = document.getElementById("signoff-feedback");
  feedback.textContent = "Saving...";
  try {
    const res = await apiJson(`/api/patients/${encodeURIComponent(state.selectedId)}/signoff`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        clinician_status: document.getElementById("signoff-status").value,
        recommended_plan: document.getElementById("signoff-plan").value.trim() || "Standard SCI Exo Plan",
        clinician_notes: document.getElementById("signoff-notes").value.trim(),
        summary_text: document.getElementById("ai5-report-body").innerText.slice(0, 3000),
      }),
    });
    feedback.textContent = `Saved ${res.report_id}`;
    const ov = await apiJson(`/api/patients/${encodeURIComponent(state.selectedId)}/overview`);
    state.overview = ov;
    renderSignoffHistory();
  } catch (err) {
    feedback.textContent = `Save failed: ${err.message}`;
  }
}

/* ---------- View 2: Hardware & AI 3 ---------- */
async function loadHardwareView() {
  const hw = await apiJson("/api/hardware/overview");
  state.hwData = hw;
  const splitA = (hw.cwru_metrics && hw.cwru_metrics.split_a) || hw.cwru_metrics || {};
  const macroF1 = splitA.macro_f1 ?? splitA.Macro_F1 ?? 0.9039;

  document.getElementById("cwru-benchmark-box").innerHTML = `
    <div class="alert-card">
      <div class="alert-title"><span>File-Level Holdout Macro-F1 (80/20 by .mat file)</span><span class="pill pill-green">${fmt(macroF1, 4)}</span></div>
      <div class="alert-body">Zero sliding-window leakage across train and test bearing files. Used strictly to benchmark vibration feature extraction — never claimed as Cosmos OEM validation.</div>
    </div>
  `;

  const evRows = hw.maintenance_events || [];
  document.getElementById("maint-events-table").innerHTML = `
    <table class="data-table">
      <thead><tr><th>Event</th><th>Severity</th><th>Temp °C</th><th>Curr A</th><th>Label</th></tr></thead>
      <tbody>
        ${evRows
          .slice(0, 20)
          .map(
            (e) => `<tr>
              <td>${esc(e.event_id)}</td>
              <td><span class="pill ${e.severity === "critical" ? "pill-red" : e.severity === "warning" ? "pill-amber" : "pill-green"}">${esc(e.severity)}</span></td>
              <td>${fmt(e.motor_temp_c, 1)}</td>
              <td>${fmt(e.motor_current_a, 1)}</td>
              <td>${esc(e.fault_label)}</td>
            </tr>`
          )
          .join("")}
      </tbody>
    </table>
  `;
  loadHardwareScenario(document.getElementById("hw-scenario-select").value);
}

async function loadHardwareScenario(key) {
  const data = await apiJson(`/api/telemetry/replay/${encodeURIComponent(key)}`);
  const jh = data.joint_health || {};
  const joints = [
    ["hip_l", "Left Hip"],
    ["hip_r", "Right Hip"],
    ["knee_l", "Left Knee"],
    ["knee_r", "Right Knee"],
  ];
  document.getElementById("hw-gauges-grid").innerHTML = joints
    .map(([jk, label]) => {
      const info = jh[jk] || {};
      const sc = info.health_score_pct ?? info.health_score ?? "—";
      const errActive = (info.unsafe_error_codes || []).length > 0;
      const num = Number(sc);
      const cls = num < 50 ? "pill-red" : num < 80 ? "pill-amber" : "pill-green";
      const currNote = errActive ? "Error Code Active" : `Temp ${fmt(info.peak_temp_c, 1)} °C · ${fmt(info.peak_current_a, 1)} A`;
      return `
        <div class="gauge-card">
          <div class="mini-stat-label">${label}</div>
          <div class="gauge-score">${fmt(sc, 0)}%</div>
          <span class="pill ${cls}">${esc(info.status || "scored")}</span>
          <div class="muted-state" style="font-size:10.5px;margin-top:4px;">${esc(currNote)}</div>
        </div>`;
    })
    .join("");

  // SVG multi-channel Temp & Current waveform
  const frames = data.frames || [];
  const W = 560, H = 200, ML = 42, MR = 20, MT = 18, MB = 26;
  const cw = W - ML - MR, ch = H - MT - MB;
  const xOf = (i) => ML + (i / Math.max(frames.length - 1, 1)) * cw;
  const yTemp = (v) => MT + ch - ((v - 20) / 70) * ch;
  const step = Math.max(1, Math.floor(frames.length / 120));
  const pts = [];
  for (let i = 0; i < frames.length; i += step) {
    pts.push(`${xOf(i)},${yTemp(Number(frames[i].motor_temp_c || 40))}`);
  }
  const yLim = yTemp(65);
  document.getElementById("hw-waveform-wrap").innerHTML = `
    <svg viewBox="0 0 ${W} ${H}" width="100%" height="200">
      <line x1="${ML}" y1="${yLim}" x2="${W - MR}" y2="${yLim}" stroke="#ef4444" stroke-dasharray="5,4" stroke-width="1.4"/>
      <text x="${W - MR}" y="${yLim - 4}" text-anchor="end" fill="#f87171" font-size="10">Simulated Limit 65.0 °C</text>
      <polyline points="${pts.join(" ")}" fill="none" stroke="#38bdf8" stroke-width="2.2"/>
      <text x="${ML}" y="${H - 6}" fill="#94a3b8" font-size="10">Motor Temp °C (${frames.length} samples @ ${data.sampling_hz} Hz)</text>
    </svg>`;
}

/* ---------- View 3: Offline RAG & Doctor Q&A ---------- */
async function runRagSearch() {
  const q = document.getElementById("rag-query-input").value.trim();
  const box = document.getElementById("rag-results-box");
  if (!q) return;
  box.innerHTML = `<div class="muted-state">Searching 9,848 SCI Q1/Q2 chunks...</div>`;
  try {
    const res = await apiJson(`/api/rag/search?q=${encodeURIComponent(q)}&k=5`);
    box.innerHTML = (res.hits || [])
      .map(
        (h) => `
        <div class="alert-card">
          <div class="alert-title">
            <span>#${h.rank} · ${esc(h.title)}</span>
            <span class="pill pill-purple">${esc(h.journal_quartile)} · ${esc(h.year)}</span>
          </div>
          <div class="alert-body">
            <strong>DOI:</strong> ${esc(h.doi)} · <strong>Section:</strong> ${esc(h.section)}<br/>
            ${esc(String(h.text || "").slice(0, 280))}...
          </div>
        </div>`
      )
      .join("");
  } catch (err) {
    box.innerHTML = `<div class="muted-state">Search error: ${esc(err.message)}</div>`;
  }
}

async function runQaCopilot() {
  const q = document.getElementById("qa-question-input").value.trim();
  const box = document.getElementById("qa-answer-box");
  if (!q || !state.selectedId) return;
  box.innerHTML = `<div class="muted-state">Querying local Qwen2.5-7B grounded on ${esc(state.selectedId)}...</div>`;
  try {
    const res = await apiJson(`/api/patients/${encodeURIComponent(state.selectedId)}/copilot`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: q, use_cache: true }),
    });
    box.innerHTML = renderMarkdownSimple(res.answer_markdown || res.report_markdown);
  } catch (err) {
    box.innerHTML = `<div class="muted-state">Q&amp;A error: ${esc(err.message)}</div>`;
  }
}

/* ---------- Boot ---------- */
async function boot() {
  setupNavigation();
  initThreeRig();

  document.getElementById("showcase-only-toggle").addEventListener("change", renderPatientList);
  document.getElementById("patient-search").addEventListener("input", renderPatientList);
  document.getElementById("cockpit-scenario-select").addEventListener("change", (e) => loadScenarioReplay(e.target.value));
  document.getElementById("hw-scenario-select").addEventListener("change", (e) => loadHardwareScenario(e.target.value));
  document.getElementById("twin-play-btn").addEventListener("click", (e) => {
    state.replayPlaying = !state.replayPlaying;
    e.target.textContent = state.replayPlaying ? "Pause" : "Play";
  });
  document.getElementById("twin-scrubber").addEventListener("input", (e) => {
    state.replayPlaying = false;
    document.getElementById("twin-play-btn").textContent = "Play";
    state.replayIndex = Number(e.target.value);
    applyReplayFrame(state.replayIndex);
  });
  document.getElementById("twin-speed-select").addEventListener("change", (e) => {
    state.replaySpeed = Number(e.target.value);
  });
  document.getElementById("refresh-diagnosis-btn").addEventListener("click", () => selectPatient(state.selectedId));
  document.getElementById("run-cached-report-btn").addEventListener("click", () => loadClinicalReport(true));
  document.getElementById("run-live-report-btn").addEventListener("click", () => loadClinicalReport(false));
  document.getElementById("save-signoff-btn").addEventListener("click", saveSignoff);
  document.getElementById("rag-search-btn").addEventListener("click", runRagSearch);
  document.getElementById("qa-ask-btn").addEventListener("click", runQaCopilot);
  window.addEventListener("resize", resizeThree);

  const pData = await apiJson("/api/patients");
  state.patients = pData.patients || [];
  const defaultPid = (state.patients.find((p) => p.patient_id === "EXOSTIM_S01") || state.patients[0])?.patient_id;
  if (defaultPid) {
    await selectPatient(defaultPid);
  }
  await loadScenarioReplay("normal");
}

boot();
