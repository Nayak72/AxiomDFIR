# Research evaluation

Run `backend/.venv/bin/python scripts/run_experiments.py` from the project root or use the Research Lab. Results in [research_results.json](research_results.json) are generated from the deterministic fixture files, not hand-entered. Each strategy starts with network evidence, uses the same categorical model and observation extraction, and stops under the same automatic sufficiency rule except exhaustive collection, which continues. Costs are laboratory assumptions. These results are not human-reviewed conclusions.

| Strategy | Sources (five cases) | Modeled cost | Correct | Incorrect | Inconclusive |
|---|---:|---:|---:|---:|---:|
| Exhaustive | 13 | 52 min | 2/5 | 0/5 | 3/5 |
| Static | 13 | 52 min | 2/5 | 0/5 | 3/5 |
| Adaptive | 11 | 42 min | 2/5 | 1/5 | 2/5 |

Adaptive used 15.4% fewer sources and 19.2% less modeled cost than exhaustive here, but it incorrectly supported account compromise in the contradictory case because it stopped before collecting the backup records. This small, synthetic comparison cannot establish real-world performance. Inconclusive cases remain in the denominator. Authorized backup is inconclusive under the conservative unreviewed-contradiction rule even when its model support is high.
