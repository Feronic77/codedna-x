# ItsDangerous issue #150 counterfactual

## Repository evidence

Issue #150 requested timezone-aware datetimes. GitHub's close event `MDExOkNsb3NlZEV2ZW50MzI0NTA1NjUwNQ==` identifies PR #151 as the closer at 2020-04-17 16:10:20 UTC. Its merge result is `1a9b8d1f9968eb248bda69f39d373a6330b692ba`. CodeDNA X verified that the SHA belongs to the selected downstream history. [Issue #150](https://github.com/pallets/itsdangerous/issues/150) · [PR #151](https://github.com/pallets/itsdangerous/pull/151) · [Merge commit](https://github.com/pallets/itsdangerous/commit/1a9b8d1f9968eb248bda69f39d373a6330b692ba)

At the merge result, `TimestampSigner.timestamp_to_datetime` passes `timezone.utc` to `datetime.fromtimestamp`. Its first parent calls `datetime.utcfromtimestamp`, which returns a naive datetime. [With the merge, line 38](https://github.com/pallets/itsdangerous/blob/1a9b8d1f9968eb248bda69f39d373a6330b692ba/src/itsdangerous/timed.py#L38) · [Without the merge, line 33](https://github.com/pallets/itsdangerous/blob/3703fbdedd13b2630dd9be75a3638408c193765d/src/itsdangerous/timed.py#L33)

## Replay and paired Docker observations

The downstream baseline `c30678d19e37011890e2374cca04f7789e101793` is the first direct descendant selected after GitHub's recorded closure. The initial replay stopped at a conflict in `CHANGES.rst`. Both commits had added adjacent entries to the same release section. In the isolated replay, the resolution removed only the omitted PR's timezone-awareness entry for issue #150 and preserved the downstream entry for issue #126 about rejecting future timestamps. [Omitted changelog edit](https://github.com/pallets/itsdangerous/commit/1a9b8d1f9968eb248bda69f39d373a6330b692ba) · [Downstream change](https://github.com/pallets/itsdangerous/commit/c30678d19e37011890e2374cca04f7789e101793)

The resolved replay applied one descendant. The resolution produced changelog blob `94c99c0cc0273e55c88eb75db3c98f0b2aebacf7` and alternative tree `6d7814094d678eb50b3be736daf9ef2f2d229323`. Two runs produced the same tree. The final run's temporary replay commit was `73fce8059f6da4fbc90c6ab29738c4d6e9cd03ad`. The script verified that the reconstructed Python source retained the downstream negative-age check and restored the naive timestamp conversion.

| Downstream snapshot | Docker outcome | Exit code | Wall time |
| --- | --- | --- | --- |
| Original downstream revision | Passed | 0 | 0.907 s |
| Resolved replay with the closing PR omitted | Assertion failed | 1 | 1.047 s |

The same focused unittest and Linux image identified below were used for both downstream runs. This verifies that the timezone-awareness regression persisted after the resolved replay. The negative-age change was checked in source. The probe covers timezone awareness, and the upstream suite was outside the experiment.

### Earlier merge-boundary comparison

The separate merge-boundary experiment compared the original merge tree against its first parent, `3703fbdedd13b2630dd9be75a3638408c193765d`, with alternative tree `38ae886141874fc1b207120e5358f99788833856`. There were zero later commits in this comparison. Both runs used the same investigator-authored unittest and the same restricted Linux Docker image. The probe calls `timestamp_to_datetime(0)` and expects midnight UTC on January 1, 1970 with timezone information.

| Snapshot | Docker outcome | Exit code | Wall time |
| --- | --- | --- | --- |
| Original merge tree | Passed | 0 | 1.110 s |
| First parent with the merge omitted | Assertion failed | 1 | 1.047 s |

The image was `sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016`. The probe SHA-256 was `abe78245b180a9424b1b52cf5b359801df3e2120f2c9ce4bf775000be6a3ca50`. The imported repository's refs were verified unchanged.

## Reproduce

With authenticated `gh`, the Linux Docker engine, and `python:3.12-slim` available, run from the CodeDNA X root. The command prints the evidence chain, initial conflict, explicit resolution, and paired results for both comparisons. The Docker tag may resolve to a newer image, so pin the recorded digest via `CODEDNA_TEST_IMAGE` for the same image.

```powershell
$env:CODEDNA_ENABLE_TESTS = "1"
uv run python -m evaluation.investigate_itsdangerous
```
