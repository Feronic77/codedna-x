# Related work

Reviewed 2026-12-10 through public source documentation and papers. This is a documentation review, without hands-on competitor benchmarks.

| System | Verified overlap | Differentiation to evaluate |
| --- | --- | --- |
| [CodeBase Time Machine](https://github.com/shaun031/CodeBase-Time-Machine) | Symbol history, blame, issue/PR context, dependency evolution, hybrid Ollama retrieval and static bug investigation | Its README expressly describes static investigation without repository execution. |
| [GitNexus](https://github.com/abhigyanpatwari/GitNexus/blob/main/gitnexus/CHANGELOG.md) | Multi-language graph indexing, branch awareness, text and vector search, impact analysis | Branch-aware indexing covers existing history. The reviewed workflow focuses on code navigation and impact. |
| [GitVane](https://github.com/mahdi-behnam/gitvane) | Static dependency analysis, semantic similarity, historical co-change, test recommendations, historical evaluation | Predicts impact and evaluates predictions against past changes. |
| [Repowise](https://github.com/repowise-dev/repowise) | Risk, code health, architectural decisions, test mapping, history, architecture diagrams | Strong overlap in proposed secondary features. |
| [CodeDelta](https://github.com/ingeniousfrog/CodeDelta) | Commit-level structural snapshots, tracing and comparison | Strong overlap in versioned graph comparison. A separate [CodeDelta product](https://github.com/code-delta-app) measures statement churn across versions. |
| [GitView](https://github.com/carstenbund/gitview) | History summaries and visualization | The name refers to several projects. This review uses the linked history viewer. |
| [CodeScene](https://docs.enterprise.codescene.io/versions/4.1.0/codescene-enterprise-edition.pdf) | Commercial behavioral analysis, hotspots, change coupling and code health | Static and historical prioritization already have commercial precedent. |
| [GitTemporalAI](https://users.cs.fiu.edu/~dluo/papers/GitTemporalAI.pdf) | GitHub temporal graph, embeddings, traversal and LLM synthesis | Direct prior work for temporal repository RAG. |
| [T-GRAG](https://arxiv.org/abs/2508.01680) | Temporal knowledge graph retrieval and temporal evaluation | Temporal filtering and graph retrieval have prior art outside code. |
| [Regression Test Selection for Distributed Software Histories](https://mir.cs.illinois.edu/marinov/publications/GligoricETAL14TestSelectionDVCS.pdf) | Reasons about Git operations and evaluates tests over real and generated histories | Replay and tests over alternate histories have research precedent. |

The proposed contribution is an auditable workflow combining a pinned baseline, an explicit historical intervention, a replay log with conflict evidence, and a paired execution report. The research question is whether graph and Git context improve the retrieval of evidence for those investigations over vector-only ranking. Public descriptions support this positioning within the reviewed set. They cannot establish global uniqueness or exclude undocumented competing capabilities.

Use controlled scenarios with predeclared evidence and expected behavior. Measure recall@5 and reciprocal rank with identical text for both retrievers. Record citation validity and manually audit entailment. Measure successful, conflicting and unsupported replays separately. Repeat paired container runs using the same image ID and test suite. Report runtimes with environment details and label unavailable coverage and resource metrics.
