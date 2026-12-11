"""Render a saved edition's editorial decisions as one offline HTML document."""
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory

from .audit import audit, compare_reports
from .model import canonical, digest


STYLE = """
:root{color-scheme:light;font:100%/1.55 'Segoe UI',sans-serif;color:#17382f;background:#f6f5ed}
*{box-sizing:border-box}body{margin:0}main,header div{max-width:68rem;margin:auto;padding:1.25rem clamp(1rem,4vw,3rem)}
header{border-bottom:3px solid #a8bf99;background:#193d34;color:#fff}
header strong{font: bold 1.35rem Georgia,serif}header span{border-left:1px solid #adc1b2;margin-left:1rem;padding-left:1rem}
h1,h2{font-family:Georgia,serif;font-weight:normal;line-height:1.15}
h1{font-size:clamp(2.2rem,5vw,3.8rem);margin:1rem 0}h2{font-size:1.8rem;margin:2.2rem 0 .8rem}
h3{font-size:1.08rem;margin:0}p{margin:.45rem 0 1rem}a{color:#155945;text-underline-offset:.16em}
:focus-visible{outline:3px solid #225fad;outline-offset:3px}
nav{display:flex;gap:.65rem 1.5rem;flex-wrap:wrap;margin:1.2rem 0}
.decision{background:#e6ecde;border-left:4px solid #356647;padding:.8rem 1.1rem}.decision p{margin:.2rem 0}
.tasks{padding:0;list-style:none}.tasks li,article{border-top:1px solid #b9c6b8;padding:.8rem 0}
.tasks p,article p{margin:.2rem 0}.state{font-weight:bold}.blocked,.stale,.unreviewed{color:#853927}.ready,.current{color:#20563c}
table{border-collapse:collapse;width:100%}th,td{text-align:left;vertical-align:top;padding:.6rem;border-bottom:1px solid #c0cabe}
thead{background:#e6ecde}th[scope=row]{font-weight:600}td small,th small{display:block;font-weight:normal}
.flow{overflow-x:auto}ul{padding-left:1.25rem}code{font-size:.9em;overflow-wrap:anywhere}main{overflow-wrap:anywhere}
details{margin:.4rem 0}summary{cursor:pointer;text-decoration:underline}article ul{margin:.4rem 0}
@media(max-width:38rem){.flow table,.flow tbody,.flow tr,.flow td,.flow th[scope=row]{display:block}
.flow thead{position:absolute;clip-path:inset(50%);height:1px;width:1px;overflow:hidden}
.flow td,.flow th[scope=row]{border:0;padding:.12rem 0}.flow tbody tr{padding:.5rem 0;border-top:1px solid #b9c6b8}
.flow td[data-label]::before{content:attr(data-label) " · ";font-weight:600}header span{margin-left:.5rem;padding-left:.5rem}}
@media print{:root{background:white;color:black;font-size:10pt}main,header div{max-width:none;padding:.35rem}
header{background:white;color:black}nav,.skip{display:none}a{color:inherit}tr,.tasks li{break-inside:avoid}h2,h3{break-after:avoid}}
.skip{position:absolute;left:-10000px}.skip:focus{left:1rem;top:.3rem;background:white;padding:.3rem}
"""


def esc(value):
    return escape(str(value), quote=True)


def unit_link(report, key):
    return f'<a href="#unit-{esc(key)}">{esc(report["units"][key]["name"])}</a>'


def bundle_list(options, units):
    """Join artifacts within each route, leaving alternative routes on separate lines."""
    return '<br>'.join(' + '.join(esc(units[key]["name"]) for key in option) for option in options) or 'None'


def table(name, columns, rows):
    heads = ''.join(f'<th scope="col">{label}</th>' for label in columns)
    body = []
    for first, *cells in rows:
        values = ''.join(f'<td data-label="{label}">{value}</td>' for label, value in zip(columns[1:], cells))
        body.append(f'<tr><th scope="row">{first}</th>{values}</tr>')
    return (f'<div class="flow"><table aria-label="{esc(name)}"><thead><tr>{heads}</tr></thead>'
            f'<tbody>{"".join(body)}</tbody></table></div>')


def review_plan(report):
    plan = report["plan"]
    if not plan["exact"]:
        return (f'<p>The edition exceeds the exact planning limit of {plan["limit"]} pending units. '
                'Use the question decisions and artifact evidence below to assign reviews.</p>')
    if not plan["size"]:
        return '<p>Every declared question and profile has a reviewed option.</p>'
    tasks = []
    selected = set(plan["choices"][0])
    for key in plan["choices"][0]:
        # Only credit a pair to this unit if this selected plan completes the option.
        pairs = [f'{esc(n["question"])} · {esc(n["profile"])}' for n in report["needs"]
                 if n["state"] == "blocked" and any(key in missing and selected.issuperset(missing)
                                                    for missing in n["missing"])]
        tasks.append(f'<li><strong>{unit_link(report, key)}</strong> · <code>{esc(report["units"][key]["file"])}</code>'
                     f'<p>Needed for {", ".join(pairs)}.</p></li>')
    choices = (f' The first of {plan["count"]} equally small plans is shown.' if plan["count"] > 1 else '')
    return (f'<p>Correct and review <strong>{plan["size"]} distinct artifacts</strong> to restore a route '
            f'for every blocked pair.{choices}</p><ul class="tasks">{"".join(tasks)}</ul>')


def comparison(before, after):
    change = compare_reports(before, after)
    guide = (f'<p>Compared with {esc(before["title"])}. Reviewed access moved from '
             f'<strong>{before["ready"]} of {before["total"]}</strong> to '
             f'<strong>{after["ready"]} of {after["total"]}</strong> question/profile pairs.</p>')
    rows = []
    for pair in change["route_changes"]:
        name = f'{esc(pair["question"])}<small>{esc(pair["profile"])}</small>'
        status = f'{esc(pair["before"].capitalize())} → {esc(pair["after"].capitalize())}'
        rows.append((name, status, bundle_list(pair["lost"], before["units"]),
                     bundle_list(pair["gained"], after["units"]), bundle_list(pair["retained"], after["units"])))
    if rows:
        decisions = table("Changes in reviewed routes by question and access profile",
                          ("Question / profile", "Access", "Lost route", "Gained route", "Still reviewed"), rows)
    else:
        decisions = '<p>Both editions have the same declared pairs and reviewed routes.</p>'
    return '<section id="comparison"><h2>Changes since the earlier edition</h2>' + guide + decisions + '</section>'


def question_decisions(report):
    rows = []
    for n in report["needs"]:
        question = f'{esc(n["question"])} · {esc(n["title"])}<small>{esc(n["profile"])}</small>'
        ready = [option for option, missing in zip(n["options"], n["missing"]) if not missing]
        state = n["state"]
        routes = []
        for missing in n["missing"]:
            if missing:
                routes.append(' + '.join(unit_link(report, k) for k in missing))
        rows.append((question, f'<span class="state {state}">{esc(state.capitalize())}</span>',
                     bundle_list(ready, report["units"]), '<br>'.join(routes) or 'None'))
    return table("Readiness by question and access profile",
                 ("Question / profile", "Decision", "Reviewed options", "Missing reviews per other option"), rows)


def evidence_value(value):
    if isinstance(value, list):
        return ', '.join(value) or 'none'
    return 'absent' if value is None else str(value)


def artifact_evidence(report):
    parts = []
    for key, unit in sorted(report["units"].items()):
        receipt = unit.get("review")
        recorded = (f'Reviewed by {esc(receipt["reviewer"])} on {esc(receipt["at"])}.'
                    if receipt else 'No receipt recorded.')
        changes = []
        for change in unit["changes"]:
            path = esc(" → ".join(change["path"]))
            facts = [f'{esc(f["label"])}: {esc(f["before"] if f["before"] is not None else "absent")} → '
                     f'{esc(f["after"] if f["after"] is not None else "absent")}' for f in change["facts"]]
            parts_changed = []
            for field, label in (("file", "File"), ("needs", "Upstream assets"), ("hash", "File SHA-256")):
                old = (change["before"] or {}).get(field)
                new = (change["after"] or {}).get(field)
                if old != new:
                    parts_changed.append(f'{label}: <code>{esc(evidence_value(old))}</code> → <code>{esc(evidence_value(new))}</code>')
            changes.append(f'<li><code>{path}</code>' + ''.join(f'<br>{s}' for s in facts + parts_changed) + '</li>')
        digests = f'<p>Current fingerprint <code>{esc(unit["fingerprint"])}</code></p>'
        if receipt:
            digests += f'<p>Receipt fingerprint <code>{esc(receipt["fingerprint"])}</code></p>'
        state = unit["state"]
        parts.append(f'<article id="unit-{esc(key)}"><h3>{esc(unit["name"])} · <span class="{state}">{esc(state)}</span></h3>'
                     f'<p><code>{esc(unit["file"])}</code> · {recorded}</p>'
                     + ('<ul>' + ''.join(changes) + '</ul>' if changes else '') +
                     f'<details><summary>Review fingerprints</summary>{digests}</details></article>')
    return ''.join(parts)


def handoff(store, baseline=None):
    report = audit(store)
    before = audit(baseline) if baseline is not None else None
    comparison_html = comparison(before, report) if before is not None else ''
    audit_ids = f'<p>Saved edition <code>{digest(canonical(report))}</code></p>'
    if before is not None:
        audit_ids += f'<p>Earlier edition <code>{digest(canonical(before))}</code></p>'
    comparison_link = '<a href="#comparison">Edition changes</a>' if comparison_html else ''
    title = esc(report["title"])
    blocked = report["total"] - report["ready"]
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>{title} · PlateProof review handoff</title><style>{STYLE}</style></head>
<body><a class="skip" href="#main">Skip to handoff</a><header><div><strong>PlateProof</strong><span>Editorial handoff</span></div></header>
<main id="main"><h1>{title}</h1>
<div class="decision"><p><strong>{report['ready']} of {report['total']} question/profile pairs ready.</strong>
{blocked} awaiting review.</p><p>Decisions reflect recorded receipts in the saved edition.</p></div>
<nav aria-label="Report sections"><a href="#plan">Review plan</a>{comparison_link}<a href="#decisions">Question decisions</a>
<a href="#evidence">Artifact evidence</a></nav>
<section id="plan"><h2>Review plan</h2>{review_plan(report)}</section>{comparison_html}
<section id="decisions"><h2>Question decisions</h2>{question_decisions(report)}</section>
<section id="evidence"><h2>Artifact evidence</h2>{artifact_evidence(report)}</section>
<section><h2>Audit identifiers</h2><p>SHA-256 of each saved edition’s audit data.</p>{audit_ids}</section></main></body></html>
"""


def write_handoff(path, content):
    target = Path(path)
    if target.suffix.lower() != ".html":
        raise ValueError("Use an .html output file for the handoff")
    if not target.parent.is_dir():
        raise ValueError(f"Cannot write {target}: {target.parent} is missing or is not a directory")
    # A private staging directory lets the file inherit normal creation permissions.
    with TemporaryDirectory(dir=target.parent) as folder:
        stage = Path(folder) / "handoff.html"
        stage.write_bytes(content)
        try:
            mode = target.stat().st_mode
        except FileNotFoundError:
            pass
        else:
            stage.chmod(mode & 0o777)
        stage.replace(target)
