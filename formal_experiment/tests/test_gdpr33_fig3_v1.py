"""Verify the saved figure against its table, predictions, and fixed evaluation scope."""

import csv
import importlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
figure = importlib.import_module("build_gdpr33_fig3_v1")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def test_unknowns_remain_misses_without_becoming_true_negatives():
    labels = ["violated", "satisfied", "violated", "satisfied", "violated", "satisfied"]
    statuses = ["unknown", "unknown", "violated", "satisfied", "satisfied", "violated"]
    cases = [dict(case_id=str(i), requirement_id="r", reference_states={"missing_action": label})
             for i, label in enumerate(labels)]
    signals = {str(i): {"missing_action": {"status": status}} for i, status in enumerate(statuses)}
    counts = figure.independent_counts(cases, signals, {}, "TYPE_A_explicit_action_precedence")
    assert {k: counts[k] for k in ("TP", "FP", "FN", "TN", "unknown_positive", "unknown_negative")} == {
        "TP": 1, "FP": 1, "FN": 2, "TN": 1, "unknown_positive": 1, "unknown_negative": 1}
    assert counts["f1"] == .4


def test_nine_saved_settings_use_the_same_201_units_and_reproduce_table_II():
    manifest = read(figure.OUT / "manifest.json")
    predictions = read(figure.OUT / "predictions.json")
    reference = read(figure.replay.paper.PAPER / "development_reference.json")
    baseline = read(figure.BASELINE)
    assert len(manifest["results"]) == len(predictions) == 9
    assert {(r["gamma"], r["theta"]) for r in manifest["results"]} == set(figure.POINTS)
    for row in manifest["results"]:
        key = f"gamma_{row['gamma']:.2f}_theta_{row['theta']:.2f}"
        for method in ("Sun", "111"):
            assert len(predictions[key][method]) == 115
            counts = figure.independent_counts(reference["cases"], predictions[key][method],
                                              reference["order_scope"], "TYPE_A_explicit_action_precedence")
            assert (counts["scored_cells"], counts["positive_support"], counts["negative_support"]) == (201, 69, 132)
            for k in counts:
                assert counts[k] == pytest.approx(row["methods"][method]["overall"][k], abs=1e-12)
            if (row["gamma"], row["theta"]) == (.55, .45):
                assert row["methods"][method] == {
                    k: baseline["methods"][method][k] for k in ("overall", "per_type")}
    for p, sha in manifest["input_sha256"].items():
        assert figure.replay.sha256(ROOT / p) == sha
    assert figure.replay.sha256(figure.OUT / "predictions.json") == manifest["predictions_sha256"]


def test_plot_rows_and_sun_curve_match_saved_metrics():
    manifest = read(figure.OUT / "manifest.json")
    with (figure.OUT / "fig3.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    with figure.OLD_CSV.open(encoding="utf-8-sig", newline="") as handle:
        old = list(csv.DictReader(handle))
    assert len(rows) == 20
    for row in rows:
        source = next(r for r in manifest["results"] if (r["gamma"], r["theta"]) == (
            float(row["gamma"]), float(row["theta"])))
        assert float(row["f1"]) == source["methods"][row["method"]]["overall"]["f1"]
        if row["method"] == "Sun":
            previous = next(r for r in old if r["method"] == "sun" and r["axis"] == row["axis"]
                            and float(r["value"]) == float(row["value"]))
            assert float(previous["f1"]) == float(row["f1"])
    assert figure.replay.sha256(figure.OUT / "fig3.pdf") == read(
        figure.OUT / "figure_manifest.json")["output_sha256"]["fig3.pdf"]
