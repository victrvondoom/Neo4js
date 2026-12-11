"""Repeatable local latency measurements; outputs JSON with environment metadata."""
import json
import platform
import statistics
import sys
from pathlib import Path
from time import perf_counter_ns

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from plateproof.audit import audit, impact

ROOT = Path(__file__).resolve().parents[1]


def measure(function, iterations=100):
    samples = []
    for _ in range(iterations):
        start = perf_counter_ns()
        function()
        samples.append((perf_counter_ns() - start) / 1_000_000)
    ordered = sorted(samples)
    return {"iterations": iterations, "median_ms": round(statistics.median(samples), 3),
            "p95_ms": round(ordered[int(iterations * .95) - 1], 3),
            "max_ms": round(ordered[-1], 3)}


def main():
    base, revised = ROOT / "data/baseline.rl", ROOT / "data/revised.rl"
    report = {"python": platform.python_version(), "platform": platform.platform(),
              "baseline_store_bytes": base.stat().st_size, "revised_store_bytes": revised.stat().st_size,
              "operations": {"audit": measure(lambda: audit(revised)),
                             "preview_two_reviews": measure(lambda: audit(revised, ["plate", "spoken"])),
                             "compare_editions": measure(lambda: impact(base, revised))}}
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
