// PlateProof decisions in the browser.
// The Cypher text matches plateproof/store.py, and the decision code follows
// plateproof/model.py and plateproof/audit.py step by step. tests/desk_parity.mjs
// compares every audit, preview, rehearsal and edition comparison with Python.

export const ENGINE_VERSION = "1.6.0";
export const GRAPH_FORMAT = "plateproof-relate-graph";

export const ACCESS_QUERY = `
MATCH (q:Question)-[:REQUIRES]->(n:Need)-[:ACCEPTS]->(o:Option)-[:USES]->(a:Asset)
RETURN q.id AS question, q.title AS title, n.profile AS profile, o.id AS option, a.id AS asset
ORDER BY question, profile, option, asset
`;
export const DEPENDENCY_QUERY = `
MATCH (a:Asset)-[:DERIVED_FROM]->(up:Asset)
RETURN a.id AS asset, up.id AS upstream ORDER BY asset, upstream
`;
export const REVIEW_QUERY = `
MATCH (r:Review)-[:CHECKED]->(a:Asset)
RETURN a.id AS asset, r.reviewer AS reviewer, r.at AS at,
       r.fingerprint AS fingerprint, r.closure AS closure
`;

// Cypher cannot take labels or relationship types as parameters.
const NAME = /^[A-Za-z_][A-Za-z0-9_]*$/;

// Python orders strings by code point. JavaScript's default sort uses UTF-16 units.
export function byCodePoint(a, b) {
  const left = Array.from(a), right = Array.from(b);
  for (let i = 0; i < Math.min(left.length, right.length); i++) {
    const delta = left[i].codePointAt(0) - right[i].codePointAt(0);
    if (delta) return delta;
  }
  return left.length - right.length;
}

const own = (object, key) => (object && Object.hasOwn(object, key) ? object[key] : undefined);
const keyUnion = (...objects) => [...new Set(objects.flatMap((o) => Object.keys(o ?? {})))].sort(byCodePoint);

export async function openEngine(base) {
  const engine = await import(new URL(`vendor/relate-wasm-${ENGINE_VERSION}/relate.js`, base));
  await engine.default({ module_or_path: new URL(`vendor/relate-wasm-${ENGINE_VERSION}/relate_bg.wasm`, base) });
  return engine;
}

export function run(db, statement, params = null, { write = false } = {}) {
  const envelope = JSON.parse(db.execute(statement, params === null ? null : JSON.stringify(params),
                                         write ? null : { readOnly: true }));
  if (envelope.error) {
    throw new Error(typeof envelope.error === "string" ? envelope.error : JSON.stringify(envelope.error));
  }
  return envelope.rows;
}

/** Rebuild an exported store in an in-memory Relate graph inside one transaction. */
export function loadGraph(db, doc) {
  if (!doc || doc.format !== GRAPH_FORMAT || doc.version !== 1 || !Array.isArray(doc.nodes) || !Array.isArray(doc.links)) {
    throw new Error("Expected a PlateProof graph document, version 1");
  }
  if (doc.counts?.nodes !== doc.nodes.length || doc.counts?.links !== doc.links.length) {
    throw new Error("The graph document is incomplete");
  }
  const nodes = new Map(), links = new Map(), known = new Set();
  for (const node of doc.nodes) {
    const labels = node?.labels;
    if (!Number.isSafeInteger(node?.id) || known.has(node.id) || !Array.isArray(labels) || !labels.length
        || !labels.every((label) => typeof label === "string" && NAME.test(label))) {
      throw new Error("Invalid node in the graph document");
    }
    known.add(node.id);
    const key = labels.join(":");
    if (!nodes.has(key)) nodes.set(key, []);
    nodes.get(key).push({ key: node.id, properties: node.properties ?? {} });
  }
  for (const link of doc.links) {
    if (typeof link?.type !== "string" || !NAME.test(link.type) || !known.has(link.source) || !known.has(link.target)) {
      throw new Error("Invalid relationship in the graph document");
    }
    if (!links.has(link.type)) links.set(link.type, []);
    links.get(link.type).push({ source: link.source, target: link.target, properties: link.properties ?? {} });
  }
  db.begin();
  try {
    for (const [labels, rows] of nodes) {
      run(db, `UNWIND $rows AS row CREATE (n:${labels} {plateproof_key: row.key}) SET n += row.properties`,
          { rows }, { write: true });
    }
    for (const [type, rows] of links) {
      run(db, `UNWIND $rows AS row MATCH (a {plateproof_key: row.source}), (b {plateproof_key: row.target}) `
              + `CREATE (a)-[r:${type}]->(b) SET r += row.properties`, { rows }, { write: true });
    }
    run(db, "MATCH (n) REMOVE n.plateproof_key", null, { write: true });
    db.commit();
  } catch (error) {
    try { db.rollback(); } catch { /* The original failure is the useful message. */ }
    throw error;
  }
  const [{ nodes: nodeCount }] = run(db, "MATCH (n) RETURN count(n) AS nodes");
  const [{ links: linkCount }] = run(db, "MATCH ()-[r]->() RETURN count(r) AS links");
  if (nodeCount !== doc.nodes.length || linkCount !== doc.links.length) {
    throw new Error("The rebuilt graph does not match the document");
  }
  return { nodes: nodeCount, links: linkCount };
}

/** The browser counterpart of plateproof.store.read. */
export function readEdition(db) {
  const editions = run(db, "MATCH (e:Edition) RETURN e.title AS title, e.schema AS schema");
  if (editions.length !== 1 || editions[0].schema !== 1) throw new Error("Expected a PlateProof edition store, schema 1");
  const assets = new Map();
  for (const r of run(db, "MATCH (a:Asset) RETURN a.id AS id, a.name AS name, a.file AS file, a.hash AS hash, a.facts AS facts")) {
    assets.set(r.id, { name: r.name, file: r.file, hash: r.hash, facts: JSON.parse(r.facts || "{}"), needs: [] });
  }
  for (const r of run(db, DEPENDENCY_QUERY)) assets.get(r.asset).needs.push(r.upstream);
  const reviews = new Map();
  for (const r of run(db, REVIEW_QUERY)) {
    if (!reviews.has(r.asset)) reviews.set(r.asset, []);
    reviews.get(r.asset).push({ ...r, closure: JSON.parse(r.closure) });
  }
  return { title: editions[0].title, assets, access: run(db, ACCESS_QUERY), reviews };
}

export function loadEdition(engine, doc) {
  const db = new engine.RelateDb();
  const counts = loadGraph(db, doc);
  db.setStatementTimeout(3000);
  return { db, counts, source: doc.source, ...readEdition(db) };
}

export function canonical(value) {
  if (Array.isArray(value)) return `[${value.map(canonical).join(",")}]`;
  if (value && typeof value === "object") {
    return `{${Object.keys(value).sort(byCodePoint).map((k) => `${JSON.stringify(k)}:${canonical(value[k])}`).join(",")}}`;
  }
  return JSON.stringify(value);
}

export async function digest(text) {
  const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return Array.from(new Uint8Array(hash), (b) => b.toString(16).padStart(2, "0")).join("");
}

export const fingerprint = (asset, closure) => digest(canonical({ schema: 1, asset, closure }));

/** Canonical closure. Including the edge lists makes dependency rewiring observable. */
export function evidence(asset, assets) {
  const found = new Map(), visiting = new Set();
  const visit = (key) => {
    if (visiting.has(key)) throw new Error(`Cyclic dependency at ${key}`);
    if (found.has(key)) return;
    if (!assets.has(key)) throw new Error(`Unknown asset ${key}`);
    visiting.add(key);
    const item = assets.get(key);
    for (const parent of item.needs) visit(parent);
    visiting.delete(key);
    const entry = { file: item.file, hash: item.hash, needs: item.needs };
    if (item.facts && Object.keys(item.facts).length) entry.facts = item.facts;
    found.set(key, entry);
  };
  visit(asset);
  return Object.fromEntries(found);
}

function trace(root, target, graph) {
  const todo = [[root, [root]]], seen = new Set([root]);
  while (todo.length) {
    const [key, path] = todo.shift();
    if (key === target) return path;
    for (const parent of own(own(graph, key), "needs") ?? []) {
      if (!seen.has(parent)) {
        seen.add(parent);
        todo.push([parent, [...path, parent]]);
      }
    }
  }
  return [];
}

// Python's datetime.fromisoformat compares instants to the microsecond.
function instant(text) {
  const m = /^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})(?::(\d{2})(?:[.,](\d{1,6}))?)?(Z|[+-]\d{2}:?\d{2}(?::?\d{2})?)$/.exec(text);
  if (!m) throw new Error(`Unsupported review time ${text}`);
  const [, y, mo, d, h, mi, s = "0", frac = "", zone] = m;
  const day = new Date(0);
  day.setUTCFullYear(+y, +mo - 1, +d);
  day.setUTCHours(+h, +mi, +s, 0);
  let micros = BigInt(day.getTime()) * 1000n + BigInt((frac + "000000").slice(0, 6));
  if (zone !== "Z") {
    const [hh, mm = "0", ss = "0"] = zone.slice(1).match(/\d{2}/g);
    const offset = BigInt((+hh * 3600 + +mm * 60 + +ss) * 1e6);
    micros += zone[0] === "+" ? -offset : offset;
  }
  return micros;
}

function laterReceipt(a, b) {
  const ta = instant(a.at), tb = instant(b.at);
  if (ta !== tb) return ta > tb;
  if (a.fingerprint !== b.fingerprint) return byCodePoint(a.fingerprint, b.fingerprint) > 0;
  return byCodePoint(a.reviewer, b.reviewer) > 0;
}

export async function assessAsset(key, assets, receipts) {
  const current = evidence(key, assets);
  const stamp = await fingerprint(key, current);
  const asset = assets.get(key);
  const result = { name: asset.name, file: asset.file, fingerprint: stamp, state: "unreviewed", changes: [] };
  if (!receipts.length) return result;
  let latest = receipts[0];
  for (const receipt of receipts.slice(1)) if (laterReceipt(receipt, latest)) latest = receipt;
  result.review = { reviewer: latest.reviewer, at: latest.at, fingerprint: latest.fingerprint };
  const previous = latest.closure;
  result.state = latest.fingerprint === stamp ? "current" : "stale";
  for (const part of keyUnion(previous, current)) {
    const before = own(previous, part) ?? null, after = own(current, part) ?? null;
    if (canonical(before) === canonical(after)) continue;
    const oldFacts = own(before, "facts") ?? {}, newFacts = own(after, "facts") ?? {};
    const facts = keyUnion(oldFacts, newFacts)
      .filter((field) => canonical(own(oldFacts, field) ?? null) !== canonical(own(newFacts, field) ?? null))
      .map((field) => ({ label: field, before: own(oldFacts, field) ?? null, after: own(newFacts, field) ?? null }));
    const path = trace(key, part, current);
    result.changes.push({ asset: part, path: path.length ? path : trace(key, part, previous), before, after, facts });
  }
  return result;
}

function popcount(x) {
  let count = 0;
  for (; x; x &= x - 1) count++;
  return count;
}

// Same order as itertools.combinations.
function* combinations(items, size) {
  if (size > items.length) return;
  const index = Array.from({ length: size }, (_, i) => i);
  while (true) {
    yield index.map((i) => items[i]);
    let i = size - 1;
    while (i >= 0 && index[i] === i + items.length - size) i--;
    if (i < 0) return;
    index[i]++;
    for (let j = i + 1; j < size; j++) index[j] = index[j - 1] + 1;
  }
}

/** Each need accepts any one bundle. A bundle requires all its review units. */
export function minimumReviews(needs, limit = 16) {
  const pending = needs.filter((row) => row.state === "blocked").map((row) => row.missing);
  const candidates = [...new Set(pending.flat(2))].sort(byCodePoint);
  if (candidates.length > limit) return { exact: false, size: null, choices: [], count: null, limit };
  const bit = new Map(candidates.map((key, i) => [key, 1 << i]));
  const mask = (keys, start = 0) => keys.reduce((m, k) => m | bit.get(k), start);
  // Ignore supersets within a need. Shared bundles across questions are checked once.
  const checks = new Map();
  for (const options of pending) {
    const bundles = [...new Set(options.map((bundle) => mask(bundle)))];
    const minimal = bundles.filter((m) => !bundles.some((other) => other !== m && (m & other) === other)).sort((a, b) => a - b);
    checks.set(minimal.join(","), minimal);
  }
  const groups = [...checks.values()];
  // A unit occurring in every accepted route is mandatory, so remove it from
  // the combinatorial search while preserving all equally small solutions.
  let mandatory = 0;
  for (const group of groups) mandatory |= group.reduce((common, option) => common & option);
  const optional = candidates.filter((key) => !(bit.get(key) & mandatory));
  for (let size = 0; size <= optional.length; size++) {
    const winners = [];
    let count = 0;
    for (const chosen of combinations(optional, size)) {
      const selected = mask(chosen, mandatory);
      if (groups.every((group) => group.some((option) => (selected & option) === option))) {
        count++;
        if (winners.length < 5) winners.push(candidates.filter((key) => selected & bit.get(key)));
      }
    }
    if (count) return { exact: true, size: size + popcount(mandatory), choices: winners, count, limit };
  }
  throw new Error("No review plan for the declared access options");
}

function compareTuples(a, b) {
  for (let i = 0; i < Math.min(a.length, b.length); i++) {
    const delta = byCodePoint(a[i], b[i]);
    if (delta) return delta;
  }
  return a.length - b.length;
}

/** Compare observed readiness and reviewed bundles, keyed by stable asset IDs. */
export function compareReports(before, after) {
  if (before.assumed?.length || after.assumed?.length) {
    throw new Error("Edition comparison requires saved reviews without preview assumptions");
  }
  // Option node IDs encode manifest position. Reordering equivalent options
  // or their members must not create a loss and gain in a handoff.
  const reviewed = (need) => new Set(need ? need.options.filter((_, i) => !need.missing[i].length)
    .map((option) => JSON.stringify([...option].sort(byCodePoint))) : []);
  const sortedRoutes = (routes) => [...routes].map((r) => JSON.parse(r)).sort(compareTuples);
  const index = (report) => new Map(report.needs.map((n) => [JSON.stringify([n.question, n.profile]), n]));
  const old = index(before), now = index(after);
  const keys = [...new Set([...old.keys(), ...now.keys()])].map((k) => JSON.parse(k)).sort(compareTuples);
  const changes = [], routeChanges = [];
  for (const [question, profile] of keys) {
    const previous = old.get(JSON.stringify([question, profile])), current = now.get(JSON.stringify([question, profile]));
    const pair = { question, profile, before: previous ? previous.state : "absent", after: current ? current.state : "absent" };
    const changedState = pair.before !== pair.after;
    if (changedState) changes.push(pair);
    const oldRoutes = reviewed(previous), newRoutes = reviewed(current);
    const same = oldRoutes.size === newRoutes.size && [...oldRoutes].every((r) => newRoutes.has(r));
    if (changedState || !same) {
      routeChanges.push({ ...pair,
        lost: sortedRoutes([...oldRoutes].filter((r) => !newRoutes.has(r))),
        gained: sortedRoutes([...newRoutes].filter((r) => !oldRoutes.has(r))),
        retained: sortedRoutes([...oldRoutes].filter((r) => newRoutes.has(r))) });
    }
  }
  return { before: { ready: before.ready, total: before.total }, after: { ready: after.ready, total: after.total },
           changes, route_changes: routeChanges, plan: after.plan };
}

function dependentPaths(source, downstream, states) {
  const towardSource = new Map([[source, null]]), queue = [source];
  while (queue.length) {
    const parent = queue.shift();
    for (const child of [...downstream.get(parent)].sort(byCodePoint)) {
      if (!towardSource.has(child)) {
        towardSource.set(child, parent);
        queue.push(child);
      }
    }
  }
  const paths = {};
  for (const unit of [...states.keys()].filter((k) => towardSource.has(k)).sort(byCodePoint)) {
    const path = [unit];
    while (path.at(-1) !== source) path.push(towardSource.get(path.at(-1)));
    paths[unit] = path;
  }
  return paths;
}

/** Compare reviewed routes before and after one edit or a pair of edits. */
export function rehearseChange(source, second, assets, needs, states) {
  const sources = second == null ? [source] : [source, second];
  if (sources.some((key) => !assets.has(key))) throw new Error("Unknown source asset");
  if (source === second) throw new Error("Choose two different source assets");
  const downstream = new Map([...assets.keys()].map((key) => [key, []]));
  for (const [key, asset] of assets) for (const parent of asset.needs) downstream.get(parent).push(key);
  const pathsBySource = Object.fromEntries(sources.map((key) => [key, dependentPaths(key, downstream, states)]));
  const affected = new Set(sources.flatMap((key) => Object.keys(pathsBySource[key])));
  const pairs = [], predicted = [];
  for (const row of needs) {
    const current = row.options.filter((_, i) => !row.missing[i].length);
    const lost = current.filter((option) => option.some((unit) => affected.has(unit)));
    const surviving = current.filter((option) => option.every((unit) => !affected.has(unit)));
    const outcome = !current.length ? "already_blocked" : !surviving.length ? "newly_blocked"
      : lost.length ? "fallback_available" : "unchanged";
    const combinedOnly = outcome === "newly_blocked" && sources.length === 2
      && Object.values(pathsBySource).every((paths) => current.some((option) => option.every((unit) => !Object.hasOwn(paths, unit))));
    const missing = row.options.map((option) => option.filter((k) => states.get(k).state !== "current" || affected.has(k)));
    predicted.push({ missing, state: surviving.length ? "ready" : "blocked" });
    pairs.push({ combined_only: combinedOnly, question: row.question, profile: row.profile, outcome, lost, surviving });
  }
  return { source, sources, paths: pathsBySource[source], paths_by_source: pathsBySource, pairs,
           plan_after: minimumReviews(predicted),
           ready_after: pairs.filter((row) => row.surviving.length).length,
           newly_blocked: pairs.filter((row) => row.outcome === "newly_blocked").length,
           fallback_available: pairs.filter((row) => row.outcome === "fallback_available").length };
}

async function unitStates(edition) {
  if (!edition.states) {
    const used = [...new Set(edition.access.map((r) => r.asset))].sort(byCodePoint);
    const states = new Map();
    for (const key of used) states.set(key, await assessAsset(key, edition.assets, edition.reviews.get(key) ?? []));
    edition.states = states;
  }
  return edition.states;
}

/** The browser counterpart of plateproof.audit.audit. */
export async function audit(edition, { assume = [], source = null, second = null, includeSources = false } = {}) {
  if (second != null && source == null) throw new Error("Choose a first source asset");
  if (source != null && assume.length) throw new Error("Choose a source change or a review preview per request");
  const states = await unitStates(edition);
  const assumed = new Set(assume);
  if (![...assumed].every((key) => states.has(key))) throw new Error("Unknown review unit in preview");
  const grouped = new Map();
  for (const r of edition.access) {
    const id = JSON.stringify([r.question, r.profile]);
    if (!grouped.has(id)) grouped.set(id, { question: r.question, title: r.title, profile: r.profile, options: new Map() });
    const options = grouped.get(id).options;
    if (!options.has(r.option)) options.set(r.option, []);
    options.get(r.option).push(r.asset);
  }
  const needs = [];
  for (const item of grouped.values()) {
    const options = [...item.options.values()];
    const missing = options.map((option) => option.filter((k) => states.get(k).state !== "current" && !assumed.has(k)));
    needs.push({ question: item.question, title: item.title, profile: item.profile, options, missing,
                 state: missing.some((m) => !m.length) ? "ready" : "blocked" });
  }
  const report = { title: edition.title, needs, units: Object.fromEntries(states), assumed: [...assumed].sort(byCodePoint),
                   ready: needs.filter((r) => r.state === "ready").length, total: needs.length, plan: minimumReviews(needs) };
  if (includeSources) {
    report.sources = Object.fromEntries([...edition.assets.keys()].sort(byCodePoint).map((k) => [k, edition.assets.get(k).name]));
  }
  if (source != null) report.rehearsal = rehearseChange(source, second, edition.assets, needs, states);
  return report;
}
