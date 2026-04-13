#!/usr/bin/env python3
"""
TargetLens Model Evaluation Runner

Runs all Gold Standard proteins through the /score endpoint and collects
raw results for metrics analysis.

Usage:
    # Ensure Forge is running on port 8001, then:
    python services/forge/eval/run_eval.py
    python services/forge/eval/run_eval.py --repeat 3 --output data/eval/results/llama31_8b.csv
    python services/forge/eval/run_eval.py --model gemma-3-12b --base-url http://localhost:8001
"""
import argparse
import csv
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

try:
    import httpx
except ImportError:
    print("ERROR: httpx required. Run: pip install httpx", file=sys.stderr)
    sys.exit(1)


# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent.parent.parent
GOLD_STANDARD_PATH = PROJECT_ROOT / "data" / "eval" / "gold_standard.json"
RESULTS_DIR = PROJECT_ROOT / "data" / "eval" / "results"

DIMENSIONS = ["safety", "efficacy", "stability", "logic_gate"]

CSV_HEADERS = [
    "gene", "tier", "dimension",
    "expected", "actual", "delta",
    "reasoning", "latency_ms", "json_valid", "source",
    "model", "run_id", "timestamp",
]


def load_gold_standard(path: Path) -> list[dict]:
    """Load and validate gold standard dataset."""
    if not path.exists():
        print(f"ERROR: Gold standard not found at {path}", file=sys.stderr)
        sys.exit(1)
    with open(path) as f:
        data = json.load(f)
    targets = data.get("targets", [])
    if not targets:
        print("ERROR: Gold standard has no targets", file=sys.stderr)
        sys.exit(1)
    return targets


def score_protein(client: httpx.Client, base_url: str, gene: str, timeout: float = 90.0) -> dict:
    """Call /score endpoint for a single protein. Returns parsed result + metadata."""
    url = f"{base_url}/score"
    payload = {"gene": gene, "context": "CAR-T cell therapy", "force_llm": True}

    start = time.monotonic()
    try:
        resp = client.post(url, json=payload, timeout=timeout)
        elapsed_ms = (time.monotonic() - start) * 1000
        resp.raise_for_status()
        data = resp.json()
        return {
            "scores": data.get("scores", {}),
            "source": data.get("source", "unknown"),
            "json_valid": True,
            "latency_ms": round(elapsed_ms, 1),
            "error": None,
        }
    except httpx.TimeoutException:
        elapsed_ms = (time.monotonic() - start) * 1000
        return {
            "scores": {},
            "source": "timeout",
            "json_valid": False,
            "latency_ms": round(elapsed_ms, 1),
            "error": "timeout",
        }
    except Exception as e:
        elapsed_ms = (time.monotonic() - start) * 1000
        return {
            "scores": {},
            "source": "error",
            "json_valid": False,
            "latency_ms": round(elapsed_ms, 1),
            "error": str(e),
        }


def run_eval(
    targets: list[dict],
    base_url: str,
    model_label: str,
    repeat: int,
    timeout: float,
) -> list[dict]:
    """Run evaluation across all targets × repeats. Returns list of CSV row dicts."""
    rows = []
    total_calls = len(targets) * repeat
    call_num = 0

    with httpx.Client() as client:
        # Pre-flight: check Forge is reachable
        try:
            health = client.get(f"{base_url}/health", timeout=10)
            health.raise_for_status()
            print(f"Forge reachable at {base_url}", file=sys.stderr)
        except Exception as e:
            print(f"ERROR: Cannot reach Forge at {base_url}: {e}", file=sys.stderr)
            sys.exit(1)

        for run_id in range(1, repeat + 1):
            if repeat > 1:
                print(f"\n--- Run {run_id}/{repeat} ---", file=sys.stderr)

            for target in targets:
                call_num += 1
                gene = target["gene"]
                tier = target["tier"]
                expected_scores = target["scores"]
                ts = datetime.now(timezone.utc).isoformat()

                print(
                    f"  [{call_num}/{total_calls}] {gene:<10} ",
                    end="", flush=True, file=sys.stderr,
                )

                result = score_protein(client, base_url, gene, timeout=timeout)

                # Status indicator
                if result["error"]:
                    status = f"FAIL ({result['error']})"
                elif result["source"] in ("fallback", "fallback_parse_error", "fallback_timeout"):
                    status = f"FALLBACK ({result['source']})"
                else:
                    status = "OK"

                print(
                    f"{result['latency_ms']:>8.0f}ms  {status}",
                    file=sys.stderr,
                )

                # Expand into per-dimension rows
                for dim in DIMENSIONS:
                    expected = expected_scores.get(dim, 0.0)
                    actual_entry = result["scores"].get(dim, {})

                    if isinstance(actual_entry, dict):
                        actual = actual_entry.get("score", None)
                        reasoning = actual_entry.get("reasoning", "")
                    else:
                        actual = None
                        reasoning = ""

                    delta = round(actual - expected, 4) if actual is not None else None

                    rows.append({
                        "gene": gene,
                        "tier": tier,
                        "dimension": dim,
                        "expected": expected,
                        "actual": actual,
                        "delta": delta,
                        "reasoning": reasoning,
                        "latency_ms": result["latency_ms"],
                        "json_valid": result["json_valid"],
                        "source": result["source"],
                        "model": model_label,
                        "run_id": run_id,
                        "timestamp": ts,
                    })

    return rows


def write_csv(rows: list[dict], output_path: Path):
    """Write evaluation results to CSV."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_HEADERS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"\nResults written to {output_path} ({len(rows)} rows)", file=sys.stderr)


def print_quick_summary(rows: list[dict]):
    """Print a quick summary to stderr after eval completes."""
    total_calls = len(set((r["gene"], r["run_id"]) for r in rows))
    valid = sum(1 for r in rows if r["json_valid"]) // len(DIMENSIONS) if rows else 0
    deltas = [abs(r["delta"]) for r in rows if r["delta"] is not None]
    latencies = list(set((r["gene"], r["run_id"], r["latency_ms"]) for r in rows))
    lat_values = [l[2] for l in latencies]

    print("\n" + "=" * 50, file=sys.stderr)
    print("QUICK SUMMARY", file=sys.stderr)
    print("=" * 50, file=sys.stderr)
    print(f"  Total proteins scored : {total_calls}", file=sys.stderr)
    print(f"  JSON compliance       : {valid}/{total_calls} ({100*valid/max(total_calls,1):.0f}%)", file=sys.stderr)

    if deltas:
        mae = sum(deltas) / len(deltas)
        print(f"  Mean Absolute Error   : {mae:.3f}", file=sys.stderr)

    if lat_values:
        lat_values.sort()
        mean_lat = sum(lat_values) / len(lat_values)
        p95_idx = int(len(lat_values) * 0.95)
        print(f"  Latency mean          : {mean_lat:.0f}ms", file=sys.stderr)
        print(f"  Latency p95           : {lat_values[min(p95_idx, len(lat_values)-1)]:.0f}ms", file=sys.stderr)

    print("=" * 50, file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description="TargetLens Model Evaluation Runner")
    parser.add_argument(
        "--model", default="unknown",
        help="Model label for CSV metadata (e.g. 'llama-3.1-8b'). Does NOT switch the model.",
    )
    parser.add_argument(
        "--repeat", type=int, default=1,
        help="Number of times to score each protein (for consistency testing). Default: 1",
    )
    parser.add_argument(
        "--output", type=str, default=None,
        help="Output CSV path. Default: data/eval/results/{model}_{timestamp}.csv",
    )
    parser.add_argument(
        "--base-url", default="http://localhost:8001",
        help="Forge service base URL. Default: http://localhost:8001",
    )
    parser.add_argument(
        "--timeout", type=float, default=90.0,
        help="Per-request timeout in seconds. Default: 90",
    )
    parser.add_argument(
        "--gold-standard", type=str, default=None,
        help=f"Path to gold_standard.json. Default: {GOLD_STANDARD_PATH}",
    )
    args = parser.parse_args()

    # Resolve paths
    gs_path = Path(args.gold_standard) if args.gold_standard else GOLD_STANDARD_PATH
    if args.output:
        output_path = Path(args.output)
    else:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = RESULTS_DIR / f"{args.model}_{ts}.csv"

    # Load gold standard
    targets = load_gold_standard(gs_path)
    print(f"Loaded {len(targets)} proteins from {gs_path}", file=sys.stderr)
    print(f"Model label: {args.model}", file=sys.stderr)
    print(f"Repeat: {args.repeat}x", file=sys.stderr)
    print(f"Output: {output_path}", file=sys.stderr)
    print("", file=sys.stderr)

    # Run evaluation
    rows = run_eval(
        targets=targets,
        base_url=args.base_url,
        model_label=args.model,
        repeat=args.repeat,
        timeout=args.timeout,
    )

    # Write results
    write_csv(rows, output_path)
    print_quick_summary(rows)


if __name__ == "__main__":
    main()
