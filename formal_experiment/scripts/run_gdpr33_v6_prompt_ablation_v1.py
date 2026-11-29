"""Prepare or execute one authorized GDPR-33 replication of the original v6 E/S/J ablation."""
from __future__ import annotations

import argparse
import json
import math
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timedelta
from statistics import mean

import run_v6_factorial_ablation_v1 as v6
import run_stage3_d1_v4_r1 as parser
import run_sun_modality_fewshot_v1 as transport
import score_gdpr33_part2_six_field_f1_v2 as six_fields
import score_gdpr33_part2_v1 as gdpr
from bpc_hybrid.modality_benchmark import boundary, llm_se

ROOT = v6.ROOT
RUN = "gdpr33_v6_prompt_ablation_v1"
PREFLIGHT = ROOT / "outputs/reports" / f"{RUN}_preflight.json"
AUTH = ROOT / "configs/authorization" / f"{RUN}.json"
LOCAL = ROOT / "outputs/development" / RUN
PROJECTION = gdpr.LOCAL / "reference_projection.json"
N = 33
MAX_CALLS = N * len(v6.ALL_ARMS)
ENDPOINT = "https://api.deepseek.com"
RATE = llm_se.PRICE_CNY_PER_MILLION["off_peak"]
ARTIFACTS = (
    "configs/schemas/stage2_prediction.schema.json",
    "scripts/run_gdpr33_v6_prompt_ablation_v1.py",
    "scripts/run_v6_factorial_ablation_v1.py",
    "scripts/run_stage3_d1_v4_r1.py",
    "scripts/run_sun_modality_fewshot_v1.py",
    "scripts/run_sun_modality_boundary_v1.py",
    "scripts/score_gdpr33_part2_v1.py",
    "scripts/score_gdpr33_part2_six_field_f1_v2.py",
    "src/bpc_hybrid/prompt_loader.py",
    "src/bpc_hybrid/modality_benchmark/boundary.py",
    "src/bpc_hybrid/modality_benchmark/llm_se.py",
    "src/bpc_hybrid/llm_client.py",
    "src/bpc_hybrid/h1_transport.py",
    "src/bpc_hybrid/llm_config.py",
    "src/bpc_hybrid/d1_schema_adapter.py",
    "src/bpc_hybrid/d1_span_canonicalizer.py",
    "src/bpc_hybrid/stage2_canonical.py",
    "src/bpc_hybrid/formal_stage2_evaluation.py",
    "src/bpc_hybrid/sep_c3_primary_evaluation.py",
    "src/bpc_hybrid/stage2_sun_literal_overlap.py",
)


@dataclass(frozen=True)
class Job:
    arm: str
    rule_id: str
    sample_id: str
    text: str
    body: dict
    request_hash: str
    reserve_cny: float

    @property
    def key(self):
        return f"{self.arm}|{self.sample_id}"


def load_inputs():
    baseline = json.loads(gdpr.REPORT.read_bytes())
    requirements = gdpr.SOURCE.read_bytes()
    native = gdpr.METHODS["llm_se_original"].read_bytes()
    if (gdpr.digest(requirements) != baseline["inputs"]["requirements"]["sha256"]
            or gdpr.digest(native) != baseline["methods"]["llm_se_original"]["prediction_source"]["sha256"]):
        raise ValueError("GDPR input or native ID source differs from the verified Part 2 comparison")
    sources = {row["rule_id"]: row["text"] for row in json.loads(requirements)["rules"]}
    previous = gdpr.load_attempts(native, sources)
    ids = {row["sample_id"]: row["record"]["sample_id"] for row in previous}
    if len(sources) != N or len(set(ids.values())) != N:
        raise ValueError("Expected 33 distinct GDPR requirement and native sample IDs")
    return baseline, sources, ids


def load_reference(baseline, sources):
    reference = PROJECTION.read_bytes()
    if gdpr.digest(reference) != baseline["reference_projection_sha256"]:
        raise ValueError("The local GDPR reference projection differs from the verified review")
    doc = json.loads(reference)
    if len(doc["records"]) != N or {r["sample_id"] for r in doc["records"]} != sources.keys():
        raise ValueError("GDPR reference and inference membership differ")
    return doc


def prepare():
    baseline, sources, ids = load_inputs()
    manifest_bytes = v6.PROMPT_MANIFEST.read_bytes()
    manifest = json.loads(manifest_bytes)
    prompt_hashes = {
        arm: gdpr.digest(v6._prompt(arm).path.read_bytes()) for arm in v6.ALL_ARMS
    }
    if (prompt_hashes != {a: m["prompt_sha256"] for a, m in manifest["arms"].items()}
            or len(set(prompt_hashes.values())) != len(v6.ALL_ARMS)
            or prompt_hashes["111"] != llm_se.PROMPT_SHA256):
        raise ValueError("The original Table II v6 prompts do not match their frozen hashes")
    jobs = {}
    for index, (rule, text) in enumerate(sources.items()):
        # Rotate the first arm, keeping the eight conditions for a rule in one batch.
        offset = index % len(v6.ALL_ARMS)
        for arm in v6.ALL_ARMS[offset:] + v6.ALL_ARMS[:offset]:
            body = v6._request_body(arm, ids[rule], text)
            job = Job(arm, rule, ids[rule], text, body, gdpr.digest(boundary.wire_bytes(body)),
                      boundary.reserve_cost(body, RATE))
            jobs[job.key] = job
    if len(jobs) != MAX_CALLS or len({job.request_hash for job in jobs.values()}) != MAX_CALLS:
        raise ValueError("Expected a distinct frozen request for every rule and arm")
    estimated = sum(llm_se.estimate_input_tokens(job.body) for job in jobs.values())
    output_tokens = MAX_CALLS * llm_se.MAX_OUTPUT_TOKENS
    reservation = sum(job.reserve_cny for job in jobs.values())
    plan = {
        "run_id": RUN, "status": "offline_ready_waiting_for_authorization", "real_api_calls": 0,
        "dataset": "GDPR-33 user-reviewed Part 2 development set",
        "samples_per_arm": N, "fresh_calls_per_cell": N, "max_calls": MAX_CALLS,
        "provider_model": llm_se.MODEL_ALIAS, "documented_release": llm_se.DOCUMENTED_RELEASE,
        "endpoint": ENDPOINT, "off_peak_only": True, "retry": 0,
        "sampling": {"temperature": 0.0, "top_p": 1.0, "max_tokens": llm_se.MAX_OUTPUT_TOKENS,
                     "thinking": "disabled", "stream": False},
        "factor_meaning": manifest["factor_meaning"], "prompt_sha256_by_arm": prompt_hashes,
        "prompt_manifest_sha256": gdpr.digest(manifest_bytes),
        "requirements_sha256": baseline["inputs"]["requirements"]["sha256"],
        "native_id_source_sha256": baseline["methods"]["llm_se_original"]["prediction_source"]["sha256"],
        "local_reference_projection_sha256": baseline["reference_projection_sha256"],
        "requests_sha256": gdpr.digest(gdpr.json_bytes([j.request_hash for j in jobs.values()])),
        "code_lf_sha256": {
            path: gdpr.digest((ROOT / path).read_text(encoding="utf-8").encode()) for path in ARTIFACTS
        },
        "primary_metric": "equal_weight_six_field_f1",
        "secondary_metrics": ["five_field_micro_f1", "first_label_four_class_macro_f1"],
        "failure_policy": "Unusable model outputs count as empty; request or billing errors stop dispatch.",
        "pricing_source": llm_se.PRICE_SOURCE_URL, "pricing_checked_beijing_date": "2026-11-30",
        "off_peak_cny_per_million": RATE,
        "estimated_input_tokens": estimated, "max_output_tokens_total": output_tokens,
        "estimated_no_cache_cny_at_max_output": round(
            (estimated * RATE["input_cache_miss"] + output_tokens * RATE["output"]) / 1_000_000, 6),
        "all_requests_conservative_reservation_cny": round(reservation, 6),
        "proposed_cny_cap": math.ceil(reservation),
    }
    return plan, jobs, load_reference(baseline, sources)


def authorize(plan):
    if not AUTH.is_file():
        raise ValueError("Waiting for a new, explicit GDPR-33 prompt-ablation authorization")
    auth = json.loads(AUTH.read_bytes())
    required = {
        "run_id": RUN, "preflight_sha256": gdpr.digest(PREFLIGHT.read_bytes()),
        "execute_authorized": True, "data_transfer_authorized": True,
        "endpoint": ENDPOINT, "model": llm_se.MODEL_ALIAS,
        "max_calls": MAX_CALLS, "off_peak_only": True, "retry": 0,
    }
    cap = auth.get("max_cost_cny")
    if (any(auth.get(k) != expected for k, expected in required.items())
            or not isinstance(auth.get("user_decision"), str) or not auth["user_decision"].strip()
            or type(cap) not in (int, float)
            or not math.isfinite(cap) or not 0 < cap <= plan["proposed_cny_cap"]):
        raise ValueError("Authorization does not bind the frozen request plan and its budget")
    return cap, gdpr.digest(AUTH.read_bytes())


def validate_completion(job, row):
    usage = row["usage"]
    cache_fields = {"prompt_cache_hit_tokens", "prompt_cache_miss_tokens"}
    if (transport.failed(row) or row["request_sha256"] != job.request_hash
            or row["returned_model"] not in transport.base.ACCEPTED_MODELS
            or gdpr.digest(row["raw_content"].encode()) != row["response_sha256"]
            or not transport.usage_valid(usage)
            or len(cache_fields & usage.keys()) == 1
            or usage["completion_tokens"] > job.body["max_tokens"]
            or row["cost_cny"] != llm_se.cost_cny(usage, RATE)
            or row["cost_cny"] > job.reserve_cny):
        raise ValueError(f"Request binding, model, transport or billing failed for {job.key}")


def dispatch(jobs, send, cap, authorization_hash):
    journal = LOCAL / "local_only/events.jsonl"
    journal.parent.mkdir(parents=True, exist_ok=True)
    lock = LOCAL / "execution.lock"
    with lock.open("x", encoding="utf-8") as handle:
        handle.write(transport.base.now() + "\n")
    try:
        events = boundary.read_events(journal)
        previous = events[-1]["event_hash"] if events else ""
        finished = {}
        for row in events:
            job = jobs.get(row["sample_id"])
            if (job is None or job.request_hash != row["request_sha256"]
                    or row["authorization_sha256"] != authorization_hash):
                raise ValueError("Journal belongs to a different request or authorization plan")
            if row["kind"] == "started":
                if row["reserved_cny"] != job.reserve_cny:
                    raise ValueError("Journal reservation differs from the current request")
            else:
                validate_completion(job, row)
                finished[job.key] = row
        started, spent, uncertain = boundary.accounting(events)
        if started != set(finished) or uncertain or spent > cap:
            raise ValueError("Unsettled prior request or exhausted budget. No request was resent.")
        remaining = [job for job in jobs.values() if job.key not in finished]
        width = len(v6.ALL_ARMS)
        with ThreadPoolExecutor(max_workers=width) as pool:
            for i in range(0, len(remaining), width):
                batch = remaining[i:i + width]
                if spent + sum(job.reserve_cny for job in batch) > cap:
                    raise ValueError(f"Budget reached before dispatch. Spent CNY {spent:.6f}.")
                now = datetime.now(llm_se.BEIJING)
                if any(llm_se.is_peak(now + timedelta(minutes=n)) for n in range(5)):
                    raise ValueError("Outside the off-peak window. Resume in the next off-peak window.")
                for job in batch:
                    previous = boundary.append_event(journal, {
                        "kind": "started", "sample_id": job.key, "timestamp": transport.base.now(),
                        "request_sha256": job.request_hash, "reserved_cny": job.reserve_cny,
                        "authorization_sha256": authorization_hash, "price_window": "off_peak",
                    }, previous)
                errors = []
                futures = {pool.submit(send, job): job for job in batch}
                for future in as_completed(futures):
                    job = futures[future]
                    try:
                        row = future.result()
                    except Exception as exc:
                        errors.append(f"{job.key} unsettled ({type(exc).__name__})")
                        continue
                    row = dict(row, sample_id=job.key, authorization_sha256=authorization_hash,
                               previous_hash=previous)
                    previous = boundary.append_event(journal, row, previous)
                    finished[job.key] = dict(row, event_hash=previous)
                    try:
                        validate_completion(job, row)
                    except ValueError as exc:
                        errors.append(str(exc))
                if errors:
                    raise ValueError(". ".join(errors))
                spent += sum(finished[job.key]["cost_cny"] for job in batch)
                print(f"{len(finished)}/{len(jobs)} requests settled. CNY {spent:.6f}.", flush=True)
        return finished
    finally:
        lock.unlink()


def score(reference, attempts, arm):
    evaluated = gdpr.evaluate_primary_view(reference, attempts, dataset_id=RUN, method_id=arm)
    expected = {r["sample_id"]: {c["modality"] for c in r["clauses"]} for r in reference["records"]}
    modality_scores = []
    for attempt in attempts:
        clauses = (attempt["record"] or {}).get("clauses", []) if attempt["request_status"] == "ok" else []
        predicted = {c["modality"]["label"] for c in clauses if (c.get("modality") or {}).get("label")}
        modality_scores.append(six_fields.label_set_f1(expected[attempt["sample_id"]], predicted))
    fields = {name: counts["f1"] for name, counts in evaluated["five_fields"].items()}
    return {
        **six_fields.average_fields(mean(modality_scores), fields),
        "sample_count": evaluated["denominator"], "failed_count": evaluated["failed_count"],
        "five_field_micro": evaluated["five_field_micro"],
        "first_label_four_class_macro_f1": evaluated["modality_labels"]["macro_f1"],
    }


def write_results(jobs, reference, finished, authorization_hash):
    predictions = {arm: [] for arm in v6.ALL_ARMS}
    for key, job in jobs.items():
        row = finished[key]
        attempt = parser.convert_response_content(
            sample_id=job.sample_id, source_text=job.text, content=row["raw_content"],
            call_meta={"body_sha256": job.request_hash, "api_call_status": "ok"},
        )
        predictions[job.arm].append(dict(attempt, sample_id=job.rule_id, native_sample_id=job.sample_id))
    output = gdpr.json_bytes(predictions)
    gdpr.frozen(LOCAL / "local_only/canonical_predictions.json", output)
    scores = {arm: score(reference, rows, arm) for arm, rows in predictions.items()}
    for row in scores.values():
        row["overall_delta_vs_111"] = row["overall_f1"] - scores["111"]["overall_f1"]
    report = {
        "run_id": RUN, "status": "completed_development_run",
        "preflight_sha256": gdpr.digest(PREFLIGHT.read_bytes()),
        "authorization_sha256": authorization_hash, "real_api_calls": len(finished), "retry": 0,
        "cost_cny": round(sum(row["cost_cny"] for row in finished.values()), 9),
        "journal_sha256": gdpr.digest((LOCAL / "local_only/events.jsonl").read_bytes()),
        "canonical_predictions_sha256": gdpr.digest(output),
        "arms": scores,
    }
    gdpr.frozen(ROOT / "outputs/reports" / f"{RUN}_manifest.json", gdpr.json_bytes(report))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_mutually_exclusive_group(required=True)
    modes.add_argument("--preflight", action="store_true")
    modes.add_argument("--execute", action="store_true")
    args = cli.parse_args()
    plan, jobs, reference = prepare()
    if args.preflight:
        gdpr.frozen(PREFLIGHT, gdpr.json_bytes(plan))
        print(f"Offline preflight passed. {MAX_CALLS} planned calls, proposed cap CNY "
              f"{plan['proposed_cny_cap']}, zero real calls.")
        return
    if json.loads(PREFLIGHT.read_bytes()) != plan:
        raise ValueError("The current inputs or code differ from the frozen preflight")
    cap, auth_hash = authorize(plan)
    config = transport.base.environment_config()

    def send(job):
        return transport.send_one(config, job.sample_id, job.text, job.body, job.request_hash, RATE)

    finished = dispatch(jobs, send, cap, auth_hash)
    write_results(jobs, reference, finished, auth_hash)


if __name__ == "__main__":
    main()
