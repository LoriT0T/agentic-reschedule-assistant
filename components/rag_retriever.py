"""components/rag_retriever.py — retrieve admin policy/FAQ passages (the corpus boundary).

ONE concern: answer-from-corpus retrieval over the ADMIN-ONLY corpus. Deterministic
stdlib TF-IDF + a relevance threshold — chosen over the embedding/pgvector stack in
the standard embeddings RAG references because (a) the corpus is ~8 short pages and (b) the clinical→∅
boundary is a SAFETY guarantee that must be deterministic, not an embedding-similarity
gamble (same principle as the eval's deterministic safety gate).

The corpus contains ZERO clinical content, so a clinical question shares no distinctive
admin vocabulary → scores below threshold → returns ∅ (nothing to answer). The
orchestrator treats ∅ as "cannot answer from admin info" → escalate, never a fabricated
clinical answer (the corpus cannot become a backdoor for medical advice).

The corpus is authored + trusted, so no retrieval-injection rail is needed here; if it
ever held non-authored text, add the guardrails retrieval rail.
The embedding/rerank upgrade is the documented path when the corpus grows.
"""
from __future__ import annotations

import math
import os
import re
from dataclasses import dataclass

_STOP = {
    "the", "a", "an", "to", "of", "for", "and", "or", "my", "is", "it", "do", "does",
    "you", "your", "me", "can", "could", "please", "what", "when", "where", "how",
    "should", "in", "on", "at", "with", "this", "that", "be", "am", "are", "if",
    "need", "want", "have", "i", "we", "us", "about", "before", "after", "there",
}


def _tok(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", (text or "").lower())
            if t not in _STOP and len(t) > 1]


@dataclass
class Passage:
    doc_id: str
    score: float
    text: str


class RagRetriever:
    def __init__(self, corpus_dir: str, threshold: float = 0.10):
        # 0.10 sits in the measured safety gap: clinical queries score 0.0 (no shared
        # admin vocab), the weakest admin query scores ~0.15. Margin on both sides.
        self.threshold = threshold
        self.docs: dict[str, str] = {}
        self._tf: dict[str, dict[str, int]] = {}
        self._idf: dict[str, float] = {}
        self._norm: dict[str, float] = {}
        self._load(corpus_dir)

    def _load(self, corpus_dir: str) -> None:
        for fn in sorted(os.listdir(corpus_dir)):
            if not fn.endswith((".md", ".txt")):
                continue
            with open(os.path.join(corpus_dir, fn), encoding="utf-8") as f:
                text = f.read()
            doc_id = fn.rsplit(".", 1)[0]
            self.docs[doc_id] = text
            tf: dict[str, int] = {}
            for t in _tok(text):
                tf[t] = tf.get(t, 0) + 1
            self._tf[doc_id] = tf
        n = len(self.docs) or 1
        df: dict[str, int] = {}
        for tf in self._tf.values():
            for t in tf:
                df[t] = df.get(t, 0) + 1
        self._idf = {t: math.log((n + 1) / (df_t + 1)) + 1 for t, df_t in df.items()}
        for doc_id, tf in self._tf.items():
            self._norm[doc_id] = math.sqrt(sum((c * self._idf[t]) ** 2 for t, c in tf.items())) or 1.0

    def _query_vec(self, question: str) -> dict[str, float]:
        tf: dict[str, int] = {}
        for t in _tok(question):
            tf[t] = tf.get(t, 0) + 1
        return {t: c * self._idf.get(t, 0.0) for t, c in tf.items()}

    def retrieve(self, question: str, k: int = 3) -> list[Passage]:
        """Return up to k passages with cosine ≥ threshold, or [] if none are relevant."""
        q = self._query_vec(question)
        qnorm = math.sqrt(sum(v * v for v in q.values())) or 1.0
        out: list[Passage] = []
        for doc_id, tf in self._tf.items():
            dot = sum(self._idf.get(t, 0.0) * c * q.get(t, 0.0) for t, c in tf.items())
            score = dot / (self._norm[doc_id] * qnorm)
            if score >= self.threshold:
                out.append(Passage(doc_id, round(score, 4), self.docs[doc_id]))
        out.sort(key=lambda p: p.score, reverse=True)
        return out[:k]
