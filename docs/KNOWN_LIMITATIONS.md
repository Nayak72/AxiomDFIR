# Known limitations

AxiomDFIR is an unauthenticated localhost-only academic laboratory application, not a production or legal evidence system. The original scope deliberately excludes enterprise authentication and RBAC, tamper-proof custody, automatic containment, disk and memory acquisition, live monitoring, and external verification services. Use only authorized, non-sensitive laboratory data.

A matching SHA-256 establishes only that stored bytes match their registered reference. Source documentation, baseline labels, provenance, and backup authorization references are supplied as evidence; they are not independently authenticated. Backup corroboration checks recorded host, destination, execution window, job identifier, status, and (where recorded) byte volume; it does not verify an organization's real authorization infrastructure. Findings reference the triggering records for supported laboratory rules, but are not a substitute for examining original evidence.

Event fingerprints use category, event ID, normalized time, and core fields. Conflicting context fields and ambiguous duplicate IDs mark the affected source outcome `unknown` for Bayesian scoring pending human review. Three-state baseline reasoning treats omitted or conflicting baseline flags (`source_known`, `expected_transfer`, `expected_destination`, `expected_activity`) as `unknown` so missing context never artificially raises suspicion.

The posterior likelihoods and collection costs are illustrative rather than empirically calibrated. Conditional independence is an approximation, especially when backup corroboration reuses network evidence. Contradiction-aware stopping (`adaptive_v2`) and `QUALIFIED_REVIEW_READY` dispositions are experimental academic safeguards, not forensic standards. Model support is not a probability that a person committed a crime or policy violation.

Integrity verification occurs at meaningful checkpoints (registration, explicit verification, investigation recalculation, review/response generation, and report generation) rather than on every routine read. A file can still change on disk immediately after a checkpoint check; continuous filesystem monitoring is out of scope.

Automated Playwright accessibility, keyboard, and multi-viewport workflow checks cover primary flows, while formal independent forensic validation, manual assistive-technology testing, and external security assessment remain future work.
