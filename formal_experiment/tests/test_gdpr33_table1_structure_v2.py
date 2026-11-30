import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import score_gdpr33_table1_structure_v2 as scoring


def test_relation_overlap_counts_each_edge_with_coverage_on_its_own_side():
    reference = {("r", "actor_action", ("actor", 0, 12), ("action", 20, 40))}
    predictions = {
        ("r", "actor_action", ("actor", 1, 7), ("action", 25, 32)),
        ("r", "actor_action", ("actor", 3, 10), ("action", 27, 38)),
        ("r", "actor_action", ("actor", 1, 7), ("action", 40, 50)),
        ("r", "actor_action", ("actor", 12, 17), ("action", 25, 32)),
        ("another", "actor_action", ("actor", 0, 12), ("action", 20, 40)),
    }
    assert scoring.coverage(reference, predictions) == scoring.previous.prf(5, 1, 2, 1)


def test_relation_overlap_requires_consistent_kind_and_direction():
    order = ("r", "action_order", ("action", 3, 10), ("action", 22, 30))
    assert scoring.edge_matches(order, ("r", "action_order", ("action", 0, 7), ("action", 25, 45)))
    assert not scoring.edge_matches(order, ("r", "action_order", order[3], order[2]))
    assert not scoring.edge_matches(order, ("r", "actor_action", order[2], order[3]))


def test_overlap_replays_the_frozen_gdpr_relation_population_and_table():
    baseline = json.loads(scoring.BASELINE.read_bytes())["methods"]
    methods = json.loads((scoring.REPORT / "manifest.json").read_bytes())["methods"]
    for method, predicted, matched_predictions, matched_reference in (("Sun", 26, 22, 22), ("LLM-SE", 40, 36, 31)):
        row = methods[method]
        assert row["relation"] == scoring.previous.prf(predicted, 43, matched_predictions, matched_reference)
        assert row["relation_by_type"]["actor_action"] == scoring.previous.prf(
            predicted, 40, matched_predictions, matched_reference)
        assert row["relation_by_type"]["action_order"] == scoring.previous.prf(0, 3, 0)
        assert all(row[field] == value for field, value in baseline[method].items()
                   if field not in {"relation", "relation_by_type"})
    table = (scoring.REPORT / "table_I.md").read_text(encoding="utf-8")
    assert scoring.RELATION_MATCH in table
    assert "exact source offsets within the same requirement" not in table
