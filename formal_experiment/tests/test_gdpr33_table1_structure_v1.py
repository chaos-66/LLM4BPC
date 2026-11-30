import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import score_gdpr33_table1_structure_v1 as evaluation


def example():
    source = "A prepares and files"
    actor = dict(id="person", text="A", start=0, end=1)
    first = dict(id="first", text="prepares", start=2, end=10)
    second = dict(id="second", text="files", start=15, end=20)
    record = {"clauses": [dict(actors=[actor], actions=[first, second])]}
    return source, record


def test_position_requires_exact_field_and_bounds_with_one_to_one_credit():
    source, gold = example()
    clause = gold["clauses"][0]
    actor, first = clause["actors"][0], clause["actions"][0]
    prediction = {"clauses": [dict(actors=[actor, actor],
                                  actions=[dict(first, end=9, text="prepare")],
                                  constraints=[clause["actions"][1]])]}
    scores = evaluation.score_structure({"r": gold}, {"r": prediction}, {"r": source}, None)
    assert scores["position"] == evaluation.prf(4, 3, 1)
    assert scores["relation"] is None


def test_relations_compare_resolved_endpoints_and_preserve_direction():
    source, gold = example()
    records, rules = {"r": gold}, [{"rule_id": "r", "text": source}]
    packet = evaluation.render_review(rules, records).replace("= 待标注", "= A1 > X1", 1)
    relation_reference = evaluation.parse_review(packet.replace("= 待标注", "= X1 > X2"), rules, records)
    pred = {"clauses": [dict(gold["clauses"][0], actor_action_map=[
        {"actor_id": "person", "action_id": "first"}, {"actor_id": None, "action_id": "second"}],
        order_relations=[{"before_action_id": "second", "after_action_id": "first"}])]}
    scores = evaluation.score_structure(records, {"r": pred}, {"r": source}, relation_reference)
    assert scores["relation"] == evaluation.prf(2, 2, 1)
    assert scores["relation_by_type"]["action_order"] == evaluation.prf(1, 1, 0)


def test_pending_answers_are_distinct_from_confirmed_empty_answers():
    source, record = example()
    rules = [{"rule_id": "r", "text": source}]
    records = {"r": record}
    packet = evaluation.render_review(rules, records)
    with pytest.raises(ValueError, match="2 项关系待标注"):
        evaluation.parse_review(packet, rules, records)
    assert evaluation.parse_review(packet.replace("= 待标注", "= -"), rules, records) == {"r": set()}
    with pytest.raises(ValueError, match="关系编号无效"):
        evaluation.parse_review(packet.replace("= 待标注", "= A2 > X1"), rules, records)
    with pytest.raises(ValueError, match="端点与当前评估输入不一致"):
        evaluation.parse_review(packet.replace("**A1**", "**A2**"), rules, records)


def test_supplement_reproduces_all_original_table_cells():
    methods = json.loads((evaluation.REPORT / "position.json").read_bytes())["methods"]
    expected = {
        "Sun": ((.8824, .8333, .8571), (.7667, .6486, .7027), (.7805, .7561, .7681),
                (.5400, .9032, .6759), (.3971, .9032, .5516), (.7143, .8333, .7692)),
        "LLM-SE": ((.9091, .8333, .8696), (.9412, .8649, .9014), (.9545, .9512, .9529),
                   (.9231, .8710, .8963), (.5745, .8387, .6819), (.7143, .8333, .7692)),
    }
    for method, rows in methods.items():
        assert tuple(tuple(round(rows[field][m], 4) for m in evaluation.METRICS)
                     for field in ("modality", *evaluation.gdpr.PLURAL_KEYS)) == expected[method]
        assert rows["relation"] is None
    assert tuple(round(rows["overall"]["f1"], 4) for rows in methods.values()) == (.7033, .8553)
    assert tuple((rows["position"]["predicted"], rows["position"]["reference"],
                  rows["position"]["matched_predictions"]) for rows in methods.values()) == (
                      (196, 146, 55), (158, 146, 101))
    assert evaluation.render_table(methods) == (evaluation.REPORT / "position.md").read_text(encoding="utf-8")
