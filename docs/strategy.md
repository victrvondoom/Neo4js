# Product decision and evidence

Initial product decision, 10 December 2026. Competitor update, 11 December 2026. The linked sources are primary project pages, standards, research or first-party reports unless identified otherwise. Scores, commercial assumptions and proposed trials below are editorial judgments.

## 1. Executive verdict

Build **PlateProof**, a local release-review tool for accessible educational materials. An editor can change a real file, follow the impact through Relate, inspect the changed value and find the smallest sufficient set of review units. The exercise is reproducible without an account or a live dataset.

## 2. Challenge and judging

The official rules require a new project started on or after 11 November, meaningful Relate use, a public GitHub repository with the `relate` topic, and disclosure of significant AI assistance. Teams can have one to four participants. The rules describe age, location, employment and other restrictions. Personal eligibility and consent belong to the entrant. The submission deadline is **12 December 2026 at 7:30 a.m. India time**. The gallery is still changing. [Rules](https://relate.devpost.com/rules) · [Schedule](https://relate.devpost.com/details/dates)

| Judging criterion | Points | Demonstrable evidence |
| --- | ---: | --- |
| Relate and connected context | 30 | Both single-file stores reopen. A question-to-source query exposes cross-format dependencies. |
| Functionality and completeness | 25 | Import, audit, hypothetical review, new receipt, rebuild and tests. |
| Usefulness | 20 | An editor sees the affected questions, learner access profiles and shared work. Publisher validation is outstanding. |
| Documentation and reproducibility | 15 | Two-command quick start, editable fixture, comparison script, video and transcript. |
| Creativity | 10 | Evidence of a change to a shared source is carried into a release decision for accessible editions. |

## 3–4. Problem and technology map

A workbook can distribute one fact across multiple representations. The visible illustration, a tactile master and two spoken question descriptions can all depend on the same measurements file. Each department might retain a valid-looking approval for its own output. The questions share those assets and also allow alternative representations. The decision therefore requires both dependency tracking and a model of which alternatives a publisher accepts.

| Existing technique | Product use | Limit |
| --- | --- | --- |
| Content addressing | Bind a review to bytes, paths and declared upstream relationships | A hash cannot judge educational equivalence. |
| Provenance graph | Follow the chain from question to changed input | Undeclared relationships are invisible. |
| Alternative-route planning | Compute minimum distinct review units under conjunctions and alternatives | Review effort varies. The MVP weights each unit equally. |
| Local publishing tools | Keep a workbook and inspectable review graph in the same release | The publisher supplies its own permissions and backup. |

## 5–7. Organizations and adjacent products

| Organization / location | Released or documented capability | Product relationship |
| --- | --- | --- |
| DAISY Consortium, international | Ace and SMART combine automated checks and manual EPUB evaluation. | Adjacent evaluation workflow. PlateProof can track the inputs to a manual check between editions. [Evaluation overview](https://smart.daisy.org/user-guide/overview.html) |
| Raised Lines Foundation, India | The 2023–24 annual report documents tactile books and work with educational partners. | An example of real production work and a potential discovery-interview audience. There is no claimed partnership or customer relationship. [Annual report](https://raisedlines.org/annual_report/Annual%20Report%2023-24.pdf) |
| Sugamya Pustakalaya, India | An accessible library with a documented reader and organization onboarding process. | Distribution is downstream of production review. The tool does not upload learner records or depend on a national identity program. [Service](https://www.sugamyapustakalaya.org.in/) |
| HumanWare, Canada / international | TactileView provides software for producing tactile graphics. | An authoring tool can supply files that an editor tracks. No proprietary integration is claimed. [Product](https://www.humanware.com/en-usa/support/tactileview/) |
| Dot Inc., South Korea | Dot Pad is a tactile graphics display. | A potential output device for future testing. Hardware compatibility has not been tested. [Product](https://www.dotincorp.com/en/product/pad) |

Funding, estimated revenues, customer numbers and pricing are omitted where there is no decision-relevant first-party evidence. Workflow overlap is stronger evidence here than accelerator membership.

## 8–9. Research groups and publications

Mengzhu Chen, Isabella Pedraza Pineros, Arvind Satyanarayan and Jonathan Zong at MIT CSAIL published *Tactile Vega-Lite* at CHI 2025. Their study included 12 tactile graphics creators. The authors report faster iteration and more consistent authoring using chart defaults and automated layout choices. The project page links a prototype, paper and code. This work informs the choice to track design inputs. It does not evaluate cross-edition review receipts, PlateProof or student learning outcomes. In India, the Raised Lines Foundation report provides production context rather than an evaluation of this mechanism. [Paper, DOI, demo and source](https://vis.csail.mit.edu/pubs/tactile-vega-lite/) · [Production context](https://raisedlines.org/annual_report/Annual%20Report%2023-24.pdf)

## 10. Standards and patent search

W3C PROV-O defines derivation relations and informs the direction of the graph edges. EPUB Accessibility 1.1 and BANA's tactile graphics guidelines define broader editorial concerns. PlateProof does not certify conformance. The public patent application US20140053055A1 describes annotated visualizations for accessible interaction. Its abstract concerns representation and interaction. This review did not establish patent scope, validity or freedom to operate. [PROV-O](https://www.w3.org/TR/2013/REC-prov-o-20130430/) · [EPUB Accessibility](https://www.w3.org/TR/epub-a11y/) · [BANA](https://www.brailleauthority.org/guidelines-and-standards-tactile-graphics) · [Patent publication](https://patents.google.com/patent/US20140053055A1/en)

## 11–13. Open source, earlier competitions and this field

The 11 December scan surfaced a closer technical comparison. Knock-On scores spreadsheet impact predictions against actual recalculation. PlateProof now checks editorial predictions against rebuilt Relate stores for every single and paired edit in the supplied workbook. A paired edit can remove Q1’s last reviewed description while Q2 keeps an alternative. This gives editors a concrete reason to inspect relationships before approving a batch of revisions. The tested claim covers one synthetic workbook. [Competitor evidence and measured scope](research/README.md) · [Reproduce the editorial example](../README.md#before-changing-a-source-file)

The primary comparison set is the [dated competitor database](research/README.md). UNLOCK and StepFree Relay both address lift-dependent transit journeys. Witness shows a small evidentiary subgraph. VisitFallback includes a test that removes a capability edge and changes a decision. Those examples raised the bar for an actual, inspectable before-and-after result. The detailed ranking cites implementation files and distinguishes a reachable demo from a tested feature. Neo4j's published Global GraphHack winners are historical examples from a different competition. This event has no announced winners at this research date. [Earlier winners](https://neo4j.com/blog/news/announcing-global-graphhack-winners/) · [Current gallery](https://relate.devpost.com/project-gallery)

## 14–15. India-specific opportunity and remaining gaps

An accessible-books team can pass a single file between an editor and a reviewer, inspect it offline and use its existing formats for sources. Multiple language descriptions can share a master but have distinct review histories. That addresses a handoff problem without requiring a new reader app or a paid AI service. Whether Indian textbook producers will maintain dependency manifests or save time remains an untested hypothesis. No exact accessible-workbook release workflow surfaced in the reviewed gallery titles and descriptions. Adjacent ideas include provenance, alternatives, dependency impact and re-review. Absolute novelty and market demand are unproven.

## 16. Five concepts considered

Estimated attainable points in the available build window. Order follows the rubric above. Scores evaluate delivery risk and demonstration quality, not competitors' submissions or odds of a prize.

| Concept | Relate /30 | Works /25 | Useful /20 | Repro /15 | Creative /10 | Total | Principal tradeoff |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Accessible-workbook review desk | 27 | 22 | 15 | 14 | 8 | 86 | Exact source-to-reader example. Requires publishers to declare alternatives. |
| Step-free station maintenance planner | 27 | 17 | 17 | 11 | 4 | 76 | Important user problem. Two inspected entries already address outages and repair scenarios. |
| Manufacturing calibration certificate impact | 25 | 16 | 15 | 11 | 7 | 74 | Strong potential buyer. No certified instrument dataset or pilot available. |
| Citation correction propagation | 25 | 18 | 14 | 13 | 4 | 74 | Public sources and useful provenance. Multiple submitted citation graphs. |
| Offline localization glossary sign-off | 22 | 21 | 13 | 14 | 6 | 76 | Achievable multilingual workflow. Less visible graph reasoning in a one-minute demonstration. |

The manufacturing idea has a plausible industrial buyer but the weakest evidence of obtainable data. The workbook project is the strongest achievable, India-relevant and demonstrable option here. No team has validated a commercial winner.

## 17–19. Differentiation, trust and final scope

Three additions were considered. The **source-bound review receipt** is the primary distinction. It identifies a changed input even when the reviewed output still has identical bytes. **Shared review planning** then chooses between alternative approved routes and exploits overlap between questions. **Selected CSV cell evidence** lets an editor read the changed fact without opening a separate diff. All three are implemented. Digital signing, semantic equivalence checks, automatic Braille translation, live student records and embossing-device control are outside the demonstrated scope.

The server is read-only and bound to loopback. File paths resolve under the chosen edition. Cypher values are parameterized. The SHA-256 evidence does not authenticate an editor. A trusted repository and a stable source checkout are assumptions. The example uses fictional editorial receipts. No learner personal data is required.

## 20–21. Architecture and evaluation

Edition files → manifest validation and hashing → staged single-file Relate graph → read-only Cypher → route and receipt evaluation → CLI, JSON or local review desk. The demonstration includes a legitimate alternative route, a shared upstream file, an AND requirement and an unaffected question.

The regression suite rebuilds and reopens a real Relate store. It covers preview isolation, receipt renewal, changed graph topology, malformed receipts, path escape, a failed rebuild and the exact planning limit. The independent oracle enumerates one route per question/profile and compares the resulting unions with the planner on 250 generated problems. The comparison script measures file-only approval and full re-review on the same source edit. No cross-project speed benchmark was run. The next meaningful external test is a blinded editorial exercise with a transcriber and a blind reviewer using their own materials.

## 22. Prize and business hypotheses

The organizer lists one Mac Studio and two Mac minis, valued at US$3,799, US$1,499 and US$899 respectively. There is no cash payout in that list. The potential buyer is a textbook publisher, accessible-format production unit or nonprofit. The end user is an editor or transcription lead. A possible paid service is manifest setup and integration into release workflows. There is no validated willingness to pay or revenue. A pilot should track review minutes, issues missed and wrongly reopened reviews across multiple independent source edits. [Official prizes](https://relate.devpost.com/#prizes)

## 23. Execution, pitch and judge questions

Open the earlier graph, switch to the revised graph, trace the 8-to-12 change, preview a single shared review and then both. Clear the preview and reopen the store to demonstrate persistence. The video, accessible transcript and CLI provide alternative judging paths.

| Judge question | Answer |
| --- | --- |
| Why use Relate here? | The decision needs question → profile → option → artifact relationships, then transitive source evidence. One portable graph preserves both. |
| Can it tell whether a diagram is educationally adequate? | A reviewer makes that judgment. The engine checks whether that judgment applies to the recorded inputs. |
| Is the plan always optimal? | Minimum number of distinct equal-cost review units for the declared, fixed snapshot, up to 16 pending units. Larger problems return individual decisions with an explicit planning limit. |
| What has been measured in practice? | The fixture, real engine, browser, mutation tests and planner oracle. No claim of production savings or reader validation. |
