#!/usr/bin/env python3
"""
TargetLens Model Comparison

Compares two eval CSVs side-by-side and generates a winner report.

Usage:
    python services/forge/eval/compare.py \
        --a data/eval/results/llama31_8b.csv \
        --b data/eval/results/gemma3_12b.csv
"""
import argparse
import csv
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

DIMENSIONS = ["safety", "efficacy", "stability", "logic_gate"]


def load_csv(path: Path) -> list[dict]:
    """Load eval CSV."""
    with open(path) as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["expected"] = float(r["expected"]) if r["expected"] else None
        r["actual"] = float(r["actual"]) if r["actual"] else None
        r["delta"] = float(r["delta"]) if r["delta"] else None
        r["latency_ms"] = float(r["latency_ms"]) if r["latency_ms"] else None
        r["json_valid"] = r["json_valid"].lower() == "true" if r["json_valid"] else False
        r["run_id"] = int(r["run_id"]) if r["run_id"] else 1
    return rows


def compute_mae(rows: list[dict], dim: str) -> float | None:
    """MAE for a dimension (run_id=1 only)."""
    deltas = [abs(r["delta"]) for r in rows
              if r["dimension"] == dim and r["run_id"] == 1 and r["delta"] is not None]
    return round(sum(deltas) / len(deltas), 4) if deltas else None


def compute_compliance(rows: list[dict]) -> float:
    """JSON compliance rate."""
    calls = set()
    valid = set()
    for r in rows:
        key = (r["gene"], r["run_id"])
        calls.add(key)
        if r["json_valid"]:
            valid.add(key)
    return round(len(valid) / max(len(calls), 1), 4)


def compute_mean_latency(rows: list[dict]) -> float | None:
    """Mean latency (deduplicated)."""
    seen = {}
    for r in rows:
        key = (r["gene"], r["run_id"])
        if key not in seen and r["latency_ms"]:
            seen[key] = r["latency_ms"]
    vals = list(seen.values())
    return round(sum(vals) / len(vals), 0) if vals else None


def main():
    parser = argparse.ArgumentParser(description="Compare two model eval results")
    parser.add_argument("--a", required=True, help="First eval CSV")
    parser.add_argument("--b", required=True, help="Second eval CSV")
    parser.add_argument("--output", default=None, help="Output markdown path")
    args = parser.parse_args()

    rows_a = load_csv(Path(args.a))
    rows_b = load_csv(Path(args.b))

    model_a = rows_a[0]["model"] if rows_a else "Model A"
    model_b = rows_b[0]["model"] if rows_b else "Model B"

    lines = []
    lines.append(f"# Model Comparison: {model_a} vs {model_b}")
    lines.append(f"")
    lines.append(f"**Generated**: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    lines.append(f"")

    # Per-dimension MAE comparison
    lines.append("## MAE by Dimension (lower = better)")
    lines.append("")
    lines.append(f"| Dimension | {model_a} | {model_b} | Winner |")
    lines.append(f"|-----------|{'---' * 5}|{'---' * 5}|--------|")

    dim_wins = {model_a: 0, model_b: 0}
    for dim in DIMENSIONS:
        mae_a = compute_mae(rows_a, dim)
        mae_b = compute_mae(rows_b, dim)
        if mae_a is not None and mae_b is not None:
            winner = model_a if mae_a <= mae_b else model_b
            dim_wins[winner] += 1
        else:
            winner = "N/A"
        lines.append(f"| {dim} | {mae_a} | {mae_b} | **{winner}** |")
    lines.append("")

    # JSON compliance
    comp_a = compute_compliance(rows_a)
    comp_b = compute_compliance(rows_b)
    lines.append("## JSON Compliance")
    lines.append("")
    lines.append(f"| Model | Rate |")
    lines.append(f"|-------|------|")
    lines.append(f"| {model_a} | {comp_a*100:.0f}% |")
    lines.append(f"| {model_b} | {comp_b*100:.0f}% |")
    lines.append("")

    # Latency
    lat_a = compute_mean_latency(rows_a)
    lat_b = compute_mean_latency(rows_b)
    lines.append("## Mean Latency")
    lines.append("")
    lines.append(f"| Model | Latency |")
    lines.append(f"|-------|---------|")
    lines.append(f"| {model_a} | {lat_a:.0f}ms |" if lat_a else f"| {model_a} | N/A |")
    lines.append(f"| {model_b} | {lat_b:.0f}ms |" if lat_b else f"| {model_b} | N/A |")
    lines.append("")

    # Overall verdict
    lines.append("## Verdict")
    lines.append("")
    a_wins = dim_wins[model_a]
    b_wins = dim_wins[model_b]
    if a_wins > b_wins:
        lines.append(f"**{model_a}** wins {a_wins}/{len(DIMENSIONS)} dimensions on MAE.")
    elif b_wins > a_wins:
        lines.append(f"**{model_b}** wins {b_wins}/{len(DIMENSIONS)} dimensions on MAE.")
    else:
        lines.append(f"Tie: {a_wins}/{len(DIMENSIONS)} dimensions each.")

    if comp_a > comp_b:
        lines.append(f"JSON compliance: **{model_a}** ({comp_a*100:.0f}% vs {comp_b*100:.0f}%)")
    elif comp_b > comp_a:
        lines.append(f"JSON compliance: **{model_b}** ({comp_b*100:.0f}% vs {comp_a*100:.0f}%)")

    if lat_a and lat_b:
        faster = model_a if lat_a < lat_b else model_b
        lines.append(f"Speed: **{faster}** is faster ({min(lat_a,lat_b):.0f}ms vs {max(lat_a,lat_b):.0f}ms)")

    lines.append("")
    lines.append("---")
    lines.append("*Generated by TargetLens eval/compare.py*")

    report = "\n".join(lines)

    if args.output:
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        with open(out, "w") as f:
            f.write(report)
        print(f"Report written to {out}", file=sys.stderr)

    print(report)


if __name__ == "__main__":
    main()
