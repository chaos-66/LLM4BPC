import io
import json
import sys
import urllib.request
from collections import Counter
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import run_gdpr33_v6_prompt_ablation_v1 as run


@pytest.fixture(scope="module")
def preflight():
    try:
        return run.prepare()
    except FileNotFoundError as exc:
        if Path(exc.filename) == run.PROJECTION:
            pytest.skip("user-confirmed GDPR reference projection is local")
        raise


def test_original_prompts_and_all_264_requests_are_frozen(preflight):
    plan, jobs, _ = preflight
    assert plan == json.loads(run.PREFLIGHT.read_bytes())
    assert Counter(job.arm for job in jobs.values()) == dict.fromkeys(run.v6.ALL_ARMS, 33)
    assert len({job.request_hash for job in jobs.values()}) == 264
    assert plan["real_api_calls"] == 0 and plan["retry"] == 0
    assert plan["proposed_cny_cap"] >= plan["all_requests_conservative_reservation_cny"]
    for job in jobs.values():
        assert job.text in job.body["messages"][1]["content"]
        assert job.body["messages"][0]["content"] == run.v6._prompt(job.arm).system_prompt
        assert "response_format" not in job.body


def test_missing_or_mismatched_authorization_refuses_before_credentials(tmp_path, monkeypatch, preflight):
    plan, _, _ = preflight
    monkeypatch.setattr(run, "prepare", lambda: preflight)
    auth = tmp_path / "auth.json"
    monkeypatch.setattr(run, "AUTH", auth)
    monkeypatch.setattr(sys, "argv", [str(run.__file__), "--execute"])
    monkeypatch.setattr(run.transport.base, "environment_config",
                        lambda: pytest.fail("Unauthorized run accessed credentials"))
    with pytest.raises(ValueError, match="explicit GDPR-33"):
        run.main()
    auth.write_bytes(run.gdpr.json_bytes({"run_id": "paper_e1_r19_v1", "max_calls": 264}))
    with pytest.raises(ValueError, match="does not bind"):
        run.authorize(plan)


def test_offline_wire_replay_and_no_resend(monkeypatch, tmp_path, preflight):
    _, all_jobs, reference = preflight
    jobs = dict(list(all_jobs.items())[:8])
    first = next(iter(jobs.values()))
    native = run.gdpr.load_attempts(
        run.gdpr.METHODS["llm_se_original"].read_bytes(),
        {job.rule_id: job.text for job in all_jobs.values()},
    )
    original = next(row["record"] for row in native if row["sample_id"] == first.rule_id)
    content = json.dumps(dict(original, source_text=first.text))
    expected_bodies = {run.boundary.wire_bytes(job.body) for job in jobs.values()}
    captured = []

    def local_response(request, timeout):
        assert request.full_url == run.ENDPOINT + "/chat/completions" and timeout == 180
        captured.append(request.data)
        response = io.BytesIO(json.dumps({"model": run.llm_se.MODEL_ALIAS,
            "choices": [{"message": {"content": content}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 20, "completion_tokens": 10}}).encode())
        response.headers = {"Content-Type": "application/json"}
        response.status = 200
        return response

    monkeypatch.setenv("DEEPSEEK_API_KEY", "offline-test-placeholder")
    monkeypatch.setattr(urllib.request, "urlopen", local_response)
    monkeypatch.setattr(run, "LOCAL", tmp_path)
    monkeypatch.setattr(run.llm_se, "is_peak", lambda _: False)
    config = run.transport.base.environment_config()

    def send(job):
        return run.transport.send_one(config, job.sample_id, job.text, job.body, job.request_hash, run.RATE)

    with pytest.raises(ValueError, match="Budget reached"):
        run.dispatch(jobs, send, 0.01, "offline")
    assert not captured
    finished = run.dispatch(jobs, send, 2.0, "offline")
    assert len(captured) == len(expected_bodies) == 8 and set(captured) == expected_bodies
    assert run.dispatch(jobs, lambda _: pytest.fail("Duplicate request"), 2.0, "offline") == finished
    row = finished[first.key]
    parsed = run.parser.convert_response_content(sample_id=first.sample_id, source_text=first.text,
        content=row["raw_content"], call_meta={"body_sha256": first.request_hash, "api_call_status": "ok"})
    assert parsed["request_status"] == "ok"
    assert run.score(reference, native, "111")["overall_f1"] == pytest.approx(0.860210, abs=0.000001)


def test_unsettled_request_cannot_be_resent(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "LOCAL", tmp_path)
    monkeypatch.setattr(run.llm_se, "is_peak", lambda _: False)
    job = run.Job("000", "rule", "sid", "text", {}, "request", 0.1)
    jobs = {job.key: job}

    def interrupted(_):
        raise RuntimeError("simulated interrupted transport")

    with pytest.raises(ValueError, match="unsettled"):
        run.dispatch(jobs, interrupted, 1.0, "offline")
    with pytest.raises(ValueError, match="Unsettled prior request"):
        run.dispatch(jobs, lambda _: pytest.fail("Duplicate request"), 1.0, "offline")


def test_failed_output_keeps_denominator_and_scores_as_empty():
    reference = {"records": [{"sample_id": "r1", "clauses": [{
        "modality": "obligation", "actions": [{"start": 0, "end": 4, "text": "send"}],
    }]}]}
    result = run.score(reference, [{"sample_id": "r1", "request_status": "failed", "record": None}], "000")
    assert result["sample_count"] == result["failed_count"] == 1
    assert result["overall_f1"] == result["five_field_micro"]["f1"] == 0
