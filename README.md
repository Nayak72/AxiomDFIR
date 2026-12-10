# AxiomDFIR

A local academic prototype for evidence verification, incident reconstruction, Bayesian hypothesis evaluation, evidence selection and advisory response. The four modules are TrustLens, CrimeScene Twin, the Adaptive Investigation Engine and EvidenceGuard. The Research Lab compares three collection strategies using synthetic cases.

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

## V2 investigation updates

Case scope and investigator details can be edited on Overview. Only events matching the documented scope are used for model observations; evidence remains in the vault. The investigation view exposes cost-aware or information-gain-only ranking and predicted outcomes. The contradiction-aware checkpoint is an illustrative proposal and does not inspect unreleased demo files. Historical reviewed findings are marked outdated when material evidence changes. Case and evidence reads, investigation, verification and report generation recheck stored bytes. Reads record custody only when integrity changes. Summary and detailed PDF reports are available in Response & Report. See [the V2 comparison](docs/research_results_v2.json) and [known limitations](docs/KNOWN_LIMITATIONS.md).

The Evidence Vault provides an inventory, filters and an inspector for provenance, integrity, records and custody. The Overview includes guided demo links. Use Ctrl/Command+K outside text fields for local navigation commands. Response & Report supports review notes, documented disagreement and contradiction acknowledgment, advisory action checklists, historical reviews and an embedded detailed PDF preview. Research Lab runs configurable experiments on either the original or expanded synthetic fixtures and exports JSON/CSV. The detailed report lists source-linked event relationships; the graph and replay visualize them.

Browser workflow tests: from `frontend`, run `npm run test:e2e` after installing dependencies with `npm install`. The tests start isolated local servers and use `/usr/bin/google-chrome` and `backend/.venv312/bin/python` by default. Override with `AXIOM_CHROME` and `AXIOM_TEST_PYTHON` as needed.

The browser suite includes automated WCAG checks for the six primary views, a keyboard navigation and dialog-focus check, and a narrow-screen replay workflow. Automated checks do not replace manual assistive-technology testing. Graph and research chart code loads on demand.

The dashboard reports connectivity from its latest case-list request and shows the number of evidence categories with verified files; this is coverage, not a measure of investigative completeness. The evidence inspector separately displays documentation, parsing and corroboration review states. Corroboration requires an investigator's assessment; a documented source is not independently authenticated.

The Playwright suite uses Chrome by default. To include Playwright Firefox and WebKit, install their browser binaries with `npx playwright install firefox webkit`, install any OS dependencies Playwright reports, and run `AXIOM_CROSS_BROWSER=1 npm run test:e2e`. Browser availability and results depend on the host; these automated checks do not replace manual assistive-technology review.
