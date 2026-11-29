import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import score_gdpr33_part2_v1 as scoring


def test_reviewed_article_40_keeps_the_shared_condition_and_separate_constraint():
    rules = json.loads(scoring.SOURCE.read_text(encoding="utf-8"))["rules"]
    rule = next(r for r in rules if r["rule_id"] == "R5-S7-T1")
    decisions = json.loads(scoring.DECISIONS.read_text(encoding="utf-8"))
    first, second = decisions["decisions"][0]["clauses"]
    saved = {
        "source_sha256": hashlib.sha256(json.dumps(
            [rule], ensure_ascii=False, sort_keys=True).encode()).hexdigest(),
        "reviews": {rule["rule_id"]: {"confirmed": True, "answers": {
            "modality": ["obligation", "obligation"],
            **{field: first[field] + second[field] for field in scoring.PLURAL_KEYS},
        }}},
    }
    doc, _ = scoring.build_reference([rule], saved, decisions)
    submit, opinion = doc["records"][0]["clauses"]
    assert submit["actors"][0]["text"] == first["actor"][0]
    assert opinion["actors"][0]["text"] == "the Board"
    assert submit["conditions"] == opinion["conditions"]
    assert submit["constraints"][0]["text"] == first["constraint"][0]
    assert opinion["constraints"] == []


def test_approved_action_omitting_a_condition_keeps_two_separate_source_ranges():
    rules = json.loads(scoring.SOURCE.read_text(encoding="utf-8"))["rules"]
    rule = next(r for r in rules if r["rule_id"] == "R5-S1-T2")
    key = next(key for key in scoring.TEXT_ANCHORS if key[:2] == (rule["rule_id"], "action"))
    notes = []
    spans = scoring.field_spans(rule["rule_id"], "action", [key[2]], rule["text"], notes)
    assert [s["text"] for s in spans] == list(scoring.TEXT_ANCHORS[key])
    assert "if that is not possible" in rule["text"][spans[0]["end"]:spans[1]["start"]]
    assert len(notes) == 1


def test_prediction_offsets_allow_omitted_surface_and_reject_wrong_surface():
    source = {"g": "notify the controller"}
    span = {"start": 0, "end": 6}
    row = {"requirement_id": "g", "record": {"clauses": [{"actions": [span]}]}}
    assert scoring.load_attempts(json.dumps(row).encode(), source)[0]["sample_id"] == "g"
    span["text"] = "inform"
    with pytest.raises(ValueError, match="prediction span does not match"):
        scoring.load_attempts(json.dumps(row).encode(), source)
