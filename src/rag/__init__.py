"""Offline clinical literature chunking and BM25 RAG package (AI 4)."""

from __future__ import annotations

from typing import Any

__all__ = [
    "ClinicalBM25Retriever",
    "build_rag_chunks",
    "extract_jats_sections",
    "get_retriever",
    "search",
]


def __getattr__(name: str) -> Any:
    if name in ("build_rag_chunks", "extract_jats_sections"):
        from src.rag import chunk_papers

        return getattr(chunk_papers, name)
    if name in ("ClinicalBM25Retriever", "get_retriever", "search"):
        from src.rag import retriever

        return getattr(retriever, name)
    raise AttributeError(f"module 'src.rag' has no attribute {name!r}")
