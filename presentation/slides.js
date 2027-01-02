/* Stride Twin — 11-Slide Executive Deck Content & Interactive Templates */

window.STRIDE_ARCH_MODULES = {
  "ai13": {
    code: "AI 1 + AI 3",
    title: "Real-Time Gait & Actuator Telemetry",
    role: "Processes 50 Hz joint kinematics (hip/knee ROM, cadence, bilateral symmetry, fatigue proxy) alongside actuator thermal, current, and bearing anomaly scoring.",
    inputs: "50 Hz joint angles, foot pressure sensors, motor temperature, current draw, error codes.",
    outputs: "Filtered gait metrics, bilateral asymmetry & fatigue flags, actuator health scores, protective hold trigger.",
    boundary: "Pure deterministic DSP & local anomaly scoring — zero LLM involvement."
  },
  "ai2": {
    code: "AI 2",
    title: "Patient-Local Longitudinal Tracking (N=1)",
    role: "Tracks all 6 standard SCI scales (LEMS, 10MWT, 6MWT, TUG, WISCI-II, SCIM-III) with MCID context, non-completion baseline guards, and strict single-patient isolation.",
    inputs: "One exact patient's longitudinal SQLite assessments & session history (WHERE patient_id = ?).",
    outputs: "Stage 1 clinical-context insights, MCID deltas, and honest withheld/experimental status.",
    boundary: "Zero cross-patient data pooling, zero group priors, zero invented clinical forecasts."
  },
  "ai4": {
    code: "AI 4",
    title: "Deterministic Fail-Closed Safety Gate",
    role: "Evaluates 10 pre-session crutch-exoskeleton medical screening items plus live hardware/gait interlocks before any therapy option is shown.",
    inputs: "10-item screening checklist, spasticity (MAS), lesion level, live actuator & gait thresholds.",
    outputs: "CLEAR, PROCEED WITH PRECAUTIONS, SCREENING_INCOMPLETE, or CLINICAL HOLD (blocks exoskeleton).",
    boundary: "Hard Python rules execute independently of AI 5 and cannot be overridden by any LLM."
  },
  "ai5": {
    code: "AI 5",
    title: "Offline Evidence-Grounded Clinical Copilot",
    role: "Synthesizes structured clinical briefs locally using Qwen2.5 7B on one 8 GB GPU, grounded in 4,456 peer-reviewed papers with 2-pass auditing and post-generation verification.",
    inputs: "Validated single-patient chart, AI 4 alerts, Stage 1 context, offline BM25 primary + counter-evidence passages.",
    outputs: "Citation-verified 4-section draft brief with explicit limitations and Approve / Modify / Reject sign-off.",
    boundary: "Read-only decision support; deterministic Python verifier blocks unsafe claims and unverified DOIs."
  },
  "unity": {
    code: "UNITY + MQTT",
    title: "Synchronized 3D Digital Twin",
    role: "Mirrors live 50 Hz gait kinematics, actuator temperatures, and safety hold states over a local LAN MQTT broker (0.0.0.0:1883) to a real-time 3D exoskeleton twin.",
    inputs: "JSON telemetry frames over local MQTT (127.0.0.1 or clinic LAN IP:1883).",
    outputs: "Live articulated lower-limb 3D replay, joint thermal/fault highlights, and protective hold posture.",
    boundary: "100% local LAN transport — runs on 1 workstation or 2 laptops over local Wi-Fi/hotspot with zero internet."
  }
};

window.STRIDE_AI5_STAGES = [
  {
    num: "STAGE 01",
    title: "Offline BM25 + Counter-Evidence",
    summary: "4,456 peer-reviewed papers (23,059 passages) queried locally in ~101 ms median.",
    detail: "Runs a primary SCI clinical query with expanded rehab synonyms plus a dedicated secondary counter-evidence pass for limitations, adverse events, and null findings — with neighbor & limitations chunk expansion inside a strict token budget."
  },
  {
    num: "STAGE 02",
    title: "Pass 1: JSON Evidence Auditor",
    summary: "Local Qwen2.5 7B audits each retrieved paper's population, device, and limitations.",
    detail: "Runs at temperature 0.0 in strict JSON mode. Python strips any hallucinated DOI and enforces clinical scope rules (e.g., flagging chronic ambulatory guidelines or treadmill-based trials that do not apply to non-ambulatory overground exoskeleton users)."
  },
  {
    num: "STAGE 03",
    title: "Pass 2: Audited Brief Synthesis",
    summary: "Generates a concise 4-section draft brief separating observations from hypotheses.",
    detail: "Receives the validated patient chart, Stage 1 longitudinal context, AI 4 safety alerts, and Pass 1 verified audit. Explicitly separates observed metrics, competing clinical vs. device hypotheses, population/device mismatches, and missing data."
  },
  {
    num: "STAGE 04",
    title: "Deterministic Python Safety Verifier",
    summary: "Post-generation firewall verifies every DOI and blocks unsafe clearance language.",
    detail: "Checks that no brief claims exoskeleton clearance when AI 4 has a hold or incomplete screening, enforces guideline scope caveats, strips unretrieved DOIs, and falls back safely to an extractive brief if any critical contradiction is detected."
  }
];

window.STRIDE_SLIDES = [
  /* SLIDE 1 — HERO */
  {
    id: "hero",
    section: "Introduction",
    title: "Stride Twin",
    shortSub: "Offline, Clinician-in-the-Loop Digital Twin Cockpit",
    notes: "Open with clarity: Stride Twin is a 100% offline, clinician-in-the-loop Digital Twin and clinical decision-support cockpit built for overground lower-limb exoskeleton rehabilitation in Spinal Cord Injury (Phase 1), architected to expand to Stroke neurorehabilitation (Phase 2). Emphasize that physiotherapists stay in complete command — Stride Twin unifies high-frequency biomechanics, safety screening, longitudinal tracking, and local peer-reviewed evidence on a single workstation.",
    render: () => `
      <div class="hero-layout">
        <div style="display:flex;flex-direction:column;gap:clamp(12px,1.8vh,22px);">
          <div class="pill pill-teal reveal">CLINICAL ROBOTICS &middot; DIGITAL TWIN COCKPIT</div>
          <h1 class="hero-title reveal reveal-d1">Stride Twin</h1>
          <p class="hero-tagline reveal reveal-d2">
            Offline, Clinician-in-the-Loop Digital Twin &amp; Clinical Decision-Support Cockpit
            for overground lower-limb exoskeleton rehabilitation in Spinal Cord Injury.
          </p>
          <div class="hero-chips reveal reveal-d3">
            <span class="pill pill-teal">Phase 1: Spinal Cord Injury</span>
            <span class="pill pill-slate">Phase 2: Stroke Neurorehab</span>
            <span class="pill pill-slate">100% Offline &middot; Single Workstation</span>
            <span class="pill pill-slate">Strict N=1 Patient Isolation</span>
          </div>
          <div class="card reveal reveal-d4" style="max-width:600px;padding:12px 16px;">
            <p style="font-size:13.5px;color:var(--text-secondary);">
              <strong style="color:var(--text-primary);">Design Principle:</strong> Deterministic safety screening first,
              real-time 50 Hz biomechanics &amp; 3D twin sync, and evidence-grounded clinical briefs &mdash;
              with mandatory physiotherapist sign-off on every decision.
            </p>
          </div>
        </div>

        <div class="hero-visual reveal reveal-d2">
          <svg class="hero-svg" viewBox="0 0 460 400" role="img" aria-label="Stride Twin exoskeleton telemetry visual motif">
            <defs>
              <linearGradient id="tealGrad" x1="0%" y1="0%" x2="100%" y2="100%">
                <stop offset="0%" stop-color="#14B8A6" stop-opacity="0.95" />
                <stop offset="100%" stop-color="#38BDF8" stop-opacity="0.85" />
              </linearGradient>
              <linearGradient id="waveFill" x1="0%" y1="0%" x2="0%" y2="100%">
                <stop offset="0%" stop-color="#14B8A6" stop-opacity="0.32" />
                <stop offset="100%" stop-color="#14B8A6" stop-opacity="0.0" />
              </linearGradient>
            </defs>
            <!-- Subtle Grid -->
            <g stroke="rgba(148,163,184,0.10)" stroke-width="1">
              <line x1="20" y1="60" x2="440" y2="60" />
              <line x1="20" y1="140" x2="440" y2="140" />
              <line x1="20" y1="220" x2="440" y2="220" />
              <line x1="20" y1="300" x2="440" y2="300" />
              <line x1="120" y1="20" x2="120" y2="370" />
              <line x1="230" y1="20" x2="230" y2="370" />
              <line x1="340" y1="20" x2="340" y2="370" />
            </g>
            <!-- Stylized Exoskeleton Lower-Limb Kinematic Rig -->
            <g transform="translate(88, 32)">
              <!-- Pelvic Harness -->
              <rect x="48" y="28" width="84" height="22" rx="11" fill="rgba(20,184,166,0.18)" stroke="#14B8A6" stroke-width="2" />
              <circle cx="90" cy="39" r="4" fill="#F8FAFC" />
              <!-- Left Leg (Stance) -->
              <line x1="66" y1="50" x2="54" y2="148" stroke="#94A3B8" stroke-width="6" stroke-linecap="round" />
              <line x1="54" y1="148" x2="48" y2="246" stroke="#94A3B8" stroke-width="5.5" stroke-linecap="round" />
              <line x1="48" y1="246" x2="78" y2="248" stroke="#94A3B8" stroke-width="5" stroke-linecap="round" />
              <!-- Right Leg (Swing - Powered Highlight) -->
              <line x1="114" y1="50" x2="142" y2="136" stroke="url(#tealGrad)" stroke-width="7" stroke-linecap="round" />
              <line x1="142" y1="136" x2="112" y2="226" stroke="url(#tealGrad)" stroke-width="6.5" stroke-linecap="round" />
              <line x1="112" y1="226" x2="146" y2="234" stroke="url(#tealGrad)" stroke-width="5.5" stroke-linecap="round" />
              <!-- Actuator Rings -->
              <g class="pulse-ring">
                <circle cx="66" cy="50" r="14" fill="none" stroke="#14B8A6" stroke-width="1.5" />
                <circle cx="114" cy="50" r="16" fill="none" stroke="#14B8A6" stroke-width="1.8" />
                <circle cx="142" cy="136" r="16" fill="none" stroke="#38BDF8" stroke-width="1.8" />
              </g>
              <circle cx="66" cy="50" r="6" fill="#0B1120" stroke="#14B8A6" stroke-width="2.5" />
              <circle cx="114" cy="50" r="6.5" fill="#0B1120" stroke="#14B8A6" stroke-width="2.5" />
              <circle cx="54" cy="148" r="5.5" fill="#0B1120" stroke="#94A3B8" stroke-width="2" />
              <circle cx="142" cy="136" r="6.5" fill="#0B1120" stroke="#38BDF8" stroke-width="2.5" />
              <!-- Callout Tags -->
              <g font-family="ui-monospace, monospace" font-size="10.5" fill="#5EEAD4">
                <line x1="130" y1="50" x2="188" y2="38" stroke="rgba(20,184,166,0.55)" stroke-dasharray="3 3" />
                <rect x="188" y="24" width="128" height="24" rx="6" fill="rgba(17,24,39,0.92)" stroke="rgba(20,184,166,0.45)" />
                <text x="197" y="40">HIP ACTUATOR 39.2°C</text>

                <line x1="158" y1="136" x2="196" y2="122" stroke="rgba(56,189,248,0.55)" stroke-dasharray="3 3" />
                <rect x="196" y="108" width="128" height="24" rx="6" fill="rgba(17,24,39,0.92)" stroke="rgba(56,189,248,0.45)" />
                <text x="205" y="124" fill="#7DD3FC">KNEE ROM 51.4° · 50Hz</text>

                <rect x="188" y="176" width="136" height="24" rx="6" fill="rgba(17,24,39,0.92)" stroke="rgba(20,184,166,0.45)" />
                <text x="197" y="192">SAFETY GATE: ACTIVE</text>
              </g>
            </g>
            <!-- Bottom 50 Hz Telemetry Waveform Motif -->
            <path d="M24 348 C58 348, 72 296, 102 296 C132 296, 146 348, 180 348 C214 348, 228 298, 258 298 C288 298, 302 348, 336 348 C370 348, 384 302, 414 302 L436 332 L436 376 L24 376 Z" fill="url(#waveFill)" />
            <path class="dash-flow" d="M24 348 C58 348, 72 296, 102 296 C132 296, 146 348, 180 348 C214 348, 228 298, 258 298 C288 298, 302 348, 336 348 C370 348, 384 302, 414 302 L436 332" fill="none" stroke="#14B8A6" stroke-width="2.4" stroke-linecap="round" />
            <path d="M24 334 C54 304, 78 352, 118 352 C158 352, 180 304, 220 304 C260 304, 282 352, 322 352 C362 352, 384 308, 436 342" fill="none" stroke="#F59E0B" stroke-width="1.6" stroke-dasharray="4 4" opacity="0.8" />
            <text x="26" y="388" font-family="ui-monospace, monospace" font-size="10" fill="#94A3B8">50 Hz BILATERAL KINEMATICS &middot; LOCAL LAN MQTT &middot; ZERO CLOUD</text>
          </svg>
        </div>
      </div>
    `
  },

  /* SLIDE 2 — THE PROBLEM */
  {
    id: "problem",
    section: "The Problem",
    title: "Why Exoskeleton Rehabilitation Needs a Clinical Digital Twin",
    shortSub: "Three operational bottlenecks limiting safe, scalable neurorehab",
    notes: "Frame the problem in three concrete realities clinics face today: (1) clinicians drown in raw telemetry while outcome scales sit on disconnected sheets; (2) medical contraindications and mid-session biomechanical or motor faults can slip through unnoticed; (3) cloud-based AI tools fail hospital IT security, clinic Wi-Fi reliability, and medical accountability requirements.",
    render: () => `
      <div class="slide-head reveal">
        <span class="slide-eyebrow">01 &middot; The Clinical &amp; Operational Gap</span>
        <h2 class="slide-title">Why Exoskeleton Rehabilitation Needs a Digital Twin</h2>
        <p class="slide-subtitle">Powered overground gait therapy generates rich biomechanical data, yet clinicians still operate with fragmented records, manual safety checks, and zero offline decision support.</p>
      </div>

      <div class="grid-3">
        <article class="card reveal reveal-d1">
          <div class="pill pill-teal">1 &middot; Visibility Gap</div>
          <h3>High-Stakes Rehab, Low Visibility</h3>
          <p>Physiotherapists must simultaneously supervise balance, crutch loading, and patient fatigue while tracking longitudinal progress across disconnected tools.</p>
          <ul class="bullet-list">
            <li><strong>Dense 50 Hz sensor streams</strong> vs. fragmented paper or spreadsheet outcome scales.</li>
            <li><strong>No unified patient timeline</strong> linking LEMS, 10MWT, 6MWT, TUG, WISCI-II, and SCIM-III.</li>
            <li><strong>Non-completion baselines</strong> (0.0 m/s or capped TUG) are routinely misread as numeric gains.</li>
          </ul>
        </article>

        <article class="card card-crimson reveal reveal-d2">
          <div class="pill pill-crimson">2 &middot; Clinical &amp; Hardware Risk</div>
          <h3>Safety &amp; Hardware Blind Spots</h3>
          <p>Overground crutch-assisted SCI walking carries high medical and electro-mechanical stakes before and during every session.</p>
          <ul class="bullet-list">
            <li><strong>Pre-session contraindications:</strong> osteoporosis/fracture risk, DVT, autonomic dysreflexia, pressure sores, orthostatic hypotension.</li>
            <li><strong>Mid-session drift:</strong> bilateral gait asymmetry (&gt;15%) and progressive neuromuscular fatigue.</li>
            <li><strong>Hardware faults:</strong> actuator overheating, overcurrent spikes, and bearing wear without protective hold visibility.</li>
          </ul>
        </article>

        <article class="card card-amber reveal reveal-d3">
          <div class="pill pill-amber">3 &middot; Deployment Barrier</div>
          <h3>Why Cloud AI Fails Clinics</h3>
          <p>Generic cloud chatbots are structurally incompatible with regulated neurorehabilitation workflows.</p>
          <ul class="bullet-list">
            <li><strong>Strict patient privacy:</strong> sending identifiable SCI records to external APIs violates clinical governance.</li>
            <li><strong>Unreliable clinic Wi-Fi:</strong> therapy sessions cannot stall when hospital networks drop.</li>
            <li><strong>Black-box hallucinations:</strong> unverified citations, cross-patient leakage, and unsafe clearance claims are unacceptable.</li>
          </ul>
        </article>
      </div>
    `
  },

  /* SLIDE 3 — THE SOLUTION (INTERACTIVE ARCHITECTURE) */
  {
    id: "solution",
    section: "Architecture",
    title: "The Stride Twin Architecture",
    shortSub: "100% offline single-workstation platform + live 3D Unity Digital Twin",
    notes: "Click through the 5 modules live to show how Stride Twin decouples deterministic safety (AI 4) and biomechanics (AI 1+3) from longitudinal tracking (AI 2) and local LLM synthesis (AI 5), while mirroring live telemetry over LAN MQTT to the 3D Unity twin.",
    render: () => `
      <div class="slide-head reveal">
        <span class="slide-eyebrow">02 &middot; The Solution (Interactive Diagram)</span>
        <h2 class="slide-title">Five Decoupled Modules on One Offline Workstation</h2>
        <p class="slide-subtitle">Click any module below to inspect its data flow, clinical role, and deterministic safety boundary.</p>
      </div>

      <div class="arch-nodes reveal reveal-d1" id="arch-nodes">
        <button type="button" class="arch-node active" data-arch="ai4">
          <span class="arch-node-code">AI 4</span>
          <span class="arch-node-title">Safety Gate</span>
          <span class="arch-node-sub">10-item screening &amp; live interlocks</span>
        </button>
        <button type="button" class="arch-node" data-arch="ai13">
          <span class="arch-node-code">AI 1 + AI 3</span>
          <span class="arch-node-title">Gait &amp; Hardware</span>
          <span class="arch-node-sub">50 Hz DSP &amp; actuator health</span>
        </button>
        <button type="button" class="arch-node" data-arch="ai2">
          <span class="arch-node-code">AI 2</span>
          <span class="arch-node-title">Longitudinal N=1</span>
          <span class="arch-node-sub">6 SCI scales &amp; Stage 1 context</span>
        </button>
        <button type="button" class="arch-node" data-arch="ai5">
          <span class="arch-node-code">AI 5</span>
          <span class="arch-node-title">Offline Copilot</span>
          <span class="arch-node-sub">Local Qwen2.5 + 2-pass BM25 RAG</span>
        </button>
        <button type="button" class="arch-node" data-arch="unity">
          <span class="arch-node-code">UNITY + MQTT</span>
          <span class="arch-node-title">3D Digital Twin</span>
          <span class="arch-node-sub">Real-time LAN 3D replay</span>
        </button>
      </div>

      <div class="arch-detail-grid reveal reveal-d2">
        <div class="arch-svg-wrap">
          <svg viewBox="0 0 640 230" id="arch-flow-svg" role="img" aria-label="Interactive Stride Twin system dataflow">
            <!-- Connection Lines -->
            <g stroke="rgba(148,163,184,0.28)" stroke-width="2" fill="none">
              <path id="edge-ai13-ai4" d="M135 66 L248 112" />
              <path id="edge-ai2-ai4" d="M135 166 L248 124" />
              <path id="edge-ai4-ai5" d="M388 112 L488 66" />
              <path id="edge-ai13-unity" d="M135 56 C270 12, 390 12, 488 164" />
              <path id="edge-ai4-unity" d="M388 124 L488 166" />
            </g>
            <!-- Nodes -->
            <g id="svg-node-ai13" class="svg-arch-box">
              <rect x="16" y="34" width="120" height="58" rx="10" fill="#111827" stroke="#334155" stroke-width="1.8" />
              <text x="76" y="58" text-anchor="middle" fill="#5EEAD4" font-family="ui-monospace, monospace" font-size="11" font-weight="700">AI 1 + AI 3</text>
              <text x="76" y="76" text-anchor="middle" fill="#E2E8F0" font-size="11">50 Hz Gait &amp; Motors</text>
            </g>
            <g id="svg-node-ai2" class="svg-arch-box">
              <rect x="16" y="136" width="120" height="58" rx="10" fill="#111827" stroke="#334155" stroke-width="1.8" />
              <text x="76" y="160" text-anchor="middle" fill="#5EEAD4" font-family="ui-monospace, monospace" font-size="11" font-weight="700">AI 2 (N=1)</text>
              <text x="76" y="178" text-anchor="middle" fill="#E2E8F0" font-size="11">6 SCI Scales &amp; SQLite</text>
            </g>
            <g id="svg-node-ai4" class="svg-arch-box">
              <rect x="248" y="84" width="140" height="64" rx="12" fill="#111827" stroke="#14B8A6" stroke-width="2.4" />
              <text x="318" y="110" text-anchor="middle" fill="#5EEAD4" font-family="ui-monospace, monospace" font-size="11.5" font-weight="700">AI 4 SAFETY GATE</text>
              <text x="318" y="129" text-anchor="middle" fill="#F8FAFC" font-size="11">Fail-Closed Rules</text>
            </g>
            <g id="svg-node-ai5" class="svg-arch-box">
              <rect x="488" y="34" width="136" height="58" rx="10" fill="#111827" stroke="#334155" stroke-width="1.8" />
              <text x="556" y="58" text-anchor="middle" fill="#5EEAD4" font-family="ui-monospace, monospace" font-size="11" font-weight="700">AI 5 COPILOT</text>
              <text x="556" y="76" text-anchor="middle" fill="#E2E8F0" font-size="11">Local Qwen2.5 + RAG</text>
            </g>
            <g id="svg-node-unity" class="svg-arch-box">
              <rect x="488" y="136" width="136" height="58" rx="10" fill="#111827" stroke="#334155" stroke-width="1.8" />
              <text x="556" y="160" text-anchor="middle" fill="#5EEAD4" font-family="ui-monospace, monospace" font-size="11" font-weight="700">UNITY + MQTT</text>
              <text x="556" y="178" text-anchor="middle" fill="#E2E8F0" font-size="11">Live 3D Twin (LAN)</text>
            </g>
          </svg>
        </div>

        <div class="card card-teal" id="arch-detail-card">
          <div class="pill pill-teal" id="arch-detail-code">AI 4</div>
          <h3 id="arch-detail-title">Deterministic Fail-Closed Safety Gate</h3>
          <p id="arch-detail-role"></p>
          <ul class="bullet-list" style="margin-top:4px;">
            <li><strong>Inputs:</strong> <span id="arch-detail-inputs"></span></li>
            <li><strong>Outputs:</strong> <span id="arch-detail-outputs"></span></li>
            <li><strong>Safety Boundary:</strong> <span id="arch-detail-boundary"></span></li>
          </ul>
        </div>
      </div>
    `
  },

  /* SLIDE 4 — FAIL-CLOSED SAFETY GATE (INTERACTIVE MINI-DEMO) */
  {
    id: "safety-gate",
    section: "Safety Gate (AI 4)",
    title: "Fail-Closed Safety Gate — Interactive Demo",
    shortSub: "Deterministic pre-session screening + live thermal/gait interlocks",
    notes: "Demonstrate this live! Toggle 'Missing Pre-Session Screening Item' to show that Stride Twin refuses to clear a patient when even 1 of the 10 crutch-exoskeleton checks is unrecorded (SCREENING_INCOMPLETE). Then toggle the Thermal/Overcurrent Fault to show an immediate CLINICAL HOLD that blocks exoskeleton plans.",
    render: () => `
      <div class="slide-head reveal">
        <span class="slide-eyebrow">03 &middot; Fail-Closed Safety Interlock (AI 4)</span>
        <h2 class="slide-title">Never Falsely Clears: Deterministic Safety Gate</h2>
        <p class="slide-subtitle">10 pre-session crutch-exoskeleton screening checks plus real-time actuator and gait interlocks execute in pure Python before any therapy option is displayed.</p>
      </div>

      <div class="split-55-45 reveal reveal-d1">
        <div class="card">
          <h3>Interactive Interlock Simulator</h3>
          <p style="font-size:13px;color:var(--text-muted);">Toggle any condition below to test fail-closed status evaluation in real time:</p>
          <div class="toggle-list">
            <label class="toggle-row warn-toggle">
              <div>
                <strong style="font-size:13.5px;display:block;">Missing Pre-Session Screening Item (e.g., BMD / DVT)</strong>
                <span style="font-size:12px;color:var(--text-muted);">Unrecorded item in 10-point medical checklist</span>
              </div>
              <input type="checkbox" id="tog-missing-screen" checked />
              <span class="toggle-switch"></span>
            </label>

            <label class="toggle-row">
              <div>
                <strong style="font-size:13.5px;display:block;">Live Thermal / Overcurrent Fault (&gt;65 °C or &gt;12 A)</strong>
                <span style="font-size:12px;color:var(--text-muted);">Triggers protective actuator hold &amp; pauses stepping</span>
              </div>
              <input type="checkbox" id="tog-thermal-fault" />
              <span class="toggle-switch"></span>
            </label>

            <label class="toggle-row warn-toggle">
              <div>
                <strong style="font-size:13.5px;display:block;">Live Gait Asymmetry (&gt;15%) or Fatigue Proxy</strong>
                <span style="font-size:12px;color:var(--text-muted);">Flags clinical precaution for interval pacing &amp; cueing</span>
              </div>
              <input type="checkbox" id="tog-asym-fatigue" />
              <span class="toggle-switch"></span>
            </label>

            <label class="toggle-row">
              <div>
                <strong style="font-size:13.5px;display:block;">Active Contraindication (Fracture Risk / DVT / AD)</strong>
                <span style="font-size:12px;color:var(--text-muted);">Hard clinical block on upright exoskeleton loading</span>
              </div>
              <input type="checkbox" id="tog-contra" />
              <span class="toggle-switch"></span>
            </label>
          </div>
        </div>

        <div class="card" style="justify-content:space-between;">
          <div style="display:flex;flex-direction:column;gap:12px;">
            <div class="safety-banner state-incomplete" id="safety-demo-banner">
              <div>
                <div style="font-size:11px;text-transform:uppercase;letter-spacing:0.08em;color:var(--text-muted);">Live Gate Decision</div>
                <div class="safety-code" id="safety-demo-code">SCREENING_INCOMPLETE</div>
              </div>
              <span class="pill pill-amber" id="safety-demo-pill">EXO BLOCKED</span>
            </div>

            <p id="safety-demo-desc" style="font-size:13.5px;"></p>

            <div>
              <div style="font-size:11.5px;font-weight:700;text-transform:uppercase;letter-spacing:0.06em;color:var(--text-muted);margin-bottom:6px;">Active Interlocks &amp; Allowed Plans</div>
              <ul class="bullet-list" id="safety-demo-reasons"></ul>
            </div>
          </div>

          <div style="padding-top:8px;border-top:1px solid var(--border-subtle);font-size:12px;color:var(--text-muted);">
            <strong style="color:var(--text-primary);">Fail-Closed Rule:</strong> Unknown or missing medical data is treated as <em>not cleared</em> until documented by the physiotherapist.
          </div>
        </div>
      </div>
    `
  },

  /* SLIDE 5 — REAL-TIME GAIT & ACTUATOR MONITORING (AI 1 + AI 3) */
  {
    id: "gait-hardware",
    section: "Telemetry (AI 1 + 3)",
    title: "Real-Time 50 Hz Gait & Actuator Monitoring",
    shortSub: "Kinematics DSP + thermal/overcurrent anomaly detection with protective hold",
    notes: "Show the live animated 50 Hz bilateral knee waveform and thermal gauge. Click 'Simulate Thermal Hold' so the audience sees temperature climb above 65 C, stepping smoothly flatten to neutral rest posture (0 steps/min — Paused), and protective hold engage — then click again to cool down and resume.",
    render: () => `
      <div class="slide-head reveal">
        <span class="slide-eyebrow">04 &middot; Biomechanics &amp; Actuator Health (AI 1 + AI 3)</span>
        <h2 class="slide-title">50 Hz Gait DSP + Protective Actuator Monitoring</h2>
        <p class="slide-subtitle">Zero-phase Butterworth filtering extracts live gait metrics while actuator thermal, current, and bearing models enforce protective holds.</p>
      </div>

      <div class="split-60-40 reveal reveal-d1">
        <div class="wave-stage">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;">
            <div>
              <strong style="font-size:14px;">Live 50 Hz Bilateral Knee Kinematics</strong>
              <div style="font-size:12px;color:var(--text-muted);" id="wave-status-sub">Left Knee (Teal) &middot; Right Knee (Amber) &middot; Smooth stepping active</div>
            </div>
            <button type="button" class="action-btn" id="btn-sim-thermal">Simulate Thermal Hold</button>
          </div>
          <canvas id="gait-canvas" width="760" height="200"></canvas>
          <div class="metric-strip">
            <div class="metric-mini">
              <div class="metric-mini-label">Cadence</div>
              <div class="metric-mini-val" id="live-cadence">98 /min</div>
            </div>
            <div class="metric-mini">
              <div class="metric-mini-label">L/R Symmetry</div>
              <div class="metric-mini-val" id="live-sym">1.8%</div>
            </div>
            <div class="metric-mini">
              <div class="metric-mini-label">Knee ROM</div>
              <div class="metric-mini-val" id="live-rom">51.2°</div>
            </div>
            <div class="metric-mini">
              <div class="metric-mini-label">Motor Status</div>
              <div class="metric-mini-val" id="live-motor-status" style="color:#5EEAD4;">Healthy</div>
            </div>
          </div>
        </div>

        <div class="card" style="justify-content:space-between;">
          <div style="display:flex;align-items:center;justify-content:space-between;">
            <h3>Actuator Thermal Gauge</h3>
            <span class="pill pill-teal" id="thermal-badge">NOMINAL</span>
          </div>

          <div style="display:flex;align-items:center;justify-content:center;padding:4px 0;">
            <svg viewBox="0 0 240 142" width="224" height="132" role="img" aria-label="Actuator thermal gauge">
              <path d="M34 112 A86 86 0 0 1 206 112" fill="none" stroke="rgba(148,163,184,0.18)" stroke-width="14" stroke-linecap="round" />
              <path id="thermal-arc" d="M34 112 A86 86 0 0 1 206 112" fill="none" stroke="#14B8A6" stroke-width="14" stroke-linecap="round" stroke-dasharray="270" stroke-dashoffset="180" />
              <text id="thermal-temp-text" x="120" y="92" text-anchor="middle" fill="#F8FAFC" font-family="ui-monospace, monospace" font-size="26" font-weight="800">39.4°C</text>
              <text id="thermal-curr-text" x="120" y="134" text-anchor="middle" fill="#94A3B8" font-family="ui-monospace, monospace" font-size="11.5">4.1 A &middot; Limit 65°C / 12 A</text>
            </svg>
          </div>

          <ul class="bullet-list">
            <li><strong>AI 1 Gait DSP:</strong> 4th-order 8 Hz Butterworth filter, cadence, joint ROM, bilateral symmetry, and session-relative fatigue proxy.</li>
            <li><strong>AI 3 Hardware Health:</strong> Motor thermal/current anomaly detection + offline bearing benchmark (explicitly caveated as non-transferable to exo hardware).</li>
            <li><strong>Protective Hold:</strong> Flattens stepping to neutral rest posture and clears automatically once cooled.</li>
          </ul>
        </div>
      </div>
    `
  },

  /* SLIDE 6 — PATIENT-LOCAL LONGITUDINAL TRACKING (AI 2) */
  {
    id: "longitudinal",
    section: "Longitudinal (AI 2)",
    title: "Patient-Local Longitudinal Tracking & Strict N=1 Isolation",
    shortSub: "All 6 SCI outcome scales, honest non-completion handling, zero cross-patient leakage",
    notes: "Highlight what makes AI 2 clinically trustworthy: it tracks all 6 standard SCI scales with MCID thresholds, refuses to treat 0.0 walk baselines or 152.4 s TUG non-completion caps as fake numeric gains, and enforces strict N=1 SQLite patient isolation — mutating one patient has zero effect on any other patient.",
    render: () => `
      <div class="slide-head reveal">
        <span class="slide-eyebrow">05 &middot; Longitudinal Clinical Recovery (AI 2)</span>
        <h2 class="slide-title">6 Standard SCI Scales Under Strict N=1 Isolation</h2>
        <p class="slide-subtitle">Honest clinical trend interpretation without cross-patient data pooling, hidden group priors, or unvalidated recovery promises.</p>
      </div>

      <div class="split-55-45 reveal reveal-d1">
        <div class="card">
          <h3>Tracked SCI Outcome Battery &amp; MCID Context</h3>
          <div class="grid-6" style="margin-top:4px;">
            <div class="metric-mini">
              <div class="metric-mini-label">Lower-Limb Strength</div>
              <div class="metric-mini-val" style="color:#5EEAD4;">LEMS</div>
              <div style="font-size:11px;color:var(--text-muted);margin-top:2px;">0–50 pts &middot; MCID +4</div>
            </div>
            <div class="metric-mini">
              <div class="metric-mini-label">Short-Burst Speed</div>
              <div class="metric-mini-val" style="color:#5EEAD4;">10MWT</div>
              <div style="font-size:11px;color:var(--text-muted);margin-top:2px;">m/s &middot; MCID +0.10</div>
            </div>
            <div class="metric-mini">
              <div class="metric-mini-label">Walking Endurance</div>
              <div class="metric-mini-val" style="color:#5EEAD4;">6MWT</div>
              <div style="font-size:11px;color:var(--text-muted);margin-top:2px;">meters &middot; MCID +45.8</div>
            </div>
            <div class="metric-mini">
              <div class="metric-mini-label">Functional Mobility</div>
              <div class="metric-mini-val" style="color:#5EEAD4;">TUG</div>
              <div style="font-size:11px;color:var(--text-muted);margin-top:2px;">sec &middot; Lower = Better</div>
            </div>
            <div class="metric-mini">
              <div class="metric-mini-label">Walking Aid Level</div>
              <div class="metric-mini-val" style="color:#5EEAD4;">WISCI-II</div>
              <div style="font-size:11px;color:var(--text-muted);margin-top:2px;">0–20 &middot; MCID +2</div>
            </div>
            <div class="metric-mini">
              <div class="metric-mini-label">Daily Independence</div>
              <div class="metric-mini-val" style="color:#5EEAD4;">SCIM-III</div>
              <div style="font-size:11px;color:var(--text-muted);margin-top:2px;">0–100 &middot; MCID +4</div>
            </div>
          </div>

          <ul class="bullet-list" style="margin-top:6px;">
            <li><strong>Honest Non-Completion Guards:</strong> <span class="mono">0.0</span> walk baselines and <span class="mono">152.4 s</span> TUG caps are flagged as <em>unable to complete</em> &mdash; never computed as inflated % or numeric MCID gains.</li>
            <li><strong>Stage 1 Context Layer:</strong> Surfaces window-separated trends and strength-vs-walking discordance automatically.</li>
          </ul>
        </div>

        <div class="card card-teal" style="justify-content:space-between;">
          <div>
            <div class="pill pill-teal">Zero Cross-Patient Leakage</div>
            <h3 style="margin-top:8px;">Strict N=1 Patient Boundary</h3>
            <p style="margin-top:4px;">Every database query, trend calculation, and forecast runs strictly on one exact <span class="mono">patient_id</span>.</p>
          </div>

          <svg viewBox="0 0 360 116" width="100%" height="110" role="img" aria-label="N=1 patient isolation diagram">
            <rect x="8" y="14" width="104" height="86" rx="10" fill="rgba(20,184,166,0.14)" stroke="#14B8A6" stroke-width="1.8" />
            <text x="60" y="42" text-anchor="middle" fill="#5EEAD4" font-family="ui-monospace, monospace" font-size="11" font-weight="700">PATIENT A</text>
            <text x="60" y="60" text-anchor="middle" fill="#CBD5E1" font-size="10.5">Isolated SQLite</text>
            <text x="60" y="76" text-anchor="middle" fill="#CBD5E1" font-size="10.5">Snapshot Only</text>

            <line x1="126" y1="57" x2="234" y2="57" stroke="#EF4444" stroke-width="2" stroke-dasharray="5 4" />
            <circle cx="180" cy="57" r="16" fill="#111827" stroke="#EF4444" stroke-width="2" />
            <text x="180" y="61" text-anchor="middle" fill="#FCA5A5" font-family="ui-monospace, monospace" font-size="11" font-weight="800">NO</text>
            <text x="180" y="92" text-anchor="middle" fill="#94A3B8" font-size="10">Zero Cross-Patient Pooling</text>

            <rect x="248" y="14" width="104" height="86" rx="10" fill="rgba(148,163,184,0.10)" stroke="#475569" stroke-width="1.6" />
            <text x="300" y="42" text-anchor="middle" fill="#E2E8F0" font-family="ui-monospace, monospace" font-size="11" font-weight="700">PATIENT B</text>
            <text x="300" y="60" text-anchor="middle" fill="#94A3B8" font-size="10.5">Byte-Identical</text>
            <text x="300" y="76" text-anchor="middle" fill="#94A3B8" font-size="10.5">Under Mutation</text>
          </svg>

          <ul class="bullet-list">
            <li><strong>Measured Patients:</strong> Patient-local forecast explicitly withheld (<span class="mono">no_validated_measured_model</span>) rather than guessing.</li>
            <li><strong>Simulated Longitudinal:</strong> Deterministic, Qwen-independent local trend projection clearly tagged as simulated-only.</li>
          </ul>
        </div>
      </div>
    `
  },

  /* SLIDE 7 — OFFLINE EVIDENCE-GROUNDED CLINICAL COPILOT (AI 5) */
  {
    id: "copilot",
    section: "Clinical Copilot (AI 5)",
    title: "Offline Evidence-Grounded Clinical Copilot",
    shortSub: "Local Qwen2.5 7B on 8 GB GPU + 2-pass JSON audit + deterministic verifier",
    notes: "Click through the 4 stages of the AI 5 pipeline. Emphasize that Stride Twin runs Qwen2.5 7B locally on a single consumer 8 GB VRAM GPU with zero API fees, retrieves both supporting and counter-evidence from 4,456 peer-reviewed papers, audits scope in Pass 1, synthesizes in Pass 2, and passes every brief through a deterministic Python safety & DOI verifier.",
    render: () => `
      <div class="slide-head reveal">
        <span class="slide-eyebrow">06 &middot; Evidence-Grounded Synthesis (AI 5)</span>
        <h2 class="slide-title">Local Qwen2.5 7B + 2-Pass Audited Offline RAG</h2>
        <p class="slide-subtitle">Runs on a single 8 GB VRAM consumer GPU with zero cloud fees. Click any pipeline stage to inspect its verification contract.</p>
      </div>

      <div class="pipeline-steps reveal reveal-d1" id="ai5-pipeline">
        ${window.STRIDE_AI5_STAGES.map((st, idx) => `
          <button type="button" class="pipe-card ${idx === 0 ? "active" : ""}" data-stage="${idx}">
            <span class="pipe-num">${st.num}</span>
            <strong style="font-size:14.5px;line-height:1.25;">${st.title}</strong>
            <span style="font-size:12px;color:var(--text-muted);line-height:1.35;">${st.summary}</span>
          </button>
        `).join("")}
      </div>

      <div class="split-60-40 reveal reveal-d2">
        <div class="card card-teal" id="ai5-stage-detail">
          <div class="pill pill-teal" id="ai5-detail-num">STAGE 01</div>
          <h3 id="ai5-detail-title">${window.STRIDE_AI5_STAGES[0].title}</h3>
          <p id="ai5-detail-text" style="font-size:14.5px;">${window.STRIDE_AI5_STAGES[0].detail}</p>
        </div>

        <div class="card">
          <h3>Anti-Hallucination Guarantees</h3>
          <ul class="bullet-list">
            <li><strong>Zero Extra VRAM:</strong> Pass 1 (JSON audit) and Pass 2 (clinical brief) share the same local <span class="mono">Qwen2.5 7B</span> model.</li>
            <li><strong>100% Verified DOIs:</strong> Any DOI not in the retrieved local corpus is deterministically stripped.</li>
            <li><strong>Graceful Fallback:</strong> If Ollama is stopped or a safety contradiction is caught, Stride Twin falls back to a verified extractive brief.</li>
          </ul>
        </div>
      </div>
    `
  },

  /* SLIDE 8 — LIVE 3D DIGITAL TWIN SYNC (UNITY + MQTT) */
  {
    id: "unity-sync",
    section: "3D Twin Sync",
    title: "Live 3D Digital Twin Sync over Local LAN",
    shortSub: "Real-time MQTT mirroring (0.0.0.0:1883) between Web Cockpit and Unity 3D",
    notes: "Explain the 2-laptop demo architecture cleanly: the Web Cockpit runs a built-in pure-Python LAN MQTT broker on port 1883. Both a single laptop (127.0.0.1:1883) and a second laptop on the same local Wi-Fi or hotspot connect instantly with zero cloud dependency. Use the Live Demo Transition card when you are ready to switch windows to the live running Stride Twin cockpit and Unity 3D twin.",
    render: () => `
      <div class="slide-head reveal">
        <span class="slide-eyebrow">07 &middot; Synchronized 3D Visualization</span>
        <h2 class="slide-title">Real-Time Web Cockpit &harr; 3D Unity Digital Twin</h2>
        <p class="slide-subtitle">Pure-Python LAN MQTT broker (<span class="mono">0.0.0.0:1883</span>) mirrors every 50 Hz live demo tick to Unity on 1 machine or across 2 laptops over local Wi-Fi.</p>
      </div>

      <div class="split-60-40 reveal reveal-d1">
        <div class="card" style="justify-content:center;">
          <svg viewBox="0 0 600 220" width="100%" role="img" aria-label="2-laptop LAN MQTT synchronization diagram">
            <!-- Laptop 1 -->
            <rect x="14" y="28" width="190" height="164" rx="14" fill="rgba(20,184,166,0.10)" stroke="#14B8A6" stroke-width="2" />
            <text x="109" y="56" text-anchor="middle" fill="#5EEAD4" font-family="ui-monospace, monospace" font-size="11.5" font-weight="700">WORKSTATION 1</text>
            <text x="109" y="78" text-anchor="middle" fill="#F8FAFC" font-size="13.5" font-weight="700">Stride Twin Cockpit</text>
            <text x="109" y="102" text-anchor="middle" fill="#CBD5E1" font-size="11">FastAPI + Offline AI 1–5</text>
            <rect x="34" y="122" width="150" height="48" rx="8" fill="#0B1120" stroke="rgba(20,184,166,0.45)" />
            <text x="109" y="142" text-anchor="middle" fill="#5EEAD4" font-family="ui-monospace, monospace" font-size="10.5">Built-in LAN Broker</text>
            <text x="109" y="159" text-anchor="middle" fill="#94A3B8" font-family="ui-monospace, monospace" font-size="10">0.0.0.0:1883 (QoS 0)</text>

            <!-- Animated Stream Arrows -->
            <line class="dash-flow" x1="210" y1="96" x2="386" y2="96" stroke="#14B8A6" stroke-width="3" />
            <polygon points="386,90 398,96 386,102" fill="#14B8A6" />
            <rect x="234" y="54" width="132" height="30" rx="8" fill="#111827" stroke="rgba(20,184,166,0.4)" />
            <text x="300" y="73" text-anchor="middle" fill="#5EEAD4" font-family="ui-monospace, monospace" font-size="10.5">50 Hz JSON Frames</text>
            <text x="300" y="122" text-anchor="middle" fill="#94A3B8" font-family="ui-monospace, monospace" font-size="10">hip_l/r · knee_l/r · temp</text>
            <text x="300" y="138" text-anchor="middle" fill="#94A3B8" font-family="ui-monospace, monospace" font-size="10">alert_level · joint_health</text>
            <text x="300" y="162" text-anchor="middle" fill="#FCD34D" font-size="10.5" font-weight="600">Local Wi-Fi / Hotspot / 127.0.0.1</text>

            <!-- Laptop 2 -->
            <rect x="398" y="28" width="188" height="164" rx="14" fill="rgba(56,189,248,0.10)" stroke="#38BDF8" stroke-width="2" />
            <text x="492" y="56" text-anchor="middle" fill="#7DD3FC" font-family="ui-monospace, monospace" font-size="11.5" font-weight="700">WORKSTATION 2 (OR SAME)</text>
            <text x="492" y="78" text-anchor="middle" fill="#F8FAFC" font-size="13.5" font-weight="700">3D Unity Digital Twin</text>
            <text x="492" y="102" text-anchor="middle" fill="#CBD5E1" font-size="11">Articulated Exo + Mannequin</text>
            <rect x="418" y="122" width="148" height="48" rx="8" fill="#0B1120" stroke="rgba(56,189,248,0.45)" />
            <text x="492" y="142" text-anchor="middle" fill="#7DD3FC" font-family="ui-monospace, monospace" font-size="10.5">Live Visual Feedback</text>
            <text x="492" y="159" text-anchor="middle" fill="#94A3B8" font-size="10">Nominal &middot; Caution &middot; Thermal Hold</text>
          </svg>
        </div>

        <div class="card card-amber" style="justify-content:space-between;">
          <div>
            <div class="pill pill-amber">LIVE DEMO TRANSITION CUE</div>
            <h3 style="margin-top:8px;">Ready for Live Cockpit Walkthrough</h3>
            <p style="margin-top:4px;">Switch to the running Stride Twin Web Cockpit + Unity 3D viewport to demonstrate:</p>
          </div>
          <ul class="bullet-list">
            <li><strong>Fail-Closed Screening:</strong> <span class="mono">EXOSTIM_S01</span> &amp; screening demos blocking unscreened sessions.</li>
            <li><strong>Live Thermal Hold:</strong> Stream <span class="mono">DEMO_LIVE_THERMAL</span> &mdash; watch Unity pause stepping &amp; flash crimson hold, then cool down cleanly.</li>
            <li><strong>2-Pass Offline Brief:</strong> Local <span class="mono">Qwen2.5 7B</span> clinical synthesis with verified Q1/Q2 citations.</li>
          </ul>
          <div style="font-family:var(--font-mono);font-size:11.5px;color:#FCD34D;background:rgba(11,17,32,0.75);padding:8px 10px;border-radius:8px;border:1px solid rgba(245,158,11,0.35);">
            Strict Isolation: Live Stream gated to DEMO_LIVE_* only
          </div>
        </div>
      </div>
    `
  },

  /* SLIDE 9 — VERIFIED ENGINEERING PROOF */
  {
    id: "proof",
    section: "Verification",
    title: "Verified Engineering Proof — Real Numbers Only",
    shortSub: "Measured repository benchmarks and automated clinical integrity verification",
    notes: "Every figure on this slide is directly verified from our test suite and offline benchmark — zero inflated claims or synthetic accuracy promises. Point out the 101 ms median retrieval latency, 100% counter-evidence/limitations coverage, and over 1,000 automated tests including the automated N=1 patient-isolation proof test.",
    render: () => `
      <div class="slide-head reveal">
        <span class="slide-eyebrow">08 &middot; Measured Evidence &amp; Test Verification</span>
        <h2 class="slide-title">Verified Engineering Proof &mdash; Real Numbers Only</h2>
        <p class="slide-subtitle">Directly measured from the offline corpus benchmark, SQLite cohort, and automated verification suite.</p>
      </div>

      <div class="kpi-grid reveal reveal-d1">
        <div class="kpi-card">
          <div class="kpi-num" data-count="42" data-suffix="">42</div>
          <div class="kpi-label">Active SCI Patient Profiles</div>
          <div class="kpi-detail">27 measured EXOSTIM clinical trial participants + 15 simulated validation profiles.</div>
        </div>

        <div class="kpi-card">
          <div class="kpi-num" data-count="4456" data-suffix="">4,456</div>
          <div class="kpi-label">Peer-Reviewed Papers</div>
          <div class="kpi-detail">23,059 indexed offline passages across SCI &amp; robotic rehabilitation literature.</div>
        </div>

        <div class="kpi-card">
          <div class="kpi-num" data-count="100" data-suffix="%">100%</div>
          <div class="kpi-label">Offline Recall@5</div>
          <div class="kpi-detail">101 ms median / 129 ms p95 retrieval latency on CPU with zero network calls.</div>
        </div>

        <div class="kpi-card">
          <div class="kpi-num" data-count="100" data-suffix="%">100%</div>
          <div class="kpi-label">Counter-Evidence Coverage</div>
          <div class="kpi-detail">Every evaluated RAG payload includes explicit study limitations or counter-evidence.</div>
        </div>

        <div class="kpi-card">
          <div class="kpi-num" data-count="1000" data-suffix="+">1,000+</div>
          <div class="kpi-label">Automated Tests Passing</div>
          <div class="kpi-detail">Includes automated N=1 patient-isolation proof, safety interlocks, and verifier tests.</div>
        </div>
      </div>

      <div class="card reveal reveal-d2" style="flex-direction:row;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px;">
        <div style="font-size:13.5px;color:var(--text-secondary);">
          <strong style="color:var(--text-primary);">Honest Clinical Framing:</strong> Stride Twin is a verified decision-support and monitoring platform &mdash; not an autonomous diagnostic device and not claiming clinical clearance.
        </div>
        <span class="pill pill-teal">Zero External APIs &middot; Reproducible Offline Suite</span>
      </div>
    `
  },

  /* SLIDE 10 — WHY STRIDE TWIN WINS */
  {
    id: "differentiators",
    section: "Differentiation",
    title: "Why Stride Twin Wins in Clinical Deployment",
    shortSub: "Four structural advantages built for real neurorehabilitation clinics",
    notes: "Summarize the four pillars that differentiate Stride Twin from both raw OEM engineering consoles and generic cloud AI wrappers: clinician authority, offline privacy with zero recurring API costs, decoupled anti-hallucination safety, and hardware-agnostic integration.",
    render: () => `
      <div class="slide-head reveal">
        <span class="slide-eyebrow">09 &middot; Competitive &amp; Clinical Advantage</span>
        <h2 class="slide-title">Four Pillars Built for Real Physiotherapy Clinics</h2>
        <p class="slide-subtitle">Designed around how licensed physiotherapists and hospital IT teams actually evaluate clinical software.</p>
      </div>

      <div class="grid-2 reveal reveal-d1">
        <article class="card card-teal">
          <div class="pill pill-teal">Pillar 01</div>
          <h3>Physiotherapist in Full Control</h3>
          <p>Read-only draft briefs, unranked safety-filtered therapy options, and mandatory <strong>Approve / Modify / Reject</strong> sign-off logging keep clinical authority 100% with the therapist.</p>
        </article>

        <article class="card">
          <div class="pill pill-teal">Pillar 02</div>
          <h3>Strict N=1 Offline Privacy &amp; Zero API Costs</h3>
          <p>All patient data, literature search, and LLM synthesis stay on the clinic workstation. Zero cloud transmission, zero per-token API fees, and zero cross-patient data mixing.</p>
        </article>

        <article class="card">
          <div class="pill pill-amber">Pillar 03</div>
          <h3>Decoupled Anti-Hallucination Architecture</h3>
          <p>Deterministic Python safety gates (AI 4) and numerical tracking (AI 2) run independently of the LLM (AI 5), backed by 2-pass evidence auditing and post-generation claim verification.</p>
        </article>

        <article class="card card-teal">
          <div class="pill pill-teal">Pillar 04</div>
          <h3>Hardware-Agnostic Software Layer</h3>
          <p>Clean telemetry contracts and standard MQTT mirroring decouple the clinical cockpit from any single robot frame &mdash; ready to sit above existing or next-generation exoskeleton hardware.</p>
        </article>
      </div>
    `
  },

  /* SLIDE 11 — MARKET, BUSINESS MODEL & ROADMAP */
  {
    id: "roadmap",
    section: "Business & Roadmap",
    title: "Market, Business Model & Clinical Roadmap",
    shortSub: "B2B clinic licensing, OEM integration, and Phase 1 -> Phase 2 expansion",
    notes: "Close with a grounded, credible go-to-market path: target neurorehab hospitals, specialized SCI/stroke clinics, academic rehab centers, and exoskeleton OEMs with a predictable B2B per-workstation offline annual license plus optional OEM white-label integration. Show the clear transition from our working Phase 1 SCI platform to Phase 2 Stroke, live sensor ingestion, EMR/FHIR, and prospective usability trials.",
    render: () => `
      <div class="slide-head reveal">
        <span class="slide-eyebrow">10 &middot; Go-To-Market &amp; Roadmap</span>
        <h2 class="slide-title">Market, Business Model &amp; Phased Expansion</h2>
        <p class="slide-subtitle">A practical B2B clinical software path grounded in offline hospital deployment and OEM interoperability.</p>
      </div>

      <div class="grid-2 reveal reveal-d1">
        <article class="card">
          <div class="pill pill-teal">Target Customers</div>
          <h3>Who Uses Stride Twin</h3>
          <ul class="bullet-list">
            <li><strong>Neurorehabilitation Hospitals</strong> operating overground powered exoskeleton programs.</li>
            <li><strong>Specialized SCI &amp; Stroke Physiotherapy Clinics</strong> needing unified safety screening &amp; longitudinal tracking.</li>
            <li><strong>Academic Rehab Research Centers</strong> requiring reproducible N=1 telemetry &amp; evidence-grounded documentation.</li>
            <li><strong>Exoskeleton OEMs</strong> seeking a clinician-facing software &amp; 3D digital twin companion layer.</li>
          </ul>
        </article>

        <article class="card card-teal">
          <div class="pill pill-teal">Business Model</div>
          <h3>B2B Offline Software Licensing</h3>
          <ul class="bullet-list">
            <li><strong>Annual Clinic Software License:</strong> Predictable per-workstation offline deployment with local model &amp; literature updates &mdash; zero metered cloud API charges.</li>
            <li><strong>OEM White-Label Integration License:</strong> Optional software-layer licensing for exoskeleton manufacturers bundling a clinician cockpit &amp; 3D twin.</li>
            <li><strong>Low Infrastructure Friction:</strong> Runs on standard clinic workstations with an 8 GB consumer GPU.</li>
          </ul>
        </article>
      </div>

      <div class="grid-2 reveal reveal-d2">
        <article class="card" style="border-color:rgba(20,184,166,0.45);">
          <div style="display:flex;align-items:center;justify-content:space-between;">
            <span class="pill pill-teal">Phase 1 &middot; Built &amp; Verified</span>
            <span class="mono" style="font-size:11px;color:#5EEAD4;">CURRENT</span>
          </div>
          <p style="font-size:13.5px;">SCI clinical cockpit, fail-closed 10-item safety gate, 50 Hz gait/actuator monitoring, 2-pass offline RAG (4,456 papers), strict N=1 isolation, and 2-laptop LAN 3D Unity sync.</p>
        </article>

        <article class="card" style="border-color:rgba(56,189,248,0.4);">
          <div style="display:flex;align-items:center;justify-content:space-between;">
            <span class="pill pill-slate" style="color:#7DD3FC;border-color:rgba(56,189,248,0.4);">Phase 2 &middot; Next Milestones</span>
            <span class="mono" style="font-size:11px;color:#7DD3FC;">EXPANSION</span>
          </div>
          <p style="font-size:13.5px;">Stroke neurorehab module, live CAN-bus &amp; wearable sensor ingestion, hospital EMR/FHIR integration, and prospective physiotherapist usability trials.</p>
        </article>
      </div>
    `
  }
];
