# Relate hackathon competitor research

Snapshot taken on 10 December 2026. The [official gallery](https://relate.devpost.com/project-gallery) returned **355 distinct submission URLs** across its pages. The database lists each team as displayed on Devpost. A repository owner and a commit author are different roles from a hackathon team member.

| Table | Contents |
| --- | --- |
| [A · Competitor repositories](A-repositories.csv) | 351 repository associations for 349 gallery entries. Includes the original submission, public team profiles, attribution confidence, commit evidence, history coverage and demo links. |
| [B · Public posts](B-public-posts.csv) | Original project-linked articles and an independently surfaced LinkedIn post. Blank dates mean a publication date could not be verified. |
| [C · Implementation](C-implementation.csv) | Technology, repository structure, setup and testing indicators, submitted demos and links. README indicators are observations, not runtime tests. |
| [D · Sources unresolved](D-unresolved.csv) | 6 confirmed gallery entries whose source attribution is still open. No private repository is presumed. |
| [E · Confidence](E-confidence.csv) | Evidence and confidence for each association. Direct submission links are confirmed associations. Independently matched repositories remain provisional. |
| [Additional discovery leads](discovery-leads.csv) | 248 further repositories with event signals. Includes possible forks, support repositories and listings. Excluded from confirmed totals. |

GitHub searches covered the event topic, event phrases in READMEs, commits, issues and pull requests. Public indexed searches also covered LinkedIn, Reddit, X, GitLab, Bitbucket and alternative event platforms. Private Discord channels and signed-in social timelines were outside coverage. Only the verified date, available history and original links are reported. Blank fields mean unknown. The earliest commit can predate participation. Commit counts and contributor identities refer to the default branch. The limited recent-feed fallback is identified individually.

## Technically substantial projects inspected

| Rank within inspected shortlist | Working evidence in the repository | Scope of verification |
| --- | --- | --- |
| 1. [Witness](https://github.com/edycutjong/witness) | Reduction implementation, rollback tests and stored graph fixtures. The [public exhibit](https://witness.edycu.dev/exhibit/two-hub.html) returned an answer and 22 relationship exhibits. | Read source and fetched exhibit. Full benchmark suite was not rerun. |
| 2. [UNLOCK](https://github.com/toskaman/unlock-accessibility-graph) | Lift status resolution, route evaluation, intervention planning and a committed accessibility snapshot. | Inspected the impact and resolution modules. Live fleet data was not validated. |
| 3. [VisitFallback](https://github.com/guelmbaye/visitfallback) | A persistent demo store and an integration test that removes a capability edge to change a decision. | Read test implementation and reached the deployed page. The browser interaction was inconclusive. |
| 4. [Whygraph](https://github.com/StartupBros-com/whygraph) | Decision queries, a committed graph and tests for citations, ranking and an MCP round trip. | Read source, tests and the [publisher's demo record](https://research.houseofvibe.ai/contest/relate-by-neo4j-hackathon/). |

[StepFree Relay](https://github.com/Gacaca6/stepfree-relay) also implements constrained transit routing. Its deployed page returned route controls. These two transit projects led us away from lift outages. PlateProof's distinctive example connects a changed workbook cell to a specific learner access profile, then shows which shared review units restore coverage. This shortlist ranks the strength of the inspected evidence, not expected judging results.

Open research includes attribution of remaining candidates and independent execution of other entrants' demos. The gallery and branches may change before the deadline.
