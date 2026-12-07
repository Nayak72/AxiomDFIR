# Methodology

SHA-256 is calculated from uploaded bytes and rechecked in chunks before current analysis. A mismatch or missing file excludes its events from reasoning; custody entries are operational records, not tamper-proof legal custody. Matching hashes prove byte consistency after registration, not truth or provenance.

Timestamps are normalized to UTC; records retain evidence and row references. Relationships based on shared fields show association, not causation. Each category contributes at most one categorical observation. Unknown outcomes make no update. The rules and illustrative likelihoods are in `backend/config/`.

Bayes' rule multiplies each prior by the observation likelihood and normalizes. With equal priors, unexpected network activity gives (0.4444, 0.4444, 0.1111). After unusual authentication it gives (0.8718, 0.1026, 0.0256). Adding corroborated backup gives (0.2556, 0.0301, 0.7143): a changed leader but below the 0.80 threshold. The model is illustrative, not empirically calibrated. Conditional independence is approximate, especially because the backup rule references network evidence.

Shannon entropy is `-sum(p * log2(p))` in bits. For each candidate source, expected information gain subtracts the predictive-probability-weighted entropy of each possible posterior from current entropy. The default score divides gain by `1 + cost/10`. Selection is deterministic. Unknown, unavailable, unauthorized and already examined sources are handled separately; collection costs are modeled minutes, not measurements.

A strong conflicting observation is flagged when a competing likelihood exceeds that of the current leader by a factor of three. The automatic support threshold and corroboration criteria are not proof or a substitute for human review. Response guidance gives ongoing harm priority; it does not perform containment.
