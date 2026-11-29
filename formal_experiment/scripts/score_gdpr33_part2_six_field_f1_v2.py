"""Aggregate the six GDPR Part 2 fields with equal weight."""

from __future__ import annotations

import json
from statistics import mean

import score_gdpr33_part2_v1 as previous


RUN_ID = "gdpr33_part2_six_field_f1_v2"
REPORT = previous.REPORT.with_name(f"{RUN_ID}.json")


def label_set_f1(expected, predicted):
    if not expected:
        raise ValueError("An annotated GDPR requirement must have a modality label")
    return 2 * len(expected & predicted) / (len(expected) + len(predicted))


def average_fields(modality, span_fields):
    if span_fields.keys() != previous.PLURAL_KEYS.keys():
        raise ValueError("Expected each of the five span fields exactly once")
    fields = {"modality": modality, **span_fields}
    return {"field_f1": fields, "overall_f1": mean(fields.values())}


def main():
    previous_data = previous.REPORT.read_bytes()
    baseline = json.loads(previous_data)
    reference_data = (previous.LOCAL / "reference_projection.json").read_bytes()
    rule_data = previous.SOURCE.read_bytes()
    if (previous.digest(reference_data) != baseline["reference_projection_sha256"]
            or previous.digest(rule_data) != baseline["inputs"]["requirements"]["sha256"]):
        raise ValueError("Reference projection or requirement texts differ from the verified comparison")
    reference = json.loads(reference_data)["records"]
    expected = {r["sample_id"]: {c["modality"] for c in r["clauses"]} for r in reference}
    sources = {r["rule_id"]: r["text"] for r in json.loads(rule_data)["rules"]}
    if len(expected) != 33 or expected.keys() != sources.keys():
        raise ValueError("Expected all 33 reviewed requirements")

    methods = {}
    for name, path in previous.METHODS.items():
        saved = baseline["methods"][name]
        data = path.read_bytes()
        if previous.digest(data) != saved["prediction_source"]["sha256"]:
            raise ValueError(f"Saved predictions differ from the verified comparison: {name}")
        attempts = previous.load_attempts(data, sources)
        scores = {}
        for attempt in attempts:
            clauses = (attempt["record"] or {}).get("clauses", []) if attempt["request_status"] == "ok" else []
            predicted = {c["modality"]["label"] for c in clauses if (c.get("modality") or {}).get("label")}
            sample_id = attempt["sample_id"]
            scores[sample_id] = label_set_f1(expected[sample_id], predicted)
        fields = {field: counts["f1"] for field, counts in saved["per_field"].items()}
        methods[name] = average_fields(mean(scores.values()), fields)
        methods[name]["modality_exact_label_set_matches"] = sum(score == 1 for score in scores.values())

    report = {
        "run_id": RUN_ID,
        "scope": "33 user-reviewed GDPR development requirements",
        "command": f"python -B formal_experiment/scripts/score_{RUN_ID}.py",
        "llm_api_calls": 0,
        "input_comparison": {"path": previous.REPORT.relative_to(previous.ROOT).as_posix(),
                             "sha256": previous.digest(previous_data)},
        "reference_projection_sha256": previous.digest(reference_data),
        "scorer_lf_sha256": previous.digest(
            (previous.ROOT / "scripts" / f"score_{RUN_ID}.py").read_text(encoding="utf-8").encode()),
        "modality_f1": "Mean over 33 requirements of 2 * matching labels / (reference labels + predicted labels).",
        "span_field_f1": "Existing same-field character-overlap F1 per field.",
        "overall_f1": "Arithmetic mean of modality, actor, action, condition, constraint and exception F1.",
        "methods": methods,
    }
    previous.frozen(REPORT, previous.json_bytes(report))
    print(REPORT)


if __name__ == "__main__":
    main()
