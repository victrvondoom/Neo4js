"""Compare source-blind approval and full re-review against the committed exercise."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from plateproof.audit import audit
from plateproof.store import read


def main():
    store = Path(__file__).resolve().parents[1] / "data/revised.rl"
    result = audit(store)
    _, assets, _, reviews = read(store)
    flat = {key for key in result["units"] if reviews[key][0]["closure"][key]["hash"] == assets[key]["hash"]}
    ready = sum(any(set(opt) <= flat for opt in row["options"]) for row in result["needs"])
    pending = {key for key, unit in result["units"].items() if unit["state"] != "current"}
    print(f"File-only readiness: {ready}/{result['total']}")
    print(f"Dependency-aware readiness: {result['ready']}/{result['total']}")
    print(f"Review every stale artifact: {len(pending)}")
    print(f"Minimum sufficient review set: {result['plan']['size']}")
    print(f"Unused alternatives still stale after preview: {len(pending - set(result['plan']['choices'][0]))}")


if __name__ == "__main__":
    main()
