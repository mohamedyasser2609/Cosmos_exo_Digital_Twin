/* Stride Twin — Executive Presentation Controller (100% Offline Vanilla ES6) */

(function () {
  "use strict";

  const slides = window.STRIDE_SLIDES || [];
  let currentIdx = 0;
  let notesOpen = false;
  let overviewOpen = false;

  // Slide 5 live animation state
  let waveRafId = null;
  let thermalHoldActive = false;
  let simTemp = 39.4;
  let simCurr = 4.1;
  let wavePhase = 0;
  let stepAmp = 1.0;

  // DOM references
  const stageEl = document.getElementById("slide-stage");
  const progressFill = document.getElementById("progress-fill");
  const sectionPill = document.getElementById("section-pill");
  const counterCurrent = document.getElementById("counter-current");
  const counterTotal = document.getElementById("counter-total");
  const btnPrev = document.getElementById("btn-prev");
  const btnNext = document.getElementById("btn-next");
  const btnOverview = document.getElementById("btn-overview");
  const btnNotes = document.getElementById("btn-notes");
  const btnFullscreen = document.getElementById("btn-fullscreen");
  const slideCounterBtn = document.getElementById("slide-counter");
  const brandHome = document.getElementById("brand-home");

  const notesDrawer = document.getElementById("notes-drawer");
  const notesSlideLabel = document.getElementById("notes-slide-label");
  const notesBody = document.getElementById("notes-body");
  const notesClose = document.getElementById("notes-close");

  const overviewModal = document.getElementById("overview-modal");
  const overviewGrid = document.getElementById("overview-grid");
  const overviewClose = document.getElementById("overview-close");

  function pad2(n) {
    return String(n).padStart(2, "0");
  }

  function stopWaveLoop() {
    if (waveRafId !== null) {
      cancelAnimationFrame(waveRafId);
      waveRafId = null;
    }
  }

  function goToSlide(index, dir = "next") {
    if (!slides.length) return;
    const clamped = Math.max(0, Math.min(slides.length - 1, index));
    stopWaveLoop();
    currentIdx = clamped;
    const slide = slides[currentIdx];

    // Update header & footer chrome
    sectionPill.textContent = slide.section;
    counterCurrent.textContent = pad2(currentIdx + 1);
    counterTotal.textContent = pad2(slides.length);
    progressFill.style.width = `${((currentIdx + 1) / slides.length) * 100}%`;
    btnPrev.disabled = currentIdx === 0;
    btnNext.disabled = currentIdx === slides.length - 1;

    // Update Presenter Notes
    notesSlideLabel.textContent = `Slide ${currentIdx + 1}: ${slide.title}`;
    notesBody.textContent = slide.notes;

    // Render Slide
    const dirClass = dir === "prev" ? "dir-prev" : "";
    stageEl.innerHTML = `<section class="slide-container ${dirClass}" data-slide-id="${slide.id}">${slide.render()}</section>`;

    // Bind slide-specific interactive widgets
    if (slide.id === "solution") initArchitectureWidget();
    if (slide.id === "safety-gate") initSafetyGateWidget();
    if (slide.id === "gait-hardware") initWaveformWidget();
    if (slide.id === "copilot") initCopilotPipelineWidget();
    if (slide.id === "proof") initKpiCountUps();

    if (overviewOpen) renderOverviewGrid();
  }

  /* ---------- Slide 3: Interactive Architecture ---------- */
  function initArchitectureWidget() {
    const modules = window.STRIDE_ARCH_MODULES || {};
    const btns = stageEl.querySelectorAll(".arch-node");

    const selectModule = (key) => {
      const m = modules[key];
      if (!m) return;
      btns.forEach((b) => b.classList.toggle("active", b.dataset.arch === key));
      const setTxt = (id, val) => {
        const el = document.getElementById(id);
        if (el) el.textContent = val;
      };
      setTxt("arch-detail-code", m.code);
      setTxt("arch-detail-title", m.title);
      setTxt("arch-detail-role", m.role);
      setTxt("arch-detail-inputs", m.inputs);
      setTxt("arch-detail-outputs", m.outputs);
      setTxt("arch-detail-boundary", m.boundary);

      // Highlight SVG nodes & edges
      ["ai13", "ai2", "ai4", "ai5", "unity"].forEach((k) => {
        const g = document.getElementById(`svg-node-${k}`);
        if (!g) return;
        const rect = g.querySelector("rect");
        if (!rect) return;
        if (k === key) {
          rect.setAttribute("stroke", "#14B8A6");
          rect.setAttribute("stroke-width", "2.6");
          rect.setAttribute("fill", "rgba(20,184,166,0.18)");
        } else {
          rect.setAttribute("stroke", "#334155");
          rect.setAttribute("stroke-width", "1.6");
          rect.setAttribute("fill", "#111827");
        }
      });

      const edgeMap = {
        ai13: ["edge-ai13-ai4", "edge-ai13-unity"],
        ai2: ["edge-ai2-ai4"],
        ai4: ["edge-ai13-ai4", "edge-ai2-ai4", "edge-ai4-ai5", "edge-ai4-unity"],
        ai5: ["edge-ai4-ai5"],
        unity: ["edge-ai13-unity", "edge-ai4-unity"]
      };
      ["edge-ai13-ai4", "edge-ai2-ai4", "edge-ai4-ai5", "edge-ai13-unity", "edge-ai4-unity"].forEach((eid) => {
        const path = document.getElementById(eid);
        if (!path) return;
        const active = (edgeMap[key] || []).includes(eid);
        path.setAttribute("stroke", active ? "#14B8A6" : "rgba(148,163,184,0.22)");
        path.setAttribute("stroke-width", active ? "2.8" : "1.8");
        path.classList.toggle("dash-flow", active);
      });
    };

    btns.forEach((b) => {
      b.addEventListener("click", () => selectModule(b.dataset.arch));
    });
    selectModule("ai4");
  }

  /* ---------- Slide 4: Interactive Fail-Closed Safety Gate ---------- */
  function initSafetyGateWidget() {
    const tMissing = document.getElementById("tog-missing-screen");
    const tThermal = document.getElementById("tog-thermal-fault");
    const tAsym = document.getElementById("tog-asym-fatigue");
    const tContra = document.getElementById("tog-contra");

    const evaluate = () => {
      const missing = Boolean(tMissing && tMissing.checked);
      const thermal = Boolean(tThermal && tThermal.checked);
      const asym = Boolean(tAsym && tAsym.checked);
      const contra = Boolean(tContra && tContra.checked);

      const banner = document.getElementById("safety-demo-banner");
      const codeEl = document.getElementById("safety-demo-code");
      const pillEl = document.getElementById("safety-demo-pill");
      const descEl = document.getElementById("safety-demo-desc");
      const reasonsEl = document.getElementById("safety-demo-reasons");
      if (!banner || !codeEl || !pillEl || !descEl || !reasonsEl) return;

      const reasons = [];
      let stateCls = "state-clear";
      let code = "CLEAR FOR EXOSKELETON";
      let pillTxt = "EXO ELIGIBLE";
      let pillCls = "pill pill-teal";
      let desc = "All 10 pre-session screening items are cleared and live telemetry is nominal. Draft therapy plans remain unranked pending physiotherapist sign-off.";

      if (contra || thermal) {
        stateCls = "state-hold";
        code = "CLINICAL HOLD · EXO BLOCKED";
        pillTxt = "EXO BLOCKED";
        pillCls = "pill pill-crimson";
        desc = "Hard safety interlock engaged. All upright exoskeleton therapy plans are blocked immediately; only non-exoskeleton seated conditioning remains eligible.";
        if (contra) reasons.push("<strong>CONTRA_ACTIVE:</strong> Unresolved medical contraindication blocks upright exoskeleton weight-bearing.");
        if (thermal) reasons.push("<strong>FLAG_ACTUATOR_THERMAL_CURRENT:</strong> Actuator &gt;65 °C or &gt;12 A &mdash; stepping paused to neutral hold.");
      } else if (missing) {
        stateCls = "state-incomplete";
        code = "SCREENING_INCOMPLETE";
        pillTxt = "NOT CLEARED";
        pillCls = "pill pill-amber";
        desc = "Fail-closed screening rule active: one or more of the 10 pre-session medical checks are unrecorded. Exoskeleton walking is withheld until documented.";
        reasons.push("<strong>SCREENING_INCOMPLETE:</strong> Missing bone density / DVT verification blocks exoskeleton clearance.");
      } else if (asym) {
        stateCls = "state-caution";
        code = "PROCEED WITH PRECAUTIONS";
        pillTxt = "PRECAUTIONS";
        pillCls = "pill pill-amber";
        desc = "Patient cleared for supervised session with active biomechanical precautions. Physiotherapist reviews interval rest and bilateral cueing options.";
      }

      if (asym) {
        reasons.push("<strong>FLAG_ASYMMETRY / FLAG_FATIGUE:</strong> Bilateral stance difference &gt;15% or cadence drop &ge;15% (motion proxy).");
      }
      if (!reasons.length) {
        reasons.push("<strong>All 10 Screening Items:</strong> Cleared &amp; documented.");
        reasons.push("<strong>Allowed Draft Options:</strong> Exoskeleton &amp; seated conditioning options open for clinician selection.");
      } else {
        reasons.push(
          contra || thermal || missing
            ? "<strong>Allowed Fallback:</strong> Seated balance, stretching &amp; tone management (no exoskeleton)."
            : "<strong>Recommended Focus:</strong> Short-bout interval stepping + unilateral weight-shift cueing."
        );
      }

      banner.className = `safety-banner ${stateCls}`;
      codeEl.textContent = code;
      pillEl.className = pillCls;
      pillEl.textContent = pillTxt;
      descEl.textContent = desc;
      reasonsEl.innerHTML = reasons.map((r) => `<li>${r}</li>`).join("");
    };

    [tMissing, tThermal, tAsym, tContra].forEach((el) => {
      if (el) el.addEventListener("change", evaluate);
    });
    evaluate();
  }

  /* ---------- Slide 5: Live 50 Hz Waveform & Thermal Hold ---------- */
  function initWaveformWidget() {
    const canvas = document.getElementById("gait-canvas");
    const btnSim = document.getElementById("btn-sim-thermal");
    if (!canvas) return;
    const ctx = canvas.getContext("2d");

    thermalHoldActive = false;
    simTemp = 39.4;
    simCurr = 4.1;
    stepAmp = 1.0;

    const updateButtonUI = () => {
      if (!btnSim) return;
      btnSim.textContent = thermalHoldActive ? "Cool Down & Resume" : "Simulate Thermal Hold";
      btnSim.classList.toggle("active-hold", thermalHoldActive);
    };

    if (btnSim) {
      btnSim.addEventListener("click", () => {
        thermalHoldActive = !thermalHoldActive;
        updateButtonUI();
      });
    }
    updateButtonUI();

    const histLen = 220;
    const leftBuf = new Array(histLen).fill(4);
    const rightBuf = new Array(histLen).fill(4);

    // Pre-seed smooth gait cycles
    for (let i = 0; i < histLen; i++) {
      const phL = (i * 0.028) % 1;
      const phR = (phL + 0.5) % 1;
      leftBuf[i] = 4 + 48 * Math.exp(-0.5 * Math.pow((phL - 0.78) / 0.095, 2));
      rightBuf[i] = 4 + 47 * Math.exp(-0.5 * Math.pow((phR - 0.78) / 0.095, 2));
    }

    const cadEl = document.getElementById("live-cadence");
    const symEl = document.getElementById("live-sym");
    const romEl = document.getElementById("live-rom");
    const motorEl = document.getElementById("live-motor-status");
    const waveSub = document.getElementById("wave-status-sub");
    const badgeEl = document.getElementById("thermal-badge");
    const arcEl = document.getElementById("thermal-arc");
    const tempTxt = document.getElementById("thermal-temp-text");
    const currTxt = document.getElementById("thermal-curr-text");

    const tick = () => {
      // Smoothly ramp temperature, current, and stepping amplitude
      const targetTemp = thermalHoldActive ? 71.8 : 39.4;
      const targetCurr = thermalHoldActive ? 13.4 : 4.1;
      simTemp += (targetTemp - simTemp) * 0.045;
      simCurr += (targetCurr - simCurr) * 0.045;

      const isHold = simTemp >= 65.0 || simCurr >= 12.0;
      const targetAmp = isHold ? 0.0 : 1.0;
      stepAmp += (targetAmp - stepAmp) * 0.08;

      wavePhase = (wavePhase + 0.024 * Math.max(0.02, stepAmp)) % 1.0;
      const phL = wavePhase;
      const phR = (wavePhase + 0.5) % 1.0;

      const kL = 4 + 48 * stepAmp * Math.exp(-0.5 * Math.pow((phL - 0.78) / 0.095, 2));
      const kR = 4 + 47 * stepAmp * Math.exp(-0.5 * Math.pow((phR - 0.78) / 0.095, 2));
      leftBuf.push(kL);
      leftBuf.shift();
      rightBuf.push(kR);
      rightBuf.shift();

      // Draw waveform
      const w = canvas.width;
      const h = canvas.height;
      ctx.clearRect(0, 0, w, h);

      // Grid lines
      ctx.strokeStyle = "rgba(148,163,184,0.12)";
      ctx.lineWidth = 1;
      for (let g = 1; g <= 3; g++) {
        const y = (h / 4) * g;
        ctx.beginPath();
        ctx.moveTo(0, y);
        ctx.lineTo(w, y);
        ctx.stroke();
      }

      const mapY = (deg) => h - 18 - (deg / 62) * (h - 32);

      // Right knee (amber dashed)
      ctx.save();
      ctx.strokeStyle = isHold ? "rgba(239,68,68,0.55)" : "rgba(245,158,11,0.85)";
      ctx.lineWidth = 2;
      ctx.setLineDash([5, 4]);
      ctx.beginPath();
      for (let i = 0; i < histLen; i++) {
        const x = (i / (histLen - 1)) * w;
        const y = mapY(rightBuf[i]);
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }
      ctx.stroke();
      ctx.restore();

      // Left knee (teal or crimson)
      ctx.strokeStyle = isHold ? "#EF4444" : "#14B8A6";
      ctx.lineWidth = 2.6;
      ctx.beginPath();
      for (let i = 0; i < histLen; i++) {
        const x = (i / (histLen - 1)) * w;
        const y = mapY(leftBuf[i]);
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }
      ctx.stroke();

      // Update live telemetry readouts
      if (cadEl) cadEl.textContent = isHold ? "0 /min" : `${Math.round(98 * stepAmp)} /min`;
      if (symEl) symEl.textContent = isHold ? "Paused" : "1.8%";
      if (romEl) romEl.textContent = `${(51.2 * stepAmp + 4 * (1 - stepAmp)).toFixed(1)}°`;
      if (motorEl) {
        motorEl.textContent = isHold ? "HOLD" : simTemp > 55 ? "Warming" : "Healthy";
        motorEl.style.color = isHold ? "#FCA5A5" : simTemp > 55 ? "#FCD34D" : "#5EEAD4";
      }
      if (waveSub) {
        waveSub.textContent = isHold
          ? "PROTECTIVE THERMAL HOLD — Stepping paused to neutral rest posture"
          : "Left Knee (Teal) · Right Knee (Amber) · Smooth 50 Hz stepping active";
      }
      if (badgeEl) {
        badgeEl.className = `pill ${isHold ? "pill-crimson" : simTemp > 55 ? "pill-amber" : "pill-teal"}`;
        badgeEl.textContent = isHold ? "CLINICAL HOLD" : simTemp > 55 ? "THERMAL RISE" : "NOMINAL";
      }
      if (tempTxt) tempTxt.textContent = `${simTemp.toFixed(1)}°C`;
      if (currTxt) currTxt.textContent = `${simCurr.toFixed(1)} A · Limit 65°C / 12 A`;
      if (arcEl) {
        const pct = Math.max(0.08, Math.min(1, (simTemp - 25) / 55));
        arcEl.setAttribute("stroke-dashoffset", String((270 * (1 - pct)).toFixed(1)));
        arcEl.setAttribute("stroke", isHold ? "#EF4444" : simTemp > 55 ? "#F59E0B" : "#14B8A6");
      }

      waveRafId = requestAnimationFrame(tick);
    };

    waveRafId = requestAnimationFrame(tick);
  }

  /* ---------- Slide 7: Interactive AI 5 Pipeline ---------- */
  function initCopilotPipelineWidget() {
    const stages = window.STRIDE_AI5_STAGES || [];
    const cards = stageEl.querySelectorAll(".pipe-card");
    const selectStage = (idx) => {
      const st = stages[idx];
      if (!st) return;
      cards.forEach((c) => c.classList.toggle("active", Number(c.dataset.stage) === idx));
      const nEl = document.getElementById("ai5-detail-num");
      const tEl = document.getElementById("ai5-detail-title");
      const dEl = document.getElementById("ai5-detail-text");
      if (nEl) nEl.textContent = st.num;
      if (tEl) tEl.textContent = st.title;
      if (dEl) dEl.textContent = st.detail;
    };
    cards.forEach((c) => {
      c.addEventListener("click", () => selectStage(Number(c.dataset.stage)));
    });
  }

  /* ---------- Slide 9: KPI Count-Up Animation ---------- */
  function initKpiCountUps() {
    const els = stageEl.querySelectorAll(".kpi-num[data-count]");
    const reduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    els.forEach((el) => {
      const target = Number(el.dataset.count);
      const suffix = el.dataset.suffix || "";
      if (reduced || !Number.isFinite(target)) {
        el.textContent = target.toLocaleString() + suffix;
        return;
      }
      const start = performance.now();
      const dur = 680;
      const step = (now) => {
        const t = Math.min(1, (now - start) / dur);
        const eased = 1 - Math.pow(1 - t, 3);
        const val = Math.round(target * eased);
        el.textContent = val.toLocaleString() + suffix;
        if (t < 1) requestAnimationFrame(step);
      };
      requestAnimationFrame(step);
    });
  }

  /* ---------- Overview Grid & Presenter Notes ---------- */
  function renderOverviewGrid() {
    overviewGrid.innerHTML = slides
      .map(
        (s, i) => `
        <button type="button" class="overview-tile ${i === currentIdx ? "current" : ""}" data-jump="${i}">
          <div class="overview-tile-top">
            <span>SLIDE ${pad2(i + 1)}</span>
            <span>${s.section}</span>
          </div>
          <div class="overview-tile-title">${s.title}</div>
          <div class="overview-tile-sub">${s.shortSub}</div>
        </button>
      `
      )
      .join("");
    overviewGrid.querySelectorAll(".overview-tile").forEach((tile) => {
      tile.addEventListener("click", () => {
        const idx = Number(tile.dataset.jump);
        setOverviewOpen(false);
        goToSlide(idx, idx >= currentIdx ? "next" : "prev");
      });
    });
  }

  function setOverviewOpen(open) {
    overviewOpen = open;
    overviewModal.classList.toggle("hidden", !open);
    btnOverview.classList.toggle("active", open);
    if (open) renderOverviewGrid();
  }

  function setNotesOpen(open) {
    notesOpen = open;
    notesDrawer.classList.toggle("hidden", !open);
    btnNotes.classList.toggle("active", open);
  }

  function toggleFullscreen() {
    if (!document.fullscreenElement) {
      document.documentElement.requestFullscreen?.().catch(() => {});
    } else {
      document.exitFullscreen?.().catch(() => {});
    }
  }

  /* ---------- Event Wiring ---------- */
  btnPrev.addEventListener("click", () => goToSlide(currentIdx - 1, "prev"));
  btnNext.addEventListener("click", () => goToSlide(currentIdx + 1, "next"));
  btnOverview.addEventListener("click", () => setOverviewOpen(!overviewOpen));
  slideCounterBtn.addEventListener("click", () => setOverviewOpen(!overviewOpen));
  overviewClose.addEventListener("click", () => setOverviewOpen(false));
  overviewModal.addEventListener("click", (e) => {
    if (e.target === overviewModal) setOverviewOpen(false);
  });

  btnNotes.addEventListener("click", () => setNotesOpen(!notesOpen));
  notesClose.addEventListener("click", () => setNotesOpen(false));
  btnFullscreen.addEventListener("click", toggleFullscreen);

  brandHome.addEventListener("click", () => goToSlide(0, "prev"));
  brandHome.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      goToSlide(0, "prev");
    }
  });

  document.addEventListener("keydown", (e) => {
    const tag = (e.target && e.target.tagName) || "";
    if (tag === "INPUT" || tag === "TEXTAREA") return;

    if (e.key === "Escape") {
      if (overviewOpen) setOverviewOpen(false);
      else if (notesOpen) setNotesOpen(false);
      return;
    }
    if (e.key === "g" || e.key === "G") {
      e.preventDefault();
      setOverviewOpen(!overviewOpen);
      return;
    }
    if (e.key === "n" || e.key === "N") {
      e.preventDefault();
      setNotesOpen(!notesOpen);
      return;
    }
    if (e.key === "f" || e.key === "F") {
      e.preventDefault();
      toggleFullscreen();
      return;
    }
    if (overviewOpen) return;

    if (e.key === "ArrowRight" || e.key === "PageDown" || e.key === " ") {
      e.preventDefault();
      goToSlide(currentIdx + 1, "next");
    } else if (e.key === "ArrowLeft" || e.key === "PageUp") {
      e.preventDefault();
      goToSlide(currentIdx - 1, "prev");
    } else if (e.key === "Home") {
      e.preventDefault();
      goToSlide(0, "prev");
    } else if (e.key === "End") {
      e.preventDefault();
      goToSlide(slides.length - 1, "next");
    }
  });

  // Touch / Swipe navigation
  let touchStartX = null;
  let touchStartY = null;
  stageEl.addEventListener("touchstart", (e) => {
    if (e.touches.length !== 1) return;
    touchStartX = e.touches[0].clientX;
    touchStartY = e.touches[0].clientY;
  }, { passive: true });

  stageEl.addEventListener("touchend", (e) => {
    if (touchStartX === null || touchStartY === null) return;
    const dx = e.changedTouches[0].clientX - touchStartX;
    const dy = e.changedTouches[0].clientY - touchStartY;
    touchStartX = null;
    touchStartY = null;
    if (Math.abs(dx) > 48 && Math.abs(dx) > Math.abs(dy) * 1.4) {
      if (dx < 0) goToSlide(currentIdx + 1, "next");
      else goToSlide(currentIdx - 1, "prev");
    }
  }, { passive: true });

  // Boot slide 1
  goToSlide(0, "next");
})();
