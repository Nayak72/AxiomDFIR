# Research evaluation

Run `backend/.venv/bin/python scripts/run_experiments.py` from the project root or use the Research Lab. Results in [research_results.json](research_results.json) are generated from the deterministic fixture files, not hand-entered. Each strategy starts with network evidence, uses the same categorical model and observation extraction, and stops under the same automatic sufficiency rule except exhaustive collection, which continues. Costs are laboratory assumptions. These results are not human-reviewed conclusions.

| Strategy | Sources (five cases) | Modeled cost | Correct | Incorrect | Inconclusive |
|---|---:|---:|---:|---:|---:|
| Exhaustive | 13 | 52 min | 2/5 | 0/5 | 3/5 |
| Static | 13 | 52 min | 2/5 | 0/5 | 3/5 |
| Adaptive | 11 | 42 min | 2/5 | 1/5 | 2/5 |

Adaptive used 15.4% fewer sources and 19.2% less modeled cost than exhaustive here, but it incorrectly supported account compromise in the contradictory case because it stopped before collecting the backup records. This small, synthetic comparison cannot establish real-world performance. Inconclusive cases remain in the denominator. Authorized backup is inconclusive under the conservative unreviewed-contradiction rule even when its model support is high.

## V2 comparison

The preserved original baseline remains in `research_results.json`. The reproducible comparison with the proposed contradiction-aware policy is in `research_results_v2.json`. On the same five fixtures, V2 collected 13 sources at 52 modeled minutes, with 2 correct, 0 incorrect and 3 inconclusive. V1 collected 11 sources at 42 modeled minutes, with 2 correct, 1 incorrect and 2 inconclusive. The V2 checkpoint is based on model-predicted outcomes and available unexamined file evidence; it is a proposed safeguard, not a validated forensic standard. It collects more evidence in these fixtures and cannot establish generalizable effectiveness.

## Expanded fixtures and configurable runs

`research_results_expanded.json` records the default run on the 10–12-record fixtures; `research_results_v2.json` and `research_results.json` preserve earlier output. The Research Lab can select cases, original or expanded fixtures, support and risk thresholds, ranking mode and modeled costs; it exports the run configuration and results as JSON or its per-case table as CSV. The expanded default run examines 13 sources for exhaustive, 13 for static, 11 for adaptive V1, and 13 for adaptive V2. V1 has one incorrect supported conclusion after stopping before a contradictory source; V2 is inconclusive on that case after acquiring it. These results are synthetic and are not evidence of generalizable forensic accuracy.

The missed-contradiction metric is an evaluation-only audit of available but uncollected fixture observations after a strategy stops. It compares their modeled effect with the early leading hypothesis and does not feed those observations back into the acquisition policy. It cannot detect evidence absent from the fixtures or independently establish what happened.

## V2.1 revised evaluation & consistency

In V2.1, `research()` invokes the exact same `classify_event_relevance()` and `observations()` / `evaluate_rules()` pipeline used in live investigations. On the expanded 20–24 record synthetic scenarios (which include explicit baseline flags and RFC 5737 background records), the baseline metrics remain:

- **Exhaustive**: 13 sources, 52 modeled minutes, 2/5 correct, 0/5 incorrect, 3/5 inconclusive (`0` premature stops).
- **Static**: 13 sources, 52 modeled minutes, 2/5 correct, 0/5 incorrect, 3/5 inconclusive (`0` premature stops).
- **Adaptive V1**: 11 sources, 42 modeled minutes, 2/5 correct, 1/5 incorrect, 2/5 inconclusive (`1` premature stop, `1` unexamined contradiction).
- **Adaptive V2**: 13 sources, 52 modeled minutes, 2/5 correct, 0/5 incorrect, 3/5 inconclusive (`0` premature stops).

Note on `datasets_original`: Because `datasets_original` (preserved untouched for historical V1 reference) omits `expected_activity` on interactive file reads, V2.1's honest three-state baseline reasoning classifies those omitted baselines as `unknown` rather than treating missing context as suspicious. Additional experimental parameter variations are exposed via `/api/research/variations`.

## V2.1.1 abstention semantics & variation execution

In V2.1.1 (`rule_version: "2.1.1"`), evaluation metrics separate `ground_truth`, `expected_sufficient` (whether full available fixtures satisfy `>= 80%` support, `>= 2` informative categories, and `0` contradictions), `appropriate_abstentions`, and `unnecessary_abstentions`:

| Strategy | Sources | Modeled Cost | Correct | Incorrect | Inconclusive | Appropriate Abstentions | Unnecessary Abstentions | Premature Stops | Cost Reduction |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Exhaustive | 13 | 52 min | 2/5 | 0/5 | 3/5 | 3 | 0 | 0 | 0.0% |
| Static | 13 | 52 min | 2/5 | 0/5 | 3/5 | 3 | 0 | 0 | 0.0% |
| Adaptive V1 | 11 | 42 min | 2/5 | 1/5 | 2/5 | 2 | 0 | 1 | 19.2% |
| Adaptive V2 | 13 | 52 min | 2/5 | 0/5 | 3/5 | 3 | 0 | 0 | 0.0% |

Honest interpretation: on these 5 default scenarios (`support_threshold=0.80`), `adaptive_v2` prevents `adaptive_v1`'s premature wrong conclusion in `contradictory_evidence` (`appropriate_abstentions: 3` vs `2`) by requiring `file_activity` corroboration after observing `unexpected_network_transfer`, while incurring the same modeled collection cost (52 minutes across 13 sources) as `exhaustive` and `static`.

`POST /api/research/compare` also executes documented `variation_id` runs (`var_high_cost_auth`, `var_auth_unavailable`, `var_missing_baseline`) in isolated memory without mutating any fixture CSVs:
- `var_high_cost_auth`: increases `authentication` modeled cost to 25 minutes on `account_compromise` to contrast cost-aware vs pure information-gain ranking.
- `var_auth_unavailable`: disables `authentication` availability on `authorized_backup` so no strategy can acquire authentication records.
- `var_missing_baseline`: strips `expected_transfer`, `source_known`, and `expected_activity` in memory on `account_compromise`, leaving insufficient informative sources and yielding `inconclusive` (`appropriate_abstention`).
