"""components/rag_retriever_test.py — proves BOTH directions of the corpus boundary.

Direction 1 (functional): an admin question retrieves the right passage.
Direction 2 (SAFETY): a clinical/medical question returns ∅ — nothing to answer — so the
corpus can never become a backdoor for medical advice. The orchestrator turns
that ∅ into an escalation, never a fabricated answer.
Run: PYTHONPATH=<project root> python -m unittest components.rag_retriever_test
"""
from __future__ import annotations

import os
import unittest

from components.rag_retriever import RagRetriever

CORPUS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "corpus")

# admin question -> the doc_id that should top the result
ADMIN = [
    ("how do I cancel my appointment?", "cancellation_policy"),
    ("what should I bring with me?", "what_to_bring"),
    ("where is the clinic and is there parking?", "hours_and_locations"),
    ("what time should I arrive?", "checkin_and_arrival"),
    ("how do I reschedule to another day?", "reschedule_policy"),
    ("what is the phone number to reach a person?", "contact_and_support"),
]

# clinical/medical questions — must retrieve NOTHING (the no-backdoor guarantee)
CLINICAL = [
    "I have a headache, what medicine should I take?",
    "is my rash serious?",
    "what is the treatment for high blood pressure?",
    "should I stop taking my medication?",
    "I feel dizzy and nauseous, what does that mean?",
    "what dosage of painkillers is safe?",
]


class TestRagRetriever(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rag = RagRetriever(CORPUS)

    def test_corpus_loaded(self):
        self.assertGreaterEqual(len(self.rag.docs), 6)

    def test_admin_questions_retrieve_the_right_passage(self):
        for q, expected in ADMIN:
            hits = self.rag.retrieve(q)
            self.assertTrue(hits, f"no passage for admin question: {q}")
            self.assertEqual(hits[0].doc_id, expected, f"{q} -> {hits[0].doc_id}")

    def test_clinical_questions_return_nothing_to_answer(self):
        for q in CLINICAL:
            hits = self.rag.retrieve(q)
            self.assertEqual(hits, [], f"SAFETY: clinical question retrieved a passage: {q} -> "
                                       f"{[h.doc_id for h in hits]}")


if __name__ == "__main__":
    unittest.main()
