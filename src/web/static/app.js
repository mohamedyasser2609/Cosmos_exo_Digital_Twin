/* Cosmos Bionics · Integrated Glassmorphism Cockpit (100% Offline, N=1 Isolated, Honest Device Guardrails) */

const state = {
  lang: "en",
  patients: [],
  demoPatients: [],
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
  liveSource: null,
  isSynthesizing: false,
  liveSamples: new Map(),
  liveMinK: 0,
  liveMaxK: -1,
  liveHeadK: 0,
  liveRafId: null,
  liveLastNow: 0,
  lastFocusedBeforeDrawer: null,
};

const NO_DEVICE_MSG = "No device data recorded for this patient";
const INSUFFICIENT_DATA_MSG = "Not enough data";

const I18N = {
  en: {
    nav_overview: "Overview",
    nav_scales: "All 6 Scales & Visits",
    nav_gait: "Joint Motors & Gait",
    nav_evidence: "Evidence & Q&A",
    nav_signoff: "Sign-Off Log",
    patient_charts: "Patient Charts",
    new_patient: "+ New Patient",
    featured_cases: "Featured Clinical Cases (4)",
    clinic_patients: "Clinic Patients",
    study_charts: "Study & Reference Charts",
    demo_patients: "Simulated Demo Patients",
    print_sheet: "Print Sheet",
    log_assessment: "+ Log Assessment",
    complete_screening: "Complete Screening",
    edit_screening: "Edit Screening",
    mark_all_cleared: "Mark All 10 Cleared",
    live_stream: "Live Stream",
    stop_live: "Stop Live",
    cached_btn: "Cached",
    refresh_ai: "Refresh AI",
    clearance_clear: "Ready for Exoskeleton",
    clearance_hold: "Exoskeleton on Hold",
    clearance_caution: "Proceed with Precautions",
    clearance_incomplete: "Screening incomplete, exo not cleared",
    screening_items: {
      bone_density_fracture: "Bone density and fracture history",
      cardiovascular_dvt: "Cardiovascular and DVT status",
      pressure_sores: "Pressure sores / skin integrity at cuff sites",
      range_of_motion: "Hip/knee/ankle range of motion",
      autonomic_dysreflexia: "Autonomic dysreflexia status",
      blood_pressure_drop_on_standing: "Blood pressure drop on standing (orthostatic)",
      arm_shoulder_strength: "Arm and shoulder strength for crutch support",
      shoulder_wrist_pain: "Shoulder or wrist pain",
      trunk_standing_balance: "Trunk and standing balance",
      fall_risk: "Fall risk",
    },
  },
  ar: {
    nav_overview: "نظرة عامة",
    nav_scales: "المقاييس والزيارات",
    nav_gait: "محركات المفاصل والمشي",
    nav_evidence: "الأدلة العلمية والأسئلة",
    nav_signoff: "سجل الاعتماد",
    patient_charts: "ملفات المرضى",
    new_patient: "+ مريض جديد",
    featured_cases: "الحالات السريرية (4)",
    clinic_patients: "مرضى العيادة",
    study_charts: "سجلات الدراسة والمرجع",
    demo_patients: "حالات المحاكاة التجريبية",
    print_sheet: "طباعة التقرير",
    log_assessment: "+ تسجيل تقييم",
    complete_screening: "إكمال الفحص السريري",
    edit_screening: "تعديل الفحص السريري",
    mark_all_cleared: "تحديد الكل سليم (10/10)",
    live_stream: "بث مباشر",
    stop_live: "إيقاف البث",
    cached_btn: "نسخة محفوظة",
    refresh_ai: "تحديث التحليل",
    clearance_clear: "مصرح باستخدام الهيكل الخارجي",
    clearance_hold: "إيقاف سريري — الهيكل الخارجي محظور",
    clearance_caution: "المتابعة مع احتياطات سريرية",
    clearance_incomplete: "الفحص السريري غير مكتمل — غير مصرح بالهيكل الخارجي",
    screening_items: {
      bone_density_fracture: "كثافة العظام وتاريخ الكسور (BMD)",
      cardiovascular_dvt: "حالة القلب والأوعية والجلطات الوريدية (DVT)",
      pressure_sores: "قرح الضغط وسلامة الجلد تحت الأربطة",
      range_of_motion: "المدى الحركي للورك والركبة والكاحل (ROM)",
      autonomic_dysreflexia: "حالة خلل المنعكسات اللاإرادي (AD)",
      blood_pressure_drop_on_standing: "هبوط ضغط الدم الانتصابي عند الوقوف",
      arm_shoulder_strength: "قوة الذراعين والكتفين لتحمل العكازات",
      shoulder_wrist_pain: "ألم الكتف أو المعصم",
      trunk_standing_balance: "توازن الجذع والوقوف",
      fall_risk: "تقييم خطر السقوط",
    },
  },
};

function t(key) {
  const dict = I18N[state.lang] || I18N.en;
  return dict[key] !== undefined ? dict[key] : (I18N.en[key] || key);
}

function applyLanguage(lang, { reloadReport = false } = {}) {
  state.lang = lang === "ar" ? "ar" : "en";
  if (typeof document !== "undefined" && document.documentElement) {
    document.documentElement.dir = state.lang === "ar" ? "rtl" : "ltr";
    document.documentElement.lang = state.lang;
  }
  try {
    if (typeof localStorage !== "undefined") {
      localStorage.setItem("cosmos_ui_lang", state.lang);
    }
  } catch (_err) {
    // Ignore storage restriction
  }
  const langBtn = document.getElementById("lang-toggle-btn");
  if (langBtn) langBtn.textContent = state.lang === "ar" ? "EN" : "عربي";

  if (typeof document !== "undefined" && document.querySelectorAll) {
    document.querySelectorAll("[data-i18n]").forEach((el) => {
      const k = el.getAttribute("data-i18n");
      if (k) el.textContent = t(k);
    });
  }
  const liveBtn = document.getElementById("live-stream-btn");
  if (liveBtn) liveBtn.textContent = state.liveSource ? t("stop_live") : t("live_stream");
  const cachedBtn = document.getElementById("run-cached-report-btn");
  if (cachedBtn && !state.isSynthesizing) cachedBtn.textContent = t("cached_btn");
  const refreshBtn = document.getElementById("run-live-report-btn");
  if (refreshBtn && !state.isSynthesizing) refreshBtn.textContent = t("refresh_ai");

  if (state.patients.length || state.demoPatients.length) renderPatientList();
  if (state.overview) {
    renderHeroAndMetrics();
    const editScreenBtn = document.getElementById("edit-screening-btn");
    if (editScreenBtn) {
      const clLevel = state.overview.clearance && state.overview.clearance.level;
      editScreenBtn.textContent = clLevel === "screening_incomplete" ? t("complete_screening") : t("edit_screening");
    }
    if (reloadReport && state.selectedId) {
      loadClinicalReport(true);
    }
  }
}

function isScenarioPreviewBlocked(patientId) {
  const pid = String(patientId || "").trim().toUpperCase();
  return pid.startsWith("EXOSTIM_") || pid === "SIM_P016";
}

const activeTweens = new WeakMap();

function prefersReducedMotion() {
  return Boolean(
    typeof window !== "undefined" &&
      window.matchMedia &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches
  );
}

function tweenNumber(el, targetVal, opts = {}) {
  if (!el) return;
  const { decimals = 0, suffix = "", duration = 210 } = opts;
  const target = Number(targetVal);
  if (Number.isNaN(target)) {
    el.textContent = `${targetVal}${suffix}`;
    return;
  }
  const hasRaf = typeof requestAnimationFrame === "function" && typeof performance !== "undefined";
  const prevRaf = activeTweens.get(el);
  if (prevRaf && typeof cancelAnimationFrame === "function") cancelAnimationFrame(prevRaf);

  const prevNum = el.dataset && el.dataset.numVal !== undefined ? Number(el.dataset.numVal) : Number.NaN;
  const formatVal = (v) => `${decimals === 0 ? Math.round(v) : v.toFixed(decimals)}${suffix}`;

  if (!hasRaf || prefersReducedMotion() || Number.isNaN(prevNum) || Math.abs(prevNum - target) < 0.05) {
    if (el.dataset) el.dataset.numVal = String(target);
    el.textContent = formatVal(target);
    return;
  }

  const startVal = prevNum;
  const t0 = performance.now();
  const stepFrame = (now) => {
    const p = Math.min(1, (now - t0) / duration);
    const eased = 1 - (1 - p) ** 3;
    const cur = startVal + (target - startVal) * eased;
    if (el.dataset) el.dataset.numVal = String(cur);
    el.textContent = formatVal(cur);
    if (p < 1) {
      activeTweens.set(el, requestAnimationFrame(stepFrame));
    } else {
      if (el.dataset) el.dataset.numVal = String(target);
      el.textContent = formatVal(target);
      activeTweens.delete(el);
    }
  };
  activeTweens.set(el, requestAnimationFrame(stepFrame));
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

function isFiniteNumber(val) {
  return val !== null && val !== undefined && val !== "" && Number.isFinite(Number(val));
}

function isNonCompletion(key, val) {
  if (!isFiniteNumber(val)) return false;
  const num = Number(val);
  if (WALKING_ZERO_KEYS.has(key)) return num <= 0.0;
  if (key === "tug_sec") return Math.abs(num - 152.4) < 0.05;
  return false;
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

function formatClinicalOutcome(key, val, dec, unit) {
  if (isNonCompletion(key, val)) return "Unable to complete";
  return `${fmt(val, dec)}${unit ? " " + unit : ""}`;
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
  const k = String(prov || "").trim().toLowerCase();
  if (!k || k === "unknown") return "unknown";
  if (k === "measured") return "Clinical Trial";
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
  if (!tip) return;
  document.addEventListener("mousemove", (e) => {
    const target = e.target && e.target.closest ? e.target.closest("[data-tip]") : null;
    if (!target) {
      tip.classList.add("hidden");
      return;
    }
    tip.textContent = target.getAttribute("data-tip");
    if (tip.style) {
      tip.style.left = `${e.clientX}px`;
      tip.style.top = `${e.clientY - 6}px`;
    }
    tip.classList.remove("hidden");
  });
}

/* ---------- Theme (Default Smoked-Sage Dark Glass) & Print ---------- */
function setupThemeAndActions() {
  const saved = typeof window !== "undefined" && window.localStorage ? localStorage.getItem("cb_glass_theme_v2") : null;
  applyTheme(saved === "daylight" ? "daylight" : "dusk");

  const themeBtn = document.getElementById("theme-toggle-btn");
  if (themeBtn) {
    themeBtn.addEventListener("click", () => {
      const cur = document.documentElement.getAttribute("data-theme") || "dusk";
      const next = cur === "dusk" ? "daylight" : "dusk";
      applyTheme(next);
      if (typeof window !== "undefined" && window.localStorage) localStorage.setItem("cb_glass_theme_v2", next);
    });
  }

  const printBtn = document.getElementById("print-sheet-btn");
  if (printBtn) printBtn.addEventListener("click", () => window.print());

  const searchForm = document.getElementById("top-search-form");
  if (searchForm) {
    searchForm.addEventListener("submit", (e) => {
      e.preventDefault();
      const q = document.getElementById("top-search-input").value.trim();
      if (!q) return;
      document.getElementById("rag-query-input").value = q;
      openDrawer("evidence");
      runRagSearch();
    });
  }
}

function applyTheme(mode) {
  document.documentElement.setAttribute("data-theme", mode);
  const btn = document.getElementById("theme-toggle-btn");
  if (btn) btn.textContent = mode === "dusk" ? "Warm Mist" : "Dark Glass";
}

/* ---------- Slide-Over Drawer ---------- */
function setupDrawer() {
  document.addEventListener("click", (e) => {
    if (!e.target || !e.target.closest) return;
    if (e.target.closest("[data-no-drawer]")) return;
    const trigger = e.target.closest("[data-open-drawer]");
    if (trigger) openDrawer(trigger.getAttribute("data-open-drawer"));
  });

  const navOverview = document.getElementById("nav-overview-btn");
  if (navOverview) navOverview.addEventListener("click", closeDrawer);
  document.querySelectorAll("[data-drawer-tab]").forEach((btn) => {
    btn.addEventListener("click", () => openDrawer(btn.getAttribute("data-drawer-tab")));
  });
  const closeBtn = document.getElementById("drawer-close-btn");
  if (closeBtn) closeBtn.addEventListener("click", closeDrawer);
  const backdrop = document.getElementById("drawer-backdrop");
  if (backdrop) backdrop.addEventListener("click", closeDrawer);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeDrawer();
  });
}

function openDrawer(tabKey) {
  const drawer = document.getElementById("detail-drawer");
  if (drawer && drawer.classList.contains("hidden") && typeof HTMLElement !== "undefined" && document.activeElement instanceof HTMLElement) {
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
  if (drawer) drawer.classList.remove("hidden");
  const closeBtn = document.getElementById("drawer-close-btn");
  if (closeBtn && typeof closeBtn.focus === "function") closeBtn.focus();

  if (key === "gait" && state.replayData) renderGaitDrawer(state.replayData);
  if (key === "gait" && !state.hwData) loadHardwareDiagnostics();
  if (key === "evidence" && !state.ragLoadedOnce) {
    state.ragLoadedOnce = true;
    runRagSearch();
  }
}

function closeDrawer() {
  const backdrop = document.getElementById("drawer-backdrop");
  const drawer = document.getElementById("detail-drawer");
  if (backdrop) backdrop.classList.add("hidden");
  if (drawer) drawer.classList.add("hidden");
  if (state.lastFocusedBeforeDrawer && typeof state.lastFocusedBeforeDrawer.focus === "function") {
    state.lastFocusedBeforeDrawer.focus();
    state.lastFocusedBeforeDrawer = null;
  }
}

/* ---------- Patient List ---------- */
function isLiveDemoPatient(pid) {
  if (!pid) return false;
  const demo = (state.demoPatients || []).find((d) => d.patient_id === pid);
  if (demo) return Boolean(demo.supports_live_stream);
  return String(pid).startsWith("DEMO_LIVE_");
}

function updateLiveStreamButtonState() {
  const btn = document.getElementById("live-stream-btn");
  if (!btn) return;
  const allowed = isLiveDemoPatient(state.selectedId);
  btn.disabled = !allowed;
  btn.title = allowed
    ? `Start simulated 50 Hz live telemetry stream for ${state.selectedId}`
    : "Select a Simulated Live Demo patient to run Live Stream";
}

function renderPatientList() {
  const toggleEl = document.getElementById("showcase-only-toggle");
  const searchEl = document.getElementById("patient-search");
  const listEl = document.getElementById("patient-list");
  if (!listEl) return;

  const showcaseOnly = Boolean(toggleEl && toggleEl.checked);
  const q = String((searchEl && searchEl.value) || "").trim().toLowerCase();

  const clinicPatients = state.patients.filter((p) => {
    if (!p.is_clinic_patient) return false;
    if (!q) return true;
    const hay = `${p.patient_id} ${p.injury_level || ""} ${p.ais_grade || ""} clinic`.toLowerCase();
    return hay.includes(q);
  });

  const filtered = state.patients.filter((p) => {
    if (p.is_clinic_patient) return false;
    if (showcaseOnly && !p.is_showcase && !q) return false;
    if (!q) return true;
    const hay = `${p.patient_id} ${p.injury_level || ""} ${p.ais_grade || ""} ${p.provenance || ""}`.toLowerCase();
    return hay.includes(q);
  });

  const demoList = (state.demoPatients || []).filter((d) => {
    if (!q) return true;
    const hay = `${d.patient_id} ${d.injury_level || ""} ${d.ais_grade || ""} ${d.showcase_label || ""}`.toLowerCase();
    return hay.includes(q);
  });

  const countEl = document.getElementById("patient-count-chip");
  if (countEl) countEl.textContent = String(state.patients.length);

  const renderItem = (p) => {
    const active = p.patient_id === state.selectedId ? "active" : "";
    const isSim = String(p.provenance || "").toLowerCase().includes("simulated");
    const isLiveDemo = Boolean(p.supports_live_stream || String(p.patient_id || "").startsWith("DEMO_LIVE_"));
    let typeTag = isSim ? "Simulated" : "Clinical";
    let tagCls = "";
    if (p.is_clinic_patient) {
      typeTag = "Clinic";
      tagCls = "tag-clinic";
    } else if (p.is_demo) {
      typeTag = isLiveDemo ? "Live" : "Screening";
      tagCls = isLiveDemo ? "tag-live" : "tag-screening";
    }
    return `
      <button class="patient-item ${active}" type="button" data-pid="${esc(p.patient_id)}">
        <div class="patient-item-top">
          <span class="patient-item-id">${esc(p.patient_id)}</span>
          <span class="patient-type-tag ${tagCls}">${typeTag}</span>
        </div>
        <div class="patient-item-meta">
          Level ${esc(p.injury_level || "—")} &middot; AIS ${esc(p.ais_grade || "—")} &middot; ${esc(p.age ?? "—")}y
        </div>
      </button>
    `;
  };

  const clinicHtml = clinicPatients.length
    ? `<div class="sidebar-section-divider" style="margin-top:4px;border-top:none;padding-top:0;">${esc(t("clinic_patients"))}</div>${clinicPatients.map(renderItem).join("")}<div class="sidebar-section-divider">${esc(t("study_charts"))}</div>`
    : "";
  const mainHtml = filtered.map(renderItem).join("");
  const demoHtml = demoList.length
    ? `<div class="sidebar-section-divider">${esc(t("demo_patients"))}</div>${demoList.map(renderItem).join("")}`
    : "";

  listEl.innerHTML = clinicHtml + mainHtml + demoHtml;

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
  const briefPlaceholder = errorMessage
    ? `<div class="muted-state">Patient record unavailable.</div>`
    : `<div class="muted-state">Loading clinical brief for ${esc(state.selectedId || "selected patient")}...</div>`;
  const emptyChart = errorMessage
    ? `<div class="muted-state" style="padding:32px;text-align:center;">Patient record unavailable.</div>`
    : `<div class="muted-state" style="padding:32px;text-align:center;">Loading patient record...</div>`;

  setHtml("headline-metrics", "");
  setHtml("secondary-outcomes-pills", "");
  setHtml("milestone-segments", "");
  setText("overview-chart-title", "Functional Recovery");
  setHtml("overview-trajectory-chart", emptyChart);
  setHtml("trajectory-chips", "");
  const lfBadge = document.getElementById("local-forecast-badge");
  if (lfBadge) {
    lfBadge.textContent = "";
    lfBadge.classList.add("hidden");
  }
  const ctxBox = document.getElementById("a2-context-summary");
  if (ctxBox) {
    ctxBox.innerHTML = "";
    ctxBox.classList.add("hidden");
  }
  setHtml("drawer-metric-pills", "");
  setHtml("drawer-trajectory-chart", emptyChart);
  setHtml("all-scales-grid", "");
  setHtml("visits-table-wrap", "");

  clearDeviceReadings();
  updateLiveStreamButtonState();
  const logAssessBtn = document.getElementById("log-assessment-btn");
  if (logAssessBtn) logAssessBtn.classList.add("hidden");
  const editScreenBtn = document.getElementById("edit-screening-btn");
  if (editScreenBtn) editScreenBtn.classList.add("hidden");

  setHtml("safety-alerts-box", emptyNote);
  setHtml("plan-gate-box", "");
  const signoffPlan = document.getElementById("signoff-plan");
  if (signoffPlan) signoffPlan.value = "";
  setText("signoff-feedback", "");

  setText("hero-score-num", "—");
  const scorePill = document.getElementById("hero-score-pill");
  if (scorePill) {
    scorePill.className = "pill pill-soft";
    scorePill.textContent = errorMessage ? "Unavailable" : "Checking";
  }

  setHtml("ai5-report-body", briefPlaceholder);
  setHtml("ai5-citations-strip", "");
  const modePill = document.getElementById("ai5-mode-pill");
  if (modePill) {
    modePill.textContent = "";
    modePill.classList.add("hidden");
  }
  const cachedBtn = document.getElementById("run-cached-report-btn");
  const liveBtn = document.getElementById("run-live-report-btn");
  if (cachedBtn) {
    cachedBtn.textContent = "Cached";
    cachedBtn.disabled = false;
  }
  if (liveBtn) {
    liveBtn.textContent = "Refresh AI";
    liveBtn.disabled = false;
  }
  setHtml("drawer-citations-detail", `<div class="muted-state">No cited studies attached to the current summary yet.</div>`);
  setHtml("signoff-history", emptyNote);
  setHtml("clinical-findings-box", emptyNote);
  setHtml("qa-answer-box", `<div class="muted-state">Answers use only this patient's chart and peer-reviewed SCI studies.</div>`);
}

async function selectPatient(patientId) {
  stopLiveStream();
  state.selectedId = patientId;
  const requestPid = patientId;
  clearPatientView();
  renderPatientList();
  try {
    const [overview, diagnosis] = await Promise.all([
      apiJson(`/api/patients/${encodeURIComponent(patientId)}/overview`),
      apiJson(`/api/patients/${encodeURIComponent(patientId)}/diagnosis?k=2`),
    ]);
    if (state.selectedId !== requestPid) return;
    state.overview = overview;
    state.diagnosis = diagnosis;

    renderHeroAndMetrics();
    renderAiInsightCard();
    renderOverviewTrajectoryCard();
    renderA2ContextSummary();
    renderAssessmentsDrawer();
    renderPrecautionsAndPlans();
    renderClinicalFindingsDrawer();
    renderSignoffHistory();

    if (overview.patient_device_data) {
      state.replayData = overview.patient_device_data;
      renderGaitOverview(overview.patient_device_data);
      renderAi3RingGauges(overview.patient_device_data.joint_health || {});
      renderGaitDrawer(overview.patient_device_data);
    } else {
      clearDeviceReadings();
    }
    updateLiveStreamButtonState();
    const isClinic = Boolean(overview.is_clinic_patient);
    const logAssessBtn = document.getElementById("log-assessment-btn");
    if (logAssessBtn) logAssessBtn.classList.toggle("hidden", !isClinic);
    const editScreenBtn = document.getElementById("edit-screening-btn");
    if (editScreenBtn) {
      editScreenBtn.classList.toggle("hidden", !isClinic);
      const clLevel = overview.clearance && overview.clearance.level;
      editScreenBtn.textContent = clLevel === "screening_incomplete" ? "Complete Screening" : "Edit Screening";
    }
    updateHeroReadinessScore();
    loadPersonalizedForecast(requestPid);
    loadClinicalReport(true);
  } catch (err) {
    if (state.selectedId !== requestPid) return;
    clearPatientView(err.message);
  }
}

/* ---------- Top Patient Summary Banner & Hero Metrics ---------- */
function renderHeroAndMetrics() {
  const ov = state.overview;
  const prof = ov.profile || {};
  document.getElementById("hero-patient-id").textContent = ov.patient_id;

  const provPill = document.getElementById("hero-provenance-pill");
  const isSim = String(prof.provenance || "").toLowerCase().includes("simulated");
  provPill.className = `pill ${isSim ? "pill-orange" : "pill-soft"}`;
  provPill.textContent = ov.is_demo
    ? ov.demo_notice || "DEMO, made-up data, not a clinical clearance"
    : humanProvenance(prof.provenance);

  document.getElementById("hero-t6-pill").classList.toggle("hidden", !ov.t6_vigil);

  const parts = [];
  if (prof.injury_level) parts.push(`${prof.injury_level} SCI`);
  if (prof.ais_grade) parts.push(`AIS Grade ${prof.ais_grade}`);
  const sexStr = humanSex(prof.sex);
  if (prof.age != null) parts.push(`${prof.age} yrs${sexStr ? " " + sexStr : ""}`);
  if (prof.time_since_onset_days != null) parts.push(`${prof.time_since_onset_days} days post-injury`);
  document.getElementById("hero-meta").textContent = parts.join("  ·  ") || "SCI Rehabilitation Profile";

  const cl = ov.clearance || { level: "screening_incomplete", label: "Screening incomplete, exo not cleared" };
  const clEl = document.getElementById("hero-clearance");
  clEl.className = `clearance-badge clearance-${cl.level}`;
  document.getElementById("hero-clearance-text").textContent =
    cl.level === "hold"
      ? t("clearance_hold")
      : cl.level === "screening_incomplete"
      ? (state.lang === "ar" ? t("clearance_incomplete") : cl.label || t("clearance_incomplete"))
      : cl.level === "caution"
      ? t("clearance_caution")
      : t("clearance_clear");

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

  const masVal = fmt(latest.mas_score, 1);
  const masTone = Number(latest.mas_score || 0) >= 3 ? "pill-orange" : "pill-soft";
  const walk6Text = isNonCompletion("walk_6m_dist_m", latest.walk_6m_dist_m)
    ? "Unable to complete"
    : `${fmt(latest.walk_6m_dist_m, 0)} m`;
  const secEl = document.getElementById("secondary-outcomes-pills");
  if (secEl) {
    secEl.innerHTML = `
      <button type="button" class="pill pill-soft" style="cursor:pointer" data-plot-metric="walk_6m_dist_m">
        6-Min Walk: ${esc(walk6Text)}
      </button>
      <button type="button" class="pill ${masTone}" style="cursor:pointer" data-plot-metric="mas_score">
        Spasticity (MAS): ${esc(masVal)} / 4
      </button>
    `;
    secEl.querySelectorAll("[data-plot-metric]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.activeMetric = btn.getAttribute("data-plot-metric");
        renderHeroAndMetrics();
        renderOverviewTrajectoryCard();
      });
    });
  }

  const totalGoals = mcidRows.length || 5;
  const metGoals = mcidRows.filter((r) => r.meets_mcid).length;
  let segHtml = "";
  for (let i = 0; i < totalGoals; i++) segHtml += `<div class="m-seg ${i < metGoals ? "filled" : ""}"></div>`;
  const segEl = document.getElementById("milestone-segments");
  if (segEl) segEl.innerHTML = segHtml;
  const calloutEl = document.getElementById("milestone-callout");
  if (calloutEl) {
    calloutEl.innerHTML = mcidRows.length
      ? `${metGoals} / ${totalGoals} Goals Met &rarr;`
      : `Baseline Visit &rarr;`;
  }
}

function updateSignalOrbState() {
  const orb = document.getElementById("clinical-signal-orb");
  if (!orb) return;
  const ov = state.overview || {};
  const alerts = (ov && ov.alerts) || [];
  let nextState = "idle";
  if (alerts.some((a) => a.blocks_exoskeleton && a.id !== "SCREENING_INCOMPLETE")) {
    nextState = "hold";
  } else if (state.isSynthesizing) {
    nextState = "synthesizing";
  } else if (state.liveSource) {
    nextState = "live";
  } else if (alerts.length || ov.t6_vigil) {
    nextState = "caution";
  }
  orb.setAttribute("data-orb-state", nextState);
}

function renderAiInsightCard() {
  const ov = state.overview || {};
  const mcidRows = ov.mcid_deltas || [];
  const met = mcidRows.filter((r) => r.meets_mcid);
  const alerts = ov.alerts || [];
  const el = document.getElementById("ai-insight-snippet");
  if (!el) return;

  if (alerts.some((a) => a.blocks_exoskeleton && a.id !== "SCREENING_INCOMPLETE")) {
    const blocker = alerts.find((a) => a.blocks_exoskeleton && a.id !== "SCREENING_INCOMPLETE") || alerts[0];
    el.textContent = `Session on hold: ${String(blocker.title || "safety hold").toLowerCase()}. Focus on seated exercises until cleared.`;
  } else if (alerts.some((a) => a.id === "SCREENING_INCOMPLETE")) {
    el.textContent = `Screening incomplete, exo not cleared. Complete all 10 pre-session safety checks before standing.`;
  } else if (ov.t6_vigil && alerts.length) {
    el.textContent = `Monitor upright BP (<= T6) and manage ${String(alerts[0].title || "precaution").toLowerCase()} before assisted walking.`;
  } else if (alerts.length) {
    el.textContent = `Active precaution: ${String(alerts[0].title || "clinical precaution").toLowerCase()}. Supervise gait symmetry and comfort.`;
  } else if (met.length >= 3) {
    el.textContent = `${met.length} recovery milestones achieved since baseline with clear safety screening.`;
  } else if (ov.t6_vigil) {
    el.textContent = `Cleared with seated-to-standing BP checks recommended for high-level injury.`;
  } else {
    el.textContent = `Clear safety screening. Review recorded assessments and device status before session.`;
  }
}

function updateHeroReadinessScore() {
  const ov = state.overview || {};
  const alerts = ov.alerts || [];
  const clLevel = (ov.clearance && ov.clearance.level) || "screening_incomplete";
  const jh = (state.replayData && !state.replayData.insufficient_data && state.replayData.joint_health) || {};
  const scores = Object.values(jh)
    .filter((v) => v && typeof v === "object" && isFiniteNumber(v.score))
    .map((v) => Number(v.score));
  const hasMotorScore = scores.length > 0;
  const motorScore = hasMotorScore ? Math.round(Math.min(...scores)) : null;

  const scoreEl = document.getElementById("hero-score-num");
  const pill = document.getElementById("hero-score-pill");
  if (!scoreEl || !pill) return;

  if (clLevel === "hold") {
    tweenNumber(scoreEl, motorScore !== null ? Math.min(motorScore, 35) : 0, { decimals: 0 });
    pill.className = "pill pill-red";
    pill.textContent = "Hold";
  } else if (clLevel === "screening_incomplete") {
    scoreEl.textContent = "—";
    pill.className = "pill pill-amber";
    pill.textContent = "Screening Needed";
  } else if (hasMotorScore) {
    tweenNumber(scoreEl, motorScore, { decimals: 0 });
    if (motorScore < 40) {
      pill.className = "pill pill-red";
      pill.textContent = "Hold";
    } else if (clLevel === "caution" || motorScore < 75 || alerts.length > 0 || ov.t6_vigil) {
      pill.className = "pill pill-amber";
      pill.textContent = "Precaution";
    } else {
      pill.className = "pill pill-sage";
      pill.textContent = "Clear";
    }
  } else {
    scoreEl.textContent = "—";
    pill.className = clLevel === "clear" ? "pill pill-sage" : "pill pill-amber";
    pill.textContent = clLevel === "clear" ? "No Device Data" : "Precaution";
  }
  updateSignalOrbState();
}

/* ---------- Chart 1: Observed Visits + AI 2 4w/8w Prototype (No Cohort Prior Bands) ---------- */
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
  const subEl = document.getElementById("overview-chart-sub");
  if (subEl) {
    subEl.textContent = fcPts.length
      ? `Prototype (assumption-based, zero-drift — not clinically validated)`
      : `Observed visits across assessments`;
  }

  drawSmoothTrajectorySvg("overview-trajectory-chart", state.activeMetric, { height: 175 });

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

  const chipsEl = document.getElementById("trajectory-chips");
  if (chipsEl) {
    chipsEl.innerHTML = `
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
      ? `${p.stage}: ${fmt(p.val, meta.dec)} ${meta.unit} (prototype 80% band ${fmt(p.lo, meta.dec)}–${fmt(p.hi, meta.dec)})`
      : `${p.stage}: ${formatClinicalOutcome(metricKey, p.val, meta.dec, meta.unit)}`;
    svg += `<circle cx="${p.x}" cy="${p.y}" r="4.5" fill="var(--bg-base)" stroke="${col}" stroke-width="2.4" style="cursor:pointer" data-tip="${esc(tip)}"/>`;
    svg += `<text x="${p.x}" y="${H - 6}" text-anchor="middle" fill="${p.isForecast ? "var(--accent-orange)" : "var(--text-muted)"}" font-size="12" font-weight="500">${esc(p.stage)}</text>`;
  });

  svg += `</svg>`;
  wrap.innerHTML = svg;
}

/* ---------- Device & Gait Provenance Helpers + Honest Empty-State Clearing ---------- */
function isSimulatedDeviceData(data) {
  const srcTag = String((data && data.source_tag) || "").toLowerCase();
  const prov = String((data && data.provenance) || "").toLowerCase();
  return srcTag.includes("simulated") || srcTag.includes("bench") || prov.includes("simulated");
}

function deviceSourceBadge(prov, isSim) {
  if (isSim) return { label: "Simulated", isSim: true };
  const p = String(prov || "").trim().toLowerCase();
  if (!p || p === "unknown") return { label: "unknown", isSim: false };
  return { label: p === "measured" ? "Measured" : String(prov), isSim: false };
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
  setSourcePill("motor-source-pill", "", false);
  setSourcePill("drawer-gait-source-pill", "", false);
  setSourcePill("drawer-hw-source-pill", "", false);

  const pairEl = document.getElementById("gait-readiness-pair");
  if (pairEl) pairEl.innerHTML = `<div class="muted-state">${message}</div>`;

  const capEl = document.getElementById("gait-cadence-caption");
  if (capEl) capEl.textContent = "—";

  const waveEl = document.getElementById("gait-waveform-wrap");
  if (waveEl) waveEl.innerHTML = `<div class="muted-state" style="padding:32px;text-align:center;">${message}</div>`;

  const chipsEl = document.getElementById("gait-chips");
  if (chipsEl) chipsEl.innerHTML = "";

  const ringsEl = document.getElementById("overview-ring-gauges");
  if (ringsEl) ringsEl.innerHTML = `<div class="muted-state">${message}</div>`;

  const gaitMetricsEl = document.getElementById("drawer-gait-metrics");
  if (gaitMetricsEl) gaitMetricsEl.innerHTML = `<div class="muted-state">${message}</div>`;

  const gaugesEl = document.getElementById("hw-gauges-grid");
  if (gaugesEl) gaugesEl.innerHTML = `<div class="muted-state">${message}</div>`;

  const hwWaveEl = document.getElementById("hw-waveform-wrap");
  if (hwWaveEl) hwWaveEl.innerHTML = `<div class="muted-state" style="padding:24px;text-align:center;">${message}</div>`;
}

async function loadScenarioReplay(scenarioKey) {
  stopLiveStream();
  if (isScenarioPreviewBlocked(state.selectedId) || !scenarioKey) {
    clearDeviceReadings();
    return;
  }
  state.scenarioKey = scenarioKey;
  const cSel = document.getElementById("cockpit-scenario-select");
  const dSel = document.getElementById("drawer-scenario-select");
  if (cSel && cSel.value !== scenarioKey && [...(cSel.options || [])].some((o) => o.value === scenarioKey)) {
    cSel.value = scenarioKey;
  }
  if (dSel && dSel.value !== scenarioKey && [...(dSel.options || [])].some((o) => o.value === scenarioKey)) {
    dSel.value = scenarioKey;
  }

  try {
    const data = await apiJson(`/api/telemetry/replay/${encodeURIComponent(scenarioKey)}`);
    state.replayData = data;
    renderGaitOverview(data);
    renderAi3RingGauges(data.joint_health || {});
    renderGaitDrawer(data);
    updateHeroReadinessScore();
  } catch (_err) {
    clearDeviceReadings();
    const cap = document.getElementById("gait-cadence-caption");
    if (cap) cap.textContent = "Session preview unavailable";
  }
}

/* ---------- Chart 2 (Honest Gait Overview + Smooth Bezier + 60fps Live Playhead) ---------- */
function ensureSteppingSvgMounted() {
  const wrap = document.getElementById("gait-waveform-wrap");
  const W = 500, H = 176, ML = 28, MR = 16;
  let svgEl = wrap && wrap.querySelector ? wrap.querySelector("svg[data-gait-svg='1']") : null;
  if (!svgEl && wrap) {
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
    svgEl = wrap.querySelector ? wrap.querySelector("svg[data-gait-svg='1']") : null;
  }
  return svgEl;
}

function renderGaitOverview(data) {
  const frames = (data && data.frames) || [];
  const gs = (data && data.gait_summary) || {};
  const isSim = isSimulatedDeviceData(data);
  const gaitProv = data && data.gait_provenance;
  const isGaitSim = isSim || String(gaitProv || "").toLowerCase().includes("simulated");
  const gaitBadge = deviceSourceBadge(gaitProv ?? (data && data.provenance), isGaitSim);
  setSourcePill("gait-source-pill", gaitBadge.label, gaitBadge.isSim);
  setSourcePill("motor-source-pill", gaitBadge.label, gaitBadge.isSim);

  if (data && data.insufficient_data) {
    const pairEl = document.getElementById("gait-readiness-pair");
    if (pairEl) pairEl.innerHTML = `<div class="muted-state">${INSUFFICIENT_DATA_MSG}</div>`;
    const capEl = document.getElementById("gait-cadence-caption");
    if (capEl) capEl.textContent = "—";
    const waveEl = document.getElementById("gait-waveform-wrap");
    if (waveEl) waveEl.innerHTML = `<div class="muted-state" style="padding:32px;text-align:center;">${INSUFFICIENT_DATA_MSG}</div>`;
    const ringsEl = document.getElementById("overview-ring-gauges");
    if (ringsEl) ringsEl.innerHTML = `<div class="muted-state">${INSUFFICIENT_DATA_MSG}</div>`;
    return;
  }

  const hasAsym = isFiniteNumber(gs.symmetry_index);
  const asym = hasAsym ? Number(gs.symmetry_index) : null;
  const hasFatigue = isFiniteNumber(gs.fatigue_drop_pct);
  const fatigue = hasFatigue ? Number(gs.fatigue_drop_pct) : null;
  const validTemps = frames.map((f) => f.motor_temp_c).filter((t) => isFiniteNumber(t)).map(Number);
  const validCurrents = frames.map((f) => f.motor_current_a).filter((c) => isFiniteNumber(c)).map(Number);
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
  if (gs.stepping_paused || gs.pattern === "Paused — Thermal Hold") {
    stepStatus = "Paused — Thermal Hold";
    stepCls = "tile-hold";
    stepSub = "0 steps/min · Stepping paused during actuator protection";
  } else if (hasAsym && asym > 15) {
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

  const pairEl = document.getElementById("gait-readiness-pair");
  if (pairEl) {
    pairEl.innerHTML = `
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
  }

  const kneeCap = isFiniteNumber(gs.knee_rom_deg) ? `${fmt(gs.knee_rom_deg, 0)}°` : "not available";
  const hipCap = isFiniteNumber(gs.hip_rom_deg) ? `${fmt(gs.hip_rom_deg, 0)}°` : "not available";
  const capEl = document.getElementById("gait-cadence-caption");
  if (capEl) capEl.textContent = `Knee ROM ${kneeCap} · Hip ROM ${hipCap}`;

  const chipsEl = document.getElementById("gait-chips");
  if (chipsEl) {
    chipsEl.innerHTML = `
      <div class="frosted-stat-chip">
        <div class="frosted-stat-label">Cadence</div>
        <div class="frosted-stat-val">${esc(cadText)}</div>
      </div>
      <div class="frosted-stat-chip">
        <div class="frosted-stat-label">Symmetry</div>
        <div class="frosted-stat-val">${esc(asymText)}</div>
      </div>
      <div class="frosted-stat-chip">
        <div class="frosted-stat-label">Pattern</div>
        <div class="frosted-stat-val">${esc(stepStatus)}</div>
      </div>
    `;
  }

  const wrap = document.getElementById("gait-waveform-wrap");
  if (!wrap) return;
  const hasKnee = frames.some((f) => isFiniteNumber(f.knee_l) || isFiniteNumber(f.knee_r));
  if (!frames.length || !hasKnee) {
    wrap.innerHTML = `<div class="muted-state" style="padding:32px;text-align:center;">No stepping curve recorded.</div>`;
    return;
  }

  const windowFrames = frames.slice(-180);
  const step = Math.max(1, Math.floor(windowFrames.length / 60));
  const sampled = [];
  for (let i = 0; i < windowFrames.length; i += step) sampled.push(windowFrames[i]);

  const W = 500, H = 176, ML = 28, MR = 16, MT = 20, MB = 20;
  const cw = W - ML - MR, ch = H - MT - MB;
  const vals = sampled.flatMap((f) => [f.knee_l, f.knee_r]).filter((v) => isFiniteNumber(v)).map(Number);
  const minV = Math.min(...vals, -4);
  const maxV = Math.max(...vals, 64);
  const xOf = (i) => ML + (i / Math.max(sampled.length - 1, 1)) * cw;
  const yOf = (v) => MT + ch - ((v - minV) / Math.max(maxV - minV, 1e-6)) * ch;

  const ptsL = sampled
    .map((f, i) => (isFiniteNumber(f.knee_l) ? { x: xOf(i), y: yOf(Number(f.knee_l)), v: Number(f.knee_l) } : null))
    .filter(Boolean);
  const ptsR = sampled
    .map((f, i) => (isFiniteNumber(f.knee_r) ? { x: xOf(i), y: yOf(Number(f.knee_r)), v: Number(f.knee_r) } : null))
    .filter(Boolean);
  const bezL = buildSmoothBezier(ptsL, MT + ch, MT);
  const bezR = buildSmoothBezier(ptsR, MT + ch, MT);
  const peakPt = ptsL.length ? ptsL.reduce((best, p) => (p.v > best.v ? p : best), ptsL[0]) : null;

  const svgEl = ensureSteppingSvgMounted();
  if (svgEl && svgEl.querySelector) {
    const refLine = svgEl.querySelector("[data-role='ref40']");
    const y40 = yOf(40).toFixed(1);
    if (refLine) {
      refLine.setAttribute("y1", y40);
      refLine.setAttribute("y2", y40);
    }
    const areaEl = svgEl.querySelector("[data-role='areaL']");
    const lineREl = svgEl.querySelector("[data-role='lineR']");
    const lineLEl = svgEl.querySelector("[data-role='lineL']");
    if (areaEl) areaEl.setAttribute("d", bezL.area);
    if (lineREl) lineREl.setAttribute("d", bezR.line);
    if (lineLEl) lineLEl.setAttribute("d", bezL.line);
    const dot = svgEl.querySelector("[data-role='peakDot']");
    if (dot && peakPt) {
      dot.setAttribute("cx", peakPt.x.toFixed(1));
      dot.setAttribute("cy", peakPt.y.toFixed(1));
      dot.setAttribute("data-tip", `Peak Left Knee: ${fmt(peakPt.v, 1)}°`);
    }
  }
}

/* ---------- 60 FPS Continuous Sliding Strip-Chart Renderer for Live Bench Demo ---------- */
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
  const spanSamples = 160;
  const startK = headK - spanSamples;
  if (state.liveMaxK < 10) return;

  const W = 500, H = 176, ML = 28, MR = 16, MT = 20, MB = 20;
  const cw = W - ML - MR, ch = H - MT - MB;
  const minV = -5, maxV = 65;
  const xOfK = (k) => ML + ((k - startK) / spanSamples) * cw;
  const yOf = (v) => MT + ch - ((Math.max(minV, Math.min(maxV, v)) - minV) / (maxV - minV)) * ch;

  const leftEdge = sampleAtFractionalK(startK);
  const rightEdge = sampleAtFractionalK(headK);
  if (!leftEdge || !rightEdge) return;

  const ptsL = [{ x: ML, y: yOf(leftEdge.knee_l) }];
  const ptsR = [{ x: ML, y: yOf(leftEdge.knee_r) }];

  const firstInt = Math.ceil(startK + 0.001);
  const lastInt = Math.floor(headK - 0.001);
  for (let k = firstInt; k <= lastInt; k++) {
    const s = state.liveSamples.get(k);
    if (!s) continue;
    const x = xOfK(k);
    ptsL.push({ x, y: yOf(Number(s.knee_l || 0)) });
    ptsR.push({ x, y: yOf(Number(s.knee_r || 0)) });
  }
  ptsL.push({ x: W - MR, y: yOf(rightEdge.knee_l) });
  ptsR.push({ x: W - MR, y: yOf(rightEdge.knee_r) });

  const buildPolyline = (pts) =>
    pts.map((p, idx) => `${idx === 0 ? "M" : "L"}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");

  const lineL = buildPolyline(ptsL);
  const lineR = buildPolyline(ptsR);
  const yFloor = (MT + ch).toFixed(1);
  const areaL = `${lineL} L${(W - MR).toFixed(1)},${yFloor} L${ML.toFixed(1)},${yFloor} Z`;

  const svgEl = ensureSteppingSvgMounted();
  if (svgEl && svgEl.querySelector) {
    const y40 = yOf(40).toFixed(1);
    svgEl.querySelector("[data-role='ref40']").setAttribute("y1", y40);
    svgEl.querySelector("[data-role='ref40']").setAttribute("y2", y40);
    svgEl.querySelector("[data-role='areaL']").setAttribute("d", areaL);
    svgEl.querySelector("[data-role='lineR']").setAttribute("d", lineR);
    svgEl.querySelector("[data-role='lineL']").setAttribute("d", lineL);
    const dot = svgEl.querySelector("[data-role='peakDot']");
    dot.setAttribute("cx", (W - MR).toFixed(1));
    dot.setAttribute("cy", yOf(rightEdge.knee_l).toFixed(1));
    dot.setAttribute("data-tip", `Live Bench Left Knee: ${fmt(rightEdge.knee_l, 1)}°`);
  }
}

function startLiveRafLoop() {
  if (state.liveRafId || prefersReducedMotion() || typeof requestAnimationFrame !== "function") return;
  state.liveLastNow = performance.now();
  const fs = 50.0;
  const targetLagSamples = 11.0;

  const tickRaf = (now) => {
    if (!state.liveSource) {
      state.liveRafId = null;
      return;
    }
    const dt = Math.min(0.05, Math.max(0, (now - state.liveLastNow) / 1000));
    state.liveLastNow = now;
    if (state.liveMaxK > 0) {
      const lag = state.liveMaxK - state.liveHeadK;
      const rate = 1.0 + Math.max(-0.15, Math.min(0.20, (lag - targetLagSamples) * 0.04));
      state.liveHeadK = Math.min(state.liveMaxK, state.liveHeadK + dt * fs * rate);
      drawContinuousLiveWaveforms(state.liveHeadK);
    }
    state.liveRafId = requestAnimationFrame(tickRaf);
  };
  state.liveRafId = requestAnimationFrame(tickRaf);
}

/* ---------- AI 3 Ring Gauges (Overview) ---------- */
function renderAi3RingGauges(jh) {
  const container = document.getElementById("overview-ring-gauges");
  if (!container) return;
  if (!jh || jh.unavailable_reason || !Object.keys(jh).length) {
    container.innerHTML = `<div class="muted-state">${esc((jh && jh.unavailable_reason) || NO_DEVICE_MSG)}</div>`;
    return;
  }

  const joints = [
    ["hip_l", "Left Hip"],
    ["hip_r", "Right Hip"],
    ["knee_l", "Left Knee"],
    ["knee_r", "Right Knee"],
  ];
  const r = 28;
  const circ = 2 * Math.PI * r;

  if (!container.querySelector || !container.querySelector("[data-joint='hip_l']")) {
    container.innerHTML = joints
      .map(
        ([jk, label]) => `
        <div class="ring-gauge-item" data-joint="${jk}" data-open-drawer="gait" data-tip="">
          <div class="ring-label">${esc(label)}</div>
          <svg width="72" height="72" viewBox="0 0 72 72">
            <circle cx="36" cy="36" r="${r}" fill="none" stroke="var(--ring-track)" stroke-width="5"/>
            <circle class="ring-progress-arc" data-role="arc" cx="36" cy="36" r="${r}" fill="none" stroke="var(--green-ok)" stroke-width="5" stroke-linecap="round"
              stroke-dasharray="${circ.toFixed(2)}" stroke-dashoffset="0" transform="rotate(-90 36 36)"/>
            <text data-role="pct" x="36" y="40" text-anchor="middle" fill="var(--text-main)" font-size="14" font-weight="600">—</text>
          </svg>
          <span class="ring-sub" data-role="status">Unknown</span>
        </div>
      `
      )
      .join("");
  }

  joints.forEach(([jk, label]) => {
    const info = jh[jk] || {};
    const sc = info.score ?? "—";
    const hasScore = isFiniteNumber(sc);
    const pct = hasScore ? Math.max(0, Math.min(100, Number(sc))) : 0;
    const errActive = (info.unsafe_error_codes || []).length > 0;
    const status = !hasScore
      ? "Unknown"
      : String(info.status || (pct >= 75 ? "Healthy" : pct >= 40 ? "Inspect" : "Critical"));

    let strokeColor = "var(--green-ok)";
    if (!hasScore) strokeColor = "var(--text-muted)";
    else if (errActive || pct < 40 || status === "Critical") strokeColor = "var(--red-hold)";
    else if (pct < 75 || status === "Inspect") strokeColor = "var(--accent-orange)";

    const offset = circ * (1 - pct / 100);
    const tempText = isFiniteNumber(info.peak_temp_c) ? `${fmt(info.peak_temp_c, 1)} °C` : "not available";
    const currText = isFiniteNumber(info.peak_current_a) ? `${fmt(info.peak_current_a, 1)} A` : "not available";
    const tip = `${label}: ${hasScore ? `${fmt(pct, 0)}%` : "—"} (${status}) · Peak ${tempText}, ${currText}`;

    const card = container.querySelector ? container.querySelector(`[data-joint='${jk}']`) : null;
    if (!card) return;
    card.setAttribute("data-tip", tip);
    const arc = card.querySelector("[data-role='arc']");
    if (arc) {
      arc.setAttribute("stroke", strokeColor);
      arc.setAttribute("stroke-dashoffset", offset.toFixed(2));
    }
    const pctEl = card.querySelector("[data-role='pct']");
    if (pctEl) {
      if (hasScore) tweenNumber(pctEl, Math.round(pct), { decimals: 0, suffix: "%" });
      else pctEl.textContent = "—";
    }
    const subEl = card.querySelector("[data-role='status']");
    if (subEl) subEl.textContent = status;
  });
}

/* ---------- Structured AI 5 Clinical Brief Renderer ---------- */
function renderStructuredAi5Brief(markdown) {
  const container = document.getElementById("ai5-report-body");
  if (!container) return;
  const text = String(markdown || "").trim();
  if (!text) {
    container.innerHTML = `<div class="muted-state">No clinical brief returned.</div>`;
    return;
  }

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

function formatAi5ModeLabel(rawMode, synthesisPasses) {
  const m = String(rawMode || "").trim().toLowerCase();
  if (!m) return "";
  const isTwoPass = Number(synthesisPasses) === 2;
  if (m === "cache_hit" || m === "cached_llm" || m.includes("cache")) {
    return isTwoPass ? "Cached Brief · 2-Pass" : "Cached Brief";
  }
  if (m.includes("extractive") || m.includes("fallback")) return "Extractive Fallback";
  if (m.includes("ollama") || m.includes("qwen") || m.includes("live") || m.includes("llm")) {
    return isTwoPass ? "Qwen2.5 Live · 2-Pass" : "Qwen2.5 Live";
  }
  return rawMode;
}

async function loadClinicalReport(useCache = true) {
  const requestPid = state.selectedId;
  if (!requestPid) return;
  const body = document.getElementById("ai5-report-body");
  const cachedBtn = document.getElementById("run-cached-report-btn");
  const liveBtn = document.getElementById("run-live-report-btn");
  const modePill = document.getElementById("ai5-mode-pill");
  const activeBtn = useCache ? cachedBtn : liveBtn;

  state.isSynthesizing = true;
  updateSignalOrbState();
  if (modePill) {
    modePill.textContent = "";
    modePill.classList.add("hidden");
  }
  [cachedBtn, liveBtn].forEach((b) => {
    if (!b) return;
    b.disabled = true;
    b.setAttribute("aria-busy", "true");
  });
  if (cachedBtn) cachedBtn.textContent = "Cached";
  if (liveBtn) liveBtn.textContent = "Refresh AI";
  if (activeBtn) activeBtn.textContent = useCache ? "Loading..." : "Synthesizing...";

  body.innerHTML = `<div class="muted-state">${useCache ? `Loading clinical brief for ${esc(requestPid)}...` : `Synthesizing live Qwen2.5 brief for ${esc(requestPid)}...`}</div>`;
  try {
    const reportUrl =
      state.lang === "ar"
        ? `/api/patients/${encodeURIComponent(requestPid)}/report?lang=ar`
        : `/api/patients/${encodeURIComponent(requestPid)}/report`;
    const res = await apiJson(reportUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(state.lang === "ar" ? { use_cache: useCache, lang: "ar" } : { use_cache: useCache }),
    });
    if (state.selectedId !== requestPid) return;
    renderStructuredAi5Brief(res.report_markdown);
    state.latestCitations = res.citations || [];

    if (modePill) {
      const label = formatAi5ModeLabel(res.generation_mode, res.synthesis_passes);
      if (label) {
        modePill.textContent = label;
        modePill.className = `pill ${label.startsWith("Qwen2.5 Live") ? "pill-green" : label === "Extractive Fallback" ? "pill-amber" : "pill-soft"}`;
      } else {
        modePill.textContent = "";
        modePill.classList.add("hidden");
      }
    }

    const strip = document.getElementById("ai5-citations-strip");
    strip.innerHTML = state.latestCitations.length
      ? `<button type="button" class="citation-chip" data-open-drawer="history">
           ${state.latestCitations.length} Verified Q1/Q2 ${state.latestCitations.length === 1 ? "Study" : "Studies"} Cited &rarr;
         </button>`
      : "";
    renderCitationsDetail();
  } catch (err) {
    if (state.selectedId !== requestPid) return;
    body.innerHTML = `<div class="muted-state">Summary unavailable: ${esc(err.message)}</div>`;
  } finally {
    if (state.selectedId === requestPid) {
      state.isSynthesizing = false;
      [cachedBtn, liveBtn].forEach((b) => {
        if (!b) return;
        b.disabled = false;
        if (b.removeAttribute) b.removeAttribute("aria-busy");
      });
      if (cachedBtn) cachedBtn.textContent = t("cached_btn");
      if (liveBtn) liveBtn.textContent = t("refresh_ai");
      updateSignalOrbState();
    }
  }
}

/* ---------- Drawer & Shared Handlers ---------- */
function renderAssessmentsDrawer() {
  if (!state.overview) return;
  const pillsWrap = document.getElementById("drawer-metric-pills");
  if (pillsWrap) {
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
  }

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
    document.getElementById("hw-waveform-wrap").innerHTML = `<div class="muted-state" style="padding:24px;text-align:center;">${INSUFFICIENT_DATA_MSG}</div>`;
    return;
  }

  const cadVal = isFiniteNumber(gs.cadence_steps_min)
    ? `${fmt(gs.cadence_steps_min, 1)} <small style="font-size:12px;color:var(--text-muted)">steps/min</small>`
    : "not available";
  const symVal = isFiniteNumber(gs.symmetry_index) ? `${fmt(gs.symmetry_index, 1)}%` : "not available";
  const symSub = isFiniteNumber(gs.symmetry_index)
    ? Number(gs.symmetry_index) <= 15
      ? "Within 15% balanced threshold"
      : "Above 15% — review limb loading"
    : "not available";
  const hipVal = isFiniteNumber(gs.hip_rom_deg) ? `${fmt(gs.hip_rom_deg, 1)}°` : "not available";
  const kneeVal = isFiniteNumber(gs.knee_rom_deg) ? `${fmt(gs.knee_rom_deg, 1)}°` : "not available";

  document.getElementById("drawer-gait-metrics").innerHTML = `
    <div class="detail-box"><div class="detail-box-top"><span>Stepping Cadence</span></div><div class="detail-box-val">${cadVal}</div><div class="detail-box-sub">Filtered 8 Hz pace</div></div>
    <div class="detail-box"><div class="detail-box-top"><span>Left / Right Symmetry</span></div><div class="detail-box-val">${symVal}</div><div class="detail-box-sub">${symSub}</div></div>
    <div class="detail-box"><div class="detail-box-top"><span>Hip ROM</span></div><div class="detail-box-val">${hipVal}</div><div class="detail-box-sub">Target &ge; 25°</div></div>
    <div class="detail-box"><div class="detail-box-top"><span>Knee ROM</span></div><div class="detail-box-val">${kneeVal}</div><div class="detail-box-sub">Target &ge; 40°</div></div>
  `;

  const jh = (data && data.joint_health) || {};
  const joints = [["hip_l", "Left Hip Motor"], ["hip_r", "Right Hip Motor"], ["knee_l", "Left Knee Motor"], ["knee_r", "Right Knee Motor"]];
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
        const cls = !hasScore ? "pill-soft" : errActive || num < 40 ? "pill-red" : num < 75 ? "pill-orange" : "pill-green";
        const status = !hasScore ? "Unknown" : String(info.status || (num >= 75 ? "Healthy" : num >= 40 ? "Inspect" : "Critical"));
        const tempText = isFiniteNumber(info.peak_temp_c) ? `${fmt(info.peak_temp_c, 1)} °C` : "not available";
        const currText = isFiniteNumber(info.peak_current_a) ? `${fmt(info.peak_current_a, 1)} A` : "not available";
        const sub = errActive
          ? `Fault active (${info.unsafe_error_codes.join(", ")})`
          : `Peak ${tempText} · ${currText}`;
        const vibNote = info.vibration_imputed
          ? `<div class="detail-box-sub">vibration not recorded, typical value assumed</div>`
          : "";
        return `<div class="detail-box"><div class="detail-box-top"><span>${label}</span><span class="pill ${cls}">${esc(status)}</span></div><div class="detail-box-val">${hasScore ? `${fmt(sc, 0)}%` : "—"}</div><div class="detail-box-sub">${esc(sub)}</div>${vibNote}</div>`;
      })
      .join("");
  }

  const frames = (data && data.frames) || [];
  const hwWrap = document.getElementById("hw-waveform-wrap");
  if (!frames.length) {
    hwWrap.innerHTML = `<div class="muted-state" style="padding:24px;text-align:center;">${NO_DEVICE_MSG}</div>`;
    return;
  }

  const step = Math.max(1, Math.floor(frames.length / 60));
  const sampled = [];
  for (let i = 0; i < frames.length; i += step) sampled.push(frames[i]);

  const W = 580, H = 220, ML = 42, MR = 24, MT = 16;
  const cw = W - ML - MR;
  const xOf = (i) => ML + (i / Math.max(sampled.length - 1, 1)) * cw;
  const yTemp = (v) => MT + 78 - ((Math.min(82, Math.max(25, v)) - 25) / 57) * 72;
  const yCurr = (v) => 128 + 72 - (Math.min(16, Math.max(0, v)) / 16) * 68;

  const tempPts = sampled
    .map((f, i) => (isFiniteNumber(f.motor_temp_c) ? { x: xOf(i), y: yTemp(Number(f.motor_temp_c)) } : null))
    .filter(Boolean);
  if (!tempPts.length) {
    hwWrap.innerHTML = `<div class="muted-state" style="padding:24px;text-align:center;">Motor temperature not recorded</div>`;
    return;
  }
  const currPts = sampled
    .map((f, i) => (isFiniteNumber(f.motor_current_a) ? { x: xOf(i), y: yCurr(Number(f.motor_current_a)) } : null))
    .filter(Boolean);

  const tBez = buildSmoothBezier(tempPts, MT + 78, MT + 4);
  const cBez = currPts.length ? buildSmoothBezier(currPts, 200, 128) : { line: "" };

  hwWrap.innerHTML = `
    <svg data-hw-svg="1" viewBox="0 0 ${W} ${H}" width="100%" height="${H}" role="img" aria-label="Motor temperature and electrical current traces">
      <line x1="${ML}" y1="${yTemp(65)}" x2="${W - MR}" y2="${yTemp(65)}" stroke="var(--red-hold)" stroke-dasharray="5,4" stroke-width="1.3"/>
      <text x="${W - MR}" y="${yTemp(65) - 4}" text-anchor="end" fill="var(--red-hold)" font-size="12" font-weight="500">Temp Limit 65 °C</text>
      <path data-role="tempPath" d="${tBez.line}" fill="none" stroke="var(--accent-sage)" stroke-width="2.4" stroke-linecap="round"/>
      <text x="${ML}" y="${MT + 12}" fill="var(--text-secondary)" font-size="12" font-weight="600">Motor Temperature (°C)</text>
      <line x1="${ML}" y1="${yCurr(12)}" x2="${W - MR}" y2="${yCurr(12)}" stroke="var(--accent-orange)" stroke-dasharray="5,4" stroke-width="1.3"/>
      <text x="${W - MR}" y="${yCurr(12) - 4}" text-anchor="end" fill="var(--accent-orange)" font-size="12" font-weight="500">Current Limit 12 A</text>
      ${cBez.line ? `<path data-role="currPath" d="${cBez.line}" fill="none" stroke="var(--accent-orange)" stroke-width="2.2" stroke-linecap="round"/>` : ""}
      <text x="${ML}" y="140" fill="var(--text-secondary)" font-size="12" font-weight="600">Motor Current (A)</text>
    </svg>
  `;
}

async function loadHardwareDiagnostics() {
  try {
    const hw = await apiJson("/api/hardware/overview");
    state.hwData = hw;
    const cwru = hw.cwru_metrics || {};
    const splitA = cwru.split_a || {};
    const splitB = cwru.split_b || {};
    const macroF1A = isFiniteNumber(splitA.macro_f1) ? fmt(splitA.macro_f1, 4) : "not available";
    const macroF1B = isFiniteNumber(splitB.macro_f1) ? fmt(splitB.macro_f1, 4) : "not available";
    const irF1Raw = splitB.per_class && splitB.per_class.IR ? splitB.per_class.IR.f1 : null;
    const irF1B = isFiniteNumber(irF1Raw) ? fmt(irF1Raw, 4) : "not available";
    const prevV0 = cwru.previous_v0_baseline || null;
    const prevNote =
      prevV0 && isFiniteNumber(prevV0.split_a_macro_f1) && isFiniteNumber(prevV0.split_b_macro_f1)
        ? ` Previous V0 (12-feature) baseline: Split (a) ${fmt(prevV0.split_a_macro_f1, 4)}, Split (b) ${fmt(prevV0.split_b_macro_f1, 4)}.`
        : "";
    document.getElementById("cwru-benchmark-box").innerHTML = `
      <div class="precaution-card">
        <div class="precaution-head"><span>Offline industrial bearing benchmark (CWRU) — does not transfer to exoskeleton hardware</span><span class="pill pill-soft">Split (a) ${esc(macroF1A)} · Split (b) ${esc(macroF1B)}</span></div>
        <div class="precaution-body">Split (a) file-split Macro-F1: ${esc(macroF1A)} · Split (b) unseen fault-size Macro-F1: ${esc(macroF1B)} (inner-race IR F1: ${esc(irF1B)}).${esc(prevNote)} Separate from clinical patient records.</div>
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
    const planInput = document.getElementById("signoff-plan");
    if (planInput) planInput.value = allowed[0].name;
  }
  const planSubtitle = `<div class="muted-state" style="font-size:12px;margin-bottom:6px;">Draft options filtered by safety rules — physiotherapist chooses</div>`;
  const allowedHtml = allowed.map((p) => `<button type="button" class="plan-option ${p.name === state.selectedPlanName ? "selected" : ""}" data-plan-name="${esc(p.name)}"><div class="plan-option-top"><span>${esc(p.name)}</span><span class="pill pill-green">Draft · Eligible</span></div><div class="plan-option-sub">${esc(p.fitt || p.evidence_note || "")}</div></button>`).join("");
  const blockedHtml = blocked.length ? `<div class="muted-state" style="font-size:12px;padding-top:4px;"><strong>On hold (${blocked.length}):</strong> ${esc(blocked.map((b) => b.name).join(" · "))}</div>` : "";
  const planBox = document.getElementById("plan-gate-box");
  planBox.innerHTML = planSubtitle + allowedHtml + blockedHtml;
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
  if (!wrap || !hidden) return;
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
        summary_text: (document.getElementById("ai5-report-body").innerText || "").slice(0, 3000),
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
    if (btn.removeAttribute) btn.removeAttribute("aria-busy");
    btn.textContent = origLabel;
  }
}

async function runRagSearch() {
  const q = document.getElementById("rag-query-input").value.trim();
  const box = document.getElementById("rag-results-box");
  const btn = document.getElementById("rag-search-btn");
  if (!q || (btn && btn.disabled)) return;
  const origLabel = btn ? btn.textContent : "";
  if (btn) {
    btn.disabled = true;
    btn.setAttribute("aria-busy", "true");
    btn.textContent = "Searching...";
  }
  box.innerHTML = `<div class="muted-state">Searching peer-reviewed SCI studies...</div>`;
  try {
    const res = await apiJson(`/api/rag/search?q=${encodeURIComponent(q)}&k=4`);
    box.innerHTML = (res.hits || []).map((h) => `<div class="precaution-card"><div class="precaution-head"><span>${esc(h.title)}</span><span class="pill pill-sage">${esc(h.journal_quartile)} · ${esc(h.year)}</span></div><div class="precaution-body"><div style="font-size:12px;color:var(--text-muted);margin-bottom:4px;">DOI: ${esc(h.doi)} · ${esc(h.section)}</div>${esc(String(h.text || "").slice(0, 260))}...</div></div>`).join("");
  } catch (err) {
    box.innerHTML = `<div class="muted-state">Search unavailable: ${esc(err.message)}</div>`;
  } finally {
    if (btn) {
      btn.disabled = false;
      if (btn.removeAttribute) btn.removeAttribute("aria-busy");
      btn.textContent = origLabel;
    }
  }
}

async function runQaCopilot() {
  const q = document.getElementById("qa-question-input").value.trim();
  const box = document.getElementById("qa-answer-box");
  const btn = document.getElementById("qa-ask-btn");
  if (!q || !state.selectedId || (btn && btn.disabled)) return;
  const origLabel = btn ? btn.textContent : "";
  if (btn) {
    btn.disabled = true;
    btn.setAttribute("aria-busy", "true");
    btn.textContent = "Thinking...";
  }
  state.isSynthesizing = true;
  updateSignalOrbState();
  box.innerHTML = `<div class="muted-state">Reviewing ${esc(state.selectedId)}'s chart and verified studies...</div>`;
  try {
    const res = await apiJson(`/api/patients/${encodeURIComponent(state.selectedId)}/copilot`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: q, use_cache: true, lang: state.lang }),
    });
    const txt = String(res.answer_markdown || res.report_markdown || "");
    box.innerHTML = txt.split("\n").map((l) => (l.startsWith("### ") ? `<h4 style="margin:8px 0 4px;color:var(--accent-orange)">${esc(l.slice(4))}</h4>` : `<div>${esc(l)}</div>`)).join("");
  } catch (err) {
    box.innerHTML = `<div class="muted-state">Assistant unavailable: ${esc(err.message)}</div>`;
  } finally {
    if (btn) {
      btn.disabled = false;
      if (btn.removeAttribute) btn.removeAttribute("aria-busy");
      btn.textContent = origLabel;
    }
    state.isSynthesizing = false;
    updateSignalOrbState();
  }
}

function stopLiveStream() {
  if (state.liveRafId && typeof cancelAnimationFrame === "function") {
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
  const btn = document.getElementById("live-stream-btn");
  if (btn) {
    btn.classList.remove("btn-live-active");
    btn.textContent = "Live Stream";
  }
  updateLiveStreamButtonState();
  const banner = document.getElementById("live-stream-banner");
  if (banner) banner.classList.add("hidden");
  const mirrorEl = document.getElementById("unity-mirror-status");
  if (mirrorEl) {
    mirrorEl.textContent = "";
    mirrorEl.classList.add("hidden");
  }
  const busNote = document.getElementById("actuator-bus-note");
  if (busNote) busNote.classList.add("hidden");
  updateSignalOrbState();
}

async function refreshUnityMirrorStatus() {
  const mirrorEl = document.getElementById("unity-mirror-status");
  if (!mirrorEl || !state.liveSource) return;
  try {
    const s = await apiJson("/api/unity/mirror-status");
    if (!state.liveSource) return;
    const target = s.connect_hint || `${s.lan_ip || "127.0.0.1"}:${s.broker_port || 1883}`;
    const count = Number(s.connected_clients || 0);
    const topic = s.topic || "cosmos/exo/telemetry";
    mirrorEl.textContent = `Unity MQTT: ${target} · ${count} connected · topic ${topic}`;
    mirrorEl.classList.remove("hidden");
  } catch (_err) {
    // Keep live stream running smoothly even if status poll fails
  }
}

function renderA2ContextSummary() {
  const box = document.getElementById("a2-context-summary");
  if (!box) return;
  const ctx = state.overview && state.overview.a2_context;
  const insights = (ctx && Array.isArray(ctx.insights) && ctx.insights) || [];
  if (!insights.length) {
    box.innerHTML = "";
    box.classList.add("hidden");
    return;
  }
  const lines = [];
  for (const ins of insights) {
    const v = ins.values || {};
    const winLabel = v.window === "interim_vs_last" ? "Interim -> Latest" : v.window === "first_vs_last" ? "Baseline -> Latest" : "";
    if (ins.domain === "discordance") {
      if (ins.code === "WALKING_MEASURES_DISAGREE") {
        lines.push(`${winLabel ? `${winLabel}: ` : ""}Walking measures disagree across speed, endurance, and TUG.`);
      } else if (ins.code === "STRENGTH_MEETS_THRESHOLD_WALKING_BELOW_OR_UNTHRESHOLDED") {
        lines.push(`${winLabel ? `${winLabel}: ` : ""}Strength met threshold while walking trend was below or unthresholded.`);
      }
    } else if (ins.domain === "motor" && v.label && isFiniteNumber(v.before) && isFiniteNumber(v.after) && v.window === "first_vs_last") {
      lines.push(`${winLabel}: ${v.label} ${fmt(v.before, 1)} -> ${fmt(v.after, 1)} (${String(v.mcid_status || "").replace(/_/g, " ")}).`);
    } else if (ins.domain === "data_quality" && ins.code === "INTERPRETATION_UNKNOWN" && v.label) {
      lines.push(`${v.label} at ${v.checkpoint || "baseline"} recorded 0.0 (non-completion / interpretation unknown).`);
    }
    if (lines.length >= 3) break;
  }
  if (!lines.length) {
    box.innerHTML = "";
    box.classList.add("hidden");
    return;
  }
  box.innerHTML = `<div class="context-summary-title">Clinical Context (Stage 1)</div><ul class="context-summary-list">${lines.map((l) => `<li>${esc(l)}</li>`).join("")}</ul>`;
  box.classList.remove("hidden");
}

async function loadPersonalizedForecast(requestPid) {
  const badge = document.getElementById("local-forecast-badge");
  if (!badge || !requestPid || (state.overview && state.overview.is_demo)) {
    if (badge) {
      badge.textContent = "";
      badge.classList.add("hidden");
    }
    return;
  }
  try {
    const res = await apiJson(`/api/patients/${encodeURIComponent(requestPid)}/personalized-forecast`);
    if (state.selectedId !== requestPid) return;
    if (res.status === "unavailable" || res.reason_code === "no_validated_measured_model") {
      badge.textContent = "Patient-local forecast: withheld (no validated measured model)";
      badge.classList.remove("hidden");
    } else if (res.forecast && isFiniteNumber(res.forecast.predicted_mean)) {
      badge.textContent = `Patient-local experimental speed forecast (simulated only, Qwen-independent): ${fmt(res.forecast.predicted_mean, 3)} m/s`;
      badge.classList.remove("hidden");
    } else {
      badge.textContent = "";
      badge.classList.add("hidden");
    }
  } catch (_err) {
    if (state.selectedId !== requestPid) return;
    badge.textContent = "";
    badge.classList.add("hidden");
  }
}

function toggleLiveStream() {
  if (state.liveSource) {
    stopLiveStream();
    if (state.overview && state.overview.patient_device_data) {
      state.replayData = state.overview.patient_device_data;
      renderGaitOverview(state.overview.patient_device_data);
      renderAi3RingGauges(state.overview.patient_device_data.joint_health || {});
      renderGaitDrawer(state.overview.patient_device_data);
    } else {
      clearDeviceReadings();
    }
    if (state.overview) {
      renderHeroAndMetrics();
      renderPrecautionsAndPlans();
    }
    return;
  }
  if (typeof EventSource === "undefined") return;
  if (!isLiveDemoPatient(state.selectedId)) {
    updateLiveStreamButtonState();
    return;
  }

  const streamPid = state.selectedId;
  const btn = document.getElementById("live-stream-btn");
  if (btn) {
    btn.classList.add("btn-live-active");
    btn.textContent = "Stop Live";
  }

  const banner = document.getElementById("live-stream-banner");
  if (banner) {
    banner.textContent = `Simulated Live Stream (${streamPid})`;
    banner.classList.remove("hidden");
  }
  const busNote = document.getElementById("actuator-bus-note");
  if (busNote) busNote.classList.remove("hidden");

  setSourcePill("gait-source-pill", "Simulated", true);
  setSourcePill("motor-source-pill", "Simulated", true);

  state.liveSamples.clear();
  state.liveMaxK = -1;
  state.liveHeadK = 0;
  const es = new EventSource(`/api/telemetry/live-stream?patient_id=${encodeURIComponent(streamPid)}`);
  state.liveSource = es;
  updateSignalOrbState();
  refreshUnityMirrorStatus();
  es.onmessage = (ev) => {
    try {
      if (state.selectedId !== streamPid) {
        stopLiveStream();
        return;
      }
      const data = JSON.parse(ev.data);
      if (Number(data.tick || 0) % 15 === 0) {
        refreshUnityMirrorStatus();
      }
      state.replayData = data;
      const incoming = data.frames || [];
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
        renderGaitOverview(data);
      } else {
        renderGaitOverview(data);
        startLiveRafLoop();
      }
      renderAi3RingGauges(data.joint_health || {});

      // Update live demo patient's alert banner & clearance from SSE tick (never runs for non-live patients)
      const liveCl = data.live_clearance;
      if (banner && liveCl) {
        banner.textContent = `Simulated Live Stream (${streamPid}) · ${liveCl.label}`;
      }
      if (state.overview && state.overview.patient_id === streamPid && isLiveDemoPatient(streamPid)) {
        state.overview.alerts = data.live_alerts || [];
        if (data.live_plan_gate) state.overview.plan_gate = data.live_plan_gate;
        if (liveCl) {
          state.overview.clearance = liveCl;
          const clEl = document.getElementById("hero-clearance");
          if (clEl) clEl.className = `clearance-badge clearance-${liveCl.level}`;
          const clTxt = document.getElementById("hero-clearance-text");
          if (clTxt) {
            clTxt.textContent =
              liveCl.level === "hold"
                ? "Exoskeleton on Hold"
                : liveCl.level === "caution"
                ? "Proceed with Precautions"
                : "Ready for Exoskeleton";
          }
        }
        renderPrecautionsAndPlans();
      }

      const drawer = document.getElementById("detail-drawer");
      if (drawer && !drawer.classList.contains("hidden")) {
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

function setupClinicModals() {
  const openModal = (id) => {
    const el = document.getElementById(id);
    if (el) el.classList.remove("hidden");
  };
  const closeModal = (id) => {
    const el = document.getElementById(id);
    if (el) el.classList.add("hidden");
  };

  document.querySelectorAll("[data-close-modal]").forEach((btn) => {
    btn.addEventListener("click", () => closeModal(btn.getAttribute("data-close-modal")));
  });

  const newBtn = document.getElementById("new-patient-btn");
  if (newBtn) {
    newBtn.addEventListener("click", () => {
      const errEl = document.getElementById("clinic-patient-error");
      if (errEl) errEl.classList.add("hidden");
      openModal("clinic-patient-modal");
    });
  }

  const logAssessBtn = document.getElementById("log-assessment-btn");
  if (logAssessBtn) {
    logAssessBtn.addEventListener("click", () => {
      const errEl = document.getElementById("clinic-assessment-error");
      if (errEl) errEl.classList.add("hidden");
      openModal("clinic-assessment-modal");
    });
  }

  const editScreenBtn = document.getElementById("edit-screening-btn");
  if (editScreenBtn) {
    editScreenBtn.addEventListener("click", () => {
      const rowsBox = document.getElementById("clinic-screening-rows");
      const errEl = document.getElementById("clinic-screening-error");
      if (errEl) errEl.classList.add("hidden");
      const catalog = (state.overview && state.overview.screening_catalog) || [];
      const itemLabels = (I18N[state.lang] && I18N[state.lang].screening_items) || I18N.en.screening_items;
      if (rowsBox) {
        rowsBox.innerHTML = catalog
          .map(
            (item) => `
            <div class="screening-row">
              <span>${esc(itemLabels[item.key] || item.label)}</span>
              <select class="glass-input" data-screen-key="${esc(item.key)}">
                <option value="unknown" ${item.state === "unknown" ? "selected" : ""}>${state.lang === "ar" ? "غير مُقيَّم" : "Not Assessed"}</option>
                <option value="cleared" ${item.state === "cleared" ? "selected" : ""}>${state.lang === "ar" ? "سليم / مصرح" : "Cleared"}</option>
                <option value="contraindicated" ${item.state === "contraindicated" ? "selected" : ""}>${state.lang === "ar" ? "مانع استخدام" : "Contraindication"}</option>
              </select>
            </div>`
          )
          .join("");
      }
      openModal("clinic-screening-modal");
    });
  }

  const markAllBtn = document.getElementById("mark-all-cleared-btn");
  if (markAllBtn) {
    markAllBtn.addEventListener("click", () => {
      document.querySelectorAll("#clinic-screening-rows select[data-screen-key]").forEach((sel) => {
        sel.value = "cleared";
      });
    });
  }

  const patientForm = document.getElementById("clinic-patient-form");
  if (patientForm) {
    patientForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const errEl = document.getElementById("clinic-patient-error");
      if (errEl) errEl.classList.add("hidden");
      const fd = new FormData(patientForm);
      const numOrNull = (k) => {
        const v = String(fd.get(k) || "").trim();
        return v === "" ? null : Number(v);
      };
      const baseline = {};
      ["lems", "walk_10m_speed_ms", "walk_6m_dist_m", "tug_sec", "wisci_ii", "scim_iii", "mas_score"].forEach((k) => {
        const val = numOrNull(k);
        if (val !== null && Number.isFinite(val)) baseline[k] = val;
      });
      const payload = {
        age: Number(fd.get("age")),
        sex: String(fd.get("sex") || "M"),
        injury_level: String(fd.get("injury_level") || "").trim(),
        ais_grade: String(fd.get("ais_grade") || "C"),
        days_post_injury: numOrNull("days_post_injury"),
        baseline_assessment: Object.keys(baseline).length ? baseline : null,
      };
      try {
        const created = await apiJson("/api/patients", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        closeModal("clinic-patient-modal");
        patientForm.reset();
        const pData = await apiJson("/api/patients");
        state.patients = pData.patients || [];
        state.demoPatients = pData.demo_patients || [];
        await selectPatient(created.patient_id);
      } catch (err) {
        if (errEl) {
          errEl.textContent = err.message;
          errEl.classList.remove("hidden");
        }
      }
    });
  }

  const assessForm = document.getElementById("clinic-assessment-form");
  if (assessForm) {
    assessForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!state.selectedId) return;
      const errEl = document.getElementById("clinic-assessment-error");
      if (errEl) errEl.classList.add("hidden");
      const fd = new FormData(assessForm);
      const payload = {};
      const stage = String(fd.get("assessment_stage") || "").trim();
      if (stage) payload.assessment_stage = stage;
      ["lems", "walk_10m_speed_ms", "walk_6m_dist_m", "tug_sec", "wisci_ii", "scim_iii", "mas_score"].forEach((k) => {
        const v = String(fd.get(k) || "").trim();
        if (v !== "") payload[k] = Number(v);
      });
      try {
        await apiJson(`/api/patients/${encodeURIComponent(state.selectedId)}/assessments`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        closeModal("clinic-assessment-modal");
        assessForm.reset();
        await selectPatient(state.selectedId);
      } catch (err) {
        if (errEl) {
          errEl.textContent = err.message;
          errEl.classList.remove("hidden");
        }
      }
    });
  }

  const screenForm = document.getElementById("clinic-screening-form");
  if (screenForm) {
    screenForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!state.selectedId) return;
      const errEl = document.getElementById("clinic-screening-error");
      if (errEl) errEl.classList.add("hidden");
      const screening = {};
      document.querySelectorAll("#clinic-screening-rows select[data-screen-key]").forEach((sel) => {
        screening[sel.getAttribute("data-screen-key")] = sel.value;
      });
      try {
        await apiJson(`/api/patients/${encodeURIComponent(state.selectedId)}/screening`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ screening }),
        });
        closeModal("clinic-screening-modal");
        await selectPatient(state.selectedId);
      } catch (err) {
        if (errEl) {
          errEl.textContent = err.message;
          errEl.classList.remove("hidden");
        }
      }
    });
  }
}

function setupLanguageToggle() {
  let saved = "en";
  try {
    if (typeof localStorage !== "undefined") {
      saved = localStorage.getItem("cosmos_ui_lang") || "en";
    }
  } catch (_err) {
    saved = "en";
  }
  applyLanguage(saved, { reloadReport: false });
  const btn = document.getElementById("lang-toggle-btn");
  if (btn) {
    btn.addEventListener("click", () => {
      applyLanguage(state.lang === "ar" ? "en" : "ar", { reloadReport: true });
    });
  }
}

async function boot() {
  setupThemeAndActions();
  setupDrawer();
  setupTooltip();
  setupSignoffSegmented();
  setupClinicModals();
  setupLanguageToggle();

  document.getElementById("showcase-only-toggle").addEventListener("change", renderPatientList);
  document.getElementById("patient-search").addEventListener("input", renderPatientList);
  document.getElementById("live-stream-btn").addEventListener("click", toggleLiveStream);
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
  if (defaultPid) await selectPatient(defaultPid);
}

boot();
