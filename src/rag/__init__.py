"""Offline clinical literature chunking, BM25 RAG, and Qwen2.5-7B AI 5 Report Engine."""

from __future__ import annotations

from typing import Any

__all__ = [
    "ClinicalBM25Retriever",
    "ask_clinical_copilot",
    "build_rag_chunks",
    "extract_jats_sections",
    "generate_clinical_report",
    "get_retriever",
    "load_single_patient_chart",
    "sanitize_and_verify_citations",
    "search",
]


def __getattr__(name: str) -> Any:
    if name in ("build_rag_chunks", "extract_jats_sections"):
        from src.rag import chunk_papers

        return getattr(chunk_papers, name)
    if name in ("ClinicalBM25Retriever", "get_retriever", "search"):
        from src.rag import retriever

        return getattr(retriever, name)
    if name in (
        "ask_clinical_copilot",
        "generate_clinical_report",
        "load_single_patient_chart",
        "sanitize_and_verify_citations",
    ):
        from src.rag import copilot

        return getattr(copilot, name)
    raise AttributeError(f"module 'src.rag' has no attribute {name!r}")
