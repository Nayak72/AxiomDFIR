# Architecture

A React client communicates with one local FastAPI process. Five SQLite tables store cases, registered evidence, normalized events, custody entries and investigation snapshots. Original bytes are kept in per-case/evidence directories. The backend performs parsing, hashing, categorical observation extraction, Bayesian updates, entropy and expected information gain; it also creates advisory response guidance and reports. The frontend provides six views. Graph edges represent shared recorded attributes, not proven causal relationships.

Case, evidence, incident and investigation reads recheck stored evidence before returning current status. Status transitions mark affected reviews and response plans outdated and create custody entries; unchanged read checks do not create entries. Files may change after a check, and hashing adds disk I/O.
