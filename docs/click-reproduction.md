# Reproduce the Click progress-bar investigation

This portfolio demonstration asks whether Click's progress bar still reaches its final position after removing the merge that fixed it. Use a fresh CodeDNA X checkout, run the locked setup in the README, and use an authenticated GitHub CLI account for public issue-closure queries. The dashboard needs a local Linux Docker engine to run the upstream suite.

## Start the experiment server

From the project root in PowerShell, build the trusted test images and start the server. Building images requires internet access. Each snapshot's test container runs without networking.

```powershell
docker build -f evaluation/itsdangerous-pytest.Dockerfile -t codedna-itsdangerous-pytest:local .
docker build -f evaluation/click-progressbar.Dockerfile -t codedna-click-repro:local .
$env:CODEDNA_ENABLE_TESTS = "1"
$env:CODEDNA_PYTEST_IMAGE = "codedna-click-repro:local"
uv run uvicorn codedna.app:app --host 127.0.0.1 --port 18948
```

## Follow the evidence

1. Open the [local dashboard](http://127.0.0.1:18948) and import https://github.com/pallets/click. At revision `f36d58bbd7f188178de2d4fe1d0292c510375ca7`, ask **Trace ProgressBar.render_finish to paired test results**. The fresh import identifies [issue #3571](https://github.com/pallets/click/issues/3571), [PR #3769](https://github.com/pallets/click/pull/3769) and [its merge](https://github.com/pallets/click/commit/150d1071d69c5cdad7de78590013ffe56cf9e3bb). It reports insufficient evidence for test outcomes until a paired run completes. If the revision has aged out of the timeline, POST the same query and full commit to the repository's ask endpoint in the interactive API reference.
2. In the experiment laboratory, choose omission and pytest. Under **Merge and conflict options**, enter the merge SHA `150d1071d69c5cdad7de78590013ffe56cf9e3bb` as both the selected commit and suite revision. Set the baseline to `fc5c7f45da0a4443f60ba2d322fe4bf829977739`, enable first-parent changes and enter issue `3571`. Run the experiment.
3. In the single conflicting block of `CHANGES.md`, choose **Use incoming**. Remove the progress-bar note introduced by #3769, keeping the independent pager note about WinError 32. Preview the diff. Against the baseline it should show four removed lines and zero additions. Apply the resolution and retry.
4. Open the completed report and choose **Use saved resolutions in new replay**. Change both the baseline and suite revision to `f36d58bbd7f188178de2d4fe1d0292c510375ca7`. Run again. Inspect the test table and download the JSON. At the same selected revision, repeat the function query to see its paired evidence.

## What the experiment measures

Both sides of each pair use the same upstream tests, including the regression test removed from the alternative source tree. This prevents a missing test from making the replay look successful. The two pairs use different suite revisions, so compare original and alternative within each row.

| Replay | Original passed / failed | Alternative passed / failed | Skipped on each side |
| --- | ---: | ---: | ---: |
| Pager merge, manual resolution | 1,969 / 0 | 1,963 / 6 | 25 |
| Later merge, saved resolution | 1,971 / 0 | 1,965 / 6 | 25 |

The six failures exercise the final progress-bar position in iteration and manual-update modes at sizes 3, 7 and 25. The later replay produced tree `7c55016bc9500edfe9c0e577da584a68ff868612`. The managed Click repository's files matched their pre-run hashes. These observations cover the pinned suites and Linux runner. [Machine-readable results with image IDs, failure names and timings](click-results.json) · [Upstream test source](https://github.com/pallets/click/blob/f36d58bbd7f188178de2d4fe1d0292c510375ca7/tests/test_termui.py)

![Dashboard evidence chain for ProgressBar.render_finish](click-citation-chain.png)

The evidence screenshot includes a Click source excerpt. Copyright 2014 Pallets. [Click's license at the pinned revision](https://github.com/pallets/click/blob/f36d58bbd7f188178de2d4fe1d0292c510375ca7/LICENSE.txt)

![Dashboard comparison for the later revision](click-paired-tests.png)

## Controlled merge edit conflict

This example introduces a conflict into a local copy of Click. It changes the wording of one ZSH entry in `CHANGES.rst` on the first parent of [Click merge 466d0ad](https://github.com/pallets/click/commit/466d0add86f48502db9c02c32e30287d39ab866b). A synthetic merge keeps the exact upstream tree, which removed the entry. Omitting the wording change makes the historical deletion conflict with the rebuilt text.

1. Import Click, then find its local ID in `GET /api/repositories`. From the project directory, run `uv run python -m evaluation.click_merge_transfer CLICK_ID` with that ID and the same state directory as the dashboard. The command adds a separate managed fixture. The synthetic commit IDs vary by run.
2. Refresh the dashboard and choose **click-transfer-fixture**. Choose **Omit commit** and **Rebuild both branches of downstream merges**. Paste the printed `omit` and `baseline` values into the two SHA fields. Use **Replay only** to inspect the trees or select **pytest** with the Click sandbox configured.
3. Run the experiment. Under **Resolve historical merge edits**, compare the original wording, the reworded base, and the empty recorded block. Choose **Use recorded merge**, then **Review resolved merge edits**. Confirm that the proposal removes the ZSH entry. The conflict and proposal reports should both show tests as **Not run**.
4. Choose **Apply merge edits and retry**. The final tree should equal `fe25ca1c47bebb8c54934cf677d990ca29b7e847`. Inspect the saved choice and both diffs under **Applied merge edits**. With the local Click image, each snapshot had 279 passes, 22 skips and zero failures or errors. This case checks restoration of the recorded tree after a controlled conflict.

![The recorded merge removes the conflicting ZSH changelog block](click-transfer-editor.png)

The editor shows a short excerpt of Click's changelog. [Click license at the source revision](https://github.com/pallets/click/blob/466d0add86f48502db9c02c32e30287d39ab866b/LICENSE.rst)

## Recorded conflicts in upstream Click

Choose the original Click import, select **Omit commit**, enable **Rebuild both branches of downstream merges**, and set the SHA fields from one row. Use the baseline pytest suite. Git produced conflicts on the original parents for each of these merges.

| Baseline | Omitted commit | Conflict | Observed outcome |
| --- | --- | --- | --- |
| `c6ef735953c7263e0e1737a1a165f879030998e5` | `289913bb608994558ac9132a9f2eefb6bc2c8b7d` | `click/_termui_impl.py` | After approval, only `docs/commands.rst` differed. |
| `8b971f73743aa3bec1f09414377d3d01369de1bd` | `f800a6f69e668f5bca874c2ad065d6b12bc450b4` | `CHANGES.rst` | After approval, only `examples/imagepipe/imagepipe.py` differed. |
| `8b971f73743aa3bec1f09414377d3d01369de1bd` | `17cc8d76f93791de70bf0e2f0379ee6e1feefea1` | Changed inputs | Replay stopped before tests. |

For the first two runs, check the matching blob IDs, the original draft diff and the proposed diff. Select **Apply merge edits and retry**. The first alternative tree was `80032394185fad31ae537134a8e581caf714071a` and the second was `a0f83d6a28a17677d17aed00c7e700515b94ea51`. Each of the four Docker snapshots had 279 passes, 22 skips and zero failures or errors. The tree comparisons establish which files changed. The test counts describe the behavior observed by those pinned suites.
