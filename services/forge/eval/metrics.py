#!/usr/bin/env python3
"""
TargetLens Evaluation Metrics Calculator

Reads eval CSV from run_eval.py, computes statistical metrics, and generates
a markdown report.

Usage:
    python services/forge/eval/metrics.py --input data/eval/results/llama31_8b.csv
    python services/forge/eval/metrics.py --input data/eval/results/llama31_8b.csv --output data/eval/results/llama31_8b_report.md
"""
import argparse
import csv
import sys
from collections import defaultdict
from datetime import datetime
from math import sqrt
from pathlib import Path

DIMENSIONS = ["safety", "efficacy", "stability", "logic_gate"]
TIERS = ["fda_approved", "clinical_risky", "emerging", "intracellular", "non_specific_surface"]


def load_csv(path: Path) -> list[dict]:
    """Load eval CSV into list of row dicts."""
    if not path.exists():
        print(f"ERROR: CSV not found at {path}", file=sys.stderr)
        sys.exit(1)
    with open(path) as f:
        reader = csv.DictReader(f)
        rows = list(reader)
    if not rows:
        print("ERROR: CSV is empty", file=sys.stderr)
        sys.exit(1)
    # Cast numeric fields
    for r in rows:
        r["expected"] = float(r["expected"]) if r["expected"] else None
        r["actual"] = float(r["actual"]) if r["actual"] else None
        r["delta"] = float(r["delta"]) if r["delta"] else None
        r["latency_ms"] = float(r["latency_ms"]) if r["latency_ms"] else None
        r["json_valid"] = r["json_valid"].lower() == "true" if r["json_valid"] else False
        r["run_id"] = int(r["run_id"]) if r["run_id"] else 1
    return rows


# ---------------------------------------------------------------------------
# Spearman rank correlation
# ---------------------------------------------------------------------------
def _rank(values: list[float]) -> list[float]:
    """Compute fractional ranks for a list of values."""
    n = len(values)
    indexed = sorted(enumerate(values), key=lambda x: x[1])
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j < n - 1 and indexed[j + 1][1] == indexed[j][1]:
            j += 1
        avg_rank = (i + j) / 2.0 + 1  # 1-based
        for k in range(i, j + 1):
            ranks[indexed[k][0]] = avg_rank
        i = j + 1
    return ranks


def spearman(x: list[float], y: list[float]) -> float | None:
    """Compute Spearman rank correlation coefficient."""
    if len(x) != len(y) or len(x) < 3:
        return None
    rx = _rank(x)
    ry = _rank(y)
    n = len(x)
    d_sq = sum((a - b) ** 2 for a, b in zip(rx, ry))
    denom = n * (n * n - 1)
    if denom == 0:
        return None
    return 1.0 - (6.0 * d_sq / denom)


# ---------------------------------------------------------------------------
# Core metrics
# ---------------------------------------------------------------------------
def compute_per_dimension(rows: list[dict]) -> dict:
    """Compute MAE, Spearman, count per dimension (using run_id=1 only for rank metrics)."""
    results = {}
    for dim in DIMENSIONS:
        dim_rows = [r for r in rows if r["dimension"] == dim and r["run_id"] == 1]
        valid = [r for r in dim_rows if r["actual"] is not None]

        if not valid:
            results[dim] = {"mae": None, "spearman": None, "n": 0}
            continue

        expected = [r["expected"] for r in valid]
        actual = [r["actual"] for r in valid]
        deltas = [abs(r["delta"]) for r in valid if r["delta"] is not None]

        mae = sum(deltas) / len(deltas) if deltas else None
        rho = spearman(expected, actual)

        results[dim] = {
            "mae": round(mae, 4) if mae is not None else None,
            "spearman": round(rho, 4) if rho is not None else None,
            "n": len(valid),
        }
    return results


def compute_json_compliance(rows: list[dict]) -> dict:
    """Compute JSON compliance rate (per unique gene × run_id)."""
    calls = set()
    valid_calls = set()
    for r in rows:
        key = (r["gene"], r["run_id"])
        calls.add(key)
        if r["json_valid"]:
            valid_calls.add(key)
    total = len(calls)
    valid = len(valid_calls)
    return {
        "total": total,
        "valid": valid,
        "rate": round(valid / total, 4) if total > 0 else 0,
    }


def compute_latency(rows: list[dict]) -> dict:
    """Compute latency statistics (deduplicated per gene × run_id)."""
    seen = {}
    for r in rows:
        key = (r["gene"], r["run_id"])
        if key not in seen and r["latency_ms"] is not None:
            seen[key] = r["latency_ms"]
    values = sorted(seen.values())
    if not values:
        return {"mean": None, "median": None, "p95": None, "max": None, "n": 0}
    n = len(values)
    mean = sum(values) / n
    median = values[n // 2]
    p95 = values[min(int(n * 0.95), n - 1)]
    return {
        "mean": round(mean, 0),
        "median": round(median, 0),
        "p95": round(p95, 0),
        "max": round(values[-1], 0),
        "n": n,
    }


def compute_tier_accuracy(rows: list[dict]) -> dict:
    """Check if tier ordering is preserved in model scores.

    Expected: fda_approved > emerging > clinical_risky > non_specific_surface > intracellular
    (by mean score across safety, efficacy, logic_gate — excluding stability which is similar across tiers)
    """
    # Use run_id=1 only
    tier_scores = defaultdict(list)
    for r in rows:
        if r["run_id"] != 1 or r["actual"] is None:
            continue
        if r["dimension"] in ("safety", "efficacy", "logic_gate"):
            tier_scores[r["tier"]].append(r["actual"])

    tier_means = {}
    for tier in TIERS:
        vals = tier_scores.get(tier, [])
        tier_means[tier] = round(sum(vals) / len(vals), 4) if vals else None

    # Check pairwise ordering
    expected_order = ["fda_approved", "emerging", "clinical_risky", "non_specific_surface", "intracellular"]
    correct_pairs = 0
    total_pairs = 0
    for i in range(len(expected_order)):
        for j in range(i + 1, len(expected_order)):
            a, b = expected_order[i], expected_order[j]
            if tier_means.get(a) is not None and tier_means.get(b) is not None:
                total_pairs += 1
                if tier_means[a] > tier_means[b]:
                    correct_pairs += 1

    return {
        "tier_means": tier_means,
        "ordering_accuracy": round(correct_pairs / total_pairs, 4) if total_pairs > 0 else None,
        "correct_pairs": correct_pairs,
        "total_pairs": total_pairs,
    }


def compute_consistency(rows: list[dict]) -> dict | None:
    """Compute per-gene per-dimension std dev when repeat > 1."""
    max_run = max(r["run_id"] for r in rows)
    if max_run <= 1:
        return None

    # Group by gene × dimension
    groups = defaultdict(list)
    for r in rows:
        if r["actual"] is not None:
            groups[(r["gene"], r["dimension"])].append(r["actual"])

    consistency = {}
    for (gene, dim), values in groups.items():
        if len(values) < 2:
            continue
        mean = sum(values) / len(values)
        variance = sum((v - mean) ** 2 for v in values) / (len(values) - 1)
        std = sqrt(variance)
        consistency[(gene, dim)] = round(std, 4)

    if not consistency:
        return None

    all_stds = list(consistency.values())
    avg_std = sum(all_stds) / len(all_stds)

    # Top 3 most unstable
    sorted_pairs = sorted(consistency.items(), key=lambda x: x[1], reverse=True)
    top_unstable = sorted_pairs[:3]

    return {
        "avg_std": round(avg_std, 4),
        "max_std": round(max(all_stds), 4),
        "top_unstable": [
            {"gene": gene, "dimension": dim, "std": std}
            for (gene, dim), std in top_unstable
        ],
        "n_pairs": len(consistency),
    }


def find_outliers(rows: list[dict], threshold: float = 0.30) -> list[dict]:
    """Find gene-dimension pairs where |delta| > threshold (run_id=1 only)."""
    outliers = []
    for r in rows:
        if r["run_id"] != 1 or r["delta"] is None:
            continue
        if abs(r["delta"]) > threshold:
            outliers.append({
                "gene": r["gene"],
                "tier": r["tier"],
                "dimension": r["dimension"],
                "expected": r["expected"],
                "actual": r["actual"],
                "delta": r["delta"],
                "reasoning": r.get("reasoning", "")[:100],
            })
    return sorted(outliers, key=lambda x: abs(x["delta"]), reverse=True)


# ---------------------------------------------------------------------------
# Report generation
# ---------------------------------------------------------------------------
def generate_report(
    rows: list[dict],
    per_dim: dict,
    compliance: dict,
    latency: dict,
    tier_acc: dict,
    consistency: dict | None,
    outliers: list[dict],
) -> str:
    """Generate markdown report."""
    model = rows[0]["model"] if rows else "unknown"
    ts = datetime.now().strftime("%Y-%m-%d %H:%M")
    n_proteins = len(set(r["gene"] for r in rows))
    max_run = max(r["run_id"] for r in rows)

    lines = []
    lines.append(f"# Eval Report: {model}")
    lines.append(f"")
    lines.append(f"**Generated**: {ts}")
    lines.append(f"**Proteins**: {n_proteins} | **Repeats**: {max_run} | **Total calls**: {compliance['total']}")
    lines.append(f"")

    # Per-dimension metrics
    lines.append("## Per-Dimension Metrics")
    lines.append("")
    lines.append("| Metric | Safety | Efficacy | Stability | Logic Gate |")
    lines.append("|--------|--------|----------|-----------|------------|")

    spearman_row = "| Spearman ρ |"
    mae_row = "| MAE |"
    for dim in DIMENSIONS:
        d = per_dim[dim]
        spearman_row += f" {d['spearman'] if d['spearman'] is not None else 'N/A'} |"
        mae_row += f" {d['mae'] if d['mae'] is not None else 'N/A'} |"
    lines.append(spearman_row)
    lines.append(mae_row)
    lines.append("")

    # JSON compliance
    lines.append("## JSON Compliance")
    lines.append("")
    lines.append(f"**{compliance['valid']}/{compliance['total']}** ({compliance['rate']*100:.0f}%)")
    lines.append("")

    # Latency
    lines.append("## Latency")
    lines.append("")
    lines.append(f"| Stat | Value |")
    lines.append(f"|------|-------|")
    lines.append(f"| Mean | {latency['mean']:.0f}ms |" if latency['mean'] else "| Mean | N/A |")
    lines.append(f"| Median | {latency['median']:.0f}ms |" if latency['median'] else "| Median | N/A |")
    lines.append(f"| P95 | {latency['p95']:.0f}ms |" if latency['p95'] else "| P95 | N/A |")
    lines.append(f"| Max | {latency['max']:.0f}ms |" if latency['max'] else "| Max | N/A |")
    lines.append("")

    # Tier accuracy
    lines.append("## Tier Ordering Accuracy")
    lines.append("")
    lines.append(f"**{tier_acc['correct_pairs']}/{tier_acc['total_pairs']}** pairwise comparisons correct")
    if tier_acc['ordering_accuracy'] is not None:
        lines.append(f"({tier_acc['ordering_accuracy']*100:.0f}% accuracy)")
    lines.append("")
    lines.append("| Tier | Mean Score (safety+efficacy+logic_gate) |")
    lines.append("|------|----------------------------------------|")
    for tier in TIERS:
        mean = tier_acc["tier_means"].get(tier)
        lines.append(f"| {tier} | {mean if mean is not None else 'N/A'} |")
    lines.append("")

    # Consistency (if repeat > 1)
    if consistency:
        lines.append("## Consistency (across repeats)")
        lines.append("")
        lines.append(f"**Average std dev**: {consistency['avg_std']}")
        lines.append(f"**Max std dev**: {consistency['max_std']}")
        lines.append(f"**Pairs measured**: {consistency['n_pairs']}")
        lines.append("")
        lines.append("### Most Unstable (top 3)")
        lines.append("")
        lines.append("| Gene | Dimension | Std Dev |")
        lines.append("|------|-----------|---------|")
        for item in consistency["top_unstable"]:
            lines.append(f"| {item['gene']} | {item['dimension']} | {item['std']} |")
        lines.append("")

    # Outliers
    if outliers:
        lines.append("## Outliers (|delta| > 0.30)")
        lines.append("")
        lines.append("| Gene | Tier | Dimension | Expected | Actual | Delta | Reasoning |")
        lines.append("|------|------|-----------|----------|--------|-------|-----------|")
        for o in outliers[:15]:
            lines.append(
                f"| {o['gene']} | {o['tier']} | {o['dimension']} "
                f"| {o['expected']} | {o['actual']} | {o['delta']:+.2f} "
                f"| {o['reasoning'][:60]}{'...' if len(o['reasoning']) > 60 else ''} |"
            )
        if len(outliers) > 15:
            lines.append(f"| ... | | | | | | ({len(outliers) - 15} more) |")
        lines.append("")

    lines.append("---")
    lines.append(f"*Generated by TargetLens eval/metrics.py*")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="TargetLens Evaluation Metrics Calculator")
    parser.add_argument(
        "--input", required=True,
        help="Path to eval CSV from run_eval.py",
    )
    parser.add_argument(
        "--output", default=None,
        help="Output markdown report path. Default: {input}_report.md",
    )
    args = parser.parse_args()

    input_path = Path(args.input)
    if args.output:
        output_path = Path(args.output)
    else:
        output_path = input_path.with_name(input_path.stem + "_report.md")

    # Load data
    rows = load_csv(input_path)
    print(f"Loaded {len(rows)} rows from {input_path}", file=sys.stderr)

    # Compute metrics
    per_dim = compute_per_dimension(rows)
    compliance = compute_json_compliance(rows)
    latency = compute_latency(rows)
    tier_acc = compute_tier_accuracy(rows)
    consistency = compute_consistency(rows)
    outliers = find_outliers(rows)

    # Generate report
    report = generate_report(rows, per_dim, compliance, latency, tier_acc, consistency, outliers)

    # Write report
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w") as f:
        f.write(report)
    print(f"Report written to {output_path}", file=sys.stderr)

    # Also print to stdout for quick viewing
    print(report)


if __name__ == "__main__":
    main()
