"""Reusable AI 4 and AI 5 dashboard sections."""
from __future__ import annotations

import time
from typing import Any

import streamlit as st

from src.clinical.diagnosis_support import diagnose_patient_from_db
from src.rag.copilot import ask_clinical_copilot, generate_clinical_report
from src.rag.retriever import search as rag_search
from src.ui.data_access import DEFAULT_DB_PATH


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

    diag_key = f"ai4_diag::{patient_id}::{assessment_stage or 'latest'}::{k_papers}"
    if diag_key not in st.session_state:
        try:
            st.session_state[diag_key] = diagnose_patient_from_db(
                patient_id,
                db_path=DEFAULT_DB_PATH,
                assessment_stage=assessment_stage,
                k_papers=k_papers,
            )
        except Exception as exc:
            st.error(f"Could not analyze `{patient_id}`: {exc}")
            return
    report = st.session_state[diag_key]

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

    if st.button("Search Offline Corpus", type="primary") and query.strip():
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
    shared_key = f"cockpit_brief::{patient_id}::{use_cache}"
    refresh = st.button("Refresh report", key="refresh_ai5_report")
    if not refresh and report_key not in st.session_state and assessment_stage is None and shared_key in st.session_state:
        st.session_state[report_key] = st.session_state[shared_key]
    if report_key not in st.session_state or refresh:
        with st.spinner("Preparing the patient report and supporting evidence..."):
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

    st.divider()
    with st.expander("Optional clinician Q&A", expanded=False):
        _render_optional_qa(patient_id, assessment_stage, use_cache)


def _render_optional_qa(patient_id: str, assessment_stage: str | None, use_cache: bool) -> None:
    st.markdown("#### Clinical Q&A (Grounded in Single-Patient Chart + Q1/Q2 RAG)")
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


