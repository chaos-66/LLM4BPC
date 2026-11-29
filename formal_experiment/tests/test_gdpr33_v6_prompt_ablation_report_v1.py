import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from report_gdpr33_v6_prompt_ablation_v1 import modality_scores


def test_modality_averages_label_set_scores_and_keeps_failed_requirements():
    reference = {"records": [
        {"sample_id": "r1", "clauses": [{"modality": "obligation"}, {"modality": "permission"}]},
        {"sample_id": "r2", "clauses": [{"modality": "definition"}]},
        {"sample_id": "r3", "clauses": [{"modality": "permission"}]},
    ]}
    attempts = [
        {"sample_id": "r1", "request_status": "ok", "record": {
            "clauses": [{"modality": {"label": "obligation"}}],
        }},
        {"sample_id": "r2", "request_status": "ok", "record": {
            "clauses": [{"modality": {"label": "definition"}}, {"modality": {"label": "obligation"}}],
        }},
        {"sample_id": "r3", "request_status": "failed", "record": None},
    ]
    assert modality_scores(reference, attempts) == pytest.approx({
        "precision": 0.5, "recall": 0.5, "f1": 4 / 9,
    })
