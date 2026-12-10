# API reference

The running FastAPI application generates the authoritative endpoint schema at `/docs` and `/openapi.json`. The API exposes `/api/health`, case creation and summaries, evidence upload/verification/custody/events, timeline and graph, investigation/history/source settings/review, response and PDF report, demo scenarios/load/release/reset/hash comparison, and `/api/research/compare`. Evidence upload is multipart; other mutations use JSON. This is an unauthenticated localhost-only laboratory application.

Request validation failures return HTTP 422 with `detail.code` set to `VALIDATION_ERROR`, a message, and a list of field locations and errors. This changes the default FastAPI validation error shape; existing clients that parsed its list must adapt. The timeline endpoint continues to return incident events; the UI merges labeled application activity from custody, history and case metadata and applies incident-specific filters only to incident events.

The routes listed in the build prompt are present; `{cid}` and `{eid}` are path parameter names for case and evidence IDs, respectively. Timeline and evidence-event responses retain their original `details` and source references and also expose normalized `event_id`, `event_type`, `original_timestamp`, host, account, source/destination IP and a neutral description. `event_id` is the internal event UUID; the original record identifier remains in `details.event_id`.

Case and evidence reads rehash stored bytes and can record an integrity transition and mark reviews or response plans outdated. Read checks with unchanged integrity do not add custody entries. A check is a point-in-time observation, not a lock against subsequent changes.
