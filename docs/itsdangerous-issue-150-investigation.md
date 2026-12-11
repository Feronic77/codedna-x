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

The same focused unittest and Linux image identified below were used for both downstream runs. This verifies that the timezone-awareness regression persisted after the resolved replay. The negative-age change was checked in source. The full upstream suite was run separately below.

### Upstream pytest suite

Both downstream snapshots used the original revision's unmodified `tests/` tree `f24ab812ce8bb5f94965fe67b405c2618b553247` and the same upstream `setup.cfg`. Code loaded from each snapshot's own `src/` tree. The image ran Python 3.12.16, pytest 8.3.5, and freezegun 1.5.1. Dependencies were installed into the image before any repository content was staged. Each run used a fresh offline container with a read-only root filesystem, a non-root user, no host mounts, and the same runner limits. [Upstream tests](https://github.com/pallets/itsdangerous/tree/c30678d19e37011890e2374cca04f7789e101793/tests) · [Upstream pytest configuration](https://github.com/pallets/itsdangerous/blob/c30678d19e37011890e2374cca04f7789e101793/setup.cfg)

| Configuration | Original passed / failed | Resolved replay passed / failed | Exit codes | Wall times |
| --- | ---: | ---: | --- | --- |
| Upstream warning policy | 415 / 0 | 317 / 98 | 0 / 1 | 2.390 s / 2.782 s |
| Diagnostic, ignoring only the `utcfromtimestamp()` deprecation warning | 415 / 0 | 401 / 14 | 0 / 1 | 2.250 s / 2.187 s |

Both configurations collected 415 cases per snapshot, with zero errors and zero skips. With the upstream policy, pytest treated the Python 3.12 deprecation warning as an error in each affected test, so all 98 failed cases reported that warning. The diagnostic pair surfaced 14 assertions comparing naive timestamps with UTC-aware expectations across timed signer, serializer, JWS, and URL-safe cases. One example is `TestTimestampSigner::test_return_timestamp`. Both comparisons reconstructed alternative tree `6d7814094d678eb50b3be736daf9ef2f2d229323`. The test image ID was `sha256:47008d46cd8d07b7fbd87fdb34c164cc496dce78a94047b48ccd19c4ea42f287`. [Upstream timestamp tests](https://github.com/pallets/itsdangerous/blob/c30678d19e37011890e2374cca04f7789e101793/tests/test_itsdangerous/test_timed.py)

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

Run the upstream pytest comparisons using the pinned evaluation image recipe:

```powershell
Get-Content evaluation/itsdangerous-pytest.Dockerfile -Raw | docker build -t codedna-itsdangerous-pytest:local -
uv run python -m evaluation.itsdangerous_pytest
uv run python -m evaluation.itsdangerous_pytest --ignore-utcfromtimestamp-warning
```

### Saved dashboard experiment

The dashboard rerun used the same upstream warning policy and stored report d3951e52014b4874945c4b27e2449b03. The original passed all 415 tests in 2.328 s, exit 0. The resolved replay passed 317 and failed 98 in 3.204 s, exit 1. Both collected the same 415 cases with zero errors or skips. The saved JSON records the suite tree, image, alternative tree, closure citation and case details. In the locally running dashboard, choose itsdangerous and reopen the report under Saved experiments. The report can also be downloaded as JSON.

### Earlier-fix experiment

The second intervention applied [PR #151's merge delta](https://github.com/pallets/itsdangerous/commit/1a9b8d1f9968eb248bda69f39d373a6330b692ba) immediately after [its first parent](https://github.com/pallets/itsdangerous/commit/3703fbdedd13b2630dd9be75a3638408c193765d) and evaluated it at that earlier baseline. The report d3951e52014b4874945c4b27e2449b03 above is the omission comparison. Earlier-fix report 65705ec36fe64521be842f5dea5de1dd is a separate intervention. It pins the same 414 upstream cases from the fix revision on both sides (test tree 4c1bedeac2935676ee311c23dbf553a5750c9689). GitHub closure evidence comes from imported head 672971d66a2ef9f85151e53283113f33d642dabd. The earlier baseline predates the actual closure.

| Earlier baseline | Passed | Failed | Exit | Wall time |
| --- | ---: | ---: | ---: | ---: |
| Original | 317 | 97 | 1 | 3.078 s |
| Fix applied early | 414 | 0 | 0 | 2.219 s |

Both ran with zero skips and zero errors in the same isolated pytest image documented above. All 97 primary failures reported the Python 3.12 utcfromtimestamp deprecation warning. In a diagnostic pair suppressing just that warning, the original still failed 14 datetime assertions while the early fix passed all 414. The reconstructed tree 288fceb1735cf3154d363263954e08bfc87e220a matched the actual fix tree. At this comparison boundary there were no intervening descendants to replay. A separate reconstruction through [the next downstream revision](https://github.com/pallets/itsdangerous/commit/c30678d19e37011890e2374cca04f7789e101793) skipped the fix at its original position, replayed that following commit, and reproduced the actual downstream tree 6b06abf80ebba42818eeeaaca9d9d59ecdf602f9. The paired results above measure the earlier boundary.

### Retaining the previous function body

At downstream revision c30678d19e37011890e2374cca04f7789e101793, retained the earlier body of TimestampSigner.timestamp_to_datetime from 3703fbdedd13b2630dd9be75a3638408c193765d. Only src/itsdangerous/timed.py changed. The baseline definition header and surrounding code were preserved, including the negative-age guard. The alternative tree was 70188c471e36360f821358da794d9ad6f2e3476d and the replacement file blob was a334b640d2b6364b66fe29e0cf1fb6d98ce8b1a7. [Baseline function](https://github.com/pallets/itsdangerous/blob/c30678d19e37011890e2374cca04f7789e101793/src/itsdangerous/timed.py#L30) · [Earlier function](https://github.com/pallets/itsdangerous/blob/3703fbdedd13b2630dd9be75a3638408c193765d/src/itsdangerous/timed.py#L29)

| Configuration | Original passed / failed | Retained body passed / failed |
| --- | ---: | ---: |
| Upstream warning policy | 415 / 0 | 319 / 96 |
| Diagnostic with only the utcfromtimestamp warning ignored | 415 / 0 | 403 / 12 |

Both sides ran the same 415 upstream cases (tree f24ab812ce8bb5f94965fe67b405c2618b553247) in separate isolated containers using the same pytest image as the previous comparison. There were zero errors and zero skips. The primary original exited 0 in 2.282 s and the alternative exited 1 in 2.797 s. All 96 primary failures were deprecation warnings. The diagnostic replay had 12 assertion failures. This comparison isolates the old method body and gives a narrower result than omitting the entire PR.

Dashboard report 0ff74e13f4aa46578e44461b1533206a was saved, reopened in Edge and downloaded as JSON. Imported refs were checked in the diagnostic rerun and remained unchanged.
