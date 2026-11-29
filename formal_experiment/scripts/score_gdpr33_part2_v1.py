"""Score saved GDPR Part 2 outputs against the user's 33 confirmed reviews."""

from __future__ import annotations

import hashlib
import json
import re
import sys
from collections import Counter, deque
from pathlib import Path

import gdpr33_review as review

ROOT = review.ROOT
sys.path.insert(0, str(ROOT / "src"))

from bpc_hybrid.formal_stage2_evaluation import MODALITY_CLASSES
from bpc_hybrid.sep_c3_primary_evaluation import evaluate_primary_view
from bpc_hybrid.stage2_sun_literal_overlap import PLURAL_KEYS

RUN_ID = "gdpr33_part2_comparison_v1"
LOCAL = ROOT / "outputs/development" / RUN_ID
REPORT = ROOT / "outputs/reports" / f"{RUN_ID}.json"
SOURCE = review.PAPER / "requirements_33.json"
DECISIONS = review.DRAFT.with_name("gdpr33_clause_decisions_v1.json")
METHODS = {
    "sun": review.PAPER / "native_CR_records/Sun.jsonl",
    "llm_se_original": review.PAPER / "native_CR_records/LLM-SE.jsonl",
    "llm_se_e1_r19": ROOT / "outputs/development/paper_e1_r19_v1/local_only/gdpr_native.jsonl",
}

# Review text is retained verbatim. These are explicit projections back to the
# original English when a review answer omits intervening words, changes
# punctuation, or resolves a pronoun. Each key binds the exact reviewed answer.
TEXT_ANCHORS = {
    ("R5-S1-T2", "action", "provide the data subject with the following further information "
     "necessary to ensure fair and transparent processing: The period for which the personal "
     "data will be stored; the criteria used to determine that period"): (
        "provide the data subject with the following further information necessary to ensure "
        "fair and transparent processing: The period for which the personal data will be stored",
        "the criteria used to determine that period",
    ),
    ("R5-S5-T4", "action", "provide written advice to the controller and, where applicable, "
     "to the processor"): (
        "provide written advice to the controller and, where applicable to the processor",
    ),
    ("R5-S6-T2", "action", "process personal data"): ("process them",),
    ("R5-S4-T3", "condition", "（第一项留空）"): (),
}

# Zero-based occurrence among exact matches. In D-01, D-02 and S3-T2 the
# later occurrence is the subject of the regulated action, outside the condition.
ACTOR_OCCURRENCE = {
    "R5-D-01": 1, "R5-D-02": 1, "R5-D-10": 1, "R5-S3-T2": 1,
    "R5-S4-T3": 0, "R5-S5-T4": 0,
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def frozen(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"Existing output differs: {path}")
        return
    with path.open("xb") as stream:
        stream.write(data)


def field_spans(rule_id, field, answers, source, projections):
    spans = []
    for answer, count in Counter(answers).items():
        key = (rule_id, field, answer)
        fragments = TEXT_ANCHORS.get(key, (answer,))
        if key in TEXT_ANCHORS:
            projections.append({"rule_id": rule_id, "field": field, "answer": answer,
                                "source_fragments": list(fragments)})
        for fragment in fragments:
            starts = [match.start() for match in re.finditer(re.escape(fragment), source)]
            if len(starts) == count:
                selected = starts
            elif len(starts) > 1 and count == 1 and field == "actor" and rule_id in ACTOR_OCCURRENCE:
                selected = [starts[ACTOR_OCCURRENCE[rule_id]]]
                projections.append({"rule_id": rule_id, "field": field, "answer": answer,
                                    "selected_1_based_occurrence": ACTOR_OCCURRENCE[rule_id] + 1})
            elif (rule_id, field, count, len(starts)) == ("R5-S7-T1", "condition", 2, 1):
                selected = starts * 2  # Explicit shared condition in the user's two-clause decision.
            else:
                raise ValueError(f"{rule_id}/{field}: {count} review entries, {len(starts)} "
                                 f"source matches for {fragment!r}")
            spans.extend({"start": start, "end": start + len(fragment), "text": fragment}
                         for start in selected)
    return spans


def make_clauses(rule_id, labels, spans, split=None):
    if split is not None:
        if [c["modality"] for c in split] != labels or any(
            [s["text"] for s in spans[plural]] != [v for c in split for v in c[field]]
            for field, plural in PLURAL_KEYS.items()
        ):
            raise ValueError(f"{rule_id}: saved review and explicit clause decision differ")
        remaining = {field: deque(values) for field, values in spans.items()}
        return [
            {"modality": c["modality"],
             **{plural: [remaining[plural].popleft() for _ in c[field]]
                for field, plural in PLURAL_KEYS.items()}}
            for c in split
        ]
    if rule_id == "R5-D-08":
        if (len(labels), len(spans["actions"]), len(spans["conditions"])) != (1, 2, 1):
            raise ValueError(f"{rule_id}: reviewed Article 15(1) split shape changed")
        return [
            {"modality": labels[0], "actors": spans["actors"], "actions": spans["actions"][i:i + 1],
             "conditions": spans["conditions"] if i else []}
            for i in range(2)
        ]
    if rule_id == "R5-D-10":
        if (len(labels), len(spans["actors"]), len(spans["actions"]),
                len(spans["conditions"]), len(spans["constraints"])) != (2, 2, 2, 1, 2):
            raise ValueError(f"{rule_id}: reviewed Article 17(1) split shape changed")
        return [
            {"modality": label, "actors": spans["actors"][i:i + 1],
             "actions": spans["actions"][i:i + 1], "conditions": spans["conditions"],
             "constraints": spans["constraints"][i:i + 1]}
            for i, label in enumerate(labels)
        ]
    if rule_id == "R5-S4-T3":
        if (len(labels), len(spans["actions"]), len(spans["conditions"]),
                len(spans["constraints"]), len(spans["exceptions"])) != (1, 2, 1, 2, 2):
            raise ValueError(f"{rule_id}: reviewed Article 28(3)(a) split shape changed")
        return [
            {"modality": labels[0], "actors": spans["actors"], "actions": spans["actions"][i:i + 1],
             "conditions": spans["conditions"] if i else [],
             "constraints": spans["constraints"][i:i + 1], "exceptions": spans["exceptions"][i:i + 1]}
            for i in range(2)
        ]
    # Field matching is global within a sample in the existing evaluator.
    # Retain every label for the multi-label diagnostic without guessing which
    # spans belong to which clause in reviews that have no explicit split.
    return [{"modality": labels[0], **spans}, *({"modality": label} for label in labels[1:])]


def build_reference(rules, saved, decisions):
    expected_ids = {r["rule_id"] for r in rules}
    snapshot_hash = digest(json.dumps(rules, ensure_ascii=False, sort_keys=True).encode("utf-8"))
    if saved["source_sha256"] != snapshot_hash or set(saved["reviews"]) != expected_ids:
        raise ValueError("Review membership or source hash differs from the 33 paper requirements")
    splits = {d["requirement_id"]: d for d in decisions["decisions"]}
    records, projections = [], []
    for rule in rules:
        rule_id, source = rule["rule_id"], rule["text"]
        row = saved["reviews"][rule_id]
        answers = row["answers"]
        labels = answers["modality"]
        if not row["confirmed"] or not labels or not set(labels) <= set(MODALITY_CLASSES):
            raise ValueError(f"{rule_id}: confirmation or modality labels are incomplete")
        if rule_id in splits and splits[rule_id]["source_text_sha256"] != digest(source.encode()):
            raise ValueError(f"{rule_id}: explicit clause decision has a different source text")
        spans = {plural: field_spans(rule_id, field, answers[field], source, projections)
                 for field, plural in PLURAL_KEYS.items()}
        split = splits.get(rule_id, {}).get("clauses")
        records.append({"sample_id": rule_id, "clauses": make_clauses(rule_id, labels, spans, split)})
    return {"records": records}, projections


def load_attempts(data, sources):
    attempts = {}
    for line in data.decode("utf-8-sig").splitlines():
        row = json.loads(line)
        rule_id, record = row["requirement_id"], row["record"]
        if rule_id in attempts:
            raise ValueError(f"Duplicate prediction for {rule_id}")
        source = sources[rule_id]
        status = row.get("request_status", "ok")
        if status == "ok":
            if record.get("source_text", source) != source:
                raise ValueError(f"{rule_id}: prediction points to different source text")
            for clause in record["clauses"]:
                for key in PLURAL_KEYS.values():
                    for span in clause.get(key, []):
                        start, end = span["start"], span["end"]
                        if not 0 <= start < end <= len(source) or (
                            "text" in span and source[start:end] != span["text"]
                        ):
                            raise ValueError(f"{rule_id}/{key}: prediction span does not match source")
        attempts[rule_id] = {"sample_id": rule_id, "request_status": status, "record": record}
    if attempts.keys() != sources.keys():
        raise ValueError("Prediction membership differs from the paper inputs")
    return list(attempts.values())


def multilabel_modality(reference, attempts):
    gold = {r["sample_id"]: {c["modality"] for c in r["clauses"]} for r in reference["records"]}
    predicted = {a["sample_id"]: {
        c["modality"]["label"] for c in (a["record"] or {}).get("clauses", [])
        if a["request_status"] == "ok" and c.get("modality") and c["modality"].get("label")
    } for a in attempts}
    per_class = {}
    for label in MODALITY_CLASSES:
        expected = {sid for sid, labels in gold.items() if label in labels}
        found = {sid for sid, labels in predicted.items() if label in labels}
        overlap = len(expected & found)
        per_class[label] = {"reference": len(expected), "predicted": len(found), "matched": overlap,
                            "f1": 2 * overlap / (len(expected) + len(found)) if expected or found else 0.0}
    return {"class_support_by_requirement": per_class,
            "macro_f1": sum(c["f1"] for c in per_class.values()) / len(per_class),
            "exact_set_matches": sum(gold[sid] == predicted[sid] for sid in gold)}


def main():
    review_snapshot = LOCAL / "review_snapshot.json"
    snapshot_data = (review_snapshot if review_snapshot.exists() else review.PROGRESS).read_bytes()
    rule_data, decision_data = SOURCE.read_bytes(), DECISIONS.read_bytes()
    rules = json.loads(rule_data)["rules"]
    sources = {r["rule_id"]: r["text"] for r in rules}
    if len(sources) != 33 or any(digest(r["text"].encode()) != r["text_sha256"] for r in rules):
        raise ValueError("Expected 33 frozen GDPR requirement texts")
    reference, projections = build_reference(rules, json.loads(snapshot_data), json.loads(decision_data))
    result = {
        "run_id": RUN_ID,
        "status": "completed_development_replay",
        "command": "python -B formal_experiment/scripts/score_gdpr33_part2_v1.py",
        "data_scope": "33 paper requirements with user-confirmed six-field reviews",
        "llm_api_calls": 0,
        "review_snapshot_sha256": digest(snapshot_data),
        "reference_projection_sha256": digest(json_bytes(reference)),
        "inputs": {
            "requirements": {"path": SOURCE.relative_to(ROOT).as_posix(), "sha256": digest(rule_data)},
            "clause_decisions": {"path": DECISIONS.relative_to(ROOT).as_posix(), "sha256": digest(decision_data)},
        },
        "code_lf_sha256": {
            path: digest((ROOT / path).read_text(encoding="utf-8").encode("utf-8"))
            for path in (
                "scripts/score_gdpr33_part2_v1.py",
                "src/bpc_hybrid/sep_c3_primary_evaluation.py",
                "src/bpc_hybrid/stage2_sun_literal_overlap.py",
                "src/bpc_hybrid/formal_stage2_evaluation.py",
            )
        },
        "primary_evaluator": "sep_c3_primary_evaluation.evaluate_primary_view",
        "span_metric": "same-field nonempty character overlap, no span merging",
        "modality_metric": "four-class macro-F1 on first label, matching the EStG paper evaluator",
        "modality_reference_support_first_label": dict(Counter(
            r["clauses"][0]["modality"] for r in reference["records"])),
        "reference_projection_actions": [{"rule_id": p["rule_id"], "field": p["field"]}
                                         for p in projections],
        "methods": {},
    }
    for method, path in METHODS.items():
        data = path.read_bytes()
        attempts = load_attempts(data, sources)
        scored = evaluate_primary_view(reference, attempts, dataset_id=RUN_ID, method_id=method)
        result["methods"][method] = {
            "prediction_source": {"path": path.relative_to(ROOT).as_posix(), "sha256": digest(data)},
            "sample_count": scored["denominator"],
            "failed_count": scored["failed_count"],
            "per_field": scored["five_fields"],
            "five_field_micro": scored["five_field_micro"],
            "modality": scored["modality_labels"],
            "modality_all_labels_diagnostic": multilabel_modality(reference, attempts),
        }
    frozen(review_snapshot, snapshot_data)
    frozen(LOCAL / "reference_projection.json", json_bytes(reference))
    frozen(LOCAL / "anchor_notes.json", json_bytes(projections))
    frozen(REPORT, json_bytes(result))
    print(REPORT)


if __name__ == "__main__":
    main()
