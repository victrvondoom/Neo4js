# Review an edition

Start with a copy of `examples/geometry` in a working directory. Keep related files together. Each asset gets a stable ID, a display name, a file path relative to the edition root and a list of immediate upstream asset IDs in `needs`. A question's `profiles` map each access profile to a list of accepted options. Each option is a list of asset IDs that must all have a current receipt.

```json
{"id":"Q1","title":"Find the area","profiles":{"Screen reader":[["spoken"],["area-note"]],"Tactile diagram":[["plate","key"]]}}
```

A spoken description or question-specific note can serve the screen-reader profile in this example. A tactile reader needs both the master and its symbol key. The publisher decides whether a route is educationally equivalent. Include everything that determines the result, such as a caption, source data, a figure, an embossing template or a translation glossary.

## Build the current graph

```sh
python -m plateproof build examples/geometry --receipts data/example-receipts --out work/current.rl
python -m plateproof audit work/current.rl
python -m plateproof serve --store work/current.rl --baseline data/baseline.rl
```

Without `--receipts`, the first snapshot starts with all declared review units unreviewed. Use a stable edition folder during a build. The importer rejects cycles, missing inputs, path escapes and dangling references. It stages a fresh store beside the destination and replaces the destination only after a successful close. Each audit reads a single immutable snapshot. Rebuild after editing source files.

Publishers can opt into cell-level evidence for CSV files. Under an asset, add `"observe":[{"label":"Base length (cm)","key":"vertex","row":"B","column":"x_cm"}]`. The importer records only that selected value alongside the file fingerprint. A selector must identify exactly one row. Selected values become visible in the saved snapshot.

## Record a completed review

For the example, first copy the sample receipts to a working receipts folder. Correct the actual spoken description and inspect it against the revised diagram and source. Correct upstream files first. After a real review, record the exact version you checked and rebuild.

```sh
python -m plateproof review path/to/edition spoken --by "Editorial reviewer" --receipts work/receipts --confirm-reviewed
python -m plateproof build path/to/edition --receipts work/receipts --out work/current.rl
python -m plateproof audit work/current.rl --json
```

The command adds a uniquely named receipt. The newest recorded review time for each asset governs its state. Store receipts under ordinary editorial access control. The hashes detect change relative to a trusted receipt. Anyone who can rewrite the receipt or graph can create a new assertion. The desk binds to loopback and writes nothing, including during previews. It stores names or pseudonyms supplied by the reviewer, file names, hashes, selected public cells and the dependency structure. Share only snapshots appropriate for the recipient.

## Read an explanation

`needs` lists the options for every question/profile pair, with missing units for each option. `units` lists the current state, selected receipt, evidence paths, prior/current input hashes and changed CSV values. `plan.choices` lists up to five equally small plans and `plan.count` gives the total. The planner exhaustively checks subsets in increasing cardinality up to 16 distinct pending units. Above that bound it returns all individual decisions and marks the exact plan unavailable.

On a graph with V ancestor assets and E dependency edges, closure construction visits O(V+E) per evaluated review unit, plus serialization and hashing. For P distinct pending units, exact planning tries at most 2^P subsets, each checked against the declared routes. Equal-cost reviews and fixed input versions are assumptions. Missing evidence is visible as unreviewed. A review of one alternative can restore the question while leaving other alternatives stale.


## Hand a release decision to a colleague

Export the edition after rebuilding it with the receipts you intend to use. The standalone HTML file includes reviewer-supplied names, artifact paths, selected cell values, and review fingerprints. Choose a recipient who should see that information.

```sh
python -m plateproof handoff work/current.rl --baseline data/baseline.rl --out review-handoff.html
python -m plateproof handoff work/current.rl --baseline data/baseline.rl --check review-handoff.html
```

Omit `--baseline` for a single-edition report. The desk includes its configured baseline when downloading the revised edition. On a preview page the download always reads saved receipts. Send the HTML for reading and the corresponding trusted snapshots for independent regeneration. Use the same PlateProof revision. The check returns exit code 0 for identical report bytes, 1 for a difference and 2 for a file or argument error. It compares the complete rendering, including its template. The audit identifiers fingerprint the data returned by each audit. Authenticating a reviewer still depends on the publisher’s receipt controls.

The JSON from `impact BEFORE AFTER` retains the state transitions in `changes`. Its `route_changes` also covers a question/profile that stays ready while a reviewed alternative disappears. `lost`, `gained` and `retained` each contain complete options, expressed as lists of asset IDs. An option requiring both a key and a tactile plate counts as one route. A profile added or removed appears even if it had no current route.
