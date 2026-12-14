# Architecture

```mermaid
flowchart LR
  UI[Browser dashboard] --> API[FastAPI on loopback]
  API --> DB[(SQLite registry and reports)]
  API --> Git[Managed Git objects]
  Git --> AST[Python AST by revision]
  AST --> Q[Temporal retrieval]
  GH[Public GitHub records] --> Q
  E[Optional Ollama embeddings] --> Q
  Q --> V[Citation and claim checks]
  DB --> V
  Git --> R[Disposable Git replay]
  R --> D[Isolated paired Docker runs]
  D --> DB
  V --> UI
```

GitHub HTTPS clone or local Git import → managed bare object store → Git history and on-demand Python AST snapshots → hybrid retrieval → cited report.

Counterfactual runs use a disposable Git object store. By default omission replays linear downstream history. With first-parent replay enabled, it starts from the target's first parent and applies each later mainline commit's change relative to its first parent, including two-parent merges. The reconstructed history contains synthetic single-parent commits. Conflicts retain the failed commit and paths and may be resolved in a new run. The original imported ref remains pinned. Paired tests use the same suite and image across both trees. Docker is an optional local execution dependency.

SQLite registry schema: repositories(id TEXT PRIMARY KEY, name TEXT, head TEXT). Object storage is keyed by repository ID. Commit identity and ancestry live in Git. Graph snapshot nodes have a path and symbols, and edges have source, target and import line. The commit tree provides temporal identity, including when an import disappears. Current graph snapshots and experiment reports are computed on demand. Durable reports and interval materialization can follow without changing evidence IDs.

| Method | Route | Purpose |
| --- | --- | --- |
| POST | /api/repositories | Import public GitHub HTTPS or local directory |
| GET | /api/repositories | List imports |
| GET | /api/repositories/{id}/history | Inspect pinned history |
| GET | /api/repositories/{id}/graph | Compute graph at a selected pinned-history commit |
| POST | /api/repositories/{id}/ask | Retrieve and synthesize source/history evidence at a selected commit |
| POST | /api/repositories/{id}/experiments | Omit a commit and compare both resulting trees |

A single FastAPI service and SQLite fit the local machine and keep setup tractable. Browser assets are bundled separately. Ollama and Docker remain optional. Prefer qwen3:4b and all-minilm on the 8 GiB NVIDIA GPU. Use a smaller quantized model or the extractive mode when memory is constrained. Confirm GPU residency using ollama ps after provisioning. model availability and throughput need measurement on the actual machine.

### GitHub records in Q&A

Public GitHub imports expose issue and pull request lookups across titles and descriptions through the existing ask endpoint. Try “What is issue #137 about?” or “Find pull requests about slsa provenance” in the matching repository. GitHub results carry the record type, number, title, canonical URL and creation, update and observation timestamps. The application constructs repository-scoped links and compares them with GitHub's returned URLs. Source citations continue to use commit IDs and source lines.

At the imported head, GitHub records reflect the live API response. For an older selected revision, a record is shown only if its creation and last update precede or equal that revision's committer timestamp. This conservative cutoff can omit older records edited since then. GitHub REST queries start anonymously and return up to five matching records. On HTTP 429 or a 403 with a rate-limit header, CodeDNA X retries through an authenticated GitHub CLI on the server's PATH. For direct lookups it verifies the repository is public before fetching the record, and topic searches include GitHub's public-only qualifier. If the CLI is unavailable or the retry fails, the lookup retains its normal insufficient-evidence behavior. Topic searches send the repository slug and up to eight query words to GitHub. Titles and excerpts are displayed as text and kept out of the local embedding pipeline.

Description citations link to the canonical issue or pull request and display one excerpt capped at 400 characters with best-effort secret masking. Topic queries require a match in the title or within the displayed excerpt. For a merged pull request, the application checks that the SHA reported by GitHub is reachable in the selected Git history before emitting the immutable commit URL. A query like “Which commit merged PR #408?” declines when that link cannot be established.

### Issue closure citations

Ask “Which PR closed issue #150?” or look up “Issue #150” to see an available closure chain. The application reads GitHub GraphQL through an authenticated GitHub CLI on the server and uses the explicit closer from the last visible close or reopen event. Cross-references alone do not establish closure. A chain includes the issue URL, close event ID and timestamp, same-repository PR URL, and the GitHub merge SHA verified against local Git ancestry. Historical queries apply the selected revision's committer timestamp to both the close and merge events. Reopens and later manual closures invalidate earlier closure claims for that view.

The lookup examines up to 100 close and reopen events and requires an authenticated gh on PATH for closure chains, including in the runtime environment if deployed separately. Ordinary public issue citations continue to work without gh. Cross-repository closers and histories beyond this event window can yield insufficient evidence.

### Saved experiment reports

Use POST /api/repositories/{id}/experiments with an omission SHA, optional baseline SHA, and runner set to pytest or unittest. The existing tests boolean still selects unittest for older clients. Set omit_merge to enable first-parent omission replay. The target must be a non-root commit on the baseline's first-parent history. Each downstream merge contributes its net first-parent tree change once, including any changes made during the original merge resolution. Side-branch commits are represented through that net change. Merges with more than two parents are unsupported. Saved omission reports record replay_mode and the original first parent for each applied commit. The optional resolutions field maps replay commit SHAs to complete paths and replacement text. The optional issue number adds a GitHub evidence chain only if its verified closing merge equals the omitted SHA at the baseline. The dashboard exposes the same inputs.

Each completed replay attempt saves a versioned JSON report in SQLite, scoped to the repository. GET /api/repositories/{id}/experiments lists the 100 newest reports and GET /api/repositories/{id}/experiments/{report_id} returns one report. Reports retain pinned SHAs, replay mapping, resolutions, tree IDs, citations when supplied, and test measurements. Temporary Git objects are cleaned up after the run. The dashboard can reopen a report and download its JSON.

`GET /api/repositories/{id}/experiments/{report_id}/history` reads the original commit graph between the saved omission base and baseline for both merge-aware omission modes. It returns up to 80 commits in topological order, their original parent IDs, and the saved replay status. In first-parent mode, links to side-branch commits identify ancestry reachable through the replayed merge's other parents and absent from its first parent's history. This lookup examines up to 80 side-branch commits per displayed replayed merge and flags truncated results. Branch-preserving reports include the ordered alternative parent IDs for each displayed replay step. The report and managed repository stay read-only.

### Branch-preserving omission

Set `preserve_merges` to true with `omit` in the experiment request. Leave `omit_merge` off. The selected commit can be on a side branch. Its first parent replaces it wherever it was a parent. Git enumerates up to 200 affected descendants through the baseline in parent-before-child order. Each ordinary commit applies its original change to its mapped parent. Unaffected parent IDs remain intact.

For every downstream two-parent merge, Git first merges the original parents inside the disposable object store. Git then merges the mapped parents using their unique common base and records them in original order. A new conflict enters the guided editor. Reusing a resolution at a rebuilt merge requires matching paths and identical first-parent, base and incoming trees. The alternative commit IDs identify temporary objects. Saved reports retain the ordered parent mappings after cleanup.

Root omissions, merges with more than two parents, collapsed parent pairs and ambiguous or missing alternative merge bases stop the experiment before tests run. Omitting a merge removes that integration point. A later independent merge can bring the same changes back into history.

### Matching a conflict in the original history

If Git reports a conflict between the original parents, branch replay checks the rebuilt conflict against it. Each path must have the same Git file mode and the same three blob IDs for the base, first parent and second parent. Only regular, bounded, readable text with all three inputs can qualify. The diff3 drafts must match after ignoring commit IDs on marker lines. The recorded file must contain a completed resolution.

The engine uses original marker labels in the rebuilt draft so synthetic commit timestamps cannot change the comparison. It computes the difference between the original conflict draft and the recorded merge, then proposes that change against the rebuilt draft. Every matched file in the proposal must equal its recorded version, including its mode. Unrelated changes in the rebuilt tree stay in place. The review lists the path and input IDs in `matched_conflicts` and requires the same approval as other historical edits. Changed or missing conflict inputs, unsupported drafts and retained markers stop replay before tests. This comparison describes how the current Git version merges the pinned parents. It cannot establish what the original developer saw.

### Reviewing historical merge edits

When the recorded tree differs from the clean automatic merge, the engine computes a three-way transfer using the automatic tree as the base, the rebuilt merge as the current state and the recorded merge as the incoming change. The difference may reflect historical merge settings or Git versions. Developer intent remains unknown.

The saved `Merge review required` report shows the historical difference and, once available, the proposed change to the rebuilt tree. File modes appear alongside the bounded text previews. An incomplete preview, masked content or binary data blocks approval. Tests wait until reconstruction completes.

If the transfer conflicts, `merge_review.can_resolve` indicates whether all the conflicts have editable drafts. Text blocks show the rebuilt merge, the automatic base and the recorded merge in that order. A modify/delete conflict offers the surviving file and an explicit deletion choice. The editor requires regular files, consistent modes, bounded UTF-8 drafts, and supported conflict stages. An older report without editable drafts requires a fresh replay.

To save a proposal, send `POST /api/repositories/{id}/experiments/{report_id}/resolve-merge-edits` with `files` keyed by the exact conflicting paths. Use a string for complete file text, including an empty string to keep an empty file. JSON `null` deletes a file only when that path allows deletion. Optional `choices` records each file's block choices, `full_file` or `delete`. Each replacement is limited to 128 KiB, with a combined 1 MiB limit across transfer and replay replacements. The server checks the commit, automatic, recorded and rebuilt trees and path set before constructing the proposed tree in a disposable index. It saves a new review without running tests. The proposal retains the conflict report ID and choices. The raw replacement map stays in private retry settings, separate from ordinary replay resolutions even for the same commit and path. Public reports include the bounded drafts and diffs.

Send an empty JSON object to `POST /api/repositories/{id}/experiments/{report_id}/apply-merge-edits` to retry a reviewable report with its pinned inputs. The server recomputes the review and requires matching commit, automatic, recorded, rebuilt and proposed tree IDs and previews. A changed proposal requires a fresh review. Each accepted edit records the source report and both diffs under `approved_merges`. Later retries carry forward these approvals and check them again. New independent experiments start with no approvals.

The pytest runner uses the baseline tests/ tree on both snapshots and requires matching top-level pytest configuration. It runs only when sandbox tests are enabled and uses one prebuilt local Linux image configured via CODEDNA_PYTEST_IMAGE. Include pytest and project test dependencies in that image. Runs use separate offline containers, a fixed pytest command and a 45-second timeout per snapshot. Each report retains up to 200 non-passing case details per snapshot alongside full outcome counts. With Coverage.py installed in a trusted image, reports can also record executable statements and covered lines under src/ in the pytest process. Subprocess execution falls outside the coverage scope. Reports retain test outcomes when coverage is unavailable.

### Guided replay conflict resolution

A saved conflict report lists the failed commit and paths. The dashboard opens an editable merged draft when all conflicting files are regular UTF-8 text with supported line endings, pass best-effort secret masking checks, and fit within the combined 128 KiB draft budget. New replay conflicts use Git diff3 marker drafts so the dashboard can show the replay, the common base used for that replay step, and the incoming change. The user can select any available version, clear the block, or edit the replacement. Older drafts may have only the replay and incoming versions. The browser assembles the full file from those choices and preserves the surrounding text. Full-file editing remains available, including when marker structure prevents block editing. The advanced JSON input remains available for conflicts without a guided draft.

POST /api/repositories/{id}/experiments/{report_id}/preview validates the proposed replacements and returns a bounded unified text diff for each resolved file against the experiment’s original baseline. This read-only preview does not run tests or save an experiment, and the dashboard clears it when the draft changes. POST /api/repositories/{id}/experiments/{report_id}/resolve takes a files object keyed by the exact conflicting paths. The server rejects retained Git conflict boundaries and reuses the saved baseline, intervention, suite, runner and earlier replacements. It starts a fresh isolated replay and saves a new report with a retry_of link to the conflict attempt. Pending settings and earlier replacements stay in the local registry and are excluded from report API responses and downloads. Dashboard retries send the ordered choice for each block, or identify a full-file edit. Reports carry those choices across repeated conflicts with the source report, failed commit, and file path. After successful reconstruction, the report includes a bounded, redacted unified diff of the original baseline against the actual reconstructed tree, covering changed files beyond the conflict editor. The final diff is calculated inside the isolated workspace before cleanup rather than copying the earlier preview.

### Reuse a saved conflict resolution

Open a completed replay report with saved resolutions and select Use saved resolutions in new replay. The dashboard fills the source experiment settings and lets the operator change them before running. The normal experiment endpoint accepts reuse_resolutions_from, a report ID belonging to the same imported repository. Exact replacement text stays in private registry metadata and is excluded from report responses and downloads. Older completed reports need a fresh resolution because they did not retain the replacement bytes.

Replay applies a stored resolution only when it encounters the same conflicted commit and file set with the same replay tree, merge base, and incoming revision. A mismatch leaves the conflict available for review. An explicit replacement for that step takes precedence. A new run records the source report and marks the steps where reuse applied. Paired tests run again against the new replay and its selected baseline.

### Apply a fix earlier

Set apply_after to the SHA immediately before the desired insertion. The existing omit field identifies the selected fix in this intervention. The baseline is the revision at which to compare behavior and may precede the fix's original position. The anchor, fix, and baseline must lie on the same first-parent history. The engine applies the fix's first-parent delta to the anchor, then replays the original first-parent sequence through the baseline, skipping the fix's original occurrence if that sequence reaches it. Merge deltas require explicit opt-in and replay conflicts retain their normal reporting and resolution behavior. The resulting history is synthetic in the isolated object store.

A paired pytest run can pin suite_commit so a regression suite written later can be applied identically to both source snapshots. GitHub closure provenance for an earlier-fix experiment is verified at the imported head and recorded as citation_revision. It describes the actual history even when the experiment baseline predates the issue closure.

### Retain a previous function implementation

POST /api/repositories/{id}/experiments accepts a retain object with revision, path, and symbol. Set runner to pytest for a paired comparison. The revision must be a strict ancestor of the baseline. The qualified name identifies a module function or a method inside explicitly named classes in the same tracked Python file. CodeDNA X locates both bodies with Python AST, requires matching arguments, function kind, indentation and encoding, and replaces only the baseline statement span, including a body docstring if present. Baseline decorators and the signature text remain in place. Ambiguous symbols, inline bodies and identical bodies are rejected. Imports and other definitions remain at the baseline revision, so dependency compatibility is left to paired tests.

The temporary commit uses the baseline as its parent. Saved JSON records the baseline and earlier source SHAs, definition lines, original blob IDs, replacement blob and alternative tree. GitHub imports include links to both definitions. The dashboard exposes the same fields under Retain previous function implementation.

### Revert an architectural decision

POST /api/repositories/{id}/experiments accepts revert_decision with a commit SHA and an optional later baseline. This is a user-selected historical change. The engine inverts that commit's parent-to-child tree delta on top of the baseline in a temporary repository. It does not rebuild history by omitting the commit. The decision must be on the baseline's first-parent chain. A two-parent decision merge requires the first-parent opt-in. A conflict blocks test execution until an explicit resolution replaces exactly the files reported for that decision SHA. The saved report captures the decision, parent, baseline, resolution blob IDs, synthetic tree, and paired results. For a supplied GitHub issue, Q&A verifies its closing PR and merge at the baseline before attaching the citation.

### Architectural Decision DNA

GET /api/repositories/{id}/decisions/{issue} accepts an optional commit query parameter. The dashboard's Trace decision form uses the selected historical revision. It starts from a user-selected GitHub issue, checks the explicit closing PR and Git ancestry, shows bounded prose excerpts from the issue and PR, and compares the merge's first-parent changed paths with the selected Git tree. Each visible source path links to its pinned GitHub revision. File comparison reports tree differences and cannot establish whether the original rationale still applies.

Historical views respect the closure cutoff and omit descriptions updated after it. Related saved decision-reversal experiments are linked when their baselines are in scope. The trace does not classify issues automatically or infer author intent. Public description lookups use GitHub REST. The closure chain uses the existing authenticated gh workflow.

### Technical Debt Propagation

GET /api/repositories/{id}/debt accepts optional commit and focus (repository-relative Python path) query parameters. The response reports parsed Python files at the selected commit, skipped files, and the number of first-parent commits examined. Branch points count AST if, for, while, exception handler, and conditional-expression nodes. Churn is added plus removed lines for the current path across up to 30 first-parent commits, including merge differences against their first parent. Rename history and binary line counts are excluded. Direct importer counts use unique resolved source paths.

The response selects a focus file and traces reverse imports to up to three hops, keeping one shortest chain per reachable importer and avoiding cycles. Each chain edge cites the importing line. The dashboard labels these paths as inferred exposure. Complexity and churn are screening signals, and the paths do not establish causal propagation of debt. Dynamic and unresolved imports fall outside the graph.

### Explainable change risk

GET /api/repositories/{id}/risk accepts an optional pinned commit. It ranks non-test Python modules using capped linear contributions: branch points (25 points at 20), 30-commit line churn (25 at 100), distinct production importers (20 at five), and commits with possible defect-fix subjects touching the path in up to 120 first-parent commits (20 at three). If test files are indexed, the static test-link contribution is 10 divided by one plus the number of direct test importers. If no tests are indexed, that driver is unavailable and the other contributions are normalized to 100. The API includes the raw values, contribution and source links for each driver.

Simple src/ layout aliases assist static import resolution. Defect matches are commit-subject heuristics and may miss bugs or admit false matches. Test import links do not measure line coverage. Saved baseline pytest counts are shown separately when both the code and test suite match the selected revision. The result is a prioritization heuristic and has not been calibrated as a failure probability.

### Self-verifying Q&A

The existing ask endpoint accepts either a normal query or a structured claim. Normal queries keep their retrieval and return per-evidence classifications. The dashboard's Verify a claim form sends a direct_import, potential_impact, or paired_outcome claim. Direct imports are checked against the selected Python AST graph. Impact claims are inferred from cited static import paths up to three hops. Unsupported paths yield insufficient evidence.

Paired outcome claims name a saved report and the expected original and alternative pass/fail outcomes. The report must belong to the same repository, its baseline must be reachable at the selected revision, and both snapshots must have usable completed results with suite and image provenance. The check compares stored exit statuses and pytest counts where available. A match is experimentally verified for that recorded run, and a mismatch is contradicted. Missing, out-of-scope, incomplete, or ambiguous test results yield insufficient evidence. Verifying a claim reads saved results and does not rerun repository code. The dashboard links the citation to the complete experiment report.

### Multi-hop Temporal Graph RAG

The existing ask endpoint recognizes issue-anchored trace questions such as “Trace issue #150 through timed.py to paired test results.” It uses the selected revision to verify GitHub's closing PR and reachable merge, retrieves changed Python paths and bounded excerpts of the first-parent Git diff, and joins saved paired reports by the exact commit targeted by their intervention. An explicit file path or unique filename constrains the code branch. Each response carries typed, ordered citation chains with separate classifications for source facts and recorded experiment outcomes.

Report joins require the same imported repository, a reachable baseline, an eligible suite revision and a completed paired observation with its provenance. These are retrospective experiments over pinned histories. A recorded suite result applies to the experiment as a whole. Missing joins produce an explicit insufficient-evidence response while preserving any verified partial chains. The query shape is issue-anchored; it does not search all GitHub history from an arbitrary symbol.

A trace can also start with a Python path, unique filename, or qualified function name, such as “Trace TimestampSigner.timestamp_to_datetime to paired test results.” Code-first lookup resolves the source at the selected snapshot and searches up to 60 first-parent commits along its path history. It follows exact file moves when the blob identifies one path in each tree. It can also follow an edited file move with Git similarity of at least 80% when the commit has one Python removal and one Python addition, both versions are regular files, and their blobs do not also appear at competing paths. New files, copies, and ambiguous moves stop the lineage.

#### Following a renamed function

The tracer compares Python syntax trees, ignoring docstring-only changes to a function body. When a name first appears, it looks for one unchanged definition under a removed name in the same module or class. If there is no exact match, it can infer a rename plus one statement insertion, deletion or replacement in the outer function body. The function kind, parameters, decorators and annotations must match. At least two distinct unchanged statements of four or more AST nodes each must remain in order. Together the unchanged statements must contain at least as many nodes as the changed statement on either side. An old name still in use, competing matches in either direction, or a change of scope stops this inference.

The dashboard labels each such rename **Inferred** and cites both definitions by commit, path and line. A change at the rename itself uses the real before-and-after diff. An earlier merge uses the name and location at that merge. GitHub closure and recorded tests keep their own evidence labels. A complete trace that depends on an inferred rename stays **Inferred** overall. Missing paired results still give **Insufficient evidence**.

#### Following a function between classes and modules

If the definition is missing at the same location in the first parent and no same-scope rename matches, the tracer looks for an unchanged function in another class or module. The leaf name and full Python syntax tree must match, including decorators, annotations and docstrings. Formatting and comments can differ. To avoid matching trivial stubs, the body excluding its docstring must have at least seven syntax nodes.

Both trees must have exactly one matching definition, counting duplicates under other names. The old location must disappear and the new one must be absent in the parent. Local functions and conditional definitions can block a match but cannot serve as endpoints. The scan reads regular Python blobs in a single Git batch, deduplicates identical blobs and counts each path separately. An unreadable source or a tree over 500 Python files, 250,000 bytes per file or 8 MiB total stops this inference.

The tracer follows at most four such moves within the original 60 path-history entries. It resumes from the old path at the parent revision. A pure move contributes an **Inferred** pair of source locations. The implementation diff and GitHub evidence still come from the historical change. Identical syntax does not guarantee identical behavior when surrounding imports or class state differ.

#### Checking GitHub evidence

Each trace request checks up to 12 PR candidates from merge or squash subjects. A PR must have the exact GitHub merge SHA, and an issue mentioned with a closing keyword must independently confirm that PR and SHA in its closure record. Candidates with matching saved experiments receive priority. File-only traces pause after five verified PRs or 12 candidate checks and return `next_trace_offset` when candidates remain in the 60-commit search. Submit that offset as `trace_offset` with the same query, repository, and revision. The dashboard appends results without changing snapshots. If several changes match a page, the response classifies the intended change as insufficient evidence and includes issue and PR choices. Individual repository citations and sandbox observations retain their own classifications.

With an authenticated GitHub CLI, code-first traces fetch each page of candidate PR records in a single GraphQL request. The response must identify the expected public repository. Individual REST lookups are available when batching fails. The issue timeline and pinned Git ancestry are still checked independently. Multi-hop traces skip the description fields used only by the architectural decision view.

Trace chains that cross an edited file move label that continuity as an inference. The closing PR, merge hash, and historical source location retain their repository evidence.

Explicit issue queries and the decision view can display a separate closure gap when GitHub currently links a same-repository public PR but the issue timeline does not verify its role in closing the issue. Each displayed PR must have a verified merge reachable at the selected revision. The lookup records when the association was observed because GitHub does not supply a historical timestamp for that link. The diagnostic stays outside verified citation chains and does not attach code or test conclusions. Candidate discovery for file-first and function-first searches skips this extra lookup.
