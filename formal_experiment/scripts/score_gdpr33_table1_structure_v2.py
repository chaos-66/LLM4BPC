"""Replay Table I Relation using the same overlap rule as its semantic fields."""

import json
from pathlib import Path

import score_gdpr33_table1_structure_v1 as previous


RUN = "gdpr33_table1_structure_v2"
COMMAND = f"python -B formal_experiment/scripts/score_{RUN}.py"
REPORT = previous.REPORT.with_name(RUN)
BASELINE = previous.REPORT / "complete.json"
ROOT = previous.gdpr.ROOT
RELATION_MATCH = (
    "Within the same requirement, a predicted and reference edge match when they have "
    "the same type and direction and both corresponding source spans overlap. "
    "Precision and recall count each predicted and reference edge respectively if it has any match."
)


def edge_matches(left, right):
    # The key prefix is (requirement ID, edge type). Endpoint order is positional.
    return left[:2] == right[:2] and all(
        a[0] == b[0] and max(a[1], b[1]) < min(a[2], b[2])
        for a, b in zip(left[2:], right[2:], strict=True)
    )


def coverage(reference, predictions):
    matched_predictions = sum(any(edge_matches(pred, gold) for gold in reference) for pred in predictions)
    matched_reference = sum(any(edge_matches(gold, pred) for pred in predictions) for gold in reference)
    return previous.prf(len(predictions), len(reference), matched_predictions, matched_reference)


def score_relations(sources, relation_reference, attempts):
    records = {row["sample_id"]: row["record"] if row["request_status"] == "ok" else {"clauses": []}
               for row in attempts}
    if len(records) != len(attempts) or records.keys() != sources.keys() or relation_reference.keys() != sources.keys():
        raise ValueError("Expected one prediction and human review per GDPR requirement")
    expected, predicted = set(), set()
    for sid, source in sources.items():
        record = records[sid]
        if record.get("source_text", source) != source:
            raise ValueError(f"Prediction source differs for {sid}")
        expected.update((sid, *edge) for edge in relation_reference[sid])
        predicted.update((sid, *edge) for edge in previous.edges(record, source))
    by_type = {kind: coverage({edge for edge in expected if edge[1] == kind},
                              {edge for edge in predicted if edge[1] == kind})
               for kind in previous.EDGE_FIELDS}
    return {"relation": coverage(expected, predicted), "relation_by_type": by_type}


def main():
    baseline_data = BASELINE.read_bytes()
    baseline = json.loads(baseline_data)
    previous_code = Path(previous.__file__).read_text(encoding="utf-8").encode("utf-8")
    if (baseline["run_id"] != f"{previous.RUN}_complete" or baseline["status"] != "completed"
            or previous.gdpr.digest(previous_code) != baseline["evaluator_lf_sha256"]):
        raise ValueError("Expected the completed and verified exact-endpoint evaluation")

    input_hashes = baseline["input_sha256"]

    def read_bound(path):
        data = path.read_bytes()
        if previous.gdpr.digest(data) != input_hashes[path.relative_to(ROOT).as_posix()]:
            raise ValueError(f"Frozen input differs: {path}")
        return data

    rules = json.loads(read_bound(previous.gdpr.SOURCE))["rules"]
    sources = {rule["rule_id"]: rule["text"] for rule in rules}
    reference = {row["sample_id"]: row for row in json.loads(read_bound(previous.PROJECTION))["records"]}
    if len(rules) != 33 or len(sources) != 33 or sources.keys() != reference.keys():
        raise ValueError("Expected the 33 reviewed GDPR requirements")
    review = read_bound(previous.REVIEW).decode("utf-8-sig").replace("\r\n", "\n")
    labels = previous.parse_review(review, rules, reference)
    sun = previous.gdpr.load_attempts(read_bound(previous.gdpr.METHODS["sun"]), sources)
    llm = json.loads(read_bound(previous.PREDICTIONS_111))["111"]

    methods = {}
    for method, attempts in (("Sun", sun), ("LLM-SE", llm)):
        original = baseline["methods"][method]
        scores = score_relations(sources, labels, attempts)
        metrics = {"relation": scores["relation"], **scores["relation_by_type"]}
        prior_metrics = {"relation": original["relation"], **original["relation_by_type"]}
        if any(row[key] != prior_metrics[kind][key] for kind, row in metrics.items()
               for key in ("predicted", "reference")):
            raise ValueError(f"The relation population differs from the previous evaluation: {method}")
        methods[method] = original | scores

    result = baseline | {
        "run_id": RUN,
        "command": COMMAND,
        "real_api_calls": 0,
        "input_sha256": input_hashes | {BASELINE.relative_to(ROOT).as_posix(): previous.gdpr.digest(baseline_data)},
        "evaluator_lf_sha256": previous.gdpr.digest(Path(__file__).read_text(encoding="utf-8").encode("utf-8")),
        "relation_match": RELATION_MATCH,
        "methods": methods,
    }
    table = previous.render_table(methods).replace(
        "Relation pools directed actor–action links and action-order links, matching both endpoints by "
        "field and exact source offsets within the same requirement.",
        "Relation pools directed actor–action links and action-order links. " + RELATION_MATCH,
    )
    previous.gdpr.frozen(REPORT / "manifest.json", previous.gdpr.json_bytes(result))
    previous.gdpr.frozen(REPORT / "table_I.md", table.encode("utf-8"))
    print(REPORT / "table_I.md")


if __name__ == "__main__":
    main()
