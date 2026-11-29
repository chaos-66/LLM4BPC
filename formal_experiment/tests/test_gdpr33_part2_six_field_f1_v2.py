import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from score_gdpr33_part2_six_field_f1_v2 import average_fields, label_set_f1


def test_modality_penalizes_missing_and_extra_labels_without_counting_absent_classes():
    assert label_set_f1({"obligation"}, {"obligation"}) == 1
    assert label_set_f1({"obligation", "permission"}, {"obligation"}) == pytest.approx(2 / 3)
    assert label_set_f1({"obligation"}, {"obligation", "definition"}) == pytest.approx(2 / 3)
    assert label_set_f1({"permission"}, set()) == 0


def test_overall_f1_weights_all_six_fields_equally():
    span_fields = dict.fromkeys(("actor", "action", "condition", "constraint", "exception"), 0.5)
    result = average_fields(1.0, span_fields)
    assert list(result["field_f1"]) == ["modality", *span_fields]
    assert result["overall_f1"] == pytest.approx(3.5 / 6)
