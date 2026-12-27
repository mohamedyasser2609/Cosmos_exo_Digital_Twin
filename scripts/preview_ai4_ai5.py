"""
Standalone offline Streamlit UI for AI 4 (Safety + Diagnosis Support + BM25 RAG)
and AI 5 (Automated Clinical Report Generator + Optional Clinician Q&A Copilot).

Follows the same decoupled pattern as `scripts/preview_tab_hardware.py` so
`src/ui/app.py` (M4-2's 4-tab layout & tests) stays untouched.
100% offline: zero external CDN links, strict single-patient SQLite isolation.
"""

from __future__ import annotations

import socket
import sys
import time
from pathlib import Path
from typing import Any

import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.clinical.diagnosis_support import diagnose_patient_from_db
from src.rag.copilot import ask_clinical_copilot, generate_clinical_report
from src.rag.retriever import search as rag_search
from src.ui.data_access import SHOWCASE_PATIENT_LABELS, list_active_sci_patients

DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "exo_digital_twin.db"
PRIORITY_LABELS: dict[str, str] = {
    **SHOWCASE_PATIENT_LABELS,
    "EXOSTIM_S15": "EXOSTIM_S15 · Real MAS=3.0 & C4 <= T6 (Cached AI 5 Report)",
}


def _ollama_is_reachable(host: str = "127.0.0.1", port: int = 11434) -> bool:
    """Fast local TCP check without triggering network proxies."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(0.3)
    try:
        sock.connect((host, port))
        return True
    except OSError:
        return False
    finally:
        sock.close()


def _render_sidebar() -> tuple[str, str | None, bool]:
    st.sidebar.title("AI 4 & AI 5 Copilot")
    ollama_up = _ollama_is_reachable()
    if ollama_up:
        st.sidebar.success("Ollama live on `127.0.0.1:11434` (`qwen2.5:7b`)")
    else:
        st.sidebar.info(
            "Ollama offline — AI 5 uses verified `answer_cache.json` hits "
            "or deterministic extractive RAG fallback."
        )

    st.sidebar.divider()
    patients = list_active_sci_patients(DEFAULT_DB_PATH)
    if not patients:
        st.error("No active Phase-1 SCI patients found in `data/exo_digital_twin.db`.")
        st.stop()

    priority_order = list(PRIORITY_LABELS.keys())
    patients.sort(
        key=lambda p: (
            0 if p["patient_id"] in PRIORITY_LABELS else 1,
            priority_order.index(p["patient_id"]) if p["patient_id"] in PRIORITY_LABELS else 999,
            p["patient_id"],
        )
    )
    options = [p["patient_id"] for p in patients]

    def _fmt_patient(pid: str) -> str:
        if pid in PRIORITY_LABELS:
            return PRIORITY_LABELS[pid]
        match = next((p for p in patients if p["patient_id"] == pid), {})
        return f"{pid} · {match.get('injury_level') or '—'} AIS {match.get('ais_grade') or '—'} ({str(match.get('provenance', '')).upper()})"

    selected_id = st.sidebar.selectbox(
        "Active SCI Patient (Isolated N=1)",
        options=options,
        index=0,
        format_func=_fmt_patient,
    )

    stage_choice = st.sidebar.selectbox(
        "Assessment Stage",
        options=["latest", "baseline", "interim", "followup"],
        index=0,
        help="Use 'latest' for full trajectory (matches cached reports), or cap at a stage to prevent future-visit leakage.",
    )
    assessment_stage = None if stage_choice == "latest" else stage_choice

    use_cache = st.sidebar.checkbox(
        "Use verified answer cache (`answer_cache.json`)",
        value=True,
    )

    st.sidebar.warning(
        "**Decision-Support Only:** All outputs carry `requires_clinician_signoff = True` "
        "and cite only DB-verified Q1/Q2 DOIs."
    )
    return selected_id, assessment_stage, use_cache


def _render_evidence_cards(cards: list[dict[str, Any]]) -> None:
    for ev in cards:
        quartile = ev.get("journal_quartile", "")
        year = ev.get("year", "")
        section = ev.get("section", "Abstract")
        doi = ev.get("doi", "")
        title = ev.get("title", "")
        journal = ev.get("journal", "")
        snippet = ev.get("snippet") or ev.get("text", "")[:360]
        with st.expander(f"[{quartile} · {year}] {title} — DOI: {doi}"):
            st.caption(f"Journal: {journal or '—'} | Section: {section} | Source: `{ev.get('source_type', 'abstract')}` | Provenance: `{ev.get('provenance', 'published_aggregate')}`")
            st.write(snippet)


def _render_tab_diagnosis(patient_id: str, assessment_stage: str | None) -> None:
    st.subheader("AI 4 · Clinical Safety & Diagnosis-Support Mapper (`M1-1` + `M1-3`)")
    k_papers = st.slider("Supporting Q1/Q2 papers per finding", min_value=1, max_value=5, value=2)

    try:
        report = diagnose_patient_from_db(
            patient_id,
            db_path=DEFAULT_DB_PATH,
            assessment_stage=assessment_stage,
            k_papers=k_papers,
        )
    except Exception as exc:
        st.error(f"Could not analyze `{patient_id}`: {exc}")
        return

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Exoskeleton Safe?", "YES" if report["is_safe_for_exoskeleton"] else "BLOCKED")
    c2.metric("Safety Alerts", len(report["safety_alerts"]))
    c3.metric("Clinical Findings", report["findings_count"])
    c4.metric("Verified Q1/Q2 DOIs", len(report["cited_dois"]))

    if report["safety_alerts"]:
        st.markdown("#### Active Safety Alerts (`safety_rules.py`)")
        for alert in report["safety_alerts"]:
            sev = str(alert.get("severity", "warning")).lower()
            box = st.error if sev in ("block", "critical") else st.warning
            box(
                f"**{alert['id']} — {alert.get('title', '')}** (`blocks_exoskeleton={alert.get('blocks_exoskeleton')}`, "
                f"`requires_clinician_signoff={alert.get('requires_clinician_signoff', True)}`)\n\n"
                f"- **Reason:** {alert.get('reason', '')}\n"
                f"- **Action:** {alert.get('recommendation', '')}"
            )
    else:
        st.success("No active `CONTRA_01..05` or `FLAG_*` alerts triggered for this stage.")

    st.markdown("#### Mapped Physiotherapy Hypotheses & Evidence (`diagnosis_support.py`)")
    if not report["findings"]:
        st.info("No anomaly patterns triggered from the available clinical fields at this stage.")
    else:
        for f in report["findings"]:
            with st.container(border=True):
                st.markdown(f"**{f['title']}** (`{f['pattern_id']}` · severity: `{f['severity']}`)")
                st.caption(
                    f"Observed: `{f['observed_metric']} = {f['observed_value']}` | "
                    f"Reference: {f['threshold_reference']} | "
                    f"`decision_support_only={f['decision_support_only']}`"
                )
                col_h, col_p = st.columns(2)
                with col_h:
                    st.markdown("**Clinical Hypotheses (Not Autonomous Diagnosis)**")
                    for h in f.get("clinical_hypotheses", []):
                        st.markdown(f"- {h}")
                with col_p:
                    st.markdown("**Physiotherapy Review Options**")
                    for opt in f.get("physiotherapy_focus_options", []):
                        st.markdown(f"- {opt}")
                if f.get("supporting_evidence"):
                    _render_evidence_cards(f["supporting_evidence"])

    st.caption(report["disclaimer"])


def _render_tab_rag_search() -> None:
    st.subheader("AI 4 · Offline Q1/Q2 SCI BM25 Literature Search (`M1-2`)")
    col_q, col_k = st.columns([4, 1])
    with col_q:
        query = st.text_input(
            "Clinical evidence query",
            value="autonomic dysreflexia T6 blood pressure spinal cord injury exoskeleton",
        )
    with col_k:
        k = st.number_input("Top-k papers", min_value=1, max_value=10, value=5, step=1)

    if st.button("Search Offline Corpus", type="primary") or query.strip():
        t0 = time.perf_counter()
        try:
            hits = rag_search(
                query.strip(),
                k=int(k),
                condition="sci",
                require_doi=True,
                max_per_paper=1,
            )
        except Exception as exc:
            st.error(f"Retriever error: {exc}")
            return
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        st.caption(f"Returned **{len(hits)}** distinct DB-verified SCI Q1/Q2 papers in **{elapsed_ms:.1f} ms** (100% offline BM25).")
        _render_evidence_cards(hits)


def _render_copilot_output(result: dict[str, Any]) -> None:
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Generation Mode", str(result.get("generation_mode", "—")))
    c2.metric("Model", str(result.get("model", "—")))
    c3.metric("Latency (ms)", str(result.get("latency_ms", "—")))
    c4.metric("Verified / Stripped DOIs", f"{len(result.get('cited_dois', []))} / {len(result.get('stripped_unverified_dois', []))}")

    if result.get("ollama_fallback_reason"):
        st.caption(f"Fallback note: {result['ollama_fallback_reason']}")

    st.markdown(result.get("report_markdown") or result.get("answer_markdown") or "")

    citations = result.get("citations") or []
    if citations:
        st.markdown("#### Verified Cited Q1/Q2 Sources")
        for cit in citations:
            st.markdown(
                f"- **{cit.get('citation_label', cit.get('doi'))}** — {cit.get('title', '')} "
                f"*({cit.get('journal', '')}, {cit.get('year', '')})*"
            )

    st.caption(result.get("disclaimer", "Clinical decision support only — requires clinician sign-off."))


def _render_tab_copilot(patient_id: str, assessment_stage: str | None, use_cache: bool) -> None:
    st.subheader("AI 5 · Automated Clinical Report & Q&A Copilot (`M1-4`)")

    st.markdown("#### 1. Automated 4-Section Clinical Report (Zero Doctor Input)")
    report_key = f"ai5_report::{patient_id}::{assessment_stage or 'latest'}::{use_cache}"
    if st.button(f"Generate Clinical Report for {patient_id}", type="primary", key="btn_gen_report"):
        with st.spinner("Synthesizing patient chart, AI 4 safety/findings, and Q1/Q2 evidence..."):
            try:
                st.session_state[report_key] = generate_clinical_report(
                    patient_id,
                    assessment_stage=assessment_stage,
                    use_cache=use_cache,
                    allow_extractive_fallback=True,
                    db_path=DEFAULT_DB_PATH,
                )
            except Exception as exc:
                st.error(f"Report generation failed: {exc}")

    if report_key in st.session_state:
        _render_copilot_output(st.session_state[report_key])
    else:
        st.caption(
            "Click **Generate Clinical Report** to run `generate_clinical_report()` "
            "(checks `answer_cache.json`, calls live Ollama `qwen2.5:7b` when running, "
            "or falls back to deterministic extractive RAG offline)."
        )

    st.divider()
    st.markdown("#### 2. Optional Clinician Q&A (Grounded in Single-Patient Chart + Q1/Q2 RAG)")
    with st.form("ai5_qa_form"):
        question = st.text_area(
            "Ask a clinical physiotherapy question for this patient",
            value="Is exoskeleton gait training safe given this patient's lesion level and spasticity, and what should be monitored?",
            height=80,
        )
        submitted = st.form_submit_button("Ask AI 5 Copilot")

    qa_key = f"ai5_qa::{patient_id}::{assessment_stage or 'latest'}"
    if submitted and question.strip():
        with st.spinner("Retrieving SCI evidence and synthesizing answer..."):
            try:
                st.session_state[qa_key] = ask_clinical_copilot(
                    question.strip(),
                    patient_id=patient_id,
                    assessment_stage=assessment_stage,
                    use_cache=use_cache,
                    allow_extractive_fallback=True,
                    db_path=DEFAULT_DB_PATH,
                )
            except Exception as exc:
                st.error(f"Q&A failed: {exc}")

    if qa_key in st.session_state:
        _render_copilot_output(st.session_state[qa_key])


def main() -> None:
    st.set_page_config(
        page_title="Cosmos Bionics · AI 4 & AI 5 Copilot",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    selected_id, assessment_stage, use_cache = _render_sidebar()

    st.title(f"AI 4 & AI 5 · {selected_id}")
    st.caption(
        "Phase 1: Spinal Cord Injury (SCI-First) · Strict N=1 Patient Isolation · "
        "100% Offline BM25 RAG + Local Ollama Qwen2.5-7B (with cache & extractive fallback)"
    )

    tab_diag, tab_rag, tab_copilot = st.tabs(
        [
            "1. AI 4 · Diagnosis Support & Safety",
            "2. AI 4 · Offline BM25 Evidence Search",
            "3. AI 5 · Clinical Report & Q&A Copilot",
        ]
    )
    with tab_diag:
        _render_tab_diagnosis(selected_id, assessment_stage)
    with tab_rag:
        _render_tab_rag_search()
    with tab_copilot:
        _render_tab_copilot(selected_id, assessment_stage, use_cache)


if __name__ == "__main__":
    main()
