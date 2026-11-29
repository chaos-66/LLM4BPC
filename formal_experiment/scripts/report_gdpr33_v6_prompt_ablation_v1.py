"""Render P/R/F1 tables from the completed GDPR-33 v6 ablation and its local predictions."""
from __future__ import annotations

import json
import math
from statistics import mean

import run_gdpr33_v6_prompt_ablation_v1 as run


METRICS = ("precision", "recall", "f1")
FIELD_NAMES = {
    "modality": "情态", "actor": "主体", "action": "动作", "condition": "条件",
    "constraint": "约束", "exception": "例外",
}
REPORT = run.PREFLIGHT.with_name(f"{run.RUN}_prf.md")
MANIFEST = run.PREFLIGHT.with_name(f"{run.RUN}_manifest.json")


def modality_scores(reference, attempts):
    expected = {r["sample_id"]: {c["modality"] for c in r["clauses"]} for r in reference["records"]}
    scores = []
    for attempt in attempts:
        clauses = (attempt["record"] or {}).get("clauses", []) if attempt["request_status"] == "ok" else []
        predicted = {c["modality"]["label"] for c in clauses if (c.get("modality") or {}).get("label")}
        gold = expected[attempt["sample_id"]]
        matched = len(gold & predicted)
        scores.append({
            "precision": matched / len(predicted) if predicted else 0.0,
            "recall": matched / len(gold),
            "f1": run.six_fields.label_set_f1(gold, predicted),
        })
    return {metric: mean(row[metric] for row in scores) for metric in METRICS}


def score_arms(reference, predictions, manifest):
    if set(predictions) != set(run.v6.ALL_ARMS) or predictions.keys() != manifest["arms"].keys():
        raise ValueError("The P/R/F1 report requires all eight E/S/J arms")
    arms = {}
    for arm in run.v6.ALL_ARMS:
        attempts = predictions[arm]
        result = run.gdpr.evaluate_primary_view(reference, attempts, dataset_id=run.RUN, method_id=arm)
        fields = {"modality": modality_scores(reference, attempts), **result["five_fields"]}
        overall = {metric: mean(row[metric] for row in fields.values()) for metric in METRICS}
        saved = manifest["arms"][arm]
        if (result["denominator"] != run.N or result["denominator"] != saved["sample_count"]
                or result["failed_count"] != saved["failed_count"]
                or result["five_field_micro"] != saved["five_field_micro"]
                or not math.isclose(overall["f1"], saved["overall_f1"], rel_tol=0, abs_tol=1e-12)
                or {field: row["f1"] for field, row in fields.items()} != saved["field_f1"]):
            raise ValueError(f"Replay differs from the frozen run results for arm {arm}")
        arms[arm] = {
            "overall": overall, "micro": result["five_field_micro"], "fields": fields,
            "failed": result["failed_count"],
        }
    return arms


def format_scores(scores):
    return " | ".join(f"{scores[key]:.4f}" for key in METRICS)


def render(manifest, arms):
    lines = [
        "# GDPR-33 原版 v6 E/S/J Prompt 消融",
        "",
        f"八组各评估 33 条人工确认的 GDPR 要求。使用 `deepseek-v4-pro`，"
        f"共 {manifest['real_api_calls']} 次真实请求，零重试，费用 ¥{manifest['cost_cny']:.6f}。",
        "",
        "P 为 Precision，R 为 Recall。E 为语义示例，S 为语义判定规则，J 为 JSON 输出契约。"
        "1 表示开启，0 表示关闭。E=0 组保留原方案的键名和类型示例。",
        "",
        "## 八组汇总",
        "",
        "| E/S/J | 六字段 P | 六字段 R | 六字段 F1 | 五字段 Micro-P | 五字段 Micro-R | 五字段 Micro-F1 | 失败数 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for arm, row in arms.items():
        lines.append(f"| {arm} | {format_scores(row['overall'])} | {format_scores(row['micro'])} | {row['failed']} |")
    lines.extend([
        "",
        "六字段 P、R、F1 分别为六个字段对应分数的等权平均。情态先按每条要求的"
        "标注标签集合与预测标签集合计算 P、R、F1，再对 33 条分别取均值。"
        "其余五字段按原始字符跨度重叠评分。五字段 Micro 指标先合并五字段的计数再计算。"
        "失败预测按空输出纳入 33 条分母。",
        "",
        "## 各字段 P、R、F1",
        "",
        "| 字段 | E/S/J | P | R | F1 |",
        "|---|---|---:|---:|---:|",
    ])
    for field, name in FIELD_NAMES.items():
        for arm, row in arms.items():
            lines.append(f"| {name} | {arm} | {format_scores(row['fields'][field])} |")
    lines.extend(["", f"[运行清单]({MANIFEST.name}) · [离线预检]({run.PREFLIGHT.name})", ""])
    return "\n".join(lines)


def main():
    manifest = json.loads(MANIFEST.read_bytes())
    predictions = (run.LOCAL / "local_only/canonical_predictions.json").read_bytes()
    journal = (run.LOCAL / "local_only/events.jsonl").read_bytes()
    if (manifest["run_id"] != run.RUN or manifest["status"] != "completed_development_run"
            or manifest["real_api_calls"] != run.MAX_CALLS
            or manifest["preflight_sha256"] != run.gdpr.digest(run.PREFLIGHT.read_bytes())
            or manifest["authorization_sha256"] != run.gdpr.digest(run.AUTH.read_bytes())
            or manifest["journal_sha256"] != run.gdpr.digest(journal)
            or manifest["canonical_predictions_sha256"] != run.gdpr.digest(predictions)):
        raise ValueError("The report must use the completed run's bound predictions and ledger")
    baseline, sources, _ = run.load_inputs()
    reference = run.load_reference(baseline, sources)
    arms = score_arms(reference, json.loads(predictions), manifest)
    run.gdpr.frozen(REPORT, render(manifest, arms).encode("utf-8"))
    print(REPORT)


if __name__ == "__main__":
    main()
