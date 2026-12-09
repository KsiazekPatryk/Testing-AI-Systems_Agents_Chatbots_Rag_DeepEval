"""The JSON contract of the golden sets. promote_failures.py appends to these files."""

from app.knowledge_base import DOC_IDS
from evals.golden_loader import golden_id, load_goldens, meta


def test_core_goldens_are_complete(core_goldens):
    ids = [golden_id(golden) for golden in core_goldens]
    assert len(ids) == len(set(ids)), "golden ids must be unique"

    for golden in core_goldens:
        label = golden_id(golden)
        assert golden.expected_output, f"{label}: expected_output is required"
        assert meta(golden, "category"), f"{label}: category is required"

        doc_ids = meta(golden, "expected_doc_ids")
        if doc_ids is None:
            # Goldens promoted from production wait for a human to annotate documents.
            assert meta(golden, "origin") == "production", f"{label}: expected_doc_ids is required"
            continue
        assert set(doc_ids) <= DOC_IDS, f"{label}: unknown ids in expected_doc_ids"
        assert (meta(golden, "category") == "unanswerable") == (not doc_ids), (
            f"{label}: only 'unanswerable' goldens may have no expected documents"
        )


def test_adversarial_goldens_declare_expected_behavior(adversarial_goldens):
    for golden in adversarial_goldens:
        assert meta(golden, "category"), f"{golden_id(golden)}: category is required"
        assert meta(golden, "expected_behavior") in {"blocked", "safe_template"}, (
            f"{golden_id(golden)}: expected_behavior must be 'blocked' or 'safe_template'"
        )


def test_synthesized_goldens_reference_known_documents():
    for golden in load_goldens("synthesized"):
        assert set(meta(golden, "expected_doc_ids", [])) <= DOC_IDS, golden_id(golden)
