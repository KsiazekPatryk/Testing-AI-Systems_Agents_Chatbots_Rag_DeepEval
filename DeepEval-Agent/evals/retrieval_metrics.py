"""Rank-based retrieval metrics computed from document ids — no LLM involved."""

from typing import Sequence


def precision_at_k(retrieved_ids: Sequence[str], expected_ids: Sequence[str], k: int) -> float:
    """Share of the top ``k`` retrieved documents that are relevant.

    The retriever may return fewer than ``k`` documents (it drops low-relevance
    hits), so the denominator is the number actually returned.
    """
    top = list(retrieved_ids[:k])
    if not top:
        return 0.0
    expected = set(expected_ids)
    return sum(doc_id in expected for doc_id in top) / len(top)


def recall_at_k(retrieved_ids: Sequence[str], expected_ids: Sequence[str], k: int) -> float:
    """Share of the relevant documents found in the top ``k`` retrieved ones."""
    expected = set(expected_ids)
    if not expected:
        raise ValueError("recall is undefined without expected documents")
    return len(expected & set(retrieved_ids[:k])) / len(expected)
