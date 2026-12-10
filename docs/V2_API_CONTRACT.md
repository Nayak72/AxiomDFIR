# V2 API changes

Existing endpoints remain available. Case creation accepts optional investigator, severity and scope fields; PATCH preserves omitted fields. Evidence responses add current hash and verification timestamp. Assessments may return a null `leading_hypothesis`, a `leading_hypotheses` list, findings with source references, and model-based contradiction risk. Case, evidence, timeline, graph and investigation reads recheck evidence and record custody only when integrity status changes; explicit verification records its result. Investigation and report generation also check integrity. Review accepts a constrained conclusion, notes and optional contradiction acknowledgment; unsupported reviewed conclusions return a validation error. Existing evidence and case records are migrated in place. These contracts preserve original posterior math and never use scenario ground truth for live reasoning.

## Remaining V2 work

`POST /api/research/compare` accepts an optional JSON body with `scenarios`, `dataset` (`expanded` or `original`), `support_threshold`, `contradiction_risk_threshold`, `cost_aware`, and `costs`. Omitting it retains a deterministic default. Its results include the configuration, stop reasons and aggregate metrics calculated over the selected scenarios. `POST /api/cases/{id}/review` accepts an optional contradiction acknowledgment and disagreement justification; the model posterior is never changed by a review. `PATCH /api/cases/{id}/response` records advisory checklist statuses and notes without executing actions. Existing records and APIs remain readable.

## Incident explorer and report preview

`GET /api/cases/{id}/graph` returns nodes for valid events, recorded hosts, accounts, IP addresses, sessions, files, backup jobs and registered evidence. Edges are labeled as recorded associations and include only evidence references that passed integrity verification. Graph labels never imply causation. `GET /api/cases/{id}/report?preview=true` returns the same current PDF inline and does not record a report export; normal report downloads retain their existing custody event. Existing response fields and default report behavior remain compatible.

The investigation assessment includes `calculation_steps`, with each informative source's prior distribution, likelihood vector, weighted values, normalization denominator and resulting posterior. Graph edges include `relationship_type` and verified `evidence_ids`; current edges describe observed record associations. Research rows include `entropy_progression` with the entropy following each acquisition. Existing response fields remain available.

Successful authentication records can generate dashed `inferred_association` account-to-host edges, with `event_ids` and verified `evidence_ids`; they do not establish causation. Response generation accepts optional `notes` and returns `generated_at`. The case metadata retains timestamped response-plan and checklist activity. Older records may lack these fields.

Research comparisons include `tampering_detection` with actual SHA-256 results from original selected synthetic network fixtures and in-memory modified copies, plus unchanged controls and per-scenario hashes. No fixture is modified. This small controlled experiment is not a reliability certification.
