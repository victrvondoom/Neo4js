# PlateProof

An offline review desk for accessible workbooks. When a diagram changes, PlateProof tells an editor which questions still have a reviewed tactile or screen-reader version, shows the dependency that invalidated each receipt, and finds the smallest set of artifacts to correct and re-review.

[Watch the narrated 82-second demonstration](https://raw.githubusercontent.com/victrvondoom/Neo4js/main/demo/walkthrough.mp4) · [Read the transcript](demo/transcript.md) · [Open the captions](demo/walkthrough.vtt)

**Explore it without installing anything.** [Open the browser review desk](https://victrvondoom.github.io/Neo4js/desk/). The page loads Relate 1.6.0's WebAssembly engine and rebuilds both committed graphs in your tab. It then runs the same Cypher and reaches the same decisions as the CLI. A read-only Cypher console lets you query either snapshot. [Open the paired edit directly](https://victrvondoom.github.io/Neo4js/desk/?edition=baseline&source=spoken&second=area-note#source-change). Two individually safe edits remove Q1's last reviewed screen-reader description.

**Read a sample editorial handoff offline.** Download [review-handoff.html](demo/review-handoff.html) using GitHub’s **Download raw file** button and open it in a browser. It shows which four question/profile pairs lost their reviewed options, the two artifacts to correct, and the measurement behind the decision. The report opens without Python or a server.

## Try it in two commands

From the repository root, use Python 3.11 or newer with a supported Relate wheel. Python 3.12 and 3.13 on Linux were tested. The install needs internet access once. Both the CLI and review desk then run offline.

```sh
python -m pip install -r requirements.txt
python -m plateproof audit
```

The committed revised edition returns **2 of 6 question/profile pairs ready**. A change to the base of a triangle, from 8 cm to 12 cm, invalidates both access routes for two geometry questions. The independent arithmetic question keeps both routes. The exact plan identifies **two distinct review units**, the shared tactile master and spoken diagram.

```sh
python -m plateproof serve
```

Open [the local review desk](http://127.0.0.1:8765/). Choose **Before revision** and **After revision**. Expand **Tactile diagram master** under **Review evidence** to see the cell change, dependency path and fingerprints. In **Preview a review**, select the tactile master and then the spoken diagram. The ready count goes from 2 to 4 to 6. Clearing the preview restores the saved result. The page supports keyboard navigation, native form controls and text labels. The CLI and JSON expose the same decisions.

## Send a saved edition to another reviewer

Choose **Download saved edition handoff** in the local review desk. The single HTML file includes the review plan, the questions each task helps restore, the alternatives that still work, and evidence from the recorded reviews. Downloading from a preview always exports the saved decisions.

To generate the same report from the two committed snapshots, then verify the received copy, run:

```sh
python -m plateproof handoff data/revised.rl --baseline data/baseline.rl --out review-handoff.html
python -m plateproof handoff data/revised.rl --baseline data/baseline.rl --check review-handoff.html
```

Comparing two saved editions now shows lost, gained and retained reviewed options even if overall readiness holds steady. For example, if only the shared spoken diagram changes in the original workbook, **6 of 6 pairs still qualify**, but Q1 and Q2 each lose a reviewed option. Their individual descriptions keep the screen-reader routes open.

## Before changing a source file

An editor preparing the next workbook can see who would lose reviewed access before touching the artwork. Open **Before revision**, go to **Rehearse a source change**, choose **Triangle measurements**, and activate **Check access after edit**. Four question/profile pairs would lose their last reviewed option. Expand **Trace dependent review units** to follow the tactile master through the drawing back to the measurements.

Choose **Shared spoken diagram** instead. All six pairs would stay ready, but two would depend on their question-specific descriptions. The table names the lost and surviving options for each question. On an already revised edition, previously blocked pairs are identified separately. Now select **Shared spoken diagram** and **Area question description** together. Changing either file alone preserves all six pairs. Changing both removes the last reviewed description for Q1 while Q2 keeps its own description. The desk identifies this combined effect, shows the surviving options, and gives a minimum recovery plan. Either one of two artifacts can restore Q1 after correction and re-review.

The rehearsal assumes the selected files’ bytes change while the declared dependency graph stays fixed.

```sh
python -m plateproof rehearse data/baseline.rl measurements
python -m plateproof rehearse data/baseline.rl spoken
python -m plateproof rehearse data/baseline.rl spoken area-note
python tests/benchmark_rehearsal.py --runs 100
```

The local HTTP endpoint also returns the rehearsal in JSON at [the baseline measurement forecast](http://127.0.0.1:8765/audit.json?edition=baseline&source=measurements). Every route prediction was checked by changing the corresponding file and building a new Relate store. All 540 comparisons of surviving options matched across nine single edits, 36 paired edits, six question/profile pairs and two starting editions. The predicted minimum review plans matched the rebuilt plans for all 90 scenarios.

| Selected change | Pairs still ready | Pairs using a remaining alternative | Median | 95th percentile |
| --- | ---: | ---: | ---: | ---: |
| Triangle measurements | 2/6 | 0 | 7.88 ms | 15.52 ms |
| Shared spoken diagram | 6/6 | 2 | 6.06 ms | 15.31 ms |
| Shared spoken diagram and area description | 5/6 | 1 | 6.23 ms | 11.14 ms |

One local Linux x86-64 run with Python 3.12.16 and Relate 1.6.0. Each scenario received one warm-up and 100 timed calls, each opening the committed baseline, reading the graph, evaluating receipts and computing the forecast. Browser rendering is outside the timed interval. Larger workbooks need separate measurements.

## How it uses Relate

PlateProof uses **single-file mode** so an editor can hand another reviewer an inspectable snapshot with the actual relationships and review evidence. Python embeds Relate in process. A local web server is optional. Every audit opens the selected graph read-only and runs Cypher against it. The browser desk runs the same queries in Relate's WebAssembly build, so both runtimes read the same relationships.

| Relationship | Meaning |
| --- | --- |
| Edition → Question → Need | A question has a declared access profile, such as a screen-reader edition. |
| Need → Option → Asset | Any listed option can satisfy a need. Every artifact in the chosen option must be current. |
| Asset → DERIVED_FROM → Asset | A tactile master depends on a drawing, which depends on measured values. |
| Review → CHECKED → Asset | A receipt binds the asset to its transitive input files, content hashes and dependency edges at review time. |

The engine returns the question-to-artifact paths, provenance edges and stored receipts. Python compares their fingerprints, identifies changed inputs and solves the shared review problem. The source for each query is in [store.py](plateproof/store.py). Run this query with the optional Relate CLI, or paste it into another Relate client.

```sh
relate -d data/revised.rl "MATCH (q:Question)-[:REQUIRES]->(n:Need)-[:ACCEPTS]->(:Option)-[:USES]->(a:Asset)-[:DERIVED_FROM]->(d:Asset) RETURN q.id AS question, n.profile AS profile, a.id AS adaptation, d.id AS source ORDER BY question, profile"
```

## The same graph in Relate WebAssembly

![The browser desk rehearsing two edits made together. Q1 for screen readers would lose access only when both files change. Q2 keeps its side comparison description. One of two artifacts restores coverage.](demo/browser-desk.png)

The [browser review desk](https://victrvondoom.github.io/Neo4js/desk/) is a static page with no server-side code. `python -m plateproof export` copies every node and relationship from each committed `.rl` store, together with the store's SHA-256. In the browser, the page rebuilds each graph in Relate's in-memory WebAssembly engine inside one transaction and checks the node and relationship counts. It then runs the Cypher text used in [store.py](plateproof/store.py). [engine.js](docs/desk/engine.js) follows `audit.py` step by step and recomputes every receipt fingerprint with the browser's SHA-256. The desk includes edition switching, review evidence, review previews, single and paired source rehearsals and the comparison with the earlier edition. Settings are kept in the address, so a link can reopen a specific rehearsal.

```sh
python tests/desk_expected.py expected.json
node tests/desk_parity.mjs expected.json
```

The parity check runs the page in headless Chromium through Playwright. It compares **272 audits, previews and rehearsals, 6 edition comparisons and 303 generated review-planning problems** with Python. Every result must match exactly. It covers both committed editions and a third one built during the test. In that edition, the latest receipt depends on time-zone offsets, seconds, microseconds and fingerprint ties. Deliberately changing receipt ordering, time parsing or option coverage in `engine.js` makes the check fail. The same script exercises the interface, keyboard focus, the read-only console and its statement time limit. CI runs it on every push. One local axe-core 4.10.3 scan found no WCAG 2.2 AA or best-practice violations in three page states.

To serve the page yourself, run `python -m http.server 8000 --bind 127.0.0.1 --directory docs` and open [http://127.0.0.1:8000/desk/](http://127.0.0.1:8000/desk/). After rebuilding a store, regenerate its export with `python -m plateproof export data/revised.rl --out docs/desk/editions/revised.json`. Verify it with `--check`. The unit tests fail if a committed export drifts from its store.

The page loads nothing from other origins and uploads nothing. Its content policy refuses inline scripts and permits WebAssembly compilation only. Console statements run in read-only mode and stop after three seconds. The [vendored engine](docs/desk/vendor/relate-wasm-1.6.0/SOURCE.md) matched npm's published integrity value, and the tests pin each file by SHA-256. The engine download is about 9.5 MB before compression. Building stores and recording receipts remain CLI tasks.

## Where the evidence lives

| Path | Use |
| --- | --- |
| [data/revised.rl](data/revised.rl) | Default snapshot with the revised measurement and original review receipts. |
| [data/baseline.rl](data/baseline.rl) | Earlier edition with six current pairs. |
| [examples/geometry](examples/geometry) | Editable source workbook, SVG masters, descriptions, BRF prompt and dependency manifest. |
| [examples/history](examples/history) | Original measurement file used to reconstruct the earlier edition. |
| [data/example-receipts](data/example-receipts) | Synthetic review records for the teaching example. |
| [docs/desk](docs/desk) | Browser review desk, graph exports of both stores and the pinned Relate WebAssembly engine. |
| [tests/desk_parity.mjs](tests/desk_parity.mjs) | Browser and Python decision comparison, plus interface checks. |
| [Author guide](docs/authoring.md) | Adapt the manifest, build a graph and record an actual editorial review. |
| [Research and competitor tables](docs/research/README.md) | 519 gallery entries, 599 source URLs, a ranked technical comparison and the evidence behind each attribution. |
| [Product strategy](docs/strategy.md) | Prior art, rubric, technical choices and validation gaps. |

## Reproduce and compare

```sh
python -m plateproof reproduce --out work
python -m plateproof audit work/baseline.rl
python -m plateproof audit work/revised.rl --json
python -m plateproof audit work/revised.rl --assume plate
python -m unittest discover -s tests -v
python tests/compare_baselines.py
```

| Method on the same revised workbook | Result |
| --- | --- |
| Match each output file to its own reviewed bytes | 6/6 appear ready. All four affected pairs are missed. |
| Check every dependency in Relate | 2/6 have a current access route. |
| Review every stale adaptation | 4 distinct artifacts. |
| Find a sufficient set across alternative routes | 2 distinct artifacts. Other stale alternatives remain visible. |

These are measured fixture outcomes. Signed-off routes depend on the publisher declaring dependencies and acceptable alternatives accurately. A person still checks the adapted content, tactile layout and physical output. A current receipt describes the recorded review of those exact inputs. There has been no publisher pilot or validation by blind readers. The planner minimizes the number of distinct review units on a fixed edition. Changed source files can invalidate additional receipts when the graph is rebuilt.

## Edition impact and measured latency

Run `python -m plateproof impact data/baseline.rl data/revised.rl` to see each question and access profile that changed state between saved graphs. The output also includes the current minimum review plan. The local review desk remains bound to loopback and now checks the Host header, limits request length, disables browser framing, and sets a restrictive content policy. Import rejects nonregular assets and symlinked receipt files. These checks reduce accidental exposure and input abuse. They do not establish immunity to an attacker who controls the host, receipt directory, or Relate binary.

Run `python tests/benchmark.py` to reproduce median, 95th percentile, and maximum latency over 100 sequential operations. The benchmark opens the committed graph each time and includes query, evaluation and planning time. Results depend on machine load and Relate version. [Benchmark measurements](docs/benchmark.json) record the environment and exact results from one run.

The planner removes redundant access bundles and fixes review units required by every route before searching for other choices. The exact result and all equally small plans remain unchanged. The new regression case checks both conditions, and the independent random oracle still checks 250 generated problems. This is a search improvement, with no measured speedup claimed for the small sample edition.

## Project details

Built for the [Relate by Neo4j Hackathon](https://relate.devpost.com/). The [submission text](docs/submission.md) lists the tools used and the scope of the demonstration. The project code and original educational fixtures use the [MIT license](LICENSE).
