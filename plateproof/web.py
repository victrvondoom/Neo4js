"""A keyboard-accessible, read-only desk over two local Relate snapshots."""
from functools import partial
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlsplit

from .audit import audit
from .handoff import handoff

STYLE = """
:root{color-scheme:light;--ink:#172f2a;--paper:#f5f4ec;--line:#c4c9bb;--green:#175c49;--rust:#8b3520}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font:17px/1.5 'Atkinson Hyperlegible Next','Segoe UI',sans-serif}
header{background:#173c34;color:white;border-bottom:4px solid #acc498}header div,main{max-width:1120px;margin:auto;padding:18px 4%}
header div{display:flex;align-items:center;gap:16px}header strong{font:700 21px Georgia,serif}header span{border-left:1px solid #89a497;padding-left:16px;color:#e0e9dd;font-size:15px}
main{padding-top:26px;padding-bottom:80px}.skip{position:absolute;left:-9999px}.skip:focus{left:8px;top:5px;color:black;background:white;padding:5px}
h1,h2,h3,p{margin:0}h1{font:normal clamp(36px,5vw,65px)/1.14 Georgia,serif;letter-spacing:-.04em;margin:12px 0}
h2{font:normal 31px/1.3 Georgia,serif;margin:26px 0 12px}h3{font-size:17px}
section{scroll-margin-top:14px}.switch{display:flex;flex-wrap:wrap;gap:8px}a{color:var(--green)}.switch a,button{border:1px solid #8f9e8d;border-radius:4px;padding:7px 13px;text-decoration:none;font-weight:650;font-size:15px}
.switch a[aria-current=page],button{background:var(--green);border-color:var(--green);color:white}button{cursor:pointer}
.metrics{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:0;margin:23px 0 12px;background:#e6ecde;border:1px solid var(--line);border-top:3px solid var(--green)}
.metric{padding:14px 18px;border-right:1px solid var(--line)}.metric:last-child{border:0}.metric b{display:block;font:normal 39px/1.15 Georgia,serif}.metric span{font-size:15px}
table{border-collapse:collapse;width:100%}caption{text-align:left}th,td{text-align:left;padding:9px 8px;border-bottom:1px solid var(--line)}
thead{background:#e9ebe2}th{font-size:15px}td:first-child{font-weight:600}.ready,.blocked{font-weight:700}.ready{color:#215d42}.blocked{color:var(--rust)}
.layout{display:grid;grid-template-columns:minmax(0,1.65fr) minmax(260px,1fr);gap:24px}.plan{background:#fffef8;border:1px solid var(--line);padding:17px;margin-top:28px;align-self:start}.plan h2{margin:0 0 8px}.plan ul{padding-left:22px;margin:10px 0}
details{background:#fffcf5;border:1px solid var(--line);margin:8px 0;padding:9px 13px}summary{cursor:pointer;font-weight:650}code{overflow-wrap:anywhere;font-size:.86em}
:focus-visible{outline:3px solid #316cba;outline-offset:3px}fieldset{margin:12px 0;border:1px solid var(--line);padding:12px 16px}
label{display:inline-block;padding:5px 11px 5px 0}input{width:18px;height:18px;vertical-align:middle}.sub{color:#43574e}.notice{margin-top:12px;color:var(--rust);font-weight:650}
.change{border-top:3px solid var(--green);background:#fffef8;padding:0 clamp(12px,3vw,28px) 20px;margin:28px 0}
.change h2{padding-top:16px;margin-top:0}.change form{margin:12px 0 18px;display:flex;align-items:center;gap:8px;flex-wrap:wrap}.change label{font-weight:650}
select{max-width:100%;padding:7px;border:1px solid #8f9e8d;border-radius:4px;font:inherit;color:var(--ink);background:white}
.change-table{margin:16px 0;overflow-x:auto}.change caption{font-weight:650;padding:5px 0}.change details{background:var(--paper)}
@media(max-width:760px){.layout{display:block}.metric{padding:10px 8px}.metric b{font-size:29px}td,th{padding:8px 4px;font-size:14px}.metrics{margin-top:15px}.plan{margin-top:16px}}
"""


def change_panel(report, edition):
    def label(key):
        return escape(report["sources"][key])
    simulation = report.get("rehearsal", {})
    def asset_options(selected):
        values = []
        for key in sorted(report["sources"], key=lambda k: report["sources"][k].casefold()):
            state = " selected" if key == selected else ""
            values.append(f'<option value="{escape(key, quote=True)}"{state}>{label(key)}</option>')
        return "".join(values)
    sources = simulation.get("sources", [])
    second = sources[1] if len(sources) == 2 else None
    panel = (f'<section class="change" id="source-change" aria-labelledby="change-heading">'
             '<h2 id="change-heading">Rehearse a source change</h2>'
             '<p>Check whether editing one or two files in the same revision would remove a learner’s last reviewed option.</p>'
             f'<form method="get" action="/#source-change"><input type="hidden" name="edition" value="{edition}">'
             '<label for="source">Workbook asset</label><select id="source" name="source">'
             + asset_options(simulation.get("source")) + '</select> '
             '<label for="second">Second asset (optional)</label><select id="second" name="second">'
             '<option value="">None</option>' + asset_options(second) + '</select> '
             '<button>Check access after edit</button></form>')
    if not simulation:
        return panel + '</section>'
    outcomes = {"newly_blocked": "Would lose access", "fallback_available": "Alternative still ready",
                "already_blocked": "Already awaiting review", "unchanged": "Ready as before"}
    rows = []
    def bundles(options):
        return " or ".join(" + ".join(label(k) for k in option) for option in options)
    for row in simulation["pairs"]:
        status = outcomes[row["outcome"]]
        if row["combined_only"]:
            status += " only when edited together"
        css = "ready" if row["surviving"] else "blocked"
        lost = bundles(row["lost"]) or "None"
        surviving = bundles(row["surviving"]) or "None"
        rows.append(f'<tr><th scope="row">{escape(row["question"])} · {escape(row["profile"])}</th>'
                    f'<td class="{css}">{status}</td><td>{lost}</td><td>{surviving}</td></tr>')
    paths = [f'<li>{" → ".join(label(k) for k in path)}</li>' for paths in simulation["paths_by_source"].values()
             for path in paths.values()]
    proof = ('<details><summary>Trace dependent review units</summary><ul>' + ''.join(paths)
             + '</ul></details>') if paths else '<p>No review unit depends on this asset.</p>'
    plan = simulation["plan_after"]
    if not plan["exact"]:
        recovery = f'Exact planning exceeds the {plan["limit"]}-unit limit.'
    elif plan["size"]:
        noun = "artifact" if plan["size"] == 1 else "artifacts"
        choices = ", ".join(label(k) for k in plan["choices"][0])
        recovery = f'Correct and re-review {plan["size"]} {noun} to restore full coverage. One minimum plan uses {choices}.'
        if plan["count"] > 1:
            recovery += f' There are {plan["count"]} equally small plans.'
    else:
        recovery = 'Every pair would still have a reviewed option.'
    return (panel + f'<h3>After editing {" and ".join(label(k) for k in sources)}</h3>'
            f'<p><strong>{simulation["ready_after"]} of {report["total"]}</strong> pairs would stay ready. '
            f'{simulation["newly_blocked"]} would lose access. '
            f'{simulation["fallback_available"]} would rely on a remaining alternative.</p>'
            '<div class="change-table"><table><caption>Predicted access by question and profile</caption>'
            '<thead><tr><th scope="col">Question and profile</th><th scope="col">After edit</th>'
            '<th scope="col">Lost options</th><th scope="col">Still reviewed</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div><h3>Review work after these edits</h3><p>{recovery}</p>{proof}'
            f'<a href="/?edition={edition}#source-change">Clear source change</a></section>')


def page(report, current, compare):
    esc = lambda value: escape(str(value), quote=True)
    def unitname(key):
        return esc(report["units"][key]["name"])
    controls = ""
    if compare:
        for mode, label in (("baseline", "Before revision"), ("revised", "After revision")):
            chosen = ' aria-current="page"' if mode == current else ""
            controls += f'<a href="/?edition={mode}"{chosen}>{label}</a>'
    rows = []
    for n in report["needs"]:
        status = "Ready" if n["state"] == "ready" else "Review needed"
        rows.append(f'<tr><th scope="row">{esc(n["question"])} · {esc(n["title"])}</th>'
                    f'<td>{esc(n["profile"])}</td><td class="{n["state"]}">{status}</td></tr>')
    plan = report["plan"]
    if not plan["exact"]:
        advice = f'Above the exact planning limit of {plan["limit"]} pending units. Individual review paths are available below.'
    elif not plan["size"]:
        advice = "Every declared access profile has a current review path."
    else:
        advice = "<p>Correct and review these shared artifacts to cover every blocked pair.</p><ul>" + "".join(
            f'<li><a href="#unit-{esc(key)}">{unitname(key)}</a></li>' for key in plan["choices"][0]) + "</ul>"
        if plan["count"] > 1:
            advice += f'<p>{plan["count"]} equally small plans. The first is shown.</p>'
    review_boxes, traces = [], []
    for key, unit in report["units"].items():
        if unit["state"] != "current":
            checked = " checked" if key in report["assumed"] else ""
            review_boxes.append(f'<label><input name="assume" type="checkbox" value="{esc(key)}"{checked}> {unitname(key)}</label>')
        changes = []
        for change in unit["changes"]:
            old = (change["before"] or {}).get("hash", "absent")
            new = (change["after"] or {}).get("hash", "absent")
            facts = "".join(f'<strong>{esc(f["label"])}: {esc(f["before"])} → {esc(f["after"])}</strong><br>' for f in change["facts"])
            changes.append(f'<li>{facts}Dependency path: <code>{esc(" → ".join(change["path"]))}</code><br>'
                           f'Previous hash <code>{esc(old[:16])}</code> · Current hash <code>{esc(new[:16])}</code></li>')
        receipt = unit.get("review")
        reviewer = f'Last reviewed by {esc(receipt["reviewer"])} on {esc(receipt["at"][:10])}.' if receipt else "No receipt recorded."
        routes = [f'{n["question"]} / {n["profile"]}' for n in report["needs"] if any(key in opt for opt in n["options"])]
        traces.append(f'<details id="unit-{esc(key)}"><summary>{unitname(key)} · {esc(unit["state"])}</summary>'
                      f'<p>{esc(unit["file"])}. {reviewer}</p><p>Used by {esc(", ".join(routes))}.</p>'
                      + ("<ul>" + "".join(changes) + "</ul>" if changes else "") + "</details>")
    preview = ""
    if review_boxes:
        preview = (f'<form method="get"><input type="hidden" name="edition" value="{current}"><fieldset>'
                   '<legend>Assume these reviews are complete</legend>' + "".join(review_boxes) +
                   '</fieldset><button>Preview impact</button></form>')
    simulated = ('<p class="notice" role="status">Preview only · ' +
                 ", ".join(unitname(k) for k in report["assumed"]) +
                 f' · <a href="/?edition={current}">Clear preview</a></p>') if report["assumed"] else ""
    minimum = plan["size"] if plan["exact"] else "—"
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>PlateProof · Edition review</title><style>{STYLE}</style></head>
<body><a class="skip" href="#main">Skip to edition</a><header><div><strong>PlateProof</strong><span>Accessible publishing</span></div></header>
<main id="main"><nav aria-label="Edition snapshot" class="switch">{controls}</nav><h1>{esc(report['title'])}</h1>
<p class="sub">Release review for tactile and screen-reader editions.</p>{simulated}
<div class="metrics"><div class="metric"><b>{report['ready']} / {report['total']}</b><span>Question/profile pairs ready</span></div>
<div class="metric"><b>{report['total']-report['ready']}</b><span>Pairs awaiting review</span></div>
<div class="metric"><b>{minimum}</b><span>Minimum distinct reviews</span></div></div>
<div class="layout"><section><h2>Question readiness</h2><table aria-label="Readiness by question and access profile">
<thead><tr><th>Question</th><th>Access profile</th><th>Decision</th></tr></thead><tbody>{''.join(rows)}</tbody></table></section>
<aside class="plan"><h2>Review plan</h2>{advice}
<p><a href="/handoff.html?edition={current}" download>Download saved edition handoff</a></p></aside></div>
{change_panel(report, current)}
<section><h2>Review evidence</h2><p class="sub">Open an artifact to trace its receipt and upstream changes.</p>{''.join(traces)}</section>
<section><h2>Preview a review</h2>{preview or '<p>There are no outstanding reviews.</p>'}</section></main></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def __init__(self, *args, store, baseline, **kwargs):
        self.store, self.baseline = store, baseline
        super().__init__(*args, **kwargs)

    def do_GET(self):
        url = urlsplit(self.path)
        if len(self.path) > 4096:
            self.send_error(414)
            return
        if self.headers.get("Host") not in {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}:
            self.send_error(403)
            return
        if url.path not in ("/", "/audit.json", "/handoff.html"):
            self.send_error(404)
            return
        try:
            import json
            params = parse_qs(url.query, max_num_fields=128, keep_blank_values=url.path == "/handoff.html")
            edition = params.get("edition", ["revised"])[0]
            if edition not in ("revised", "baseline") or (edition == "baseline" and not self.baseline):
                raise ValueError("Unknown edition")
            source = params.get("source", [None])
            second = params.get("second", [None])
            if len(source) != 1 or len(second) != 1:
                raise ValueError("Choose one asset per selection")
            store = self.baseline if edition == "baseline" else self.store
            is_json = url.path == "/audit.json"
            download = url.path == "/handoff.html"
            if download:
                if {"assume", "source", "second"}.intersection(params):
                    raise ValueError("Export the saved edition without preview parameters")
                document = handoff(store, self.baseline if edition == "revised" else None)
            else:
                report = audit(store, params.get("assume", []), source=source[0], second=second[0], include_sources=not is_json)
                document = json.dumps(report, ensure_ascii=False) if is_json else page(report, edition, self.baseline)
            body = document.encode("utf-8")
        except ValueError as exc:
            self.send_error(400, str(exc))
            return
        self.send_response(200)
        self.send_header("Content-Type", ("application/json" if is_json else "text/html") + "; charset=utf-8")
        if download:
            self.send_header("Content-Disposition", f'attachment; filename="plateproof-{edition}-handoff.html"')
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)


def serve(store, baseline, port):
    audit(store)
    if baseline:
        audit(baseline)
    with HTTPServer(("127.0.0.1", port), partial(Handler, store=store, baseline=baseline)) as server:
        print(f"Review desk: http://127.0.0.1:{server.server_port}", flush=True)
        server.serve_forever()
