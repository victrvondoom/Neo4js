"""Measure one full read-only rehearsal, including opening the committed Relate DB."""
import argparse
import platform
import statistics
import sys
from importlib.metadata import version
from math import ceil
from pathlib import Path
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from plateproof.audit import audit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=100)
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("--runs must be positive")
    store = ROOT / "data/baseline.rl"
    print(f"{platform.system()} {platform.machine()}, Python {platform.python_version()}, Relate {version('relate-db')}")
    for source, second in (("measurements", None), ("spoken", None), ("spoken", "area-note")):
        audit(store, source=source, second=second)
        samples = []
        for _ in range(args.runs):
            started = perf_counter_ns()
            rehearsal = audit(store, source=source, second=second)["rehearsal"]
            samples.append((perf_counter_ns() - started) / 1_000_000)
        samples.sort()
        p95 = samples[ceil(.95 * len(samples)) - 1]
        label = " + ".join(key for key in (source, second) if key)
        print(f"{label}: {len(samples)} runs, median {statistics.median(samples):.2f} ms, "
              f"p95 {p95:.2f} ms, {rehearsal['ready_after']} pairs stay ready")


if __name__ == "__main__":
    main()
