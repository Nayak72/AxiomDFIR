# V2.1 implementation status

AxiomDFIR V2.1 refines the V2 academic prototype across forensic correctness, state synchronization, workstation UI/UX, and reporting:

- **Forensic correctness**:
  - Consolidated deterministic rule evaluation (`parsing.evaluate_rules` + `findings.extract_findings`) driving both Bayesian scoring and structured findings.
  - Three-state baseline handling (`true` / `false` / `unknown`), never treating missing context as suspicious activity.
  - Three-level event relevance classification (`directly_relevant`, `contextually_relevant`, `background`) with explicit inclusion explanations and contextual backup correlation.
  - Independent source state dimensions (availability, authorization, collection, integrity, examination, informative observation, supplementary eligibility) and non-repetitive recommendations.
  - Atomic evidence recovery and re-acquisition (`POST /api/evidence/{eid}/recover`) preserving historical integrity failures and custody without double-counting observations.
  - Structured contradiction dispositions (`detected`, `under_review`, `unresolved`, `reviewed_unresolved`, `explained_with_supporting_evidence`) with `QUALIFIED_REVIEW_READY` status and assessment-revision verification.
- **State synchronization & workstation UI**:
  - Single-snapshot `GET /api/cases/{cid}/workspace` with deterministic `assessment_revision` and `workspace_revision`; routine GET reads do not mutate verification timestamps or custody logs.
  - Complete **Graphite & Mineral Teal** workstation layout (`WorkbenchLayout` + 6 modular pages + reusable `InspectorDrawer`, entity-centered React Flow graph, time histogram, synchronized replay, and synchronized A4 PDF preview/download snapshots).
- **Reporting & datasets**:
  - ReportLab Platypus summary and 15-section detailed reports at 10.5pt body / 9pt table typography with probability and entropy charts, wrapped monospace SHA-256 blocks, and flowing long-content paragraphs.
  - Expanded 20–24 record synthetic scenarios with complete manifests (`datasets/`) while preserving `datasets_original/`.

See [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md) for deliberate scope boundaries and scientific, forensic, and validation limits. This application remains a local academic demonstration and has not been independently validated for forensic use.
