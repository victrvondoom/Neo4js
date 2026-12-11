// The browser review desk: the same edition decisions as `python -m plateproof serve`,
// computed by Relate's WebAssembly engine inside this tab. Nothing is uploaded.
import { ENGINE_VERSION, audit, compareReports, loadEdition, openEngine } from "./engine.js";

const BASE = new URL(".", import.meta.url);
const REPOSITORY = "https://github.com/victrvondoom/Neo4js";
const EDITIONS = { baseline: "Before revision", revised: "After revision" };
const OUTCOMES = { newly_blocked: "Would lose access", fallback_available: "Alternative still ready",
                   already_blocked: "Already awaiting review", unchanged: "Ready as before" };
const PRESETS = [
  ["Trace each question to its adaptations and their sources",
   "MATCH (q:Question)-[:REQUIRES]->(n:Need)-[:ACCEPTS]->(:Option)-[:USES]->(a:Asset)-[:DERIVED_FROM]->(d:Asset)\n"
   + "RETURN q.id AS question, n.profile AS profile, a.id AS adaptation, d.id AS source\nORDER BY question, profile"],
  ["List the accepted options for each access profile",
   "MATCH (q:Question)-[:REQUIRES]->(n:Need)-[:ACCEPTS]->(o:Option)-[:USES]->(a:Asset)\n"
   + "WITH q, n, o, collect(a.id) AS bundle\nRETURN q.id AS question, n.profile AS profile, collect(bundle) AS accepted_options\n"
   + "ORDER BY question, profile"],
  ["Find every artifact downstream of the measurements",
   "MATCH p = (a:Asset)-[:DERIVED_FROM*1..]->(:Asset {id: 'measurements'})\nRETURN a.id AS artifact, length(p) AS hops\nORDER BY hops, artifact"],
  ["Show review receipts",
   "MATCH (r:Review)-[:CHECKED]->(a:Asset)\nRETURN a.id AS artifact, r.reviewer AS reviewer, r.at AS reviewed_at,\n"
   + "       substring(r.fingerprint, 0, 12) AS fingerprint\nORDER BY artifact"],
  ["Count nodes by label", "MATCH (n) RETURN labels(n)[0] AS label, count(*) AS nodes ORDER BY label"],
];

const editions = {};
const state = readLocation();

function readLocation() {
  const params = new URLSearchParams(location.search);
  return { edition: params.get("edition") === "baseline" ? "baseline" : "revised",
           assume: params.getAll("assume"), source: params.get("source") || "", second: params.get("second") || "" };
}

function writeLocation() {
  const params = new URLSearchParams({ edition: state.edition });
  for (const key of state.assume) params.append("assume", key);
  if (state.source) params.set("source", state.source);
  if (state.second) params.set("second", state.second);
  history.replaceState(null, "", `?${params}${location.hash}`);
}

function h(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value == null || value === false) continue;
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key === "class") node.className = value;
    else node.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat(Infinity)) {
    if (child != null && child !== false) node.append(child instanceof Node ? child : String(child));
  }
  return node;
}

const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;
const unitName = (report, key) => report.sources?.[key] ?? report.units[key]?.name ?? key;
const bundles = (report, options) => options.map((o) => o.map((k) => unitName(report, k)).join(" + ")).join(" or ");

function focusHeading(id) {
  const target = document.getElementById(id);
  if (target) {
    target.focus({ preventScroll: false });
    target.scrollIntoView({ block: "start" });
  }
}

async function render(focus) {
  const edition = editions[state.edition];
  let report;
  try {
    report = await audit(edition, { assume: state.assume, source: state.source || null,
                                    second: state.second || null, includeSources: true });
  } catch (error) {
    state.assume = [];
    state.source = state.second = "";
    report = await audit(edition, { includeSources: true });
    announce(`That link could not be applied: ${error.message}. Showing the saved edition.`);
  }
  writeLocation();
  const app = document.getElementById("app");
  app.replaceChildren(...[
    editionSwitch(),
    h("h1", {}, report.title),
    h("p", { class: "sub" }, "Release review for tactile and screen-reader editions."),
    report.assumed.length ? h("p", { class: "notice", role: "status" }, "Preview only · ",
      report.assumed.map((k) => unitName(report, k)).join(", "), " · ",
      h("button", { type: "button", class: "link", onclick: () => update({ assume: [] }, "preview-heading") }, "Clear preview")) : null,
    metrics(report),
    h("div", { class: "layout" }, readiness(report), plan(report)),
    await sinceBaseline(),
    changePanel(report),
    evidencePanel(report),
    previewPanel(report),
  ].filter(Boolean));
  document.getElementById("console-edition").textContent = EDITIONS[state.edition];
  if (focus) focusHeading(focus);
}

function update(changes, focus) {
  Object.assign(state, changes);
  return render(focus);
}

function editionSwitch() {
  return h("nav", { "aria-label": "Edition snapshot", class: "switch" },
    Object.entries(EDITIONS).map(([key, label]) => h("button", {
      type: "button", "aria-pressed": String(key === state.edition),
      onclick: () => update({ edition: key, assume: [], source: "", second: "" }) }, label)));
}

function metrics(report) {
  const minimum = report.plan.exact ? report.plan.size : "—";
  return h("div", { class: "metrics" },
    h("div", { class: "metric" }, h("b", {}, `${report.ready} / ${report.total}`), h("span", {}, "Question/profile pairs ready")),
    h("div", { class: "metric" }, h("b", {}, report.total - report.ready), h("span", {}, "Pairs awaiting review")),
    h("div", { class: "metric" }, h("b", {}, minimum), h("span", {}, "Minimum distinct reviews")));
}

function readiness(report) {
  return h("section", {}, h("h2", {}, "Question readiness"),
    h("table", { "aria-label": "Readiness by question and access profile" },
      h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Question"), h("th", { scope: "col" }, "Access profile"),
                       h("th", { scope: "col" }, "Decision"), h("th", { scope: "col" }, "Reviewed options"))),
      h("tbody", {}, report.needs.map((n) => h("tr", {},
        h("th", { scope: "row" }, `${n.question} · ${n.title}`), h("td", {}, n.profile),
        h("td", { class: n.state }, n.state === "ready" ? "Ready" : "Review needed"),
        h("td", {}, bundles(report, n.options.filter((_, i) => !n.missing[i].length)) || "None"))))));
}

function plan(report) {
  const p = report.plan;
  let advice;
  if (!p.exact) advice = h("p", {}, `Above the exact planning limit of ${p.limit} pending units. Individual review paths are available below.`);
  else if (!p.size) advice = h("p", {}, "Every declared access profile has a current review path.");
  else {
    advice = [h("p", {}, "Correct and review these shared artifacts to cover every blocked pair."),
      h("ul", {}, p.choices[0].map((k) => h("li", {}, h("a", { href: `#unit-${k}` }, unitName(report, k))))),
      p.count > 1 ? h("p", {}, `${p.count} equally small plans. The first is shown.`) : null];
  }
  return h("aside", { class: "plan", "aria-labelledby": "plan-heading" }, h("h2", { id: "plan-heading" }, "Review plan"), advice,
    h("p", { class: "sub" }, "A reviewer still checks the adapted content. The plan counts distinct review units for this saved edition."));
}

async function sinceBaseline() {
  if (state.edition !== "revised") return null;
  const comparison = compareReports(await audit(editions.baseline), await audit(editions.revised));
  if (!comparison.route_changes.length) return null;
  const routes = (options) => options.map((o) => o.join(" + ")).join(" or ") || "None";
  return h("section", { "aria-labelledby": "since-heading" }, h("h2", { id: "since-heading" }, "Since the earlier edition"),
    h("p", {}, `Readiness moved from ${comparison.before.ready} of ${comparison.before.total} to `
      + `${comparison.after.ready} of ${comparison.after.total} pairs. `
      + `${plural(comparison.route_changes.length, "pair", "pairs")} lost or gained a reviewed option.`),
    h("div", { class: "change-table" }, h("table", {},
      h("caption", {}, "Reviewed options compared with the earlier saved edition"),
      h("thead", {}, h("tr", {}, ["Question and profile", "Before", "After", "Lost options", "Still reviewed"]
        .map((t) => h("th", { scope: "col" }, t)))),
      h("tbody", {}, comparison.route_changes.map((c) => h("tr", {},
        h("th", { scope: "row" }, `${c.question} · ${c.profile}`), h("td", { class: c.before }, c.before),
        h("td", { class: c.after }, c.after), h("td", {}, routes(c.lost)), h("td", {}, routes(c.retained))))))));
}

function assetSelect(id, report, selected, empty) {
  const keys = Object.keys(report.sources).sort((a, b) => report.sources[a].localeCompare(report.sources[b]));
  return h("select", { id, name: id },
    h("option", { value: "" }, empty),
    keys.map((k) => h("option", { value: k, selected: k === selected }, report.sources[k])));
}

function changePanel(report) {
  const form = h("form", { onsubmit: (event) => {
    event.preventDefault();
    const source = form.elements.source.value, second = form.elements.second.value;
    if (!source && !second) return announce("Choose a workbook asset to rehearse.");
    if (source === second) return announce("Choose two different source assets.");
    update({ source: source || second, second: source ? second : "", assume: [] }, "rehearsal-heading");
  } },
    h("label", { for: "source" }, "Workbook asset"), assetSelect("source", report, state.source, "Choose an asset"),
    h("label", { for: "second" }, "Second asset (optional)"), assetSelect("second", report, state.second, "None"),
    h("button", {}, "Check access after edit"));
  const panel = h("section", { class: "change", id: "source-change", "aria-labelledby": "change-heading" },
    h("h2", { id: "change-heading" }, "Rehearse a source change"),
    h("p", {}, "Check whether editing one or two files in the same revision would remove a learner’s last reviewed option."),
    form);
  const simulation = report.rehearsal;
  if (!simulation) return panel;
  const sources = simulation.sources.map((k) => unitName(report, k)).join(" and ");
  const p = simulation.plan_after;
  let recovery = "Every pair would still have a reviewed option.";
  if (!p.exact) recovery = `Exact planning exceeds the ${p.limit}-unit limit.`;
  else if (p.size) {
    recovery = `Correct and re-review ${plural(p.size, "artifact", "artifacts")} to restore full coverage. `
      + `One minimum plan uses ${p.choices[0].map((k) => unitName(report, k)).join(", ")}.`
      + (p.count > 1 ? ` There are ${p.count} equally small plans.` : "");
  }
  const traces = Object.values(simulation.paths_by_source).flatMap((paths) => Object.values(paths))
    .map((path) => h("li", {}, path.map((k) => unitName(report, k)).join(" → ")));
  panel.append(
    h("h3", { id: "rehearsal-heading", tabindex: "-1" }, `After editing ${sources}`),
    h("p", { role: "status" }, h("strong", {}, `${simulation.ready_after} of ${report.total}`),
      ` pairs would stay ready. ${simulation.newly_blocked} would lose access. `
      + `${simulation.fallback_available} would rely on a remaining alternative.`),
    h("div", { class: "change-table" }, h("table", {},
      h("caption", {}, "Predicted access by question and profile"),
      h("thead", {}, h("tr", {}, ["Question and profile", "After edit", "Lost options", "Still reviewed"]
        .map((t) => h("th", { scope: "col" }, t)))),
      h("tbody", {}, simulation.pairs.map((row) => h("tr", {},
        h("th", { scope: "row" }, `${row.question} · ${row.profile}`),
        h("td", { class: row.surviving.length ? "ready" : "blocked" },
          OUTCOMES[row.outcome] + (row.combined_only ? " only when edited together" : "")),
        h("td", {}, bundles(report, row.lost) || "None"), h("td", {}, bundles(report, row.surviving) || "None")))))),
    h("h3", {}, "Review work after these edits"), h("p", {}, recovery),
    traces.length ? h("details", {}, h("summary", {}, "Trace dependent review units"), h("ul", {}, traces))
      : h("p", {}, "No review unit depends on this asset."),
    h("p", {}, "The rehearsal assumes the selected files’ bytes change while the declared dependency graph stays fixed."),
    h("button", { type: "button", class: "secondary", onclick: () => update({ source: "", second: "" }, "change-heading") },
      "Clear source change"));
  return panel;
}

function evidencePanel(report) {
  const units = Object.keys(report.units).sort();
  return h("section", { "aria-labelledby": "evidence-heading" }, h("h2", { id: "evidence-heading" }, "Review evidence"),
    h("p", { class: "sub" }, "Open an artifact to trace its receipt and upstream changes."),
    units.map((key) => {
      const unit = report.units[key];
      const receipt = unit.review;
      const routes = report.needs.filter((n) => n.options.some((o) => o.includes(key))).map((n) => `${n.question} / ${n.profile}`);
      return h("details", { id: `unit-${key}` }, h("summary", {}, `${unit.name} · ${unit.state}`),
        h("p", {}, `${unit.file}. `, receipt ? `Last reviewed by ${receipt.reviewer} on ${receipt.at.slice(0, 10)}.` : "No receipt recorded."),
        h("p", {}, `Used by ${routes.join(", ")}.`),
        h("p", {}, "Current fingerprint ", h("code", {}, unit.fingerprint.slice(0, 16)),
          receipt ? [" · Receipt fingerprint ", h("code", {}, receipt.fingerprint.slice(0, 16))] : null),
        unit.changes.length ? h("ul", {}, unit.changes.map((change) => h("li", {},
          change.facts.map((f) => [h("strong", {}, `${f.label}: ${f.before} → ${f.after}`), h("br")]),
          "Dependency path: ", h("code", {}, change.path.join(" → ")), h("br"),
          "Previous hash ", h("code", {}, (change.before?.hash ?? "absent").slice(0, 16)),
          " · Current hash ", h("code", {}, (change.after?.hash ?? "absent").slice(0, 16))))) : null);
    }));
}

function previewPanel(report) {
  const pending = Object.keys(report.units).sort().filter((k) => report.units[k].state !== "current");
  const section = h("section", { "aria-labelledby": "preview-heading" },
    h("h2", { id: "preview-heading", tabindex: "-1" }, "Preview a review"));
  if (!pending.length) {
    section.append(h("p", {}, "There are no outstanding reviews."));
    return section;
  }
  const form = h("form", { onsubmit: (event) => {
    event.preventDefault();
    const assume = [...form.querySelectorAll("input:checked")].map((input) => input.value);
    update({ assume, source: "", second: "" }, "preview-heading");
  } },
    h("fieldset", {}, h("legend", {}, "Assume these reviews are complete"),
      pending.map((k) => h("label", {}, h("input", { type: "checkbox", name: "assume", value: k,
        checked: state.assume.includes(k) }), ` ${report.units[k].name}`))),
    h("button", {}, "Preview impact"));
  section.append(form);
  return section;
}

function announce(message) {
  document.getElementById("announcer").textContent = message;
}

function cell(value) {
  if (value === null || value === undefined) return "null";
  if (typeof value === "string") return value;
  return JSON.stringify(value, (_, v) => (typeof v === "bigint" ? v.toString() : v));
}

function setupConsole(parseEnvelope) {
  const select = document.getElementById("preset");
  const editor = document.getElementById("cypher");
  const output = document.getElementById("query-result");
  PRESETS.forEach(([label], i) => select.append(h("option", { value: String(i) }, label)));
  select.addEventListener("change", () => { editor.value = PRESETS[+select.value][1]; });
  editor.value = PRESETS[0][1];
  document.getElementById("console").addEventListener("submit", (event) => {
    event.preventDefault();
    const started = performance.now();
    let envelope;
    try {
      envelope = parseEnvelope(editions[state.edition].db.execute(editor.value, null, { readOnly: true }));
    } catch (error) {
      output.replaceChildren(h("p", { class: "error" }, `The engine stopped: ${error.message}. Reload the page to start it again.`));
      return;
    }
    const ms = (performance.now() - started).toFixed(1);
    if (envelope.error) {
      output.replaceChildren(h("p", { class: "error" }, "Relate returned an error"), h("pre", {}, cell(envelope.error)));
      return;
    }
    const rows = envelope.rows ?? [];
    const shown = rows.slice(0, 200);
    output.replaceChildren(
      h("p", {}, `${plural(rows.length, "row", "rows")} from ${EDITIONS[state.edition]} in ${ms} ms.`,
        rows.length > shown.length ? ` The first ${shown.length} are shown.` : ""),
      envelope.columns?.length ? h("div", { class: "change-table" }, h("table", {},
        h("thead", {}, h("tr", {}, envelope.columns.map((c) => h("th", { scope: "col" }, c)))),
        h("tbody", {}, shown.map((row) => h("tr", {}, envelope.columns.map((c) => h("td", {}, cell(row[c])))))))) : null);
  });
}

async function main() {
  const status = document.getElementById("status");
  try {
    const started = performance.now();
    const [engine, envelope] = await Promise.all([
      openEngine(BASE), import(new URL(`vendor/relate-wasm-${ENGINE_VERSION}/envelope.js`, BASE))]);
    for (const name of Object.keys(EDITIONS)) {
      const response = await fetch(new URL(`editions/${name}.json`, BASE));
      if (!response.ok) throw new Error(`Could not load ${name}.json (${response.status})`);
      editions[name] = loadEdition(engine, await response.json());
    }
    await render();
    if (location.hash) document.getElementById(decodeURIComponent(location.hash.slice(1)))?.scrollIntoView();
    const seconds = ((performance.now() - started) / 1000).toFixed(1);
    status.replaceChildren(`Relate ${ENGINE_VERSION} WebAssembly is running in this tab. It rebuilt both saved editions in ${seconds} s. `,
      ...Object.entries(EDITIONS).flatMap(([key, label]) => {
        const e = editions[key];
        return [h("span", {}, `${label}: ${e.counts.nodes} nodes, ${e.counts.links} relationships from `,
          h("code", {}, `data/${e.source.name}`), " · SHA-256 ", h("code", {}, e.source.sha256.slice(0, 12))), " "];
      }));
    setupConsole(envelope.parseEnvelope);
    document.getElementById("explore").hidden = false;
    document.body.dataset.ready = "true";
  } catch (error) {
    status.classList.add("error");
    status.replaceChildren(`The browser desk could not start: ${error.message}. `,
      h("a", { href: `${REPOSITORY}#try-it-in-two-commands` }, "Run the same decisions with the Python CLI"), ".");
    document.body.dataset.ready = "error";
  }
}

main();
