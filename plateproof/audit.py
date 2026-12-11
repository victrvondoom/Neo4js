"""Evaluate edition readiness and find a minimum set of distinct review tasks."""
from collections import deque
from datetime import datetime
from itertools import combinations

from .model import evidence, fingerprint
from .store import read


def trace(root, target, graph):
    todo = deque([(root, [root])])
    seen = {root}
    while todo:
        key, path = todo.popleft()
        if key == target:
            return path
        for parent in graph.get(key, {}).get("needs", []):
            if parent not in seen:
                seen.add(parent)
                todo.append((parent, path + [parent]))
    return []


def assess_asset(key, assets, receipts):
    current = evidence(key, assets)
    stamp = fingerprint(key, current)
    result = {"name": assets[key]["name"], "file": assets[key]["file"], "fingerprint": stamp,
              "state": "unreviewed", "changes": []}
    if not receipts:
        return result
    latest = max(receipts, key=lambda r: (datetime.fromisoformat(r["at"].replace("Z", "+00:00")),
                                          r["fingerprint"], r["reviewer"]))
    result["review"] = {k: latest[k] for k in ("reviewer", "at", "fingerprint")}
    previous = latest["closure"]
    result["state"] = "current" if latest["fingerprint"] == stamp else "stale"
    for part in sorted(previous.keys() | current.keys()):
        before, after = previous.get(part), current.get(part)
        if before == after:
            continue
        old_facts = (before or {}).get("facts", {})
        new_facts = (after or {}).get("facts", {})
        facts = [{"label": field, "before": old_facts.get(field), "after": new_facts.get(field)}
                 for field in sorted(old_facts.keys() | new_facts.keys()) if old_facts.get(field) != new_facts.get(field)]
        result["changes"].append({"asset": part, "path": trace(key, part, current) or trace(key, part, previous),
                                  "before": before, "after": after, "facts": facts})
    return result


def minimum_reviews(needs, limit=16):
    """Each need accepts any one bundle. A bundle requires all its review units."""
    pending = [row["missing"] for row in needs if row["state"] == "blocked"]
    candidates = sorted({key for options in pending for opt in options for key in opt})
    if len(candidates) > limit:
        return {"exact": False, "size": None, "choices": [], "count": None, "limit": limit}
    bit = {key: 1 << i for i, key in enumerate(candidates)}
    # Ignore supersets within a need. Shared bundles across questions are checked once.
    checks = set()
    for options in pending:
        bundles = {sum(bit[k] for k in bundle) for bundle in options}
        checks.add(tuple(sorted(mask for mask in bundles
                                if not any(other != mask and mask & other == other for other in bundles))))
    # A unit occurring in every accepted route is mandatory, so remove it from
    # the combinatorial search while preserving all equally small solutions.
    mandatory = 0
    for group in checks:
        common = group[0]
        for option in group[1:]:
            common &= option
        mandatory |= common
    optional = [key for key in candidates if not bit[key] & mandatory]
    for size in range(len(optional) + 1):
        winners, count = [], 0
        for chosen in combinations(optional, size):
            mask = mandatory | sum(bit[k] for k in chosen)
            if all(any(mask & option == option for option in group) for group in checks):
                count += 1
                if len(winners) < 5:
                    winners.append([key for key in candidates if mask & bit[key]])
        if count:
            return {"exact": True, "size": size + mandatory.bit_count(),
                    "choices": winners, "count": count, "limit": limit}
    raise ValueError("No review plan for the declared access options")


def impact(before_path, after_path):
    """Show exactly which learner access routes changed across saved editions."""
    before = audit(before_path)
    after = audit(after_path)
    old = {(item["question"], item["profile"]): item for item in before["needs"]}
    new = {(item["question"], item["profile"]): item for item in after["needs"]}
    changes = []
    for question, profile in sorted(old.keys() | new.keys()):
        previous = old.get((question, profile))
        current = new.get((question, profile))
        if previous and current and previous["state"] == current["state"]:
            continue
        changes.append({"question": question, "profile": profile,
                        "before": previous["state"] if previous else "absent",
                        "after": current["state"] if current else "absent"})
    return {"before": {"ready": before["ready"], "total": before["total"]},
            "after": {"ready": after["ready"], "total": after["total"]},
            "changes": changes, "plan": after["plan"]}


def audit(path, assume=()):
    title, assets, access, reviews = read(path)
    used = sorted({r["asset"] for r in access})
    states = {key: assess_asset(key, assets, reviews.get(key, [])) for key in used}
    assumed = set(assume)
    if not assumed <= states.keys():
        raise ValueError("Unknown review unit in preview")
    grouped = {}
    for r in access:
        group = grouped.setdefault((r["question"], r["profile"]),
                                   {"question": r["question"], "title": r["title"], "profile": r["profile"], "options": {}})
        group["options"].setdefault(r["option"], []).append(r["asset"])
    needs = []
    for item in grouped.values():
        item["options"] = list(item["options"].values())
        item["missing"] = [[k for k in option if states[k]["state"] != "current" and k not in assumed]
                           for option in item["options"]]
        item["state"] = "ready" if [] in item["missing"] else "blocked"
        needs.append(item)
    return {"title": title, "needs": needs, "units": states, "assumed": sorted(assumed),
            "ready": sum(r["state"] == "ready" for r in needs), "total": len(needs),
            "plan": minimum_reviews(needs)}
