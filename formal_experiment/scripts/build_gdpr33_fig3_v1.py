"""Replay Fig. 3 with saved full-prompt 111 records, or render saved metrics only."""

import argparse
import csv
import json
import os
import sys
import time
from pathlib import Path

import replay_gdpr33_part3_ablation_v1 as replay

ROOT = replay.paper.ROOT
RUN = "gdpr33_fig3_v6_111_v1"
OUT = ROOT / "outputs/reports" / RUN
BASELINE = replay.REPORTS / "gdpr33_part3_ablation_replay_v1_manifest.json"
OLD_CSV = replay.paper.PAPER / "fig3/fig3_sun_formula_replay.csv"
GAMMA = (.35, .45, .55, .65, .75)
THETA = (.25, .35, .45, .55, .65)
POINTS = tuple(dict.fromkeys([(g, .45) for g in GAMMA] + [(.55, t) for t in THETA]))


def independent_counts(cases, signals, order_scope, main_order_type):
    """Count alarms directly; unknown positives remain FN, unknown negatives are not TN."""
    counts = dict(TP=0, FP=0, FN=0, TN=0, unknown_positive=0, unknown_negative=0,
                  scored_cells=0, positive_support=0, negative_support=0)
    for case in cases:
        for check in replay.paper.TYPES:
            if check == "out_of_order" and order_scope.get(case["requirement_id"]) != main_order_type:
                continue
            gold = case["reference_states"].get(check)
            if gold not in ("violated", "satisfied"):
                continue
            status = signals[case["case_id"]][check]["status"]
            positive, alarm = gold == "violated", status == "violated"
            counts["scored_cells"] += 1
            counts["positive_support" if positive else "negative_support"] += 1
            if positive:
                counts["TP" if alarm else "FN"] += 1
            elif alarm:
                counts["FP"] += 1
            elif status == "satisfied":
                counts["TN"] += 1
            if status not in ("violated", "satisfied"):
                counts["unknown_positive" if positive else "unknown_negative"] += 1
    tp, fp, fn = (counts[k] for k in ("TP", "FP", "FN"))
    counts.update(precision=tp / (tp + fp) if tp + fp else 0.,
                  recall=tp / (tp + fn) if tp + fn else 0.,
                  f1=2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0.)
    return counts


def replay_figure(out, *, checker, evaluator, rules, models, targets, reference,
                  input_hashes, started_utc, started, runtime):
    if out.exists():
        raise FileExistsError(out)
    baseline = replay.paper.read(BASELINE)
    with OLD_CSV.open(encoding="utf-8-sig", newline="") as handle:
        old_rows = list(csv.DictReader(handle))
    for path in (Path(__file__).resolve(), BASELINE, OLD_CSV):
        input_hashes[path.relative_to(ROOT).as_posix()] = replay.sha256(path)
    for path, expected in baseline["input_sha256"].items():
        # This runner now has an opt-in figure branch; the frozen baseline remains intact.
        if path == Path(replay.__file__).resolve().relative_to(ROOT).as_posix():
            continue
        if path in input_hashes and input_hashes[path] != expected:
            raise ValueError(f"Baseline input differs: {path}")
    results, predictions = [], {}
    for gamma, theta in POINTS:
        checker.set_thresholds(gamma=gamma, theta=theta)
        methods, saved = {}, {}
        for method, records in rules.items():
            actual = {cid: checker.check_rule_record(records[rid], models[cid]) for cid, rid in targets.items()}
            # Save the complete set of type statuses; no legal text or model weights are exported.
            saved[method] = {cid: {check: {"status": row[check]["status"]}
                                   for check in replay.paper.TYPES} for cid, row in actual.items()}
            metrics = evaluator.evaluate_dev_method(method, reference["cases"],
                {(method, cid, check): row[check] for cid, row in actual.items() for check in replay.paper.TYPES},
                reference["order_scope"])
            counts = independent_counts(reference["cases"], saved[method], reference["order_scope"], evaluator.MAIN_ORDER_TYPE)
            if (counts["scored_cells"], counts["positive_support"], counts["negative_support"]) != (201, 69, 132):
                raise ValueError("Evaluation population differs")
            if any(abs(counts[k] - metrics["overall"][k]) > 1e-12 for k in counts):
                raise ValueError("Independent counts disagree with evaluator")
            methods[method] = {key: metrics[key] for key in ("overall", "per_type")}
            if (gamma, theta) == (.55, .45) and methods[method] != {
                    key: baseline["methods"][method][key] for key in ("overall", "per_type")}:
                raise ValueError(f"Table II baseline differs for {method}")
            if method == "Sun":
                old = next(row for row in old_rows if row["method"] == "sun"
                           and float(row["gamma"]) == gamma and float(row["theta"]) == theta)
                if abs(float(old["f1"]) - metrics["overall"]["f1"]) > 1e-12:
                    raise ValueError("Sun curve differs from frozen formula-corrected replay")
        key = f"gamma_{gamma:.2f}_theta_{theta:.2f}"
        predictions[key] = saved
        results.append(dict(gamma=gamma, theta=theta, methods=methods))
        print(f"gamma={gamma:.2f}, theta={theta:.2f}: " + ", ".join(
            f"{m} F1={s['overall']['f1']:.4f}" for m, s in methods.items()), flush=True)
    if any(replay.sha256(ROOT / p) != digest for p, digest in input_hashes.items()):
        raise ValueError("An input changed during replay")
    out.mkdir(parents=True)
    replay.paper.frozen(out / "predictions.json", predictions)
    report = dict(run_id=RUN, scope="GDPR development; fixed full-prompt arm 111; one-factor sensitivity",
        started_utc=started_utc, elapsed_seconds=round(time.perf_counter()-started, 2),
        real_api_calls=0, cost_cny=0, extraction_rerun=False, requirement_count=33,
        bpmn_case_count=115, scored_units=201, positive_support=69, negative_support=132,
        fixed_thresholds=dict(tau=.8, gamma=.55, theta=.45), gamma_values=GAMMA, theta_values=THETA,
        mpnet_revision=replay.paper.REVISION, runtime=runtime, input_sha256=input_hashes,
        predictions_sha256=replay.sha256(out / "predictions.json"), results=results,
        validation=dict(table_II_baseline_exact=True, independent_counts_all_settings=True,
                        sun_matches_frozen_curve=True, input_bytes_unchanged=True))
    replay.paper.frozen(out / "manifest.json", report)


def render(out):
    """Render saved metrics without loading an NLP or embedding model."""
    data = replay.paper.read(out / "manifest.json")
    for p, digest in data["input_sha256"].items():
        if replay.sha256(ROOT / p) != digest:
            raise ValueError(f"Figure source changed: {p}")
    names = ("fig3.pdf", "fig3.png", "fig3.csv", "replacement.tex", "README.md", "figure_manifest.json")
    if any((out / name).exists() for name in names):
        raise FileExistsError("Figure outputs already exist")
    os.environ.setdefault("MPLCONFIGDIR", str(ROOT / ".tmp/fig3_matplotlib_cache"))
    sys.path.insert(0, str(ROOT / ".tmp/fig3_plot_runtime"))
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FormatStrFormatter
    plt.rcParams.update({"font.family": "serif", "font.serif": ["Times New Roman"],
        "mathtext.fontset": "stix", "font.size": 7, "axes.labelsize": 7,
        "axes.titlesize": 7.5, "xtick.labelsize": 6.3, "ytick.labelsize": 6.3,
        "legend.fontsize": 7, "axes.linewidth": .7, "pdf.fonttype": 42,
        "savefig.facecolor": "white"})
    fig, axes = plt.subplots(1, 2, figsize=(3.5, 1.52))
    fig.subplots_adjust(left=.12, right=.965, bottom=.29, top=.845, wspace=.52)
    styles = {"Sun": dict(color="#707070", marker="s", label="Sun et al."),
              "111": dict(color="#0064ab", marker="o", label="LLM-SE (Ours)")}
    rows, peaks = [], {}
    for ax, axis, values in zip(axes, ("gamma", "theta"), (GAMMA, THETA)):
        peaks[axis] = {}
        for method in styles:
            series = [next(r for r in data["results"] if r[axis] == value and
                      r["theta" if axis == "gamma" else "gamma"] == (.45 if axis == "gamma" else .55)) for value in values]
            ys = [r["methods"][method]["overall"]["f1"] for r in series]
            ax.plot(values, ys, linewidth=1.1, markersize=3.3, markeredgewidth=.4, clip_on=False, **styles[method])
            peaks[axis][method] = dict(f1=max(ys), values=[v for v, y in zip(values, ys) if y == max(ys)])
            for value, r in zip(values, series):
                rows.append(dict(axis=axis, value=value, gamma=r["gamma"], theta=r["theta"], method=method,
                                 **r["methods"][method]["overall"]))
        ax.set_ylim(.35, .60)
        ax.set_yticks([.35, .40, .45, .50, .55, .60])
        ax.set_xlim(values[0]-.006, values[-1]+.006)
        ax.set_xticks(values)
        ax.xaxis.set_major_formatter(FormatStrFormatter("%.2f"))
        ax.yaxis.set_major_formatter(FormatStrFormatter("%.2f"))
        ax.grid(axis="y", color="#d9d9d9", linewidth=.45, linestyle="--")
        ax.set_axisbelow(True)
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(direction="out", length=2.3, width=.65, pad=1.8)
        ax.set_ylabel(r"$F_1$", rotation=0, labelpad=6)
        ax.set_xlabel(r"Action threshold $\gamma$" if axis == "gamma" else r"Actor threshold $\theta$", labelpad=3)
        ax.set_title(r"$\theta$ fixed at 0.45" if axis == "gamma" else r"$\gamma$ fixed at 0.55", pad=5)
    fig.legend(*axes[0].get_legend_handles_labels(), loc="lower center", bbox_to_anchor=(.55, -.005),
               ncol=2, frameon=False, handlelength=1.7, columnspacing=1.2, handletextpad=.5, borderaxespad=0)
    fig.savefig(out / "fig3.pdf")
    fig.savefig(out / "fig3.png", dpi=600)
    plt.close(fig)
    with (out / "fig3.csv").open("x", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    replay.paper.frozen(out / "figure_manifest.json", dict(run_id=RUN, peaks=peaks,
        matplotlib_version=matplotlib.__version__, manifest_sha256=replay.sha256(out / "manifest.json"),
        output_sha256={n: replay.sha256(out / n) for n in ("fig3.pdf", "fig3.png", "fig3.csv")}))
    print(json.dumps(peaks, indent=2), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--render-only", action="store_true")
    args = parser.parse_args()
    if args.render_only:
        render(OUT)
    else:
        if OUT.exists():
            parser.error(f"Output exists: {OUT}")
        replay.main(None, figure_dir=OUT)
