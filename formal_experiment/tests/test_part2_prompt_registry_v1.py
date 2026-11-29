"""Offline checks of the shared prompt, archive integrity and real CLI messages."""

from __future__ import annotations

from copy import deepcopy
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from bpc_hybrid.llm_config import LLMConfig
from bpc_hybrid.prompt_loader import load_prompt
from scripts import generate_file_catalog, run_v6_factorial_ablation_v1 as v6

REGISTRY = json.loads((ROOT / "prompts/registry.json").read_text(encoding="utf-8"))
PRIMARY_SHA = "3aa64877cd4c4dae9f13cb40d102c3c9b04cc9bee5d478c34ad04621c0ede895"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def test_primary_and_all_ablation_arms_keep_their_frozen_paper_bindings():
    primary = REGISTRY["primary"]
    raw = (ROOT / primary["path"]).read_bytes()
    assert digest(raw) == primary["sha256"] == PRIMARY_SHA
    assert load_prompt(primary["name"]).path == ROOT / primary["path"]
    for mirror in primary["frozen_mirrors"]:
        assert (ROOT / mirror).read_bytes() == raw
    ablation = REGISTRY["ablation"]
    assert digest((ROOT / ablation["manifest"]).read_bytes()) == ablation["manifest_sha256"]
    frozen = json.loads((ROOT / ablation["manifest"]).read_bytes())
    assert ablation["factor_order"] == ["E", "S", "J"]
    assert set(ablation["arms"]) == {f"{n:03b}" for n in range(8)}
    for arm, entry in ablation["arms"].items():
        arm_bytes = (ROOT / entry["path"]).read_bytes()
        assert digest(arm_bytes) == entry["sha256"] == frozen["arms"][arm]["prompt_sha256"]
        assert (ROOT / entry["paper_mirror"]).read_bytes() == arm_bytes
    assert (ROOT / ablation["arms"]["111"]["path"]).read_bytes() == raw


def test_archive_contains_only_the_registered_exact_historical_bytes():
    archive = REGISTRY["archive"]
    archive_path = ROOT / archive["path"]
    entries = REGISTRY["archived_compatibility"]
    assert digest(archive_path.read_bytes()) == archive["sha256"]
    assert len(entries) == archive["file_count"]
    names = {entry["path"] for entry in entries}
    assert len(names) == len(entries)
    with zipfile.ZipFile(archive_path) as bundle:
        assert bundle.testzip() is None
        assert len(bundle.namelist()) == len(entries) + 1
        assert set(bundle.namelist()) == names | {archive["manifest_member"]}
        manifest = json.loads(bundle.read(archive["manifest_member"]))
        assert manifest["entries"] == entries
        for entry in entries:
            relative = Path(entry["path"])
            assert relative.parts[:2] == ("prompts", "sun_compat")
            assert not relative.is_absolute() and ".." not in relative.parts
            assert relative.name != ".env" and "__pycache__" not in relative.parts
            raw = bundle.read(entry["path"])
            assert len(raw) == entry["size_bytes"]
            assert digest(raw) == entry["sha256"]
            # ZIP hashes describe archived raw bytes; Git's historical checkout
            # policy can give compatibility text a different line ending.
            assert (ROOT / relative).is_file()


def test_active_catalog_excludes_history_but_keeps_primary_arms_and_auxiliary():
    active = set(generate_file_catalog.collect_files())
    archived = {Path(entry["path"]) for entry in REGISTRY["archived_compatibility"]}
    current = {Path(REGISTRY["primary"]["path"])}
    current.update(Path(entry["path"]) for entry in REGISTRY["ablation"]["arms"].values())
    current.update(Path(entry["path"]) for entry in REGISTRY["auxiliary"])
    assert archived.isdisjoint(current)
    assert archived.isdisjoint(active)
    assert current <= active


def test_default_cli_sends_the_same_messages_as_complete_ablation_arm(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("shared_v6_runner", ROOT / "scripts/run_direct_llm.py")
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    monkeypatch.setattr(runner, "ROOT", tmp_path)
    prompt = load_prompt(REGISTRY["primary"]["name"])
    prediction = deepcopy(prompt.few_shot_examples[0]["output"])
    sample_id, source_text = prediction["sample_id"], prediction["source_text"]
    source = tmp_path / "input.jsonl"
    source.write_text(json.dumps({"sample_id": sample_id, "text": source_text}) + "\n", encoding="utf-8")
    output, manifest = tmp_path / "predictions.jsonl", tmp_path / "manifest.json"
    config = LLMConfig(enabled=True, provider="openai_compatible", model="offline-model", api_key="offline-placeholder")
    requests = []

    class OfflineTransport:
        last_request_policy = {}

        def __init__(self, *args, **kwargs):
            pass

        def send(self, request):
            requests.append(request)
            return SimpleNamespace(model="offline-model", content=json.dumps(prediction))

    # Env and transport are replaced before the runner can access credentials/network.
    monkeypatch.setattr(runner.LLMConfig, "from_env", staticmethod(lambda **kwargs: config))
    monkeypatch.setattr(runner, "RealAPITransport", OfflineTransport)
    monkeypatch.setattr(sys, "argv", [
        "run_direct_llm.py", "--development", "--allow-llm", "--max-calls", "1",
        "--input", str(source), "--output", str(output), "--manifest", str(manifest),
    ])
    assert runner.main() == 0
    assert len(requests) == 1
    expected = v6._request_body("111", sample_id, source_text)["messages"]
    assert requests[0].system_prompt == expected[0]["content"]
    assert requests[0].user_prompt == expected[1]["content"]
    saved = json.loads(manifest.read_text(encoding="utf-8"))
    assert saved["sample_count_written"] == 1
    assert saved["prompts"][0]["sha256"] == PRIMARY_SHA


def test_default_cli_still_refuses_without_real_call_authorization(tmp_path, monkeypatch, capsys):
    from scripts import run_direct_llm as runner

    def forbidden(*args, **kwargs):
        pytest.fail("Unauthorized CLI accessed credentials or transport")

    monkeypatch.setattr(runner.LLMConfig, "from_env", staticmethod(forbidden))
    monkeypatch.setattr(runner, "RealAPITransport", forbidden)
    monkeypatch.setattr(sys, "argv", [
        "run_direct_llm.py", "--development", "--output", str(tmp_path / "predictions.jsonl"),
        "--manifest", str(tmp_path / "manifest.json"),
    ])
    assert runner.main() == 2
    assert "real LLM calls require explicit authorization" in capsys.readouterr().out
    assert list(tmp_path.iterdir()) == []
