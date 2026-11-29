"""Replay the paper's fixed GDPR checker with saved v6 ablation predictions."""

import argparse
import hashlib
import json
import os
import sys
import time
import types
from datetime import datetime, timezone
from pathlib import Path

import score_paper_e1_r19_gdpr as paper


RUN = "gdpr33_part3_ablation_replay_v1"
REPORTS = paper.ROOT / "outputs/reports"
ABLATION = REPORTS / "gdpr33_v6_prompt_ablation_v1_manifest.json"
PREDICTIONS = (paper.ROOT / "outputs/development/gdpr33_v6_prompt_ablation_v1"
               / "local_only/canonical_predictions.json")
PROCESS_RECORDS = paper.ROOT / "paper_experiments/01_bpmn_process_records/process_records.json"
ARMS = tuple(f"{arm:03b}" for arm in range(8))
RULE_FIELDS = ("actions", "actors", "actor_action_pairs", "order_relations")


def sha256(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def read_jsonl(path):
    with path.open(encoding="utf-8-sig") as handle:
        return [json.loads(line) for line in handle]


def arm_records(rows, sources, original):
    if len(rows) != len(sources) or {row["sample_id"] for row in rows} != sources.keys():
        raise ValueError("Ablation requirement membership differs from the paper")
    records = {}
    for row in rows:
        rule_id = row["sample_id"]
        native_id = original[rule_id]["sample_id"]
        record = row["record"] if row["request_status"] == "ok" else None
        if row["native_sample_id"] != native_id or (record is not None and (
                record["sample_id"] != native_id or record["source_text"] != sources[rule_id])):
            raise ValueError(f"Ablation input binding differs for {rule_id}")
        records[rule_id] = record
    return records


def main(output_path, *, figure_dir=None):
    started = time.perf_counter()
    started_utc = datetime.now(timezone.utc).isoformat()
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", TOKENIZERS_PARALLELISM="false")
    import spacy
    import torch

    torch.set_num_threads(2)
    package = types.ModuleType("bpc_hybrid")
    package.__path__ = [str(paper.SNAPSHOT)]
    sys.modules["bpc_hybrid"] = package
    from bpc_hybrid.stage3_v2.checker_v2 import SharedStage3CheckerV2
    from bpc_hybrid.stage3_v2.rule_order_adapter_v3 import SharedRuleOrderAdapterV3
    from bpc_hybrid.stage3_v2.rule_record_converter_v2 import canonical_to_rule_record_v2
    from bpc_hybrid.stage3_v2.semantic_matcher_v2 import SharedSemanticMatcherV2, normalize_text_v2

    base = paper.PAPER
    corrected_model = base / "method/sun_model.py"
    if hashlib.sha256(corrected_model.read_text(encoding="utf-8").encode()).hexdigest() != (
            "ccc6758ef9c8b9e81011de8b06a0a1707571f6572fa9b8e8145a38699591b42f"):
        raise ValueError("Corrected paper checker differs")
    inputs = [Path(__file__).resolve(), ABLATION, PREDICTIONS, PROCESS_RECORDS, *(base / name for name in (
        "requirements_33.json", "native_CR_records/LLM-SE.jsonl", "rule_records.json",
        "development_reference.json", "predictions_201.jsonl", "table_III.json",
        "threshold_selection.json", "method/sun_model.py", "method/evaluation_v2.py",
        "method/local_mpnet_backend_v1.py")), paper.SOURCE / "manifest.json",
        paper.SOURCE / "similarity_cache.json", *(paper.SNAPSHOT / "stage3_v2" / name for name in (
            "checker_v2.py", "rule_order_adapter_v3.py", "rule_record_converter_v2.py", "semantic_matcher_v2.py"))]
    input_hashes = {path.relative_to(paper.ROOT).as_posix(): sha256(path) for path in inputs}
    ablation = paper.read(ABLATION)
    if input_hashes[PREDICTIONS.relative_to(paper.ROOT).as_posix()] != ablation["canonical_predictions_sha256"]:
        raise ValueError("Saved ablation predictions differ from the completed Part 2 manifest")
    candidates = paper.read(PREDICTIONS)
    sources = {r["rule_id"]: r["text"] for r in paper.read(base / "requirements_33.json")["rules"]}
    original = {row["requirement_id"]: row["record"]
                for row in read_jsonl(base / "native_CR_records/LLM-SE.jsonl")}
    if len(sources) != 33 or original.keys() != sources.keys() or set(candidates) != set(ARMS):
        raise ValueError("Paper requirement or ablation arm membership differs")
    native = {arm: arm_records(candidates[arm], sources, original) for arm in ARMS}

    manifest = paper.read(paper.SOURCE / "manifest.json")
    model_dir = (paper.ROOT.parent / ".tmp/hf_cache/hub/models--sentence-transformers--all-mpnet-base-v2"
                 / "snapshots" / paper.REVISION)
    module = paper.load("paper_local_mpnet", base / "method/local_mpnet_backend_v1.py")
    backend = module.LocalMPNetBackend(model_dir)
    if backend.hashes != manifest["backend"]["artifact_sha256"]:
        raise ValueError("Frozen MPNet weights or configuration differ")
    cache = paper.read(paper.SOURCE / "similarity_cache.json")
    if backend.identity() != cache["backend"]:
        raise ValueError("Frozen MPNet cache identity differs")
    nlp = spacy.load("en_core_web_sm")
    if (spacy.__version__, nlp.meta["version"]) != (manifest["nlp_version"], manifest["nlp_model_version"]):
        raise ValueError("Frozen spaCy runtime differs")
    matcher = SharedSemanticMatcherV2(backend)
    for pair in cache["pairs"]:
        if pair["key"][0] != matcher._identity_sha:
            raise ValueError("Similarity cache entry has another model")
        matcher._cache[tuple(pair["key"])] = pair["similarity"]

    adapter = SharedRuleOrderAdapterV3(SharedSemanticMatcherV2(backend))
    saved = paper.read(base / "rule_records.json")
    rules = {"Sun": saved["sun"]}
    for method, records in {"LLM-SE original": original, **native}.items():
        rules[method] = {rid: canonical_to_rule_record_v2(records[rid], text, rid, nlp, order_adapter=adapter)
                         for rid, text in sources.items()}
    for rid, row in rules["LLM-SE original"].items():
        if any(row[field] != saved["ours"][rid][field] for field in RULE_FIELDS):
            raise ValueError(f"Historical rule conversion differs for {rid}")

    model_class = paper.load("paper_sun_process", base / "method/sun_model.py").SunProcessModel
    evaluator = paper.load("paper_gdpr_evaluation", base / "method/evaluation_v2.py")
    models = {cid: model_class(row["process_id"], row, nlp)
              for cid, row in paper.read(PROCESS_RECORDS).items()}
    reference = paper.read(base / "development_reference.json")
    targets = {row["case_id"]: row["requirement_id"] for row in reference["cases"]}
    if len(targets) != 115 or len(reference["cases"]) != 115 or models.keys() != targets.keys():
        raise ValueError("Frozen paper case population differs")
    frozen_rows = read_jsonl(base / "predictions_201.jsonl")
    keys = {(row["case_id"], row["check_type"]) for row in frozen_rows}
    reference_cells = {(row["case_id"], check): label for row in reference["cases"]
                       for check, label in row["reference_states"].items()
                       if label in ("violated", "satisfied") and (check != "out_of_order" or
                           reference["order_scope"].get(row["requirement_id"]) == evaluator.MAIN_ORDER_TYPE)}
    if len(frozen_rows) != 201 or keys != reference_cells.keys() or any(
            row["reference"] != reference_cells[row["case_id"], row["check_type"]]
            or row["requirement_id"] != targets[row["case_id"]] for row in frozen_rows):
        raise ValueError("Frozen scored units differ from the paper reference")

    selected = paper.read(base / "threshold_selection.json")["selected"]
    thresholds = {name: selected[name] for name in ("tau", "gamma", "theta")}
    checker = SharedStage3CheckerV2(matcher, nlp, **thresholds)
    texts = {text for arm in rules.values() for row in arm.values() for field in ("actions", "actors")
             for text in row[field]}
    for model in models.values():
        texts.update(action["name"] for action in model.actions)
        texts.update(model.actors)
        texts.update(row["object"] for row in model.business_objects)
    print("Inputs verified. Computing local embeddings for the fixed paper checker.", flush=True)
    backend.embed(sorted({normalize_text_v2(checker.scorer._lemma(text)) for text in texts if text}))

    if figure_dir is not None:
        from build_gdpr33_fig3_v1 import replay_figure
        replay_figure(figure_dir, checker=checker, evaluator=evaluator,
                      rules={"Sun": rules["Sun"], "111": rules["111"]}, models=models,
                      targets=targets, reference=reference, input_hashes=input_hashes,
                      started_utc=started_utc, started=started,
                      runtime={"torch": torch.__version__, "spacy": spacy.__version__,
                               "spacy_model": nlp.meta["version"]})
        return

    table = paper.read(base / "table_III.json")["methods"]
    scores = {}
    for method, records in {**rules, "Winter": None}.items():
        if records is None:
            signals = {(method, row["case_id"], row["check_type"]): {"status": row[method]} for row in frozen_rows}
        else:
            signals = {(method, cid, check): signal for cid, rid in targets.items()
                       for check, signal in checker.check_rule_record(records[rid], models[cid]).items()
                       if check in paper.TYPES}
        metrics = evaluator.evaluate_dev_method(method, reference["cases"], signals, reference["order_scope"])
        result = {key: metrics[key] for key in ("overall", "per_type")}
        historical_name = "LLM-SE" if method == "LLM-SE original" else method
        column = historical_name if historical_name in table else "LLM-SE"
        changed = sum(signals[method, row["case_id"], row["check_type"]]["status"] != row[column]
                      for row in frozen_rows)
        if historical_name in table and (changed or metrics["overall"] != table[historical_name]):
            raise ValueError(f"Frozen Table IV does not reproduce for {method}")
        if method in native:
            result["changed_scored_labels_vs_original"] = changed
            result["changed_rule_records_by_field_vs_original"] = {
                field: sum(records[rid][field] != rules["LLM-SE original"][rid][field] for rid in sources)
                for field in RULE_FIELDS}
            result["part2_six_field_f1"] = ablation["arms"][method]["overall_f1"]
            result["part2_five_field_micro_f1"] = ablation["arms"][method]["five_field_micro"]["f1"]
            result["part2_failed_predictions"] = sum(record is None for record in native[method].values())
            if result["part2_failed_predictions"] != ablation["arms"][method]["failed_count"]:
                raise ValueError(f"Part 2 failure count differs for {method}")
        scores[method] = result
        print(f"{method}: F1={metrics['overall']['f1']:.4f}", flush=True)

    output = {"run_id": RUN, "scope": "paired target-bound GDPR development replay",
              "started_utc": started_utc, "elapsed_seconds": round(time.perf_counter() - started, 2),
              "real_api_calls": 0, "cost_cny": 0, "requirement_count": len(sources),
              "bpmn_case_count": len(targets), "scored_units": len(frozen_rows),
              "checker_thresholds": thresholds, "winter_source": "frozen native labels rescored",
              "mpnet_revision": paper.REVISION, "runtime": {"torch": torch.__version__,
              "spacy": spacy.__version__, "spacy_model": nlp.meta["version"]},
              "input_sha256": input_hashes, "methods": scores}
    paper.frozen(output_path, output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=REPORTS / f"{RUN}_manifest.json")
    args = parser.parse_args()
    if args.output.exists():
        parser.error(f"Output exists: {args.output}")
    main(args.output)
