# API reference

The running FastAPI application generates the authoritative endpoint schema at `/docs` and `/openapi.json`. Key endpoints include:

- `GET /api/health`: Backend status and model version (`1.0.0`).
- `GET /api/cases`, `POST /api/cases`, `GET /api/cases/{cid}`, `PATCH /api/cases/{cid}`: Case listing, creation, metadata/scope/severity updates.
- `GET /api/cases/{cid}/workspace`: Consolidated consistent snapshot (`case`, `case_ref`, `evidence`, `source_states`, `timeline`, `investigation`, `history`, `review`, `response`, `workspace_revision`, `assessment_revision`, `integrity_summary`) without mutating verification timestamps.
- `GET /api/cases/{cid}/evidence`, `POST /api/cases/{cid}/evidence`, `GET /api/evidence/{eid}`, `POST /api/evidence/{eid}/verify`, `POST /api/evidence/{eid}/recover`, `POST /api/cases/{cid}/verify`: Evidence registration, authorization/availability checks, checkpoint integrity verification, and atomic recovery of invalid/missing copies.
- `GET /api/cases/{cid}/timeline`, `GET /api/cases/{cid}/graph`: Three-level relevance-classified forensic timeline and source-backed entity relationship graph.
- `POST /api/cases/{cid}/investigate`, `GET /api/cases/{cid}/investigation`, `GET /api/cases/{cid}/history`, `PATCH /api/cases/{cid}/sources`: Bayesian evaluation, source ranking, and source configuration.
- `POST /api/cases/{cid}/review`: Investigator conclusion with structured `contradiction_dispositions` and `assessment_revision` concurrency check (HTTP 409 on stale revision).
- `POST /api/cases/{cid}/response`, `PATCH /api/cases/{cid}/response`, `GET /api/cases/{cid}/response`: Advisory-only response plan and checklist.
- `GET /api/cases/{cid}/report`: Generates or serves snapshot-consistent Summary or Detailed PDFs (`X-Axiom-Snapshot-Id`, `X-Axiom-Assessment-Revision`).
- `GET /api/demo/scenarios`, `POST /api/demo/load`, `POST /api/demo/{cid}/release-evidence`, `POST /api/demo/{cid}/reset`, `POST /api/demo/invalidation-demo`, `POST /api/demo/tamper-demo`, `POST /api/demo/tamper-check`: Controlled synthetic scenario and integrity demos.
- `GET /api/research/variations`, `POST /api/research/compare`: Configurable four-strategy research comparison.

Request validation failures return HTTP 422 with `detail.code` set to `VALIDATION_ERROR`. Routine GET reads do not rehash disk files or mutate `verified_at`; integrity checks occur at registration, explicit verification, investigation recalculation, review/response generation, and report generation.
