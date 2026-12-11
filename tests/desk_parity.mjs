// Check that the browser review desk and the Python CLI make identical decisions,
// then exercise the page the way a judge would. Requires Python and Playwright:
//   python tests/desk_expected.py expected.json
//   node tests/desk_parity.mjs expected.json [screenshot.png]
import { spawn } from "node:child_process";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const { chromium } = createRequire(import.meta.url)("playwright");
const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const [expectedPath, screenshot] = process.argv.slice(2);
const { scenarios, comparisons, planner, extra_editions: extra } = JSON.parse(readFileSync(expectedPath, "utf8"));

// Same canonical form as the receipt fingerprint: sorted keys, no whitespace.
const canonical = (v) => Array.isArray(v) ? `[${v.map(canonical).join(",")}]`
  : v && typeof v === "object" ? `{${Object.keys(v).sort().map((k) => `${JSON.stringify(k)}:${canonical(v[k])}`).join(",")}}`
  : JSON.stringify(v);

const port = 8000 + Math.floor(Math.random() * 1000);
const server = spawn(process.env.PYTHON || "python3",
  ["-m", "http.server", String(port), "--bind", "127.0.0.1", "--directory", resolve(ROOT, "docs")], { stdio: "ignore" });
const failures = [];
const check = (ok, message) => { if (!ok) failures.push(message); };
let browser;
try {
  const url = `http://127.0.0.1:${port}/desk/`;
  for (let i = 0; i < 50; i++) {
    try { if ((await fetch(url)).ok) break; } catch { /* Server is starting. */ }
    await new Promise((r) => setTimeout(r, 100));
  }
  browser = await chromium.launch();
  const page = await browser.newPage({ deviceScaleFactor: screenshot ? 2 : 1, viewport: { width: 1200, height: 900 } });
  const problems = [];
  page.on("console", (m) => { if (m.type() === "error" || m.type() === "warning") problems.push(m.text()); });
  page.on("pageerror", (e) => problems.push(e.message));
  await page.goto(url);
  await page.waitForSelector("body[data-ready]", { timeout: 60000 });
  check(await page.getAttribute("body", "data-ready") === "true", `Desk did not start: ${await page.textContent("#status")}`);

  // 1. Every decision, computed by the page's own engine module.
  const actual = await page.evaluate(async ({ cases, comparisons, planner, extra }) => {
    const engine = await import("./engine.js");
    const relate = await engine.openEngine(new URL("./", location.href));
    const editions = {};
    for (const name of ["baseline", "revised"]) {
      editions[name] = engine.loadEdition(relate, await (await fetch(`editions/${name}.json`)).json());
    }
    for (const [name, doc] of Object.entries(extra)) editions[name] = engine.loadEdition(relate, doc);
    const results = [];
    for (const { edition, options } of cases) {
      try {
        results.push({ report: await engine.audit(editions[edition], { assume: options.assume ?? [],
          source: options.source ?? null, second: options.second ?? null, includeSources: !!options.include_sources }) });
      } catch (error) {
        results.push({ error: error.message });
      }
    }
    const compared = [];
    for (const { before, after } of comparisons) {
      compared.push(engine.compareReports(await engine.audit(editions[before]), await engine.audit(editions[after])));
    }
    const plans = planner.map(({ needs }) => engine.minimumReviews(needs));
    return { results, compared, plans };
  }, { cases: scenarios.map(({ edition, options }) => ({ edition, options })), comparisons, planner, extra });
  scenarios.forEach((s, i) => check(canonical(actual.results[i]) === canonical(s.expected),
    `Mismatch for ${s.edition} ${JSON.stringify(s.options)}:\n  python  ${canonical(s.expected).slice(0, 400)}\n  browser ${canonical(actual.results[i]).slice(0, 400)}`));
  comparisons.forEach((c, i) => check(canonical(actual.compared[i]) === canonical(c.expected),
    `Edition comparison ${c.before} -> ${c.after} differs from Python`));
  planner.forEach((p, i) => check(canonical(actual.plans[i]) === canonical(p.expected),
    `Review plan ${i} differs: python ${canonical(p.expected)} browser ${canonical(actual.plans[i])}`));

  // 2. The interface a judge sees.
  const metric = async () => (await page.textContent(".metric b")).trim();
  check(await metric() === "2 / 6", `Revised edition shows ${await metric()}`);
  check(!/\b(null|undefined|NaN)\b/.test(await page.textContent("#app")), "Empty values leaked into the page");
  await page.getByRole("button", { name: "Before revision" }).click();
  check(await metric() === "6 / 6", `Baseline edition shows ${await metric()}`);
  await page.selectOption("#source", "measurements");
  await page.getByRole("button", { name: "Check access after edit" }).click();
  await page.waitForSelector("#rehearsal-heading");
  check((await page.textContent("#source-change")).includes("2 of 6 pairs would stay ready"), "Measurement rehearsal summary");
  check(await page.evaluate(() => document.activeElement?.id) === "rehearsal-heading", "Focus did not move to the rehearsal result");
  check(page.url().includes("source=measurements"), "Rehearsal is not in the shareable URL");
  await page.goto(`${url}?edition=baseline&source=spoken&second=area-note`);
  await page.waitForSelector("body[data-ready=true]");
  check((await page.textContent("#source-change")).includes("only when edited together"), "Paired edit is not identified");
  await page.getByRole("button", { name: "After revision" }).click();
  await page.check("input[value=plate]");
  await page.check("input[value=spoken]");
  await page.getByRole("button", { name: "Preview impact" }).click();
  check(await metric() === "6 / 6", `Preview of both shared reviews shows ${await metric()}`);
  await page.getByRole("button", { name: "Clear preview" }).click();
  check(await metric() === "2 / 6", "Clearing the preview did not restore the saved result");
  check((await page.textContent("#since-heading")) === "Since the earlier edition", "Edition comparison is missing");
  await page.getByRole("button", { name: "Run query" }).click();
  await page.waitForSelector("#query-result table");
  check((await page.textContent("#query-result p")).startsWith("9 rows"), "Default Cypher example");
  await page.fill("#cypher", "CREATE (:Asset {id: 'x'})");
  await page.getByRole("button", { name: "Run query" }).click();
  await page.waitForSelector("#query-result .error");
  await page.fill("#cypher", "MATCH (a:Asset {id: 'x'}) RETURN count(a) AS n");
  await page.getByRole("button", { name: "Run query" }).click();
  await page.waitForFunction(() => document.querySelector("#query-result td")?.textContent === "0");
  await page.fill("#cypher", "UNWIND range(1, 1000000000) AS i RETURN count(i) AS n");
  await page.getByRole("button", { name: "Run query" }).click();
  await page.waitForSelector("#query-result .error", { timeout: 15000 });
  await page.fill("#cypher", "RETURN 1 AS still_running");
  await page.getByRole("button", { name: "Run query" }).click();
  await page.waitForFunction(() => document.querySelector("#query-result td")?.textContent === "1");
  check(!problems.length, `Browser console reported: ${problems.join(" | ")}`);
  if (screenshot) {
    await page.goto(`${url}?edition=baseline&source=spoken&second=area-note`);
    await page.waitForSelector("body[data-ready=true]");
    await page.locator("#source-change").screenshot({ path: screenshot });
  }
  console.log(`Compared ${scenarios.length} audits, previews and rehearsals, ${comparisons.length} edition comparisons `
    + `and ${planner.length} review-planning problems with Python: ${failures.length ? `${failures.length} failures` : "all identical"}.`);
} catch (error) {
  failures.push(error.stack || String(error));
} finally {
  await browser?.close();
  server.kill();
}
if (failures.length) {
  console.error(failures.join("\n"));
  process.exit(1);
}
