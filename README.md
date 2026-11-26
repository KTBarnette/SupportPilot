# SupportPilot

SupportPilot is a technical assessment for a fictional B2B SaaS support agent. The planned demo follows a synthetic customer from an Enterprise upgrade question through policy retrieval, contract verification, explicit confirmation, and a simulated receipt.

## Status

M1 foundation candidate. The application currently serves a static Next.js page and FastAPI health and readiness endpoints. Chat, retrieval, live voice, deployment, and the Loom remain pending.

## Run locally

Start Docker Desktop, then run:

```sh
docker compose up --build --wait
```

Open http://127.0.0.1:8765. `/api/health` checks process liveness and `/api/ready` requires the local database and pgvector. Run `docker compose down` to stop the stack. The database has no published port and uses passwordless authentication on an isolated Compose network for synthetic local development only. Hosted configuration will use authenticated database access.

For component checks, use Node from `.node-version`, Python from `.python-version`, npm, and uv.

```sh
(cd apps/api && uv sync --locked && uv run --locked ruff check . && uv run --locked pytest -q)
(cd apps/web && npm ci && npm run lint && npm run typecheck && npm run build)
(cd apps/web && npx playwright install chromium && npm run test:e2e)
```

The Playwright smoke expects the Compose stack to be running. GitHub Actions checks repository hygiene, scans for secrets, audits dependencies, and runs the locked builds and tests. These checks require no paid provider credentials. Live provider and hardware tests have separate acceptance evidence.

## Planning documents

- [Assessment requirements](ASSESSMENT_REQUIREMENTS.md)
- [Product specification](PRODUCT_SPEC.md)
- [Architecture and chunking decisions](ARCHITECTURE.md)
- [Milestones and approval gates](IMPLEMENTATION_PLAN.md)
- [Test plan](TEST_PLAN.md)
- [Demo script](DEMO_SCRIPT.md)
- [Definition of done](DEFINITION_OF_DONE.md)

All application and test data are synthetic. Keep actual credentials outside source control.
