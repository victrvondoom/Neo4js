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
    """Compare two saved editions using the same evidence as the review desk."""
    return compare_reports(audit(before_path), audit(after_path))


def compare_reports(before, after):
    """Compare observed readiness and reviewed bundles, keyed by stable asset IDs."""
    if before.get("assumed") or after.get("assumed"):
        raise ValueError("Edition comparison requires saved reviews without preview assumptions")

    def reviewed_options(need):
        if need is None:
            return set()
        # Option node IDs encode manifest position. Reordering equivalent options
        # or their members must not create a loss and gain in a handoff.
        return {tuple(sorted(option)) for option, missing in zip(need["options"], need["missing"])
                if not missing}

    old = {(item["question"], item["profile"]): item for item in before["needs"]}
    new = {(item["question"], item["profile"]): item for item in after["needs"]}
    changes, route_changes = [], []
    for key in sorted(old.keys() | new.keys()):
        previous, current = old.get(key), new.get(key)
        pair = {"question": key[0], "profile": key[1],
                "before": previous["state"] if previous else "absent",
                "after": current["state"] if current else "absent"}
        changed_state = pair["before"] != pair["after"]
        if changed_state:
            changes.append(pair)
        old_routes = reviewed_options(previous)
        new_routes = reviewed_options(current)
        if changed_state or old_routes != new_routes:
            route_changes.append({**pair,
                                  "lost": [list(opt) for opt in sorted(old_routes - new_routes)],
                                  "gained": [list(opt) for opt in sorted(new_routes - old_routes)],
                                  "retained": [list(opt) for opt in sorted(old_routes & new_routes)]})
    return {"before": {"ready": before["ready"], "total": before["total"]},
            "after": {"ready": after["ready"], "total": after["total"]},
            "changes": changes, "route_changes": route_changes, "plan": after["plan"]}


def dependent_paths(source, downstream, states):
    toward_source = {source: None}
    queue = deque([source])
    while queue:
        parent = queue.popleft()
        for child in sorted(downstream[parent]):
            if child not in toward_source:
                toward_source[child] = parent
                queue.append(child)

    paths = {}
    for unit in sorted(states.keys() & toward_source.keys()):
        path = [unit]
        while path[-1] != source:
            path.append(toward_source[path[-1]])
        paths[unit] = path

    return paths


def rehearse_change(source, second, assets, needs, states):
    """Compare reviewed routes before and after one edit or a pair of edits."""
    sources = [source] if second is None else [source, second]
    if any(key not in assets for key in sources):
        raise ValueError("Unknown source asset")
    if source == second:
        raise ValueError("Choose two different source assets")
    downstream = {key: [] for key in assets}
    for key, asset in assets.items():
        for parent in asset["needs"]:
            downstream[parent].append(key)
    paths_by_source = {key: dependent_paths(key, downstream, states) for key in sources}
    affected = set().union(*paths_by_source.values())
    pairs, predicted = [], []
    for row in needs:
        current = [option for option, missing in zip(row["options"], row["missing"]) if not missing]
        lost = [option for option in current if any(unit in affected for unit in option)]
        surviving = [option for option in current if all(unit not in affected for unit in option)]
        if not current:
            outcome = "already_blocked"
        elif not surviving:
            outcome = "newly_blocked"
        elif lost:
            outcome = "fallback_available"
        else:
            outcome = "unchanged"
        combined_only = (outcome == "newly_blocked" and len(sources) == 2
                         and all(any(all(unit not in paths for unit in option) for option in current)
                                 for paths in paths_by_source.values()))
        missing = [[k for k in opt if states[k]["state"] != "current" or k in affected] for opt in row["options"]]
        predicted.append({"missing": missing, "state": "ready" if surviving else "blocked"})
        pairs.append({"combined_only": combined_only, "question": row["question"], "profile": row["profile"], "outcome": outcome,
                      "lost": lost, "surviving": surviving})
    return {"source": source, "sources": sources, "paths": paths_by_source[source],
            "paths_by_source": paths_by_source, "pairs": pairs, "plan_after": minimum_reviews(predicted),
            "ready_after": sum(bool(row["surviving"]) for row in pairs),
            "newly_blocked": sum(row["outcome"] == "newly_blocked" for row in pairs),
            "fallback_available": sum(row["outcome"] == "fallback_available" for row in pairs)}


def audit(path, assume=(), *, source=None, second=None, include_sources=False):
    if second is not None and source is None:
        raise ValueError("Choose a first source asset")
    if source is not None and assume:
        raise ValueError("Choose a source change or a review preview per request")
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
    report = {"title": title, "needs": needs, "units": states, "assumed": sorted(assumed),
            "ready": sum(r["state"] == "ready" for r in needs), "total": len(needs),
            "plan": minimum_reviews(needs)}
    if include_sources:
        report["sources"] = {k: assets[k]["name"] for k in sorted(assets)}
    if source is not None:
        report["rehearsal"] = rehearse_change(source, second, assets, needs, states)
    return report
