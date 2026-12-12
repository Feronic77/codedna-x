# CodeDNA X v0.3.0 draft

File traces now offer **Search more changes**. The dashboard keeps the selected revision and earlier citations while checking the next group of verified PR candidates. For Black's `linegen.py`, this recovered an older case-block formatting fix alongside the later f-string fix. [Held-out benchmark](heldout-evaluation.md)

The frozen Black, Packaging, and attrs benchmark passed 15 of 16 questions using the v0.2.0 behavior and 16 of 16 with continuation. Both runs abstained when paired test evidence was missing.

An independent nine-question confirmation run passed five labels on the first page and six with continuation. It recovered an older typing-extensions fix on page two. Three Jinja labels lacked the verified closure evidence required at the pinned revision. [Confirmation results and timing](heldout-evaluation.md#independent-confirmation)

Candidate PR metadata is fetched in batches. The same nine confirmation queries returned identical citations and classifications before and after the change. In a serial repeat, the typing-extensions file trace took 95.84 seconds before and 18.06 seconds after, while the Jinja trace took 72.29 and 23.67 seconds. These are single live-network measurements. [Timing and methodology](heldout-evaluation.md#batched-pr-lookups)

The change-risk heuristic kept its existing weights. It beat churn alone on four of nine targets, tied on two, and lost on three in the retrospective evaluation. The prospective study records scores before later fixes land.

The application supports Python repositories and runs locally for one operator. Search still follows a bounded first-parent history. Function renames that also change the implementation remain outside exact rename matching.
