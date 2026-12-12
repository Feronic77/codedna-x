# CodeDNA X v0.2.0

CodeDNA X now shows competing verified changes when a file-only question could refer to multiple fixes. In ItsDangerous, a trace of `timed.py` offers both the timestamp fix and the serializer typing change. Choose an issue in the dashboard or ask about `TimestampSigner.timestamp_to_datetime` to narrow the evidence.

## Changes since v0.1.0

- Trace exact Python file moves and uniquely matched function renames within the same scope. Citations use the historical file and function names at the fix.
- See measured line coverage alongside paired pytest outcomes when the trusted runner image includes Coverage.py. Measurements cover `src/` in the pytest process.
- Reproduce the live trace benchmark and compare change-risk rankings with churn alone. In a six-fix retrospective check across four repositories, the heuristic ranked three targets higher and tied on three. Risk scores remain heuristics.

The dashboard remains a local, single-operator application for Python repositories. It reports up to five verified choices from a bounded history search. The rename check requires an unchanged definition and a unique predecessor within its scope.

The live trace benchmark passed 18 of 18 cases under the revised labels, including both controlled function renames and all six negative controls. [Setup and demo](https://github.com/Feronic77/codedna-x/tree/v0.2.0#run-locally) · [Benchmark and verification details](https://github.com/Feronic77/codedna-x/blob/v0.2.0/PROGRESS.md)
