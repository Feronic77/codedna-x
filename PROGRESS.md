# Progress

## Environment and research

Windows 11 Home build 26300. Intel Core i5-13450HX, 10 cores and 16 logical processors. Approximately 16 GiB RAM and 24 GiB free storage. NVIDIA RTX 5050 Laptop GPU with 8151 MiB VRAM, plus Intel integrated graphics. Python 3.12.10, Git 2.56.1, GitHub CLI authenticated, Codex-bundled Node 24.22.3, pnpm and uv available. npm absent from PATH. WSL is uninstalled. Docker and Ollama are unavailable on PATH. No Git author identity is configured. No system software was installed. Prior art and the testable differentiator are recorded in RESEARCH.md.

## Verified implementation

Local ingestion copies only committed Git metadata and object data into a managed bare repository. The source-fingerprint test covers staged, unstaged and untracked content and every regular file inside .git. Public HTTPS ingestion was also exercised against pallets/itsdangerous at 672971d66a2ef9f85151e53283113f33d642dabd (15 parsed Python files).

Tests cover timeline order, commit-scoped AST definitions and import edges, absence of future evidence, cited retrieval, successful omission replay, conflict paths, source preservation after replay, sandbox packaging, disabled execution, and API integration. The final local suite passed 10 tests and skipped the Linux Docker integration test. Ruff passed. Edge browser automation imported the registered fixture into the view, inspected a dependency, retrieved evidence and reconstructed history. The screenshot is in docs/workspace.png.

Replay uses git merge-tree with the original parent explicitly named as the merge base, then commit-tree in a disposable bare repository. This keeps checkout filters and imported files out of the host working tree. The dependency explorer uses bundled HTML/CSS/JavaScript. The default answer generator extracts observed facts with citations. The optional embedding backend requires Ollama. No imported code ran on this host.

## Pending and next verification

Run the CI Docker integration test on Linux with the base image present. It expects the baseline to pass and the alternative to fail on the same controlled regression suite. This comparison has not yet run here. Probe Ollama embeddings, measure vector-only against graph-assisted retrieval on labeled questions, and validate Docker Compose deployment. Expand snapshot coverage, import resolution, redaction and resource controls before broader use. GitHub metadata enrichment, additional historical interventions and the advanced analysis modules remain pending. No remote repository was created.

## Runtime verification · 2026-12-10

### Docker pricing experiment

With CODEDNA_ENABLE_TESTS=1, the application reconstructed the alternative from invoice-ledger head 8384267f4c43f9fe8e81b58ff505c495485be30e, omitting pricing fix 80e39bf5b248df5758e7ee350eb22f9f18bb6f9c. The paired runner returned Unavailable. No test pass, failure or timing was observed. Windows reported WSL uninstalled. Docker CLI, Docker Desktop and the engine service were absent.

### Docker Compose deployment

Verified the downloaded standalone Compose v5.8.1 CLI against its published SHA-256 digest. Configuration validation passed. A real isolated-project up --build --detach attempt exited 1 while connecting to the missing docker_engine named pipe. Image build, startup and HTTP checks remain pending. After WSL 2 and Docker Desktop are available, check port 8765 for the existing native service before retrying deployment.

### Ollama semantic search

Installed Ollama 0.40.21 for the current Windows user, then pulled all-minilm:latest (45 MB, ID 1b226e2802db). The live API integration test passed in 58.94 seconds including fixture creation and model startup. For the paraphrase “Which revision fixed the amount charged for one product?”, the pricing-fix commit 65715d0002aee6be8b2dde59bf2e6c95b7880b0b ranked first in both embedding-only and hybrid mode. Querying the earliest revision returned only evidence from that revision. Ollama reported 100% GPU placement. This is one labeled question and cannot establish a retrieval quality advantage. Reproduce with CODEDNA_OLLAMA=1 and uv run python -m pytest -qs tests/test_ollama.py. Enable that variable in the API server environment to use semantic retrieval there.

The integration test uncovered an incorrect fixture lookup also present in the Docker test. Both checks now pass the repository ID to the API or registry. The Docker runtime outcome still needs measurement. Next action requires the owner to enable WSL in elevated PowerShell and start Docker Desktop using Linux containers.

## Docker verification completed

Linux Docker Engine 29.10.1 and Compose v5.8.1 were reachable from the per-user Docker Desktop installation. The Windows-hosted CodeDNA runner executed invoice-ledger's baseline test suite in separate restricted Linux containers. Both runs used python:3.12-slim image sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 and suite commit 8384267f4c43f9fe8e81b58ff505c495485be30e.

| Version | Observed result | Wall time including container lifecycle |
| --- | --- | --- |
| Original head 8384267f4c43f9fe8e81b58ff505c495485be30e | Passed | 0.875 s |
| Omit fix 80e39bf5b248df5758e7ee350eb22f9f18bb6f9c, resulting tree 766fbe50bd1262106acc27e21fc7b75472b858e3 | Failed | 0.828 s |

The fixture checks that a single item priced at 1 totals 1. The independent automated Docker integration test reproduced the expected pair (1 passed in 5.27 s).

Compose built and started project codedna-verify. Port 8765 was occupied, so CODEDNA_PORT=8766 published the container on loopback. Edge browser automation received HTTP 200, inspected invoice.py's dependency on price.py, retrieved cited evidence, and reconstructed the omission experiment. The composed dashboard remains running at http://127.0.0.1:8766. Paired execution was verified through the host runner; the web container has no Docker socket mount.

## Labeled retrieval and citation evaluation

Evaluated the unchanged application retriever on 14 pre-labeled invoice-ledger questions across all four revisions ending at 8384267f4c43f9fe8e81b58ff505c495485be30e. Twelve questions have evidence, including one requiring two import edges. Two negative controls ask about an invoice function before its introduction and encryption absent from the fixture. Both modes used local Ollama all-minilm (ID 1b226e2802db), identical questions and the same revision-filtered candidate facts. Hybrid adds a module-name graph boost of 0.3. This compares the incremental reranking effect; both modes already receive Git and graph facts.

| Metric | Vector only | Temporal graph hybrid |
| --- | ---: | ---: |
| Answerable questions with relevant first citation | 11/12 | 10/12 |
| Mean fraction of labeled evidence retrieved in first five | 100% | 100% |
| Mean reciprocal rank of first relevant citation, cutoff five | 0.9583 | 0.9167 |
| Returned citations verified against Git (including repeated occurrences) | 61/61 | 61/61 |
| Negative controls correctly labeled insufficient evidence | 0/2 | 0/2 |

Audit compared commit subjects with Git and checked each cited source line for the claimed definition or import at the selected revision. Import targets existed and all cited commits fell within the requested history. On the invoice-introduction question the module-name boost moved the function definition ahead of the relevant commit. Both modes ranked the invoice function definition ahead of the import line on the dependency question. On both negative controls they returned real but irrelevant evidence and labeled it supported. These results measure retrieval on a small controlled fixture. They do not establish that either mode generalizes better.

Run uv run python -m evaluation.compare from the project root with Ollama running and the invoice-ledger demo registered (uv run python -m codedna.demo creates one). evaluation/compare.py contains the question labels and audit logic. evaluation/results.json preserves the measured run, including selected commits, ordered citations, classifications and audit outcomes. Rerunning replaces the JSON. Next evaluation priority is evidence sufficiency on negative controls and validation on an independently labeled larger repository.

## Evidence sufficiency · 2026-12-11

Evidence checks now run before ranking results for display. The two missed invoice paraphrases required recognizing pricing language in a function definition and matching a single-item billing correction to a commit subject. The check uses those topic cues alongside the requested fact type and commit action. Ollama inputs are sent in batches of 16 because the earlier single large request failed on the upstream repository.

The final invoice rerun used all-minilm (1b226e2802db) on the same 14 labels and four revisions ending at 8384267f4c43f9fe8e81b58ff505c495485be30e. Both modes ranked price.py:1 first for the charge calculation and commit 80e39bf5b248df5758e7ee350eb22f9f18bb6f9c first for the billing correction. For both modes, the count of answerable questions with relevant evidence in the first five went from 12/12 before the check to 10/12 with the initial check and back to 12/12 after the fix. Unsupported questions correctly declined went from 0/2 to 2/2 and stayed at 2/2. Both modes finished with 12/12 relevant first results, 100% recall@5, MRR@5 of 1.0, and 14/14 returned citations verified against Git per mode.

Local suite passed 11 tests and skipped two opt-in integrations. The live Ollama integration also passed separately. Ruff and git diff --check passed.

The upstream rerun used the same 10 labels at itsdangerous commit 672971d66a2ef9f85151e53283113f33d642dabd. In each mode, 5/5 answerable questions ranked the labeled definition first both before and after. Correct abstentions improved from 0/5 before the check to 5/5 with the initial check and stayed at 5/5 after the fix. All five final citations per mode match the definition at the cited Git source line. The upstream cases focus on exact symbol lookups and unsupported requests. The pricing vocabulary was informed by the invoice fixture, so these small evaluations leave broader paraphrase accuracy unmeasured.

Raw local outputs are retained in .codedna/evidence-2026-12-11. With Ollama running, reproduce the invoice run with uv run python -m evaluation.compare and the upstream run with uv run python -m evaluation.external .codedna/external-evaluation.json.

## GitHub issue and pull request evidence · 2026-12-11

Repository Q&A now supports explicit public GitHub record lookups by number and topic searches across titles. Results show type, number, title, a clickable canonical link, and timestamps. The head view reports live records. Historical views conservatively exclude records created or updated after the selected commit. Bodies, comments, reviews, and causal claims about what fixed an issue are outside this milestone.

Live validation exercised POST /api/repositories/{id}/ask with pallets/itsdangerous at imported head 672971d66a2ef9f85151e53283113f33d642dabd.

| Query | Result |
| --- | --- |
| What is issue #137 about? | Issue #137, TimestampSigner writes local-time timestamps and reads them as UTC |
| Find issues about local-time timestamps | Issue #137 |
| What is PR #408 about? | Pull request #408, remove slsa provenance |
| Find pull requests about slsa provenance | Pull request #408 |
| Issue #137 at the root b393ac71cb83e67b037b5766a765b9138fbd15e5 | Insufficient evidence |
| Ask for #408 as an issue | Insufficient evidence |
| Ask for nonexistent issue #99999999 | Insufficient evidence |

All four citation occurrences matched the corresponding GitHub issue or pull request detail endpoint on number, title, URL, creation timestamp and update timestamp. Links: https://github.com/pallets/itsdangerous/issues/137 and https://github.com/pallets/itsdangerous/pull/408.
An Edge smoke test rendered the verified pull request as a clickable dashboard link. The local suite passed 12 tests and skipped two opt-in integrations. Ruff and the JavaScript syntax check passed.

## GitHub description and merge evidence

The repository Q&A endpoint and dashboard now show issue and pull request description excerpts with canonical citation links. Topic search includes descriptions. For merged pull requests, Q&A checks GitHub's reported merge SHA against the selected local history before showing its commit link. An explicit merge question yields insufficient evidence for unmerged pull requests and SHAs outside the selected history.

Live validation used pallets/itsdangerous at imported head 672971d66a2ef9f85151e53283113f33d642dabd. Three unique description sources matched the GitHub API bodies and canonical URLs. The body-only query “Find issues mentioning utcfromtimestamp” found issue #137. Both PR merge links matched the GitHub PR and commit endpoints and passed local Git ancestry checks.

| GitHub record | Verified result |
| --- | --- |
| [Issue #137](https://github.com/pallets/itsdangerous/issues/137) | Description excerpt and canonical record link, including the body-only search |
| [PR #408](https://github.com/pallets/itsdangerous/pull/408) | Description excerpt and [merge commit b0410878b9e46bd4c008eeac8cf4ed3d345e69b4](https://github.com/pallets/itsdangerous/commit/b0410878b9e46bd4c008eeac8cf4ed3d345e69b4) |
| [PR #296](https://github.com/pallets/itsdangerous/pull/296) | Description excerpt and [merge commit 25494a8b4d0968b8fe92877435a62abd1aa54c47](https://github.com/pallets/itsdangerous/commit/25494a8b4d0968b8fe92877435a62abd1aa54c47) |

“Which commit merged PR #408?” returned the verified SHA at the imported head and “Insufficient evidence” at the merge commit's parent. Edge rendered the description citation and merge link. The local suite passed 12 tests and skipped two opt-in integrations. Ruff and the JavaScript syntax check passed.

## Issue closure citation chains · 2026-12-11

Repository Q&A now cites the issue, its explicitly recorded closing PR, and the GitHub merge commit after verifying its ancestry in the selected local revision. This uses GitHub GraphQL through the existing authenticated gh session and records the close event ID and time. The dashboard displays clickable issue, PR and commit links. Direct closure questions abstain when the latest visible event is a reopen or manual closure, when no same-repository closing PR is recorded, or when the merge is outside the selected history. The lookup checks the last 100 close/reopen events.

Live validation exercised the Q&A API on pallets/itsdangerous at 672971d66a2ef9f85151e53283113f33d642dabd. Both closures matched GitHub's GraphQL closer, the REST issue and PR URLs, the REST timeline closure timestamp, the REST commit endpoint and local Git ancestry.

| Issue | Closing PR | Verified merge result |
| --- | --- | --- |
| [#150](https://github.com/pallets/itsdangerous/issues/150) | [#151](https://github.com/pallets/itsdangerous/pull/151) | [1a9b8d1f9968eb248bda69f39d373a6330b692ba](https://github.com/pallets/itsdangerous/commit/1a9b8d1f9968eb248bda69f39d373a6330b692ba) |
| [#370](https://github.com/pallets/itsdangerous/issues/370) | [#371](https://github.com/pallets/itsdangerous/pull/371) | [1e9550e9c30a1a9c346fed78815c4b23573ffb73](https://github.com/pallets/itsdangerous/commit/1e9550e9c30a1a9c346fed78815c4b23573ffb73) |

For issue #150, GitHub recorded closure at 2020-04-17 16:10:20 UTC. The API abstained at the parent 3703fbdedd13b2630dd9be75a3638408c193765d and at merge SHA 1a9b8d1f9968eb248bda69f39d373a6330b692ba, whose Git committer timestamp was 16:10:19 UTC. It returned the chain at descendant c30678d19e37011890e2374cca04f7789e101793 at 16:11:48 UTC. Issue #237 abstained because GitHub recorded no closer, despite a PR cross-reference. Local regression coverage verified reopen, manual closure, and unreachable merge behavior. The local suite passed 13 tests and skipped two opt-in integrations. Ruff and JavaScript syntax checks passed.

## Real-repository investigation · 2026-12-11

CodeDNA X traced [ItsDangerous issue #150](https://github.com/pallets/itsdangerous/issues/150) through [PR #151](https://github.com/pallets/itsdangerous/pull/151) to merge SHA 1a9b8d1f9968eb248bda69f39d373a6330b692ba. The original merge tree passed the focused timezone-awareness unittest in 1.110 s (exit 0). Omitting that merge at the same boundary reconstructed its first parent 3703fbdedd13b2630dd9be75a3638408c193765d and failed the same assertion in 1.047 s (exit 1). Both runs used identical investigator-authored probe bytes and the same restricted Linux image. This was a one-behavior probe.

At downstream baseline c30678d19e37011890e2374cca04f7789e101793, replay after the omission stopped at a CHANGES.rst conflict. The downstream experiment produced no paired test outcome. The investigation script uses an explicit Python-side opt-in for first-parent omission of a two-parent merge and verifies that imported refs stay unchanged. See [the cited investigation report](docs/itsdangerous-issue-150-investigation.md) for immutable links, image and probe digests, and reproduction instructions.

Ruff and git diff --check passed. The local suite with Docker integration enabled passed 15 tests and skipped the opt-in Ollama test.

## Resolved downstream replay and paired test

The isolated replay of c30678d19e37011890e2374cca04f7789e101793 now resolves CHANGES.rst explicitly. It removes PR #151's timezone-awareness entry for issue #150 and preserves the downstream future-timestamp entry for issue #126. The replacement applies only to that replay commit and its complete reported conflict set. The reconstruction retained the negative-age guard and restored the naive timestamp conversion. Imported refs were unchanged.

The resolved alternative tree was 6d7814094d678eb50b3be736daf9ef2f2d229323 in two runs. At the downstream revision the original passed the focused Docker probe in 0.907 s (exit 0) and the alternative failed the same assertion in 1.047 s (exit 1). These times are from the final run and include container lifecycle. Both versions used the same probe bytes and image as the earlier merge-boundary comparison. The upstream suite was outside this focused experiment. The local suite with Docker integration enabled passed 15 tests and skipped the opt-in Ollama test. Ruff and git diff --check passed. See [the updated investigation](docs/itsdangerous-issue-150-investigation.md).

## Upstream ItsDangerous pytest comparison

Ran all 415 upstream pytest cases from c30678d19e37011890e2374cca04f7789e101793 (tests tree f24ab812ce8bb5f94965fe67b405c2618b553247) against the pinned original and the resolved downstream alternative tree 6d7814094d678eb50b3be736daf9ef2f2d229323. Both used identical test files and upstream pytest configuration, in separate offline restricted Docker containers. The pinned test environment used Python 3.12.16, pytest 8.3.5 and freezegun 1.5.1.

| Configuration | Original | Resolved replay |
| --- | --- | --- |
| Upstream warning policy | 415 passed, 0 failed, exit 0, 2.390 s | 317 passed, 98 failed, exit 1, 2.782 s |
| Diagnostic with only the utcfromtimestamp deprecation warning ignored | 415 passed, 0 failed, exit 0, 2.250 s | 401 passed, 14 failed, exit 1, 2.187 s |

Every primary failure reported the Python 3.12 utcfromtimestamp deprecation warning. All 14 remaining diagnostic failures were naive-versus-UTC-aware datetime assertions. There were no test errors or skips in any of the upstream runs. The Docker-enabled CodeDNA X suite also passed 15 tests and skipped the opt-in Ollama test. Raw results are retained under .codedna/itsdangerous-pytest-312.json and .codedna/itsdangerous-pytest-312-diagnostic.json. See [the cited report](docs/itsdangerous-issue-150-investigation.md) for image provenance, settings, and reproduction commands.

## Reusable paired pytest reports

The dashboard now launches paired pytest experiments and shows a side-by-side comparison with counts, exit codes, wall times, citations, and expandable details. The SQLite report can be reopened after reload or downloaded as versioned JSON. The reusable runner is also available to the API and uses an operator-configured local image, a fixed baseline tests/ suite, and separate restricted offline containers.

Verified in Edge against the real ItsDangerous case by submitting baseline c30678d19e37011890e2374cca04f7789e101793, omission 1a9b8d1f9968eb248bda69f39d373a6330b692ba, issue #150, and the explicit changelog resolution. Report d3951e52014b4874945c4b27e2449b03 stored alternative tree 6d7814094d678eb50b3be736daf9ef2f2d229323. Original: 415 passed, exit 0, 2.328 s. Replay: 317 passed and 98 failed, exit 1, 3.204 s. Both ran 415 tests with no skips or errors. Edge reopened the report after reload, showed the issue link, and displayed warning details. The imported refs were unchanged. The local suite passed 15 tests and skipped the opt-in Ollama test. Ruff, JavaScript syntax, and git diff --check passed. See [the cited investigation](docs/itsdangerous-issue-150-investigation.md).

## Apply a fix earlier · 2026-12-11

Added an earlier-fix intervention to the replay engine, API and dashboard. It applies a fix at a user-selected first-parent anchor, replays through the comparison baseline, and skips the original occurrence if reached. Pytest can use an explicitly pinned suite revision on both snapshots. Reports retain the anchor, fix, original baseline, replay actions, and evidence revision.

In Edge, applied ItsDangerous PR #151's merge delta 1a9b8d1f9968eb248bda69f39d373a6330b692ba after 3703fbdedd13b2630dd9be75a3638408c193765d and compared at that earlier baseline. Used the fix revision's tests on both sides. The original passed 317 and failed 97 (exit 1, 3.078 s). The early-fix replay passed all 414 (exit 0, 2.219 s). No errors or skips. Suppressing only the utcfromtimestamp deprecation warning in a diagnostic pair left 14 original assertion failures and zero replay failures. The primary report 65705ec36fe64521be842f5dea5de1dd reopened after reload, including its issue citation and JSON download. Imported refs were unchanged.

A later reconstruction skipped the fix at its original position, replayed c30678d19e37011890e2374cca04f7789e101793, and reproduced that revision's tree exactly. The paired result above covers the earlier baseline. The Docker-enabled project suite passed 16 tests with one opt-in skip. Ruff, JavaScript syntax and git diff --check passed. See [the cited investigation](docs/itsdangerous-issue-150-investigation.md).

## Retain a previous function implementation · 2026-12-11

Added a function-body intervention to the experiment API and dashboard. It replaces one matched Python function or method body from a strict ancestor while preserving the baseline signature, decorators and rest of the tree. The structured report records both source revisions, line links, blob IDs and the resulting tree.

Verified on ItsDangerous downstream revision c30678d19e37011890e2374cca04f7789e101793, retaining TimestampSigner.timestamp_to_datetime from 3703fbdedd13b2630dd9be75a3638408c193765d. The alternative tree 70188c471e36360f821358da794d9ad6f2e3476d changed only src/itsdangerous/timed.py and kept the negative-age guard. Original: 415 passed, exit 0, 2.282 s. Retained body: 319 passed and 96 failed on deprecation warnings, exit 1, 2.797 s. A separate diagnostic run ignoring only that warning produced 415 passes for the original and 403 passes plus 12 assertion failures for the retained body. All four containers collected 415 cases with zero errors or skips. Saved report 0ff74e13f4aa46578e44461b1533206a reopened and downloaded in Edge. See [the cited investigation](docs/itsdangerous-issue-150-investigation.md).
The Docker-enabled CodeDNA X suite passed 17 tests and skipped the opt-in Ollama test. Ruff, JavaScript syntax and git diff --check passed.

## Revert an architectural decision · 2026-12-11

Added inverse-delta experiments to the API and dashboard. The intervention creates a synthetic child of the selected baseline in an isolated repository, preserves changes outside the reversed delta, and reports conflicts for explicit resolution. Merges require the first-parent opt-in.

Verified on ItsDangerous. [Issue #146](https://github.com/pallets/itsdangerous/issues/146) and [PR #152](https://github.com/pallets/itsdangerous/pull/152) document adopting the standard-library JSON backend in place of optional simplejson and deprecating the old JSON export. GitHub confirmed the closing merge 981ade6e73ff9ce420aa29143039de0aaccb9770. Its first parent was 542fad1e9627a402620453610b3e6923f879fd84. Reversed the decision at later baseline b11475aa0e1534f1fe7736d56140d81e872b1f5f. The initial conflict was CHANGES.rst. The resolution removed PR #152's two entries and kept the later [PR #153](https://github.com/pallets/itsdangerous/pull/153) JWS deprecation entry. The later JWS warning also remained in the reconstructed source. Resolution blob 6b0f3efdc75fc131df2f6901a062a61c140a57b6 yielded alternative tree 7c6e7975251d81acaabb5e8de06ad908b22f43cd. Imported refs were unchanged.

| Paired upstream run | Passed | Failed | Errors / skips | Exit | Wall time |
| --- | ---: | ---: | --- | ---: | ---: |
| Original later baseline | 415 | 0 | 0 / 0 | 0 | 2.250 s |
| Decision reversed | 415 | 0 | 0 / 0 | 0 | 2.282 s |

Both used the same tests tree 5d2bbb7dae28a811ef0d9b7b3c63a0a03408f6c7 in separate isolated Docker containers. The local image sha256:3ec36a574aab7fc4fd1b357a04d7e3aa40286103dec5b7dae7b680e86e295541 included simplejson 3.19.3 for both runs. The upstream suite detected no regression. A separate focused Docker assertion confirmed the backend selection differed: the standard-library backend assertion passed on the original (exit 0) and failed on the restored simplejson backend (exit 1). Probe SHA-256 7d18cca2183131964bff890a38fcd0e47d9bab35c4403e6bb81fc90c9ded8019. These results cover this reversal and test environment.

Edge submitted, reopened, and downloaded JSON report a64abaa885034d499d50ff79a5a2ad9d with its issue/PR/merge citation. The reproducible evaluator is evaluation/itsdangerous_architecture.py. Build the base pytest image first, then use evaluation/itsdangerous-architecture.Dockerfile, enable sandbox tests and run uv run python -m evaluation.itsdangerous_architecture. The CodeDNA X suite passed 18 tests, with the opt-in Ollama test skipped. Ruff, JavaScript syntax, and git diff --check passed.

## Architectural Decision DNA · 2026-12-11

Added an issue-led decision trace in the API and dashboard. It shows the verified issue → closing PR → merge commit chain, sourced excerpts, the first-parent changed paths, their state in the selected revision, and related saved decision-reversal experiments. Excerpts are attributed to the issue or PR authors. File differences are Git observations and are kept separate from rationale. Historical views withhold edited descriptions and out-of-scope report baselines.

Verified in Edge on ItsDangerous at 672971d66a2ef9f85151e53283113f33d642dabd. [Issue #146](https://github.com/pallets/itsdangerous/issues/146) → [PR #152](https://github.com/pallets/itsdangerous/pull/152) → [merge 981ade6e73ff9ce420aa29143039de0aaccb9770](https://github.com/pallets/itsdangerous/commit/981ade6e73ff9ce420aa29143039de0aaccb9770). Compared all six paths to the first-parent Git diff, and checked four issue excerpts and two PR excerpts against the GitHub REST descriptions. At the imported head all six paths differed from their state at the merge. The dashboard opened the existing paired pytest reversal report a64abaa885034d499d50ff79a5a2ad9d. Its baseline and results are historical experiment evidence.

At b11475aa0e1534f1fe7736d56140d81e872b1f5f the closure was visible and both subsequently edited descriptions were withheld. At the decision's first parent 542fad1e9627a402620453610b3e6923f879fd84 the API returned Insufficient evidence. A second live query traced issue #150 to PR #151 and merge 1a9b8d1f9968eb248bda69f39d373a6330b692ba. The Docker-enabled CodeDNA X suite passed 19 tests with one opt-in test skipped. Ruff, the JavaScript syntax check and git diff --check passed.

## Portfolio readiness review · 2026-12-11

Reviewed the working checkout during development at HEAD 952820a4be661bfd3e5ca6129ec414c9d1500f40. The default suite passed 18 tests with two opt-in skips. The Docker and Ollama integrations passed when run separately from the default suite. Pytest emitted a Starlette TestClient deprecation warning. Debt analysis changes were in progress during the review and were outside these verified results.

The proposed portfolio release is a single-operator, Python-first local application. Remaining gates are clean-install and CI verification, a repeatable dashboard walkthrough, validation on another Python repository, and documentation that reflects the supported interventions and runtime requirements. Release publication requires owner approval.

## Technical Debt Propagation · 2026-12-11

Added a revision-scoped debt API and dashboard. The view lists measured AST branch points, Git line additions and removals, touching commits and direct importer counts. It separately shows inferred reach within three import hops, with a cited import line for every step. It uses the existing static Python import graph and skips unresolved relations. Churn is path-based and does not follow renames.

Verified on ItsDangerous head 672971d66a2ef9f85151e53283113f33d642dabd. The report covered 15 Python files and 30 first-parent commits, ending at oldest included commit 3ddb1ce418712d02f674a171b3f13ab20f6839a7. An independent AST count confirmed 22 branch points in serializer.py. Comparing each commit to its first parent confirmed two added and four removed lines for that file, all from [commit 4dffa1963f89](https://github.com/pallets/itsdangerous/commit/4dffa1963f896a0a311dec3c14f003a5f382c446).

For signer.py the graph measured three unique direct importers and inferred four reachable importers. The two-hop path was [url_safe.py:10](https://github.com/pallets/itsdangerous/blob/672971d66a2ef9f85151e53283113f33d642dabd/src/itsdangerous/url_safe.py#L10) → [serializer.py:10](https://github.com/pallets/itsdangerous/blob/672971d66a2ef9f85151e53283113f33d642dabd/src/itsdangerous/serializer.py#L10) → signer.py. Checked each cited import line against the pinned source. A historical request at b11475aa0e1534f1fe7736d56140d81e872b1f5f excluded the later serializer churn evidence. Edge rendered the separate measured and inferred panels with the verified links. The Docker-enabled project suite passed 20 tests and skipped one opt-in test. Ruff, JavaScript syntax and git diff --check passed.

## Explainable change risk · 2026-12-11

Added revision-scoped risk ranking and an expandable dashboard driver explanation. The score uses AST branch points, Git line churn, direct production importers, possible defect-fix commits, and static direct test importers. Missing indexed tests are shown as unavailable. Saved pytest outcomes require an exact baseline and suite match and appear as repository-level context. The heuristic is not calibrated.

Verified in Edge on ItsDangerous. At 672971d66a2ef9f85151e53283113f33d642dabd, serializer.py ranked first at 43.50/100: 25.00 for 22 branch points, 1.50 for six churn lines, 12.00 for three production importers, 0.00 for zero matching defect subjects, and 5.00 for one direct test importer. Checked the AST count, arithmetic, and [test import](https://github.com/pallets/itsdangerous/blob/672971d66a2ef9f85151e53283113f33d642dabd/tests/test_itsdangerous/test_serializer.py#L15). No saved pytest run matched that head's source and suite.

At c30678d19e37011890e2374cca04f7789e101793, timed.py scored 63.42/100: 18.75 for 15 branch points, 25.00 for 203 churn lines, 8.00 for two production importers, 6.67 for one possible defect-fix commit, and 5.00 for one direct test importer. Verified that the [cited commit](https://github.com/pallets/itsdangerous/commit/c30678d19e37011890e2374cca04f7789e101793) touched timed.py and that cited import lines existed. The dashboard displayed the saved revision-matched upstream pytest observation with 415 cases and no failures, errors, or skips. Tests cover exclusion of later commits, handling missing test links, and correct score arithmetic. The Docker-enabled suite passed 21 tests and skipped one opt-in test. Ruff, JavaScript syntax and git diff --check passed.

## Self-verifying Q&A · 2026-12-11

Added structured claim checks to the repository assistant. Direct imports are supported by pinned source lines, possible impacts are inferred from bounded static paths, and paired outcome claims are compared with completed repository-scoped Docker reports. Outcome proof includes baseline SHA, alternative tree, suite, image, exit codes and available pytest counts. Normal retrieval retains per-evidence classification metadata. The verifier abstains for missing, errored, incomplete or out-of-scope runs.

Verified all five classifications in Edge on ItsDangerous. Saved report d3951e52014b4874945c4b27e2449b03 pinned baseline c30678d19e37011890e2374cca04f7789e101793 and alternative tree 6d7814094d678eb50b3be736daf9ef2f2d229323. It recorded exit 0 for the original and exit 1 for the replay, with 415 pytest cases on each side and 98 replay failures. The same report experimentally verified “original passed, alternative failed” and contradicted “both passed.” The dashboard reopened the cited report. At the earlier revision 3703fbdedd13b2630dd9be75a3638408c193765d, the same paired claim returned Insufficient evidence.

At imported head 672971d66a2ef9f85151e53283113f33d642dabd, the direct serializer.py → signer.py import was supported by repository evidence. Potential exposure from signer.py to url_safe.py was inferred through the pinned imports [url_safe.py:10](https://github.com/pallets/itsdangerous/blob/672971d66a2ef9f85151e53283113f33d642dabd/src/itsdangerous/url_safe.py#L10) and [serializer.py:10](https://github.com/pallets/itsdangerous/blob/672971d66a2ef9f85151e53283113f33d642dabd/src/itsdangerous/serializer.py#L10). The verification is bounded to the supported claim types. It does not establish arbitrary conclusions from unrelated tests.
The Docker-enabled project suite passed 22 tests and skipped the opt-in Ollama test. Ruff, JavaScript syntax, and git diff --check passed.

## Multi-hop Temporal Graph RAG · 2026-12-11

Added issue-anchored multi-hop questions in the Repository assistant. It resolves the issue to a verified closing PR and merge, retrieves code changes from the merge's first-parent diff, and branches from the same merge to saved, matching paired experiments. The dashboard shows pinned code links, diff excerpts, and separate supported and experimentally verified classifications. Report joins require matching intervention SHA, the same repository, reachable baseline and suite revisions, and a valid completed observation.

Verified in Edge on ItsDangerous at 672971d66a2ef9f85151e53283113f33d642dabd:

| Issue and PR | Pinned code evidence | Verified paired evidence |
| --- | --- | --- |
| [Issue #150](https://github.com/pallets/itsdangerous/issues/150) → [PR #151](https://github.com/pallets/itsdangerous/pull/151) | [timed.py at merge 1a9b8d1](https://github.com/pallets/itsdangerous/blob/1a9b8d1f9968eb248bda69f39d373a6330b692ba/src/itsdangerous/timed.py#L3) | Omission report d3951e52014b4874945c4b27e2449b03, original passed, alternative failed 98 of 415 cases. An earlier-fix report was also returned and labeled separately. |
| [Issue #146](https://github.com/pallets/itsdangerous/issues/146) → [PR #152](https://github.com/pallets/itsdangerous/pull/152) | [_json.py at merge 981ade6](https://github.com/pallets/itsdangerous/blob/981ade6e73ff9ce420aa29143039de0aaccb9770/src/itsdangerous/_json.py#L1) | Reversal report a64abaa885034d499d50ff79a5a2ad9d, both snapshots passed all 415 cases. |

Cross-checked the PR merge SHAs against GitHub, merge ancestry against local Git, and paired counts against the saved reports. Both report links reopened from the dashboard. A pre-closure revision returned no chain. An unrelated file produced an incomplete answer without a fabricated code citation. Automated coverage checks that unrelated interventions and future test suites cannot join a historical chain. The Docker-enabled project suite passed 23 tests with one opt-in test skipped. Ruff, JavaScript syntax and git diff --check passed.

## File- and function-first Temporal Graph RAG · 2026-12-11

Added unnumbered file and qualified-function traces. CodeDNA resolves the selected Git snapshot, searches recent first-parent changes to the path, and compares function AST bodies so a neighboring edit does not become a function citation. Candidate PRs from Git commit subjects are verified against the GitHub merge SHA and an independently recorded issue closure before being joined to revision-scoped reports.

Verified in Edge at ItsDangerous head 672971d66a2ef9f85151e53283113f33d642dabd. Both an unnumbered question about TimestampSigner.timestamp_to_datetime and an unnumbered timed.py path query led to [issue #150](https://github.com/pallets/itsdangerous/issues/150), [PR #151](https://github.com/pallets/itsdangerous/pull/151), and [merge 1a9b8d1f9968eb248bda69f39d373a6330b692ba](https://github.com/pallets/itsdangerous/commit/1a9b8d1f9968eb248bda69f39d373a6330b692ba). The function citation points to [its exact definition at line 30](https://github.com/pallets/itsdangerous/blob/1a9b8d1f9968eb248bda69f39d373a6330b692ba/src/itsdangerous/timed.py#L30) and displays the UTC-aware conversion in its diff.

Both queries returned earlier-fix report 65705ec36fe64521be842f5dea5de1dd (original failed 97 of 414, alternative passed all 414) and omission report d3951e52014b4874945c4b27e2449b03 (original passed all 415, alternative failed 98). Checked counts against the saved reports and reopened the omission report from Edge. At pre-fix revision 3703fbdedd13b2630dd9be75a3638408c193765d, the trace found older issue #106 and PR #107 as code history, then returned insufficient evidence for a complete paired-test chain. It excluded issue #150 and both later reports. The full Docker- and Ollama-enabled suite passed 25 tests with one existing TestClient deprecation warning. Ruff, JavaScript syntax, and git diff --check passed.

## Second real repository verification · Click · 2026-12-11

At [downstream baseline fc5c7f45da0a4443f60ba2d322fe4bf829977739](https://github.com/pallets/click/commit/fc5c7f45da0a4443f60ba2d322fe4bf829977739), the function-first query `Trace ProgressBar.render_finish to paired test results` traced the [pinned definition](https://github.com/pallets/click/blob/150d1071d69c5cdad7de78590013ffe56cf9e3bb/src/click/_termui_impl.py#L156) to [Click issue #3571](https://github.com/pallets/click/issues/3571), [closing PR #3769](https://github.com/pallets/click/pull/3769), and [merge 150d1071d69c5cdad7de78590013ffe56cf9e3bb](https://github.com/pallets/click/commit/150d1071d69c5cdad7de78590013ffe56cf9e3bb). GitHub recorded the closure two seconds after the merge commit timestamp, so the downstream baseline was used for the verified issue citation.

The initial downstream omission reached the replay engine's merge-history limit. The successful experiment reversed the verified merge's first-parent change at the downstream baseline. Its isolated `CHANGES.md` resolution removed only the four lines introduced by PR #3769 and preserved the later pager entry. The alternative tree is `55dc5a5799afe6c3084ba4a71b418c2f8e57dad1`. Imported Git refs matched before and after the successful experiment.

Both containers used the [same upstream suite](https://github.com/pallets/click/tree/150d1071d69c5cdad7de78590013ffe56cf9e3bb/tests) at the merge, suite tree `76f88b0ced65a96973fcfaac74eff19e914dbff1`, with Python 3.12.16 and pytest 8.3.5. The generic pytest image hit a collection error. A diagnostic image then exposed shared failures from the missing `less` pager and unavailable snapshot imports in Python subprocesses. The final [Click image](evaluation/click-progressbar.Dockerfile) provided the pager, development-version metadata, and the extracted snapshot's import path for subprocesses. The experiment ran without network access using image `sha256:d3e1a60f252e23e4c3ab4d36d43c11ee9c7b5926e0df6bb043e4764b065a8f37`.

| Snapshot | Passed | Failed | Errors | Skipped | Exit | Wall time |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original | 1,969 | 0 | 0 | 25 | 0 | 7.656 s |
| Fix reversed | 1,963 | 6 | 0 | 25 | 1 | 8.437 s |

All six added failures came from the [upstream progress-bar regression test](https://github.com/pallets/click/blob/150d1071d69c5cdad7de78590013ffe56cf9e3bb/tests/test_termui.py#L111). Both iteration and manual updates stopped at 18, 14, and 0 for thresholds 3, 7, and 25 respectively, against the expected 20.

Saved dashboard report `60cf9084e4f94baea7f60192d87f7f07` under Click in the local registry. Raw report JSON is retained in `.codedna/click-progressbar-clean.json`. The Docker-enabled CodeDNA X suite passed 24 tests, with one opt-in Ollama test skipped and one existing TestClient deprecation warning.

At the merge timestamp and at its first parent `8b44edfff7d9a6c895fa804148c16b3a0bc9efb5`, the query returned `Insufficient evidence` and excluded both issue #3571 and the downstream report.
To reproduce, build `codedna-itsdangerous-pytest:local` from `evaluation/itsdangerous-pytest.Dockerfile`, then build `codedna-click-pytest:local` from `evaluation/click-progressbar.Dockerfile`. Start CodeDNA X with `CODEDNA_ENABLE_TESTS=1` and `CODEDNA_PYTEST_IMAGE=codedna-click-pytest:local`. In the counterfactual lab choose decision reversal, select the cited merge and downstream baseline, use first-parent changes, choose pytest, and set the suite revision to the merge. Supply issue 3571 and a `CHANGES.md` resolution made by removing only the target merge's added paragraph from the baseline file.

The anonymous GitHub REST quota was exhausted during repeat verification. The local browser verification used the existing authenticated GitHub CLI for live REST reads limited to public Click issues and PRs. This kept the evidence source the same and required no changes to the application's authentication code.

In Edge, verified all four citation links, opened the paired report from the answer, downloaded JSON with matching results, and reopened the saved report after reloading.

## GitHub CLI REST rate-limit fallback · 2026-12-11

Public GitHub REST requests now retry with the server's existing GitHub CLI login on HTTP 429 or a rate-limit HTTP 403. Direct lookups verify public repository visibility before retrying, and topic searches use a public-only qualifier. A missing CLI or failed retry preserves the normal evidence-unavailable behavior. The app delegates credential handling to the CLI and keeps the existing historical and citation checks.

Verified against live GitHub. A request to the same Click PR endpoint using the app's anonymous headers returned HTTP 403 with `X-RateLimit-Remaining: 0`. In Edge, the standard app launched with `uv run uvicorn codedna.app:app` answered `Trace ProgressBar.render_finish to paired test results` at `fc5c7f45da0a4443f60ba2d322fe4bf829977739` without the temporary authentication wrapper. It cited the pinned function, issue #3571, PR #3769, and merge `150d1071d69c5cdad7de78590013ffe56cf9e3bb`. Opened the existing report `60cf9084e4f94baea7f60192d87f7f07` from the answer, downloaded matching JSON, and reopened it after a reload. The report still showed 1,969 original passes and six failures after reversing the fix. This milestone reran Q&A and checked the saved Docker measurements.

The Docker-enabled CodeDNA X suite passed 31 tests with one opt-in Ollama test skipped and one existing TestClient deprecation warning. Ruff and git diff --check passed.

## First-parent downstream merge replay · Click · 2026-12-11

Omission can now replay later two-parent merges when first-parent replay is enabled. It starts at the omitted commit's first parent and applies each downstream mainline commit once, using its recorded first-parent tree change. The reconstructed history has synthetic single-parent commits. Reports show the replay mode and record the original parent for each applied commit. The default linear-history behavior remains available.

Omitted [PR #3769's merge 150d1071d69c5cdad7de78590013ffe56cf9e3bb](https://github.com/pallets/click/commit/150d1071d69c5cdad7de78590013ffe56cf9e3bb), verified from [Click issue #3571](https://github.com/pallets/click/issues/3571). Starting at its first parent `8b44edfff7d9a6c895fa804148c16b3a0bc9efb5`, the experiment replayed the [downstream pager merge fc5c7f45da0a4443f60ba2d322fe4bf829977739](https://github.com/pallets/click/commit/fc5c7f45da0a4443f60ba2d322fe4bf829977739). The first attempt reported a conflict in `CHANGES.md`. The explicit resolution preserved the downstream pager note and excluded only the four lines added by PR #3769. The synthetic alternative tree `55dc5a5799afe6c3084ba4a71b418c2f8e57dad1` matched the independently reconstructed reversal tree. A byte-level fingerprint of the managed Click repository matched before and after replay.

Both offline Docker runs used the upstream pytest suite pinned at the omitted merge, suite tree `76f88b0ced65a96973fcfaac74eff19e914dbff1`, and Click image `sha256:d3e1a60f252e23e4c3ab4d36d43c11ee9c7b5926e0df6bb043e4764b065a8f37`.

| Snapshot | Passed | Failed | Errors | Skipped | Exit | Wall time |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original downstream merge | 1,969 | 0 | 0 | 25 | 0 | 7.046 s |
| Downstream merge replayed without PR #3769 | 1,963 | 6 | 0 | 25 | 1 | 6.906 s |

All six failures were in the [upstream progress-bar regression test](https://github.com/pallets/click/blob/150d1071d69c5cdad7de78590013ffe56cf9e3bb/tests/test_termui.py#L111), at thresholds 3, 7, and 25 for both iteration and manual updates. Saved the cited dashboard report as `d1c2039ca29e4fe7b2540a1c1301123b`. The local JSON export is `.codedna/click-first-parent-omission.json`.

The regression test checked that the downstream merge contributes its change once, a side-branch target is rejected in first-parent mode, and the managed repository files remain unchanged. All six replay tests passed. The Docker-enabled project suite passed 32 tests with one opt-in Ollama test skipped and one existing TestClient deprecation warning. Ruff, JavaScript syntax, and git diff --check passed.

In Edge, the function-first answer linked to the new omission report. The report displayed first-parent replay and the paired result table. Its JSON download matched the stored replay and test data, and the saved report reopened after reloading the dashboard.

## Guided conflict resolution · Click · 2026-12-11

The dashboard now opens a saved replay conflict as an editable merged draft for each supported text file. It identifies the failed commit, provides a jump to the next conflict marker, and rejects submissions that still contain Git conflict boundaries. Retrying reuses the pinned experiment settings and saves a new report linked to the failed attempt. The manual JSON input remains available for conflicts without a safe guided draft. Drafts are bounded to 128 KiB total, which accommodates Click's roughly 68 KiB changelog.

Verified in Edge on the [Click PR #3769 omission](https://github.com/pallets/click/pull/3769) at [downstream merge fc5c7f45da0a4443f60ba2d322fe4bf829977739](https://github.com/pallets/click/commit/fc5c7f45da0a4443f60ba2d322fe4bf829977739). Reopened conflict report `e0198a44aaa24db28f8f9225884bdbb5` after refreshing, jumped to the markers in `CHANGES.md`, and verified an untouched draft was rejected. Submitted an edited file that kept the pager note and removed the four lines from the omitted merge. The reconstructed tree was `55dc5a5799afe6c3084ba4a71b418c2f8e57dad1`, and the byte-level fingerprint of the imported repository was unchanged.

The guided retry reran both isolated Docker containers with the same [upstream suite pinned at merge 150d1071](https://github.com/pallets/click/tree/150d1071d69c5cdad7de78590013ffe56cf9e3bb/tests) and Click image `sha256:d3e1a60f252e23e4c3ab4d36d43c11ee9c7b5926e0df6bb043e4764b065a8f37`.

| Snapshot | Passed | Failed | Errors | Skipped | Exit | Wall time |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original | 1,969 | 0 | 0 | 25 | 0 | 7.813 s |
| Guided replay without PR #3769 | 1,963 | 6 | 0 | 25 | 1 | 6.922 s |

All six failures were in Click's [upstream progress-bar regression test](https://github.com/pallets/click/blob/150d1071d69c5cdad7de78590013ffe56cf9e3bb/tests/test_termui.py#L111). Dashboard report `1e6eb4674c924073961c58e97698f2f0` links back to the conflict attempt. Verified the dashboard table and downloaded matching JSON to `.codedna/click-guided-report.json`. The Docker-enabled project suite passed 33 tests with one opt-in Ollama test skipped and one existing TestClient deprecation warning. Ruff, JavaScript syntax and diff checks passed.

## Side-by-side conflict blocks · Click · 2026-12-11

Saved conflict reports now show the replay and incoming text side by side for each parsed block. The operator can choose a side, remove the block contents, or edit the replacement. The dashboard blocks unresolved submissions and assembles the replacement file while retaining surrounding text. On a narrow screen the two sides stack. The full-file editor remains available for overrides and drafts without a recognized marker structure. The retry API and sandbox settings are unchanged.

Node checks covered multiple conflict blocks, empty sides, diff3 markers, custom marker widths, and malformed drafts. The Docker-enabled CodeDNA X suite passed 33 tests with one opt-in Ollama test skipped and one existing TestClient deprecation warning. Ruff, JavaScript syntax and diff checks passed.

In Edge, reopened Click conflict report `e0198a44aaa24db28f8f9225884bdbb5` at downstream merge `fc5c7f45da0a4443f60ba2d322fe4bf829977739`. Verified the two-column desktop layout, stacked narrow layout, both side choices, and the unresolved-block guard. Selected the incoming block, edited out only the four lines from [PR #3769](https://github.com/pallets/click/pull/3769), and kept the later pager entry. Submitting the block reconstructed tree `55dc5a5799afe6c3084ba4a71b418c2f8e57dad1`. The imported repository's byte-level fingerprint was unchanged.

The retry reran the same [pinned upstream pytest suite](https://github.com/pallets/click/tree/150d1071d69c5cdad7de78590013ffe56cf9e3bb/tests) in isolated Docker containers using image `sha256:d3e1a60f252e23e4c3ab4d36d43c11ee9c7b5926e0df6bb043e4764b065a8f37`.

| Snapshot | Passed | Failed | Errors | Skipped | Exit | Wall time |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original | 1,969 | 0 | 0 | 25 | 0 | 6.891 s |
| Block-resolved replay without PR #3769 | 1,963 | 6 | 0 | 25 | 1 | 6.500 s |

All six failures were in the [progress-bar regression test](https://github.com/pallets/click/blob/150d1071d69c5cdad7de78590013ffe56cf9e3bb/tests/test_termui.py#L111). The dashboard saved report `5a4786cb949b4a599e17d637550e23e2`. Verified the result table and downloaded matching JSON to `.codedna/click-side-by-side-report.json`.

## Common base and resolved diff preview · Click · 2026-12-11

New replay conflicts use Git diff3 drafts. The editor shows the replay, the common base used for that replay step, and the incoming change. Any available version can seed the block resolution. Older two-way reports remain editable and show that base content is unavailable.

The preview endpoint shows the proposed replacements as a bounded unified diff against the pinned original baseline. It does not run tests or save an experiment. Editing a block clears the old preview. Edge verified that the common-base column exactly matched the four lines from Click PR #3769, choosing the base copied those lines into the editor, and the custom resolution preview showed exactly four deletions with no additions. The downstream pager note was retained. Verified that editing the block invalidated the old preview and refreshing it reproduced the same diff.

The new conflict report `9676376c49e14b02af177993fc66ff71` was generated by omitting [merge 150d1071](https://github.com/pallets/click/commit/150d1071d69c5cdad7de78590013ffe56cf9e3bb) and replaying [downstream merge fc5c7f45](https://github.com/pallets/click/commit/fc5c7f45da0a4443f60ba2d322fe4bf829977739). Submitting the previewed resolution rebuilt tree `55dc5a5799afe6c3084ba4a71b418c2f8e57dad1`. The byte-level fingerprint of the imported repository was unchanged. The retry used the same pinned upstream suite and isolated Click Docker image as the previous run.

| Snapshot | Passed | Failed | Errors | Skipped | Exit | Wall time |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original | 1,969 | 0 | 0 | 25 | 0 | 7.281 s |
| Resolved replay without PR #3769 | 1,963 | 6 | 0 | 25 | 1 | 7.453 s |

All six failures came from the [upstream progress-bar regression test](https://github.com/pallets/click/blob/150d1071d69c5cdad7de78590013ffe56cf9e3bb/tests/test_termui.py#L111). Verified the dashboard results and matching JSON download for report `4ced66f7de1e4610b04e7c39668d9584` in `.codedna/click-three-way-report.json`.

The Docker-enabled CodeDNA X suite passed 33 tests with one opt-in Ollama test skipped and one existing TestClient deprecation warning. Coverage now checks the Git base section, exact replacement diff, and that previewing creates no experiment report. Ruff, JavaScript syntax and diff checks passed.

## Saved conflict choices and final diff · Click · 2026-12-11

The dashboard records each block's selected replay, common base, incoming, empty, or custom resolution, linked to the source conflict report, failed commit, and file. Full-file edits are labeled separately. Choices from earlier retry steps carry into subsequent reports. A successful guided retry computes the final diff from the original baseline to the reconstructed Git tree before temporary objects are cleaned up. The dashboard and JSON download retain that bounded, redacted diff, including changed files outside the conflict editor.

In Edge, reopened Click's diff3 conflict report `9676376c49e14b02af177993fc66ff71` for [downstream merge fc5c7f45](https://github.com/pallets/click/commit/fc5c7f45da0a4443f60ba2d322fe4bf829977739). Started from the incoming block and removed only the four lines from [PR #3769](https://github.com/pallets/click/pull/3769). The new report recorded `CHANGES.md` block 1 as a custom resolution. Its final diff showed those four deletions, matched the changelog preview, and also included `src/click/_termui_impl.py` and `tests/test_termui.py`. The reconstructed tree remained `55dc5a5799afe6c3084ba4a71b418c2f8e57dad1`. The imported repository's byte-level fingerprint was unchanged.

The retry ran the same pinned Click suite and Docker image as the previous experiment.

| Snapshot | Passed | Failed | Errors | Skipped | Exit | Wall time |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original | 1,969 | 0 | 0 | 25 | 0 | 7.219 s |
| Resolved replay without PR #3769 | 1,963 | 6 | 0 | 25 | 1 | 7.484 s |

All six failures came from the [upstream progress-bar regression test](https://github.com/pallets/click/blob/150d1071d69c5cdad7de78590013ffe56cf9e3bb/tests/test_termui.py#L111). Verified that report `fed43fa6bcec421c95f3c0d56c2e4089` displayed the choices and diff after reloading Edge and that the JSON download matched. The export is `.codedna/click-conflict-audit-report.json`.

The Docker-enabled CodeDNA X suite passed 33 tests with one opt-in Ollama test skipped and one existing TestClient deprecation warning. The API regression test checks invalid choice counts, stored choices, and the final diff from the replayed tree. Ruff, JavaScript syntax and diff checks passed.

## Reuse saved replay resolutions · Click · 2026-12-11

Completed replay reports now offer **Use saved resolutions in new replay**. The dashboard loads the source settings and allows the operator to edit the new replay inputs. Replacement bytes stay in private registry metadata. A saved edit is applied only when the conflicted commit, paths, replay tree, merge base, and incoming revision match. A mismatch stops at the conflict for review. The new report records the source report, marks applied replay steps, and preserves their recorded block choices.

Older reports contain hashes, choices, and a bounded diff, so they cannot act as exact replacement sources. A fresh guided resolution creates a reusable report.

In Edge, reopened Click's `CHANGES.md` conflict from the [PR #3769 omission](https://github.com/pallets/click/pull/3769) at [downstream merge fc5c7f45](https://github.com/pallets/click/commit/fc5c7f45da0a4443f60ba2d322fe4bf829977739). Resolved it once to create source report `0d5509e489e3402b8ffb1f5309600fa4`, then used its reuse button to start a new experiment. The new request supplied the source report ID with no manual replacements. The replay used the saved resolution at the downstream merge and produced the same tree `55dc5a5799afe6c3084ba4a71b418c2f8e57dad1`, diff, and custom block choice. The byte-level fingerprint of the managed Click repository was unchanged.

The new replay used the same [pinned upstream suite](https://github.com/pallets/click/tree/150d1071d69c5cdad7de78590013ffe56cf9e3bb/tests) and isolated Click image.

| Snapshot | Passed | Failed | Errors | Skipped | Exit | Wall time |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original | 1,969 | 0 | 0 | 25 | 0 | 6.562 s |
| Replay with saved resolution | 1,963 | 6 | 0 | 25 | 1 | 6.360 s |

All six failures were from the [upstream progress-bar regression test](https://github.com/pallets/click/blob/150d1071d69c5cdad7de78590013ffe56cf9e3bb/tests/test_termui.py#L111). Verified the source reference in dashboard report `5b5eb1c933994238a426f16be0b4dde0` and checked its JSON download at `.codedna/click-reused-resolution-report.json`. The download excludes private replacement text.

The Docker-enabled CodeDNA X suite passed 33 tests with one opt-in Ollama test skipped and one existing TestClient deprecation warning. Regression tests exercise same-repository reuse, cross-repository rejection, and a mismatched context that stops before tests. Ruff, JavaScript syntax, and diff checks passed.

## Saved resolution at a later Click baseline · 2026-12-11

Used source report `0d5509e489e3402b8ffb1f5309600fa4`, which recorded a `CHANGES.md` resolution at merge `fc5c7f45da0a4443f60ba2d322fe4bf829977739`. The later experiment targeted [Click merge f36d58bbd7f188178de2d4fe1d0292c510375ca7](https://github.com/pallets/click/commit/f36d58bbd7f188178de2d4fe1d0292c510375ca7), two first-parent merges after the original baseline. The positive replay omitted PR #3769's merge and pinned the upstream suite at the later baseline. The mismatch control attempted to reverse the pager change at that same later baseline using the same saved source.

### Matching resolution and paired Docker tests

In Edge, opened the source report, selected **Use saved resolutions in new replay**, changed the baseline and suite revision, and ran with the manual editor empty. The saved resolution applied at `fc5c7f45da0a4443f60ba2d322fe4bf829977739`. First-parent replay then applied `cbd7a4109da16ce58f54c2a618b4c986e3041fcf` and `f36d58bbd7f188178de2d4fe1d0292c510375ca7` without further resolutions. The reconstructed tree was `7c55016bc9500edfe9c0e577da584a68ff868612`. The changelog diff still contained exactly the four deletions from the omitted PR and no additions.

Both isolated Docker containers used image `sha256:d3e1a60f252e23e4c3ab4d36d43c11ee9c7b5926e0df6bb043e4764b065a8f37` and suite tree `23c6a314ccda6f3d67996410c5ea44295e43e077`.

| Snapshot | Passed | Failed | Errors | Skipped | Exit | Wall time |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original at later baseline | 1,971 | 0 | 0 | 25 | 0 | 7.875 s |
| Later replay with saved resolution | 1,965 | 6 | 0 | 25 | 1 | 7.797 s |

All six failures came from the [progress-bar regression test in the later suite](https://github.com/pallets/click/blob/f36d58bbd7f188178de2d4fe1d0292c510375ca7/tests/test_termui.py). Saved and verified dashboard report `da9de39eb333457c8a915200d848582a`, exported to `.codedna/click-later-reuse.json`.

### Mismatched resolution

The [pager PR #3764](https://github.com/pallets/click/pull/3764) reversal hit the same failed commit and the same `CHANGES.md` path. The reversal used a different replay tree and exchanged the merge base and incoming revision relative to the stored forward replay. CodeDNA X applied zero saved resolutions, displayed the conflict editor and mismatch notice, and recorded tests as `Not run`. Saved and verified dashboard report `3004da0d5f37409a8cf6e520a23d0185`, exported to `.codedna/click-later-reuse-mismatch.json`.

The managed Click repository's byte-level fingerprint matched before and after both runs. The Docker-enabled CodeDNA X suite passed 33 tests with one opt-in Ollama test skipped and one existing TestClient deprecation warning. Ruff, JavaScript syntax, and diff checks passed.

## Clean checkout and portfolio demonstration · 2026-12-11

Cloned CodeDNA X at `6e92884a822eb657db075d18cdceebd4713b465a` without local Git object sharing. Initialized a fresh virtual environment and empty application state, synced the lockfile, seeded the invoice demo, started the loopback dashboard and imported Click from GitHub. The workstation supplied Git, uv, Docker Desktop, existing GitHub CLI authentication and cached build layers. Fixed stray plus signs in the base pytest Dockerfile and verified both image builds from the checkout.

At the later pinned revision the initial function query verified issue #3571, PR #3769 and the merge, and abstained on test outcomes. Guided manual resolution of the pager conflict produced dashboard report `6cb7d91e53e6418ea16133d9abdf789f` (1,969 original passes, 1,963 alternative passes and six failures). Reusing that choice two merges later on the rebuilt runner produced report `dc7349418cfe46b28682b2dc65aef94e` (1,971 original passes, 1,965 alternative passes and the same six failures). Each snapshot skipped 25. Byte-level checks of the managed Click import matched before and after replay. The final dashboard trace linked both report IDs as experimentally verified observations.

Updated the README, [walkthrough and dashboard screenshots](docs/click-reproduction.md), and [structured result extract](docs/click-results.json). The clean-checkout Docker-enabled project suite passed 33 tests with one skipped. The skipped Ollama integration test then passed separately. Ruff and JavaScript syntax checks passed. One existing Starlette TestClient deprecation warning remains. Next release check is hosted CI, subject to owner approval for remote publication.

## Local release checks and portfolio materials · 2026-12-12

Updated the Windows and Linux GitHub Actions workflow to select Python 3.12 explicitly, use read-only repository permissions, and check dashboard JavaScript syntax. The Linux job now builds and starts Compose, seeds the invoice demo, checks the dashboard and repository API over HTTP, and collects logs on failure. A local run exposed a startup race that returned an empty response. The corrected smoke step passed from a fresh Compose volume on Docker Desktop's Linux engine. It served the workspace and returned invoice-ledger at `083924d0978878c85a7cef43e9f5ef19126caeac`.

Locked dependency sync, Ruff, JavaScript syntax, and Git diff checks passed. The default pytest run passed 32 tests with two opt-in checks skipped. The paired Docker check passed separately. Ollama first refused the connection while stopped and then timed out during the cold run. After a direct embedding completed, the separate semantic retrieval test passed in 28.93 seconds. The existing Starlette TestClient deprecation warning remains.

Added contribution instructions and [résumé, LinkedIn, portfolio, and interview drafts](docs/portfolio.md) using the measured Click results. The checkout has no Git remote. Hosted CI is pending an owner-approved repository destination and push.

## First hosted GitHub Actions run · 2026-12-12

Created the private Feronic77/codedna-x repository and pushed commit `24134606374f39878860c7ef894346e75bf53f16` to main. The [first hosted run](https://github.com/Feronic77/codedna-x/actions/runs/48927423084) passed on Windows and Ubuntu. Each runner passed 32 tests with two opt-in checks skipped and the existing Starlette warning. Ubuntu separately passed the paired Docker test and served the dashboard and seeded invoice repository through Compose. Live Ollama was checked locally in the previous milestone.

The first run also reported the Node 20 deprecation for the checkout and uv setup actions. The workflow now pins Node 24 versions of both actions by commit and disables persistent checkout credentials.

## Public release candidate review · 2026-12-12

Reviewed the private repository at `fd98c1b420ed726c282de673fc2be9fc022d22dd`. The [second hosted CI run](https://github.com/Feronic77/codedna-x/actions/runs/48927600164) passed on Windows and Ubuntu, including the paired Docker and Compose checks on Ubuntu. The Node 20 annotation cleared.

Scanned 243 historical blobs for common credential formats, user home paths, and sensitive filenames. The checks returned no matches. Reviewed the three existing PNGs and their metadata, verified the published-document paths and the Click counts in the structured result extract, and attributed the Click code shown in the evidence screenshot.

From a fresh GitHub clone, installed locked dependencies, seeded the invoice demo, opened the dashboard and OpenAPI reference, checked cited import evidence, and reconstructed the invoice history in replay-only mode. That run omitted `7045247dd33207aae4aa9be8a22afd126d35a023` from baseline `1aee547e0c26c555035821b6c0bc16d0ae34970f` and returned alternative tree `766fbe50bd1262106acc27e21fc7b75472b858e3`. Updated the README and screenshot to match the verified flow. [Draft v0.1.0 release notes](docs/release-v0.1.0.md)

Public visibility and release publication remain owner decisions.

## v0.2 development · retrieval, coverage, and risk · 2026-12-12

### Labeled history traces

Run `uv run python -m evaluation.history_trace .codedna/history-trace.json` with authenticated GitHub CLI. This creates a fresh registry and calls the normal Q&A endpoint. It tests issue, file and function queries on pinned Click and ItsDangerous history. It also tests pre-closure cutoffs, unrelated files, missing functions, and controlled exact file moves built on top of each real repository. The case labels require the specific issue, PR, merge and source path. Function citations must also match the exact definition line. With an empty experiment registry every case must abstain on paired test outcomes.

The trace now follows exact first-parent file moves when the source blob identifies one path on each side. It cites the historical filename at the closing merge. An addition or copy starts a new lineage, and duplicate blobs stop exact-move traversal. Automated tests check an exact move, a copy, and an ambiguous move. Changes to the qualified function name and file moves made alongside edits remain open.

| Check | Before | After |
| --- | ---: | ---: |
| Strict case labels matched | 11 / 16 | 14 / 16 |
| Exact-file-move cases matched | 0 / 4 | 3 / 4 |
| Pre-closure, unrelated-file and missing-symbol controls passed | 6 / 6 | 6 / 6 |
| Questions that abstained on missing paired test observations | 16 / 16 | 16 / 16 |

Both remaining strict mismatches were file-only ItsDangerous questions. They returned a verified chain for [issue #347](https://github.com/pallets/itsdangerous/issues/347), [PR #374](https://github.com/pallets/itsdangerous/pull/374), and [serializer typing changes in the same file](https://github.com/pallets/itsdangerous/blob/385c0eb7501b121b1fddafe19c547073f5a458a0/src/itsdangerous/timed.py#L20). The benchmark labels target issue #150. Asking for the timestamp function explicitly recovered issue #150 both before and after its file was moved with the new lookup. The controlled changes are synthetic file moves on real upstream trees.

### Paired coverage measurements

The updated pytest image includes Coverage.py. The two offline Docker snapshots for [ItsDangerous issue #150](https://github.com/pallets/itsdangerous/issues/150) used baseline and suite `c30678d19e37011890e2374cca04f7789e101793`, suite tree `f24ab812ce8bb5f94965fe67b405c2618b553247`, and image `sha256:45ca3ad811fd50a3981b4a9a238dcf88d184386970791152c002d39855ad9517`. Verified the saved API report `c0609baff6f94a2a902c882f93f80278` in Edge and checked that both displayed fractions matched the JSON.

| Snapshot | Passed | Failed | Lines covered under src/ |
| --- | ---: | ---: | ---: |
| Original | 415 | 0 | 498 / 498 |
| Replay omitting the timestamp fix | 317 | 98 | 489 / 496 |

A separate diagnostic run ignored the Python deprecation warning in the unchanged upstream tests. The replay then passed 401 tests and failed 14, with 496 of 496 executable statements covered. The original again passed 415 of 415. The diagnostic illustrates that executing every line can still leave incorrect behavior. Coverage is measured inside the pytest process, with no subprocess coverage. Raw reports are in the ignored local state directory.

### Risk ranking pilot

Run `uv run python -m evaluation.risk_backtest .codedna/risk-backtest.json` to rank each affected file at the first parent of its known fix. Scores used only history available at that parent.

| Later fix target | Risk rank | Churn-only rank |
| --- | ---: | ---: |
| Click progress-bar implementation | 5 of 44 | 8 of 44 |
| ItsDangerous timestamp implementation | 4 of 12 | 6 of 12 |

Both selected files ranked higher with the risk heuristic. These two previously investigated fixes form a retrospective pilot. Broad predictive validation requires a larger, independently labeled set of future defect windows and comparison files.

Verification passed with 34 project tests, one opt-in Ollama skip, and the existing TestClient deprecation warning. Ruff, JavaScript syntax, and Git whitespace checks passed. The live benchmark artifacts are `.codedna/history-trace-full-before.json` and `.codedna/history-trace-after.json`. The coverage observation is `.codedna/coverage-dashboard.json` and the ranking pilot is `.codedna/risk-backtest.json`. Next, expand the independently labeled evaluation set and add tests for changes to function names before broadening lineage rules.

## v0.2.0 candidate · ambiguous traces and function renames · 2026-12-12

### Trace choices and function history

File-only traces return up to five distinct verified closing chains from at most 12 PR candidates, with an explicit ambiguity result when several choices match. Selecting an issue in the dashboard keeps the repository and revision and submits an issue-scoped trace. The initial three-choice limit excluded the fourth verified ItsDangerous change, issue #150. The revised limit covers it and keeps the query bounded. Function-specific retrieval keeps its focused result.

A function rename is accepted within the same module or class scope when the old definition disappeared and the complete parsed definition matches uniquely on both sides once its name is ignored. Copies, duplicate implementations and scope changes stop this part of the history search. Tests cover the positive rename, duplicate predecessors and successors, and copies. On both upstream histories the benchmark adds a controlled file move and a separate function rename without executing imported code.

In Edge at ItsDangerous revision `672971d66a2ef9f85151e53283113f33d642dabd`, the file-only trace showed choices for [issue #150 and PR #151](https://github.com/pallets/itsdangerous/pull/151) and [issue #347 and PR #374](https://github.com/pallets/itsdangerous/pull/374). Selecting #150 removed unrelated chains. The function query directly cited [the original declaration at line 30](https://github.com/pallets/itsdangerous/blob/1a9b8d1f9968eb248bda69f39d373a6330b692ba/src/itsdangerous/timed.py#L30). The blank report registry correctly left the experimental outcome unverified.

### Expanded change-risk check

Scored six manually selected defect targets at each fix's first parent. Compared the unchanged heuristic with churn alone across candidate production modules and retained rank intervals for ties. The heuristic placed three targets higher and tied on the other three. This check used known fixes, so it provides no estimate of future defect probabilities.

| Fix | Heuristic rank | Churn-only rank |
| --- | ---: | ---: |
| [Click #3769](https://github.com/pallets/click/pull/3769) | 5 / 44 | 8 / 44 |
| [ItsDangerous #151](https://github.com/pallets/itsdangerous/pull/151) | 4 / 12 | 6 / 12 |
| [pytest #13976](https://github.com/pytest-dev/pytest/pull/13976) | 7 / 146 | 7 / 146 |
| [pytest #14098](https://github.com/pytest-dev/pytest/pull/14098) | 10 / 146 | 20–146 / 146 |
| [Requests #7309](https://github.com/psf/requests/pull/7309) | 1 / 27 | 1 / 27 |
| [Requests #2754](https://github.com/psf/requests/pull/2754) | 1 / 83 | 1 / 83 |

Reproduce with `uv run python -m evaluation.risk_backtest .codedna/risk-backtest-v02.json`. The output includes each pinned fix and scoring revision. The pytest analysis emitted warnings about invalid escape sequences in upstream source while parsing it as data.

### Candidate verification

The Docker-enabled local suite passed 35 tests, with one opt-in Ollama skip and the existing Starlette TestClient warning. Locked dependency sync, Ruff, JavaScript syntax and Git whitespace checks passed. Docker Compose served the dashboard and returned a freshly seeded invoice repository at `77b5ae23500eb4b126d9a2f49bd1c42a78ed61ca`. The existing CI HTTP retry handled an empty startup response. [Draft release notes](docs/release-v0.2.0.md)

Hosted CI for this candidate requires pushing the candidate commit to a remote. The public v0.1.0 release remains the published version.

The final live trace benchmark passed 18 of 18 cases under the updated labels. Both controlled function renames passed, all six negative controls passed, and all 18 questions abstained on missing paired test outcomes. ItsDangerous file questions required both target chains. The earlier 16-case strict-label scores used different expectations for file-only results and cannot be compared directly. Full results are in `.codedna/history-trace-v02-final.json`.

## v0.3 development · held-out evaluation · 2026-12-12

Froze the [labels](evaluation/heldout_labels.json) at commit `4c2b40f` before scoring the release implementation. The benchmark covers Black, Packaging and attrs across four pinned first-parent windows. The v0.2 trace baseline matched 15 of 16 cases. The remaining Black file query found the f-string fix but missed the case-block fix at candidate 28. The evaluator validates pinned issue, PR, merge and source links, checks ancestry at each historical cutoff, and uses an empty experiment registry.

The risk check scored files at each window's start and evaluated nine labeled file targets from 11 fixes. The heuristic beat churn on four targets, tied on two and lost on three. These are retrospective comparisons on a convenience sample, with no probability calibration. [Benchmark instructions and results](docs/heldout-evaluation.md)

Added bounded trace continuation for file queries. The dashboard keeps the requested revision and prior evidence while searching further in the same candidate list. Regression tests verify that a page without a match can still offer continuation. The Docker-enabled project suite passed 35 tests and skipped the optional Ollama check. Ruff, JavaScript syntax and Git whitespace checks passed. The existing Starlette TestClient warning and Black's upstream AST escape-sequence warnings were observed.

The follow-up matched 16 of 16 frozen questions with continuation enabled. Both runs abstained on missing paired test outcomes for all 16. In Edge, offsets 7, 16 and 24 exposed Black issue #3850 while retaining issue #4350 and the pinned revision. Actual outputs are in `.codedna/heldout-v02-trace.json`, `.codedna/heldout-v03-trace.json` and `.codedna/heldout-v02-risk.json`.

## v0.3.0 confirmation and prospective risk · 2026-12-12

Froze nine questions on typing-extensions and Jinja in `4be9d10` before the live run. The first page met five labels. Continuing met six and recovered typing-extensions issue #556 alongside #645. The two requests took 36.288 and 41.430 seconds. All nine responses abstained on paired tests. Three Jinja cases missed their labels because GitHub's explicit close events did not identify a PR closer. Jinja #1253 was also outside the pinned revision. Kept all three misses in the report. [Confirmation results](docs/heldout-evaluation.md#independent-confirmation)

Froze risk and churn ranks for 511 files in Black, Packaging, and attrs. Verified the stored rank intervals and checksum against the original artifact. The 30-day window closes January 11, 2027 at 04:48:52 UTC. The scoring protocol requires labeling later verified behavior fixes before checking the frozen ranks. [Prospective study](docs/prospective-risk-study.md)

Prepared the project and lockfile version bump and [draft release notes](docs/release-v0.3.0.md).

After restarting Docker Desktop, the candidate passed 35 tests with one opt-in Ollama skip and the existing TestClient warning. Locked dependency sync, Ruff, JavaScript syntax, and the local Compose dashboard smoke check passed. The seeded demo revision was `d08fd30d7970222a960648b763df092307da2d52`. Hosted CI for v0.3.0 awaits owner approval to push the candidate to the public repository.

## Trace lookup performance · 2026-12-12

Batched candidate PR metadata reads by page through the authenticated GitHub CLI. The batch checks public repository identity, and the existing REST fallback remains available. Multi-hop traces skip the prose lookups used by architectural decision views. Exact merge matching, issue closure events, revision cutoffs and local ancestry checks remain in the citation path.

All nine confirmation questions returned identical citations, choices, offsets, classifications and scoring before and after. In a serial repeat using a clean checkout of `a6366d0` as baseline, the typing-extensions file query took 95.84 s before and 18.06 s after across two pages. The Jinja file query took 72.29 s before and 23.67 s after. An earlier comparison with concurrent local checks had different timings, including a slower Jinja response. These are live-network samples. [Timing and methodology](docs/heldout-evaluation.md#batched-pr-lookups)

The Docker-enabled suite passed 36 tests with one opt-in skip. The additional exact-merge regression also passed in isolation. Ruff, JavaScript syntax and Git whitespace checks passed. Raw artifacts remain under `.codedna` with names beginning `v03-performance-` and `v03-serial-`.

## v0.3.0 performance candidate CI · 2026-12-12

Updated the candidate branch to `80943f7396d9a3b4c2c0d4b2f3b564df3c534a17` with the batched trace lookups and measured results in the release notes. The [hosted CI run](https://github.com/Feronic77/codedna-x/actions/runs/48958236701) passed on Windows and Ubuntu. Each standard suite reported 36 passes, two opt-in skips and the existing TestClient warning. Ubuntu separately passed the paired Docker test and the Compose dashboard check. The latest published release remains v0.2.0.

## Edited Python file moves · 2026-12-12

File-first and function-first history now follow an edited move when Git reports at least 80% similarity, the commit has exactly one Python deletion and one Python addition, and both regular-file blobs have unique locations. An edited move is reported as an inference. Its preceding issue, PR, merge, and source links still require their original verification. Test fixtures exercise a clear edited move, edited copies, a duplicate source, competing deletions, a delete-and-recreate sequence, and an unrelated rewrite.

Run `uv run python -m evaluation.history_trace .codedna/v03-edited-move-verified.json --edited-move` to reproduce the live check. It adds an edited file move and a separate symbol rename over pinned Click and ItsDangerous commits in managed fixtures. The suite checks the historical links and the inference note through the Q&A API. The prospective risk study still closes January 11, 2027.

The live benchmark passed 18 of 18 questions. All six edited-move cases included the inference note, and all 18 answers abstained on missing paired test outcomes. The Docker-enabled local suite passed 43 tests with one opt-in Ollama skip and the existing Starlette warning. Ruff, JavaScript syntax, and Git whitespace checks passed. The edited-move change is a separate local commit after the hosted release candidate.

## Prospective risk follow-up scorer · 2026-12-12

Added `evaluation.risk_followup` to compare independently reviewed fixes against the frozen risk and churn ranks. It checks the snapshot SHA-256, refuses an open window, verifies merge timestamps and first-parent ancestry, and checks each labeled production path against the pinned fix diff. The report records both input checksums, per-repository comparisons, exclusions and targets missing from the frozen roster. Repeated labels for a file count once per repository.

Four controlled tests passed, covering tied ranks, duplicate target paths, out-of-window merges, mismatched paths, older review heads, and incomplete rosters. Invoked the CLI on the real frozen snapshot before the close date. It refused to read outcome labels or create a report. No study results have been scored. [Study protocol and command](docs/prospective-risk-study.md#produce-the-final-comparison)

The Docker-enabled suite passed 46 tests with one opt-in skip. The four-test scorer check was rerun after adding the aggregate report case and passed. The existing Starlette warning remains. Ruff and Git whitespace checks passed.

## v0.3.0 public release · 2026-12-12

With owner approval, fast-forwarded main to `80943f7396d9a3b4c2c0d4b2f3b564df3c534a17` and published [CodeDNA X v0.3.0](https://github.com/Feronic77/codedna-x/releases/tag/v0.3.0). Verified that the published tag resolves to that reviewed commit and that the public latest-release URL returns v0.3.0 without authentication. The tagged commit passed [Windows and Ubuntu CI](https://github.com/Feronic77/codedna-x/actions/runs/48958236701). The edited-move and prospective-scoring changes are follow-up work.

## Explain incomplete issue closure · 2026-12-12

Explicit issue traces, direct closure lookups, and the decision view can now display related PRs when the issue's close timeline cannot verify the closer. The diagnostics confirm public repository identity and reachable merge commits at the selected revision. They distinguish links observed through GitHub today from historical verification. Diagnostics stay outside verified citation chains and do not contribute paired test evidence. File-first and function-first candidate discovery skip the extra request.

Verified live in Edge at Jinja revision `767b23617628419ae3709ccfb02f9602ae9fe51f`. The issue #2027 trace and architecture view showed [related PR #2029](https://github.com/pallets/jinja/pull/2029) and merge `1dc04bccf9384cced4262d7ca7157638b0ebd970`, with insufficient closure evidence. Selecting the merge's first parent hid the association. Controlled API tests also check that private PRs do not appear and that related merges cannot upgrade a closure claim.

## Read-only experiment merge history · 2026-12-12

Saved first-parent omission reports now open a Merge history view with original parent links and recorded replay status. The view identifies side-branch ancestry from Git and marks direct replay, omission, and the commit where a replay stopped from the saved experiment. It displays up to 80 original commits and examines up to 80 side-branch commits per displayed replayed merge. Full merge-graph reconstruction remains open.

Verified in Edge using Click report `da9de39eb333457c8a915200d848582a` at baseline `f36d58bbd7f188178de2d4fe1d0292c510375ca7`. The view showed eight commits, 12 original parent links, three directly replayed merges, three commits linked through those merges' side ancestry, and omitted PR #3769 merge `150d1071d69c5cdad7de78590013ffe56cf9e3bb`. Cross-checked every displayed parent list and side-ancestry link with Git and followed a merge-parent link in the dashboard. The managed repository and the report database were byte-identical after the browser check. The existing paired Docker results stayed visible with 1,971 passes and 25 skips at baseline and 1,965 passes, six failures, and 25 skips in the replay. The browser check reused those measurements.

The controlled fixture checked both parents, side-branch ancestry, stopped replay status, truncation, repository scoping, and source immutability. The Docker-enabled suite passed 48 tests with one opt-in Ollama skip and the existing TestClient warning. Next implementation step for merge support is to define and test the desired behavior for rebuilding a merge with separate alternative parent histories in a controlled fixture.

## Branch-preserving omission · 2026-12-12

The experiment API and dashboard now offer opt-in branch reconstruction for omissions. The engine replays affected descendants in topological order, retains unaffected parents, checks historical merge trees and saves ordered original and alternative parent IDs. Two controlled tests covered independent edits on both branches, a side-branch omission, a manual historical merge edit, a new merge conflict and rejection of a stale resolution. The source and managed Git fingerprints matched before and after the controlled replay.

In Edge, omitted Click PR #3769 merge `150d1071d69c5cdad7de78590013ffe56cf9e3bb` and used `f36d58bbd7f188178de2d4fe1d0292c510375ca7` as baseline and pytest suite. Conflict report `664760ad783f4f7da75f17323e8909be` stopped on side commit `1f9cd54f686eb343cec714230ad825ce972739ab`. In the CHANGES.md editor, retained the pager entry for PR #3764 and removed the omitted progress-bar entry. The successful retry saved dashboard report `ec71f20bbd7c466a8810a188e2ed8579`. Reopened it in Edge, checked the results table and rebuilt parent display, and verified all five replay steps against Git, including three two-parent merges.

Fresh Docker runs used image `sha256:d3e1a60f252e23e4c3ab4d36d43c11ee9c7b5926e0df6bb043e4764b065a8f37`. Baseline had 1,971 passes and 25 skips. The alternative had 1,965 passes, six failures and 25 skips. All failures were variants of test_progressbar_lands_on_final_position. The final tree `7c55016bc9500edfe9c0e577da584a68ff868612` matched first-parent report `da9de39eb333457c8a915200d848582a`. Failure and skip records matched after normalizing Python object addresses in assertion messages. This equivalence was observed for this case only.

The supported range is 200 affected descendants with at most two parents each. Historical merges with manual edits stop for review. The next merge milestone is to expose the difference between a historical merge and Git's automatic result for review before attempting to carry those edits forward. [Replay rules](ARCHITECTURE.md#branch-preserving-omission)

The full Docker-enabled suite passed 50 tests in 85.90 seconds with one optional Ollama skip and the existing Starlette TestClient warning. Ruff, JavaScript syntax and Git whitespace checks passed.

## Historical merge edit review and transfer - 2026-12-12

Branch-preserving omission now pauses when Git cleanly merges the original parents but produces a different tree from the recorded merge. The dashboard shows the historical diff and a proposed three-way transfer onto the rebuilt merge. Approval retries from the saved settings, rechecks the trees and previews, and records the approval in the new report. The sandbox pytest runner now includes the extracted repository root after src and tests to support Click's earlier flat package layout.

Verified in Edge on Click at `466d0add86f48502db9c02c32e30287d39ab866b`, omitting second-parent merge `856f0b72c8d91d1abbdaff97eecb1528810f5eb2`. Review `d273b2b6608241ef915acea9501cafdd` showed the removal of a two-line ZSH completion entry in CHANGES.rst. Both previews matched. After approval, report `d010d1cb573f45d196cd724ccb7350cf` recorded rebuilt parents `4a5ef3cd645e2ddd66d8b18e3967fe897173bc3a` and `37d897069f58f7f2a016c14b0620c6d387430b4b`. Both snapshots had tree `fe25ca1c47bebb8c54934cf677d990ca29b7e847`. Docker image `sha256:d3e1a60f252e23e4c3ab4d36d43c11ee9c7b5926e0df6bb043e4764b065a8f37` ran the pinned suite on each snapshot with 279 passes, 22 skips and zero failures or errors per run. Both saved reports reopened in Edge. The managed Git fingerprint matched before and after.

A controlled test verified that a merge correction survived alongside an omitted file and a later commit. It checked stale approval rejection, blocked transfer conflicts, masked content, binary changes, private retry settings and source immutability. The Docker-enabled suite passed 51 tests in 55.99 seconds with one optional Ollama skip and the existing TestClient warning. Ruff, JavaScript syntax and Git whitespace checks passed.

The next merge milestone is guided resolution when the historical correction conflicts with the rebuilt tree. Original parents that Git cannot merge cleanly still stop replay. [Review protocol](ARCHITECTURE.md#reviewing-historical-merge-edits)

## Guided historical edit conflicts - 2026-12-12

Added a guided three-way editor for conflicting historical changes. The operator can resolve individual blocks, edit an entire file, or choose deletion for modify/delete conflicts. A separate proposal report shows the resolved diff before approval. Raw replacements stay in private retry settings. Independent resolutions on the same commit and path survive subsequent stops. Tests cover missing or unsafe input, stale approvals, deleted versus empty files, and delayed test execution.

[Controlled Click reproduction](docs/click-reproduction.md#controlled-merge-edit-conflict) used two synthetic commits over the parents of Click `466d0add86f48502db9c02c32e30287d39ab866b`. The fixture baseline was `4ca09a5f2ccb7b33d928591d845ec3b32216cecc` and the omitted changelog rewording was `7f22e9658e5eb6981552e3133437f1a0e8e1d651`. Edge showed the rebuilt, automatic and recorded sides of CHANGES.rst. Choosing the recorded block restored upstream tree `fe25ca1c47bebb8c54934cf677d990ca29b7e847`. The conflict report `eba75d77baad4d76ba1b0b2ed8456659` and proposal `e8b8c13854aa42b1bf70b0cdf6b32188` both deferred tests. Reopened the conflict and proposal and approved the transfer. Final report `5dfc72c80124436bb4f3eacefab14782` saved both parent IDs and the block choice. The local Click import and managed fixture retained their pre-check file hashes.

Docker image `sha256:d3e1a60f252e23e4c3ab4d36d43c11ee9c7b5926e0df6bb043e4764b065a8f37` ran pytest with 279 passes, 22 skips, zero failures and zero errors per snapshot. The Docker- and Ollama-enabled project suite passed all 55 tests in 99.39 seconds with the existing Starlette TestClient warning. Ruff, JS syntax and whitespace checks passed. Next, compare original and rebuilt conflict stages to recognize unchanged historical conflicts.

## Reviewing matching conflicts in upstream history - 2026-12-12

Branch replay now recognizes conflicts in the original merge when the rebuilt merge has exactly the same paths, file modes, three input blobs and bounded text drafts. Git uses full conflict labels to avoid short versus long hash differences. Only marker labels can differ between the drafts. The proposed change must restore each recorded conflict file and mode exactly. The dashboard shows the evidence and both diffs for approval. Changed inputs or unresolved recorded markers stop the experiment before tests.

Verified two [upstream Click reproductions](docs/click-reproduction.md#recorded-conflicts-in-upstream-click) with real paired Docker pytest runs. At `c6ef735953c7263e0e1737a1a165f879030998e5`, omitting `289913bb608994558ac9132a9f2eefb6bc2c8b7d` preserved the recorded click/_termui_impl.py resolution. Review `62bdbc7b5b63476583c88793459729e1` led to report `540de8fe6fa24e499ddd8bd93d679a25`. Tree `80032394185fad31ae537134a8e581caf714071a` differed only in docs/commands.rst. Recomputed the proposal and confirmed equality with the saved review.

At `8b971f73743aa3bec1f09414377d3d01369de1bd`, omitting `f800a6f69e668f5bca874c2ad065d6b12bc450b4` preserved the CHANGES.rst resolution. Review `bab8abf770054cd3b660b163e18538d8` led to report `13466885883947038e29bda94eeb23cd`. Tree `a0f83d6a28a17677d17aed00c7e700515b94ea51` differed only in examples/imagepipe/imagepipe.py. Omitting `17cc8d76f93791de70bf0e2f0379ee6e1feefea1` instead changed the conflict inputs. Report `7af23a5c6c494f10820fad88d95e559c` stopped with Unsupported history and no tests.

Each of the four snapshots had 279 passes, 22 skips and zero errors or failures on image `sha256:d3e1a60f252e23e4c3ab4d36d43c11ee9c7b5926e0df6bb043e4764b065a8f37`. The managed Click fingerprints matched. Verified both saved outcomes in Edge and checked the [transfer editor](docs/click-transfer-editor.png) at 390 and 1280 px. The Docker- and Ollama-enabled suite passed all 58 tests in 93.58 seconds with the existing TestClient warning. Ruff, JavaScript syntax and whitespace checks passed.

Remaining limitations include historical conflicts with different input blobs and merges with more than two parents. Next roadmap priority is historical function tracing across simultaneous rename and body edits with ambiguity checks. The prospective risk study remains open until January 11, 2027.

## Tracing a rename and a body edit in one commit - 2026-12-13

Function-first Q&A can now follow a unique Python rename with one small statement change in the same scope. [Matching rules](ARCHITECTURE.md#following-a-renamed-function) require an unchanged signature and enough distinct unchanged statements. CodeDNA X labels the connection **Inferred** and cites both definitions by commit, file and line. The issue closure, historical diff and any paired test results keep separate classifications. Nine new tests cover matching, ambiguity, cutoffs, source immutability and how a saved test observation affects the answer.

The [live trace benchmark](README.md#verify) passed 20/20 questions and validated 28/28 returned chains across Click and ItsDangerous. All 20 answers correctly withheld paired outcomes because the registry was empty. The new cases use controlled edits on upstream trees. On Click, the renamed method at `479834ab109c67ebf105801a11db730fbb551a0c` connected to the previous definition at `5c297f33c6b1838089614201f3947768eb00dcf3`. Both were at line 142 in the fixture. The historical trace reached [issue #3571](https://github.com/pallets/click/issues/3571), [PR #3769](https://github.com/pallets/click/pull/3769) and [ProgressBar.render_finish at the merge](https://github.com/pallets/click/blob/150d1071d69c5cdad7de78590013ffe56cf9e3bb/src/click/_termui_impl.py#L156). The one-statement ItsDangerous method at fixture commit `ce5471c3b70d12491ea4470db8669072e5184fa7` produced no chain.

Verified the [Click evidence panel](docs/click-edited-rename.png) in Edge at 1280 and 390 pixels. Selecting the revision before the rename cleared the new name's citations. File hashes of the managed Click import and the controlled fixture matched before and after the dashboard run.

Separately, `uv run python -m evaluation.click_renames <click-import-id>` checks [four hand-picked upstream renames](evaluation/click_renames.py) offline using Git and Python syntax trees. It compares both citation locations and checks that the tracer reaches an earlier change under the old name. Three matched and one was missed. These examples only evaluate code history. The sample is too small and selective for a general accuracy estimate.

| Upstream Click change | Observed result |
| --- | --- |
| [`_verify_python3_env` → `_verify_python_env`](https://github.com/pallets/click/commit/a1d726b5a244a831533e4d27a5be3975288de698) | Matched both definitions and followed the previous name |
| [`normalize_opt` → `_normalize_opt`](https://github.com/pallets/click/commit/988c683963b14ced1b32a8cda9f9b466c32d9df1) | Matched both definitions and followed the previous name |
| [`test_base_command` → `test_custom_parser`](https://github.com/pallets/click/commit/edcd2dc240f7f97ca5ef5b3c1f43c34234e2fee3) | Matched both definitions and followed the previous name |
| [`MultiCommand._make_parser` → `MultiCommand.make_parser`](https://github.com/pallets/click/commit/d5e2fbf6774e19db6492a410e0f955d865822736) | Abstained. The changed statement outweighed the retained code and just one remaining statement met the size threshold |

The two live runs produced byte-identical JSON reports with SHA-256 `7b39ebb38b2be1ddb57ba3b0fd0c1f1066e100f9793b307040ae6656e44d9a9b`. The final local report is `.codedna/edited-symbol-final-20261213.json`. With the tracer at `6c96b3bf45450bbf71b2ae88ac56f10dfba8a1c2`, all 67 project tests passed with Docker and Ollama enabled in 531.87 seconds. The existing Starlette TestClient deprecation warning remains. Parsing the old Click source separately emitted an invalid escape warning. Ruff lint and formatting checks, JavaScript syntax and Git whitespace checks passed.

Next, evaluate moves between Python scopes, starting with unique unchanged definitions and explicit controls for copies. Large rewrites and ambiguous matches still stop the trace. The prospective risk study remains open until January 11, 2027.

## Tracing unchanged functions between Python classes and modules - 2026-12-14

The tracer can now follow up to four unique moves within the existing 60-entry history budget. The dashboard lists both locations of each inferred move separately from verified issue closure, historical source and paired observations. Copies, trivial bodies, edited or renamed moves, ambiguous definitions and incomplete scans stop this inference. A question such as `Trace sign in signing.py to paired test results` keeps the function constraint. [Matching rules](ARCHITECTURE.md#following-a-function-between-classes-and-modules)

The [live benchmark](README.md#verify) completed before the session interruption. Its saved output `.codedna/scope-moves-verified-20261213.json` had 24/24 passing questions and 31/31 validated chains (16 Click, 15 ItsDangerous). All 24 correctly withheld paired outcomes for an empty registry. The controlled Click move at `f403226c45ec599965992d60cbaaff7d3df7e4fd` traced through an earlier edited rename to issue #3571, PR #3769 and merge `150d1071d69c5cdad7de78590013ffe56cf9e3bb`. Neither copy inherited the original history. The ItsDangerous move stopped at the earlier one-statement edit. After adding conditional-copy and path-qualified query checks, Edge verified the [Click move](docs/click-scope-move.png) at 1280 and 390 pixels and cleared the citations for copy `4bbf86db1c3a9edeae909e60b281d2b6ae920193`.

The separate [five upstream examples](evaluation/scope_moves.py) matched 5/5 expected moves and reached earlier changes. Click contributed two class moves and a test function moved between modules. ItsDangerous contributed two methods moved out of `__init__.py`. File fingerprints of both imports stayed unchanged. Reproduce offline with `uv run python -m evaluation.scope_moves <click-import-id> <itsdangerous-import-id>`. This hand-picked sample checks source locations only. It cannot estimate general accuracy or establish unchanged runtime behavior.

Docker was offline during the first suite run (80 passed, one failed). Started Docker Desktop, verified the paired test on its own and reran all 81 tests with Docker and Ollama enabled. All passed in 259.45 seconds with the existing Starlette TestClient deprecation warning. Earlier Click syntax produced escape warnings during the separate offline check. Ruff, JavaScript syntax and Git whitespace checks passed.

Next, define a safe review path for historical merge conflicts with changed inputs. Keep automatic transfer disabled for such cases. The risk study window closes January 11, 2027. Publication requires owner approval.

## Local portfolio edition 1.0.0 - 2026-12-14

Closed the Python portfolio milestone for submission. Added a Windows launcher, reusable invoice registry, selectable incoming and outgoing imports, dashboard shortcuts, measured unittest outcomes, a [project report](docs/report.html) and [demonstration guide](docs/submission.md). The submission ZIP includes the exported PDF and a 25-second captioned walkthrough assembled from five real dashboard captures.

All 82 tests passed with Docker and Ollama enabled in 153.92 seconds. The Starlette TestClient deprecation warning remains. Verified the final UI in Edge against a fresh locked installation with only runtime dependencies. The invoice demo at `fe64600bb07591993663dd2d9f36314feb1d69d4` omitted `40f1999980e5375b5126ef09f7edd999239792b9`. Original passed, replay failed, and only price.py changed. Reopened the [saved result](docs/invoice-result.json) after reload and checked the dependency explorer at 390 pixels. The browser test used the launcher with --no-browser and opened Edge separately. Checked PDF page spacing and the video duration and final frame.

This is a local delivery. No tag, push or public release. Further research includes changed historical conflict inputs, more languages and risk calibration after the January 11, 2027 study cutoff. These are outside the submitted Python edition.
