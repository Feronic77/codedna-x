# CodeDNA X portfolio materials

## Résumé

- Built CodeDNA X, a Python and FastAPI platform that connects Git history, Python dependencies, GitHub issue and PR evidence, and reproducible counterfactual experiments.
- Validated commit replay and reusable conflict resolution on Click. Running the same 1,996-case pytest suite on both snapshots in isolated Docker containers showed six progress-bar regression failures after omitting the fix, compared with zero on the original.

## Portfolio

CodeDNA X investigates how Python repositories evolved and tests what could have happened if a change had landed differently. Start from a function, trace it to a GitHub issue, closing PR and merge, and compare the original and reconstructed snapshots in a browser dashboard. Each experiment records its Git revisions, test suite, runner image and results. The Click demonstration removed a progress-bar fix, reused a saved changelog resolution at a later revision, and reproduced six regression failures.

## LinkedIn draft

I built CodeDNA X for my computer science portfolio to answer a software history question I couldn’t settle by reading a Git log alone. What behavior would change if a historical fix had never landed?

I tested it on Click. Starting with a progress-bar method, CodeDNA X traced the issue to its closing PR and merge. I omitted the merge, resolved the replay conflict in the dashboard, and reused that resolution at a later revision. Both snapshots ran the same upstream pytest suite in isolated Docker containers. The original had zero failures. The replay had six, all in the progress-bar regression test.

The project combines Python AST analysis, temporal retrieval, Git replay, and evidence-backed reporting. My favorite part is being able to follow the test result back to the exact code and history that produced it.

## Interview walkthrough

“CodeDNA X answers questions about how a Python project changed. For Click, I started from a function and followed source changes to the issue and verified closing merge. I reconstructed an alternative history in a temporary Git store, resolved a changelog conflict, and held the upstream suite and runner image fixed across the two snapshots. The six regression cases failed only on the alternative. The dashboard links that result to the pinned source and records where the replay needed human input.”

### Practice questions

- **Why use the same suite on both snapshots?** Omitting the fix can also remove the regression test added with it. A shared suite measures the same behavior on both sides.
- **Why first-parent replay?** Each merge contributes its net change to the mainline once. This preserves mainline order while keeping reconstruction tractable. Complex merge topologies remain outside its scope.
- **How do you prevent unsupported answers?** The app checks ancestry and GitHub closure records and joins measured outcomes only when the saved report applies to the cited revision. It labels gaps as insufficient evidence.
- **When can a conflict resolution be reused?** The replay checks the failed commit, paths, replay tree, base and incoming revision. A changed context sends the conflict back for review.
- **What would you evaluate next?** Expand the labeled retrieval set, measure how often guided replays succeed across repositories, and compare runner time and resource use at different repository sizes.

[Click walkthrough and screenshots](click-reproduction.md) · [Measured results](click-results.json)
