# Known limitations

This is an early academic prototype, not a production or legal evidence system. It lacks authentication, access control, secure audit logs, a tamper-proof custody ledger and disk or memory acquisition. It must remain local and use authorized non-sensitive laboratory data.

The parser implements a constrained schema and requires timezone-aware timestamps. Source documentation, provenance, independent corroboration and authorization are not independently verified. Backup corroboration uses matching host, destination and a five-minute window; it does not establish job identity independently. Equivalent records are deduplicated by normalized complete fields, not semantic equivalence across arbitrary formats. The simple graph only links shared fields, and the report is a basic text PDF. It does not include all requested report sections.

Research results are a small synthetic demonstration with modeled costs. Ground truth is used only for evaluation. The automatic model-sufficiency rule is not an investigator-reviewed conclusion, and early stopping can miss later contradictions. The scenarios contain fewer records than the 10–30 requested. Only the implemented tests and browser workflows described in the delivery have been checked; broad end-to-end and accessibility coverage remains outstanding. The frontend currently does not provide a cost-ranking toggle or a disposable stored-evidence tampering demo.

Further work: stronger source provenance, controlled source baselines, richer reports and review history, complete API validation and test coverage, semantically robust deduplication, and independent forensic evaluation. Do not infer real-world accuracy from the included data.
