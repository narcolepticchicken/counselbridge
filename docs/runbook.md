# CounselBridge Runbook

## Local Development

Start the backend (run from the repository root):

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements-local.txt
cd backend
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

API docs are available at `http://127.0.0.1:8000/docs`.

Start the frontend in a second terminal (from the repository root):

```bash
cd frontend
npm install
npm run dev -- --host localhost --port 3000
```

The frontend dev server proxies `/api`, `/health`, and `/ready` to `http://127.0.0.1:8000`. Use the seeded attorney login to view the live Agent Control Plane.

## Verification

Run from the repository root with the virtualenv activated:

```bash
(cd backend && python -m pytest -q)
python scripts/policy_check.py
(cd frontend && npm run build)
```

## Seeded Users

- `admin@counselbridge.test` / `admin12345`
- `attorney@counselbridge.test` / `attorney12345`
- `client@acme.test` / `client12345`
- `client@rival.test` / `client12345`

## Provider Behavior

If `OPENAI_API_KEY` exists, the system reports OpenAI configured. The local implementation still uses deterministic providers unless provider adapters are wired to real calls. If no key exists, all RAG/classification/drafting behavior uses deterministic local fallbacks.

`JWT_SECRET` may be supplied through the environment for stable local sessions. Without it, the backend generates an ephemeral per-process development secret at startup. Docker Compose requires an explicit strong `JWT_SECRET` and the backend refuses the known insecure development default unless `COUNSELBRIDGE_ALLOW_INSECURE_DEV_SECRET=1` is set intentionally for throwaway local testing.
