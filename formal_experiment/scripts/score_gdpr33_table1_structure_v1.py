"""Score the GDPR-33 Table I supplement from saved predictions, with zero API calls."""

import argparse
import json
import re
from collections import Counter
from pathlib import Path

import score_gdpr33_part2_v1 as gdpr


RUN = "gdpr33_table1_structure_v1"
COMMAND = f"python -B formal_experiment/scripts/score_{RUN}.py"
REPORT = gdpr.REPORT.parent / RUN
REVIEW = gdpr.review.PROGRESS.with_name(f"{RUN}_relation_review.md")
ABLATION = "gdpr33_v6_prompt_ablation_v1"
ABLATION_MANIFEST = gdpr.REPORT.with_name(f"{ABLATION}_manifest.json")
PREDICTIONS_111 = gdpr.LOCAL.parent / ABLATION / "local_only/canonical_predictions.json"
PROJECTION = gdpr.LOCAL / "reference_projection.json"
METRICS = ("precision", "recall", "f1")
EDGE_FIELDS = {
    "actor_action": ("actor_action_map", "actor_id", "action_id"),
    "action_order": ("order_relations", "before_action_id", "after_action_id"),
}
REVIEW_LABELS = {"actor_action": "主体 → 动作", "action_order": "先发生 → 后发生"}
PENDING = "待标注"


def prf(predicted, reference, matched_predictions, matched_reference=None):
    matched_reference = matched_predictions if matched_reference is None else matched_reference
    precision = matched_predictions / predicted if predicted else 0.0
    recall = matched_reference / reference if reference else 0.0
    return dict(predicted=predicted, reference=reference, matched_predictions=matched_predictions,
                matched_reference=matched_reference, precision=precision, recall=recall,
                f1=2 * precision * recall / (precision + recall) if precision + recall else 0.0)


def exact_span(field, span, source):
    start, end = span["start"], span["end"]
    if (type(start) is not int or type(end) is not int or not 0 <= start < end <= len(source)
            or span["text"] != source[start:end]):
        raise ValueError(f"Invalid {field} evidence coordinates: {start}, {end}")
    return field, start, end


def positions(record, source):
    return Counter(exact_span(field, span, source)
                   for clause in record["clauses"] for field, key in gdpr.PLURAL_KEYS.items()
                   for span in clause.get(key, []))


def edges(record, source):
    result = set()
    for clause in record["clauses"]:
        endpoints = {s["id"]: exact_span(field, s, source)
                     for field in ("actor", "action")
                     for s in clause.get(gdpr.PLURAL_KEYS[field], [])}
        for kind, (key, left, right) in EDGE_FIELDS.items():
            for edge in clause.get(key, []):
                if kind == "actor_action" and edge[left] is None:
                    continue
                result.add((kind, endpoints[edge[left]], endpoints[edge[right]]))
    return result


def review_endpoints(record, source):
    spans = sorted(positions(record, source))
    return {f"{prefix}{i}": span for field, prefix in (("actor", "A"), ("action", "X"))
            for i, span in enumerate((s for s in spans if s[0] == field), 1)}


def render_review(rules, reference):
    lines = [
        "# GDPR-33 Relation 人工标注", "",
        "请在每条法规的两行 `待标注` 处填写关系。根据原文选择下方已确认的主体和动作编号。",
        "",
        "- **主体 → 动作** 填谁实施哪个动作，例如 `A1 > X1, A1 > X2`。",
        "- **先发生 → 后发生** 填原文明确要求的动作先后，例如 `X2 > X1`。普通 `and` 单独不足以判定顺序。",
        "- 确认某类没有关系时填 `-`。拿不准时保留 `待标注`。每条的编号独立，数字区间用来区分重复短语。",
        "- 如果原文涉及的主体或动作不在已确认列表中，请保留该行待标注，并把缺少的端点告诉我。",
    ]
    for rule in rules:
        sid, source = rule["rule_id"], rule["text"]
        lines.extend(["", f"## {sid}", "", *[f"> {line}" for line in source.splitlines()], ""])
        for code, (_, start, end) in review_endpoints(reference[sid], source).items():
            quotation = source[start:end].replace("\n", " ")
            lines.append(f"- **{code}** `[{start}, {end})` {quotation}")
        lines.extend(["", "```text", *[f"{label} = {PENDING}" for label in REVIEW_LABELS.values()], "```"])
    return "\n".join(lines) + "\n"


def parse_review(content, rules, reference):
    expected = render_review(rules, reference)
    pattern = re.compile(r"^((?:" + "|".join(map(re.escape, REVIEW_LABELS.values())) + r") = )([^\n]*)$", re.M)
    if pattern.sub(lambda m: m[1] + PENDING, content) != expected:
        raise ValueError("标注表的法规或端点与当前评估输入不一致。请只修改两行关系答案。")
    answers = iter(pattern.findall(content))
    missing = []
    result = {}
    for rule in rules:
        sid, source = rule["rule_id"], rule["text"]
        endpoints = review_endpoints(reference[sid], source)
        result[sid] = set()
        for kind, label in REVIEW_LABELS.items():
            _, value = next(answers)
            value = value.strip()
            if value in (PENDING, ""):
                missing.append(f"{sid} / {label}")
                continue
            if value == "-":
                continue
            for pair in re.split("[,，]", value):
                match = re.fullmatch(r"\s*([AX][0-9]+)\s*[>→]\s*(X[0-9]+)\s*", pair)
                left, right = match.groups() if match else ("", "")
                prefix = "A" if kind == "actor_action" else "X"
                if left not in endpoints or right not in endpoints or not left.startswith(prefix) or left == right:
                    raise ValueError(f"{sid} / {label} 的关系编号无效：{pair}")
                edge = (kind, endpoints[left], endpoints[right])
                if edge in result[sid]:
                    raise ValueError(f"{sid} / {label} 重复填写：{pair}")
                result[sid].add(edge)
    if missing:
        raise ValueError(f"还有 {len(missing)} 项关系待标注，第一项为 {missing[0]}。")
    return result


def score_structure(reference, predictions, sources, relation_reference):
    expected_positions, predicted_positions = Counter(), Counter()
    expected_edges, predicted_edges = set(), set()
    for sid, source in sources.items():
        gold = positions(reference[sid], source)
        pred = positions(predictions[sid], source)
        expected_positions.update({(sid, *key): n for key, n in gold.items()})
        predicted_positions.update({(sid, *key): n for key, n in pred.items()})
        predicted_edges.update((sid, *edge) for edge in edges(predictions[sid], source))
        if relation_reference is not None:
            expected_edges.update((sid, *edge) for edge in relation_reference[sid])
    scored = {"position": prf(predicted_positions.total(), expected_positions.total(),
                              (predicted_positions & expected_positions).total()),
              "relation": None, "relation_by_type": None}
    if relation_reference is not None:
        scored["relation"] = prf(len(predicted_edges), len(expected_edges), len(predicted_edges & expected_edges))
        scored["relation_by_type"] = {}
        for kind in EDGE_FIELDS:
            found = {edge for edge in predicted_edges if edge[1] == kind}
            gold = {edge for edge in expected_edges if edge[1] == kind}
            scored["relation_by_type"][kind] = prf(len(found), len(gold), len(found & gold))
    return scored


def score_table(reference_doc, attempts, sources, relation_reference, method):
    modality = gdpr.multilabel_modality(reference_doc, attempts)["class_support_by_requirement"]
    m = prf(*(sum(row[key] for row in modality.values()) for key in ("predicted", "reference", "matched")))
    primary = gdpr.evaluate_primary_view(reference_doc, attempts, dataset_id=RUN, method_id=method)
    pooled = primary["five_field_micro"]
    overall = prf(m["predicted"] + pooled["extracted"], m["reference"] + pooled["ground_truth"],
                  m["matched_predictions"] + pooled["matched_predictions"],
                  m["matched_reference"] + pooled["matched_ground_truth"])
    reference = {row["sample_id"]: row for row in reference_doc["records"]}
    predictions = {}
    for row in attempts:
        sid = row["sample_id"]
        if sid in predictions or sid not in sources:
            raise ValueError(f"Duplicate or unexpected prediction: {sid}")
        record = row["record"] if row["request_status"] == "ok" else {"clauses": []}
        if record.get("source_text", sources[sid]) != sources[sid]:
            raise ValueError(f"Prediction source differs for {sid}")
        predictions[sid] = record
    result = {"modality": m, **primary["five_fields"], "overall": overall}
    return result | score_structure(reference, predictions, sources, relation_reference)


def render_table(methods):
    lines = ["# TABLE I. Semantic extraction results on the GDPR dataset", "",
             "| Semantic concept | Metric | Sun et al. | LLM-SE |", "|---|---|---:|---:|"]
    for field in ("modality", *gdpr.PLURAL_KEYS, "position", "relation", "overall"):
        for metric in (("f1",) if field == "overall" else METRICS):
            scores = [rows[field][metric] if rows[field] is not None else None for rows in methods.values()]
            display = [f"{score:.4f}" if score is not None else "Pending" for score in scores]
            label = "Overall F1 (six concepts)" if field == "overall" else field.title()
            lines.append(f"| {label} | {metric.upper() if metric == 'f1' else metric.title()} | {' | '.join(display)} |")
    lines.extend([
        "", "Position uses pooled, one-to-one exact character-span matches within each requirement and field "
        "across Actor, Action, Condition, Constraint and Exception. The reviewed modality labels have no evidence "
        "offsets. Relation pools directed actor–action links and action-order links, matching both endpoints by "
        "field and exact source offsets within the same requirement. Overall F1 pools the original six concepts.",
    ])
    if methods["Sun"]["relation"] is None:
        lines.extend(["", "Relation is pending human annotation of the 33 requirements."])
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--relations", type=Path, help="Completed human relation review Markdown")
    args = parser.parse_args()
    inputs = {}

    def read(path, expected=None):
        data = path.read_bytes()
        digest = gdpr.digest(data)
        if expected is not None and digest != expected:
            raise ValueError(f"Frozen input differs: {path}")
        inputs[path.resolve().relative_to(gdpr.ROOT).as_posix()] = digest
        return data

    baseline = json.loads(read(gdpr.REPORT))
    manifest = json.loads(read(ABLATION_MANIFEST))
    rules = json.loads(read(gdpr.SOURCE, baseline["inputs"]["requirements"]["sha256"]))["rules"]
    sources = {rule["rule_id"]: rule["text"] for rule in rules}
    reference_doc = json.loads(read(PROJECTION, baseline["reference_projection_sha256"]))
    reference = {record["sample_id"]: record for record in reference_doc["records"]}
    if len(rules) != 33 or len(sources) != 33 or len(reference_doc["records"]) != 33 or sources.keys() != reference.keys():
        raise ValueError("Expected 33 shared GDPR requirements")
    sun = gdpr.load_attempts(read(gdpr.METHODS["sun"], baseline["methods"]["sun"]["prediction_source"]["sha256"]),
                             sources)
    llm = json.loads(read(PREDICTIONS_111, manifest["canonical_predictions_sha256"]))["111"]
    relation_reference = None
    if args.relations:
        review_text = read(args.relations).decode("utf-8-sig").replace("\r\n", "\n")
        relation_reference = parse_review(review_text, rules, reference)
    methods = {method: score_table(reference_doc, rows, sources, relation_reference, method)
               for method, rows in (("Sun", sun), ("LLM-SE", llm))}
    if tuple(round(rows["overall"]["f1"], 4) for rows in methods.values()) != (0.7033, 0.8553):
        raise ValueError("The original Table I Overall F1 did not reproduce")
    if args.relations is None and not REVIEW.exists():
        gdpr.frozen(REVIEW, render_review(rules, reference).encode("utf-8"))
    suffix = "complete" if relation_reference is not None else "position"
    result = dict(run_id=f"{RUN}_{suffix}", scope="33 GDPR development requirements",
                  status="completed" if relation_reference is not None else "relation_pending_human_review",
                  command=COMMAND + (f" --relations formal_experiment/{args.relations.resolve().relative_to(gdpr.ROOT).as_posix()}"
                                     if args.relations else ""),
                  real_api_calls=0, source_prediction_arm={"Sun": "frozen native records", "LLM-SE": "111"},
                  input_sha256=inputs, evaluator_lf_sha256=gdpr.digest(Path(__file__).read_text(encoding="utf-8").encode()),
                  methods=methods)
    gdpr.frozen(REPORT / f"{suffix}.json", gdpr.json_bytes(result))
    gdpr.frozen(REPORT / f"{suffix}.md", render_table(methods).encode("utf-8"))
    print(REPORT / f"{suffix}.md")
    if relation_reference is None:
        print(REVIEW)


if __name__ == "__main__":
    main()
