# Faculty & Mentor Demonstration Guide (AxiomDFIR V2.1.1)

This guide covers the complete end-to-end demonstration using genuine backend calculations, synthetic evidence fixtures, and live case state.

## Part 1 — Contradictory Evidence Workflow (Primary Demo)

1. **Load a Controlled Scenario**: Open **Case Overview** (or **Laboratory Tools** in the left sidebar) and load **Contradictory Evidence** (20–24 record synthetic fixtures).
2. **Inspect Scope & Case Identity**: Review the target host (`PC01`), target account (`employee01`), destination (`198.51.100.20`), incident window, and source availability indicators in **Case Overview**.
3. **Verify Initial Evidence**: Open **Evidence Vault** (`EVD-001` in the data table), verify the stored `network` artifact, and inspect its Overview, Integrity (full SHA-256), Parsed Records, Structured Findings (`NET-001`), and Custody History in the side inspector.
4. **Inspect Timeline & Relevance Filtering**: Open **Incident Explorer → Timeline**. Filter between **Relevant** (directly + contextually relevant records) and **Background** (RFC 5737 noise excluded from Bayesian scoring). Select any row to inspect the normalized fields, original timestamp, and relevance explanation.
5. **View Entity-Centered Evidence Graph**: Switch to **Incident Explorer → Evidence Graph**. Inspect typed entity nodes (`Account`, `Host`, `Session`, `BackupJob`, `NetworkEndpoint`), solid observed vs dashed inferred edges with source citations, and expand event nodes if desired.
6. **Play Incident Replay**: Switch to **Incident Explorer → Incident Replay**. Play through verified incident events in chronological UTC order; observe how application custody/export logs remain separated from historical incident events.
7. **Examine Competing Hypotheses**: Open **Investigation Engine → Assessment & Findings**. Observe the uniform prior shift to `account_compromise` and `insider_misuse` leading/tied after network evidence alone, with high Shannon entropy.
8. **Review Evidence Ranking**: Open **Investigation Engine → Evidence Ranking** to see Expected Information Gain, modeled acquisition cost, priority score, and `potential_contradiction_risk` for unexamined categories (`authentication` vs `file_activity`).
9. **Release Authentication Evidence**: Acquire `authentication` via the acquisition action.
10. **Observe Preliminary Support**: Under **Assessment**, note preliminary support rising to **87.2%** for `account_compromise` (`AUTH-002` + `NET-001`), yet Adaptive V2 warns about pending file-activity corroboration (`PENDING_CORROBORATION`).
11. **Release Corroborated Backup Evidence**: Acquire `file_activity` (`FILE-001` completed scheduled backup job).
12. **Observe Leading Hypothesis Shift & Contradiction**: Leading support shifts to **71.4%** for `authorized_backup`, while the status becomes **INCONCLUSIVE** (`71.43% < 80%` threshold and `network:unexpected_network_transfer` vs backup job evidence).
13. **Explain Remaining Uncertainty**: Open **Evidence Findings** and the **Mathematical Calculation Inspector** to walk through priors, likelihoods, posterior normalization, Shannon entropy progression, and why contradictory `expected_transfer=false` vs `authorized_backup` prevents an automated conclusion.
14. **Record an Inconclusive Review**: Open **Response & Report → Findings Review**. Record an `inconclusive` investigator review (automatically bound to the current `assessment_revision`), keeping all contradictions visible.
15. **Generate Appropriate Response Plan**: Switch to **Response Planning**, configure severity/ongoing harm/volatile evidence, and generate an evidence-aware advisory response checklist. Changing case severity afterward synchronizes cleanly and marks any older plan outdated until regenerated.
16. **Preview & Download Synchronized PDF Report**: Open **Report Preview**, preview the Summary or Detailed A4 PDF, verify revision freshness, and download the exact previewed PDF snapshot bytes.
17. **Run Research Comparison & Variations**: Open **Research Lab**, run the 4-strategy comparison (`Exhaustive`, `Static`, `Adaptive V1`, `Adaptive V2`), examine appropriate vs unnecessary abstentions and premature stops, and optionally test experimental variations (`var_high_cost_auth`, `var_auth_unavailable`, `var_missing_baseline`).

## Part 2 — Qualified Contradiction Resolution (Authorized Backup Scenario)

1. Load **Authorized Backup** from **Case Overview** or **Laboratory Tools** and acquire `authentication` and `file_activity`.
2. Observe ~**95.32%** model support for `authorized_backup` and status **QUALIFIED_REVIEW_READY** (because `network:unexpected_network_transfer` triggers a contradiction flag against `authorized_backup`).
3. Under **Response & Report → Findings Review**, attempt to resolve the contradiction using authentication evidence alone → verify the system rejects it (`400 Bad Request`).
4. Mark `network:unexpected_network_transfer` as `explained_with_supporting_evidence`, cite both the corroborated backup `file_activity` evidence and the relevant `network` evidence, enter an explanation, and submit → qualified `authorized_backup` review succeeds while Bayesian posterior probabilities remain unchanged.

## Part 3 — Evidence Tampering & Atomic Recovery Demonstration

1. Use **Laboratory Tools → Tamper Demo Copy** (on a loaded demo scenario or disposable lab evidence — never original fixtures).
2. Click **Verify Integrity** on the modified evidence item and observe `HASH_MISMATCH` (`INTEGRITY_FAILED` custody entry and automatic review/finding invalidation).
3. Click **Recover Evidence** (`RecoverEvidenceModal`), upload the original unmodified evidence CSV, confirm source availability if the source was marked unavailable, and submit.
4. Observe the historical invalid copy preserved (`is_active=0`), the active replacement linked via `replaces_evidence_id`, SHA-256 restored without duplicating events or double-counting observations, and the investigation recomputed.

## Part 4 — Clean Demo Reset

1. Open **Laboratory Tools → Reset Scenario** (or from **Response & Report**).
2. Confirm only the selected demo case is restored to its original manifest configuration (`initial_source`, `default_scope`, source availability/authorization, and cleared reviews/responses) without modifying other cases.
