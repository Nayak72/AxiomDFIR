# AxiomDFIR

A local academic prototype for evidence verification, incident reconstruction, Bayesian hypothesis evaluation, evidence selection and advisory response. The four modules are TrustLens, CrimeScene Twin, the Adaptive Investigation Engine and EvidenceGuard. The Research Lab compares four collection strategies using synthetic cases.

**Status:** prototype. Do not use this for real investigations or expose it to a network. The likelihoods and costs are illustrative, and SHA-256 verifies only that registered bytes have not changed. It cannot establish truth, authenticity or lawful acquisition. Model support is not a probability of guilt. See [known limitations](docs/KNOWN_LIMITATIONS.md).

## Architecture

`React/Vite → FastAPI → SQLite + local evidence files`  
The backend parses evidence, builds events, evaluates a categorical naive Bayes model, ranks candidate sources by expected information gain, records basic custody history, and generates PDF reports. React presents results and provides timeline, graph and replay views. No external service or API key is required.

## Start locally

Requires Python 3.11 or 3.12 and Node.js 20 or newer. If an existing `.venv` was created with another Python version, create a new environment with Python 3.12 instead of reusing it. In this workspace, `.venv312` is already set up; activate it with `source .venv312/bin/activate` from `backend`.

For a fresh setup, the example uses Python 3.12 on Linux/macOS:

```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

On Windows use `py -3.12 -m venv .venv` and `.venv\Scripts\activate` instead. In a second terminal:

```bash
cd frontend
npm ci
npm run dev
```

Open http://127.0.0.1:5173. The API documentation is at http://127.0.0.1:8000/docs. SQLite and evidence storage initialize automatically. Optional environment variables are described in `backend/.env.example` and `frontend/.env.example`; set them in the shell before starting the respective server. `AXIOM_STORAGE` controls the storage root, `AXIOM_MAX_UPLOAD_BYTES` controls upload size, and `AXIOM_ORIGINS` controls allowed frontend origins.

## Evidence formats

Authentication CSV: `event_id,timestamp,username,hostname,source_ip,status`, optionally `source_known`. Status is `success`, `failed` or `logout`. File activity CSV or JSON array: `event_id,timestamp,username,hostname,file_name,operation`; optional fields include `sensitive`, `access_type`, `job_id`, `job_status`, `authorization_reference` and `destination_ip`. Network CSV: `event_id,timestamp,hostname,source_ip,destination_ip,bytes,direction`, optionally `expected_transfer` and `expected_destination`. Timestamps must include a UTC offset. See the generated fixtures in `datasets/` for examples.

Create a case, or load one of the five demo scenarios. The loader registers only network evidence initially. Release other available sources from Investigation. Evidence bytes are stored under the case and evidence UUIDs; duplicate bytes in the same case are not registered again. Verification excludes failed files from current reasoning and marks their timeline records invalid.

## Method and evaluation

See [algorithm explanation](docs/ALGORITHM_EXPLANATION.md), [demonstration guide](docs/DEMO_GUIDE.md), [literature](docs/REFERENCES.md), and [research results](docs/RESEARCH_EVALUATION.md). Run the Research Lab comparison to regenerate results; the experiment reads fixture files and does not mutate live cases. `scripts/generate_datasets.py` regenerates the synthetic inputs deterministically.

## Tests

```bash
cd backend
python -m pytest -v tests
cd ../frontend
npm ci
npm run build
```

If a development server cannot bind, check that ports 8000 and 5173 are free and that local socket access is permitted. If the interface cannot reach the API, check the API URL and CORS origins. Untrusted CSV/JSON is data, never executable code. Do not commit the storage directory or private evidence.

## V2.1 / V2.1.1 investigation updates (Final Release)

- **Forensic correctness**: Consolidated deterministic rule evaluation (`parsing.evaluate_rules` and `findings.extract_findings`) feeds both the Bayesian model and structured findings. Three-state baseline logic treats missing or conflicting baseline flags (`expected_activity`, `source_known`, `expected_transfer`, `expected_destination`) as `unknown`. Three-level scope correlation distinguishes `directly_relevant`, `contextually_relevant` (e.g., matching backup jobs on the affected host), and `background` records.
- **Contradiction review, disagreement separation & atomic recovery**: Cases meeting the support threshold with active contradictions enter `QUALIFIED_REVIEW_READY` and require structured `explained_with_supporting_evidence` dispositions citing contradiction-specific verified findings/evidence alongside a mandatory current `assessment_revision` (`HTTP 409` if stale, `HTTP 422` if omitted). Documented manual investigator disagreement below the model threshold is distinguished explicitly from model-supported conclusions across API responses, UI banners, and PDF reports while preserving posterior probabilities. Invalid or missing active artifacts recover atomically via `POST /api/evidence/{eid}/recover` (requiring explicit availability confirmation when recovering an unavailable source, enforced with an active-copy SHA-256 unique index `WHERE is_active = 1`) while preserving historical custody and without double-counting observations or inflating category information gain.
- **Response precedence & state synchronization**: `ongoing_harm=true` enforces non-contradictory containment-first precedence across all action categories and hypotheses while preserving accessible evidence and verifying backup authorization concurrently. `GET /api/cases/{cid}/workspace` verifies snapshot consistency (returning retryable HTTP 409 on concurrent mutation), preserves unsaved review drafts across revision changes until the investigator explicitly acknowledges updated findings, keeps response severity synchronized, and binds report preview/download to identical `snapshot_id` PDF bytes across navigation. Research Lab supports isolated in-memory `variation_id` runs (`var_high_cost_auth`, `var_auth_unavailable`, `var_missing_baseline`) and separates `appropriate_abstentions` from `unnecessary_abstentions`.
- **Playwright verification**: From `frontend`, run `npm run test:e2e`. `playwright.config.js` auto-detects system Chrome/Chromium or falls back to Playwright Firefox, and auto-detects `backend/.venv312`, `backend/.venv`, or system Python.
