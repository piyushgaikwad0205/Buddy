# Buddy backend

The backend uses FastAPI, AWS Strands Agents, Amazon Bedrock, and A2A for
communication between independently running specialist agents. AWS credentials
are resolved through Boto3's standard credential chain; do not put credentials
in source code or container images.

## Local setup

Use Python 3.11 or later:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

The default model is Claude Opus 4.6 through
`global.anthropic.claude-opus-4-6-v1`. From Mumbai, this uses global
cross-Region inference and may route prompts outside India/APAC. Opus is a
billable Marketplace model, not an always-free model; AWS Free Plan credits are
limited. Complete Anthropic's first-time-use form and confirm your account's
model access, credit eligibility, and current pricing before making inference
requests. Set `BEDROCK_MODEL_ID` to a different supported profile if needed.

Local credentials can come from an AWS CLI profile (`AWS_PROFILE`) or another
standard Boto3 provider. AWS deployments should use an IAM task role.

For persistent local development, start PostgreSQL and Redis and set
`DATABASE_URL` and `REDIS_URL` in `.env`, then apply the schema:

```powershell
.\.venv\Scripts\python.exe -m alembic -c backend\alembic.ini upgrade head
```

Without those optional services, app/state/run/diagnostic data and idempotency
reservations use in-memory storage and are lost on restart. Set
`S3_ARTIFACT_BUCKET` to enable private S3 artifact upload/download.
Notebook metadata and chat history are also in-memory unless PostgreSQL is
configured. To enable document, photo, website, and grounded-chat features,
configure `S3_NOTEBOOK_SOURCE_BUCKET`, `BEDROCK_KNOWLEDGE_BASE_ID`, and
`BEDROCK_S3_DATA_SOURCE_ID` using the AWS stack outputs. The notebook features
return HTTP 503 when these AWS resources are not configured.

Start a specialist:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.a2a.server:app --port 8001
```

Start the API in a second terminal:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload
```

The example `.env` configures one local Compiler Agent. For root-orchestrator
requests, run the Compiler, State, Mutation, and Repair roles as separate
services on different ports and configure `A2A_COMPILER_URL`, `A2A_STATE_URL`,
`A2A_MUTATION_URL`, and `A2A_REPAIR_URL` on the API service. Keep remote A2A
endpoints private, use HTTPS and service authentication in production.

## API

- `GET /health` checks process liveness.
- `GET /ready` checks AWS region and credential-chain configuration; it does not
  invoke a model or verify Bedrock permissions.
- `GET /api/v1/system/info` reports service and model configuration.
- `GET /api/v1/agents` lists configured specialist services.
- `POST /api/v1/agent/generate` delegates to the Compiler Agent over A2A.
- `POST /api/v1/orchestrator/execute` routes through the Strands orchestrator.
- `POST /api/v1/apps` compiles and registers an owner-scoped application.
- `GET /api/v1/apps` and `GET /api/v1/apps/{app_id}` list/read owned apps.
- `GET/PUT /api/v1/apps/{app_id}/state` synchronizes typed DOM state with
  per-field optimistic concurrency; event history is available at
  `/api/v1/apps/{app_id}/state/events`.
- `POST /api/v1/apps/{app_id}/mutations` applies validated UI mutations;
  `/rollback` restores a retained version and `/repair` applies a typed repair
  proposal only after explicit confirmation.
- `PUT/GET /api/v1/apps/{app_id}/artifacts/{artifact_id}` stores/reads bounded
  JSON or ZIP artifacts in S3.
- `POST/GET /api/v1/notebooks` creates and lists owner-scoped study notebooks;
  `PATCH /api/v1/notebooks/{notebook_id}` renames one.
- `POST /api/v1/notebooks/{notebook_id}/sources/files` uploads private
  documents/photos; `/sources/urls` adds an authorized public website. Source
  indexing status, retries, and deletion are exposed under
  `/api/v1/notebooks/{notebook_id}/sources`.
- `GET /api/v1/notebooks/{notebook_id}/messages` reads chat history and
  `POST /api/v1/notebooks/{notebook_id}/chat` answers from indexed sources with
  validated source citations.
- `POST /api/v1/runs` executes an orchestrated agent request and records its
  result; `GET /api/v1/runs/{run_id}` reads that owner's run record.
  `/api/v1/apps/{app_id}/diagnostics` stores runtime reports.
- `GET /metrics` is disabled unless `METRICS_BEARER_TOKEN` is configured.

Application APIs use Cognito access tokens when `AUTH_ENABLED=true`. Configure
`COGNITO_REGION`, `COGNITO_USER_POOL_ID`, and `COGNITO_APP_CLIENT_ID`; the API
validates RS256 signatures via the pool JWKS and enforces issuer, expiry,
`token_use=access`, and `client_id`. Use a Cognito user-pool app client with no
secret for public clients. No identity pool is needed when clients call only
the Buddy API. In production, also configure `A2A_SERVICE_TOKEN` on the API and
each private specialist; agent-card discovery stays public, while JSON-RPC
requests require the service token.
The Tauri UI currently supports local development with `AUTH_ENABLED=false`;
it does not yet include a Cognito sign-in/token flow. Do not disable API
authentication in production. Production desktop sign-in and secure token
transport remain required before exposing notebook APIs through the desktop app.

Notebook uploads accept PDF, Word, text/Markdown, HTML, CSV, Excel, JPEG, and
PNG. Documents are limited to 50 MiB; images are limited to 3,750,000 bytes.
Website sources use the Bedrock managed Web Crawler, which honors `robots.txt`,
requires crawl permission, and crawls only the submitted seed page. The crawler
does not provide document-level ACLs; the API therefore filters every retrieved
web result against the current owner's active notebook sources before passing
any excerpt to the model. Keep the Knowledge Base API permissions restricted to
the Buddy backend role. The default managed Knowledge Base quota is 200 data
sources per Knowledge Base; Buddy creates one data source per website link.

S3 storage, Bedrock Knowledge Base ingestion/retrieval, and Claude model
inference are billable and are not guaranteed to be covered by AWS Free Plan
credits. Review the [Bedrock pricing](https://aws.amazon.com/bedrock/pricing/),
[S3 pricing](https://aws.amazon.com/s3/pricing/), and
[Knowledge Bases pricing](https://aws.amazon.com/bedrock/knowledge-bases/pricing/)
before deploying or uploading large source collections.

Compiler responses contain a validated AppSpec. Its `layout` is a flat,
render-ordered list of component IDs and parent IDs; the root uses an empty
`parent_id`. State paths use simple identifiers such as `started`.

Example:

```powershell
Invoke-RestMethod -Method Post `
  -Uri http://127.0.0.1:8000/api/v1/agent/generate `
  -ContentType "application/json" `
  -Body '{"prompt":"Create a small welcome screen with a start button."}'
```

The former `/agents` and `/v1/...` paths remain available as compatibility
aliases. Swagger/OpenAPI is available at `/docs`.

## Configuration and operations

See `.env.example` for supported settings. `LOG_LEVEL` controls JSON logging.
`OTEL_EXPORTER_OTLP_ENDPOINT` optionally enables Strands traces; route the
collector's OTLP pipeline to the CloudWatch/X-Ray destinations chosen for the
AWS deployment. A2A specialist execution is bounded to 90 seconds; A2A client
connections use a 5-second connect timeout and a 120-second request timeout.
Orchestrator JSON logs include an execution ID, selected specialist, delegation
count, and duration while retaining the HTTP request ID.
When Redis is configured, an `Idempotency-Key` header reserves a
principal/operation-scoped key for 24 hours; a duplicate returns HTTP 409.

Build the API image with:

```powershell
docker build -t buddy-backend .
```

The image runs as a non-root user and has a `/health` container health check.
Inject AWS credentials using the standard chain at runtime, never during build.

Run unit tests and the local A2A failure-path test with:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Run the real Bedrock integration test explicitly (this makes a billable inference
request and requires working AWS credentials/model permissions):

```powershell
$env:RUN_BEDROCK_INTEGRATION_TESTS = "1"
.\.venv\Scripts\python.exe -m unittest tests.integration.test_bedrock -v
```

The end-to-end A2A Compiler test uses the same opt-in flag and starts a local
specialist server:

```powershell
$env:RUN_BEDROCK_INTEGRATION_TESTS = "1"
.\.venv\Scripts\python.exe -m unittest tests.integration.test_a2a_compiler -v
```

## Project structure

```text
backend/
  api/
    app.py                 FastAPI setup, middleware, and exception handling
    routes/                Health, agent, app, notebook, artifact, run, and metrics APIs
  agents/
    model_factory.py       Native Strands Bedrock model configuration
    specialist.py          Compiler, state, mutation, and repair agents
    orchestrator.py        Strands root orchestrator
  a2a/
    client.py              A2A client for remote specialists
    server.py              A2A server and specialist executor
  db/
    models.py              PostgreSQL app, notebook, source, chat, and runtime models
    repositories.py        In-memory and SQLAlchemy app repositories
    notebook_repositories.py Owner-scoped notebook, source, and chat repositories
    migrations/            Versioned Alembic schema
  core/
    auth.py                Cognito JWT validation and local principal
    coordination.py        Optional Redis readiness and idempotency
    runtime.py             Database, Redis, S3, and repository lifecycle
    settings.py            Environment and AWS configuration
    logging_config.py      JSON logging and request correlation
    telemetry.py           Optional Strands OTLP tracing
  schemas/
    agents.py              Agent roles and structured outputs
    api.py                 HTTP request schemas
    mutation.py            Typed component mutation and rollback contracts
    repair.py              Confirmed repair proposals
    runs.py                Agent run and diagnostic contracts
    state.py               Versioned state sync, snapshots, and events
  services/
    artifact_service.py    Bounded S3 artifact storage
    notebook_rag.py        S3 source storage and Bedrock Knowledge Base operations
    notebook_service.py    Notebook, ingestion, retrieval, and grounded chat logic
    mutation_service.py    Validated, versioned AppSpec mutation and rollback
    repair_service.py      Confirmation-gated repair execution
    run_service.py         Agent run and diagnostic persistence
    validation_service.py  Deterministic AppSpec validation
    state_service.py       Per-field optimistic state synchronization
  main.py                  Stable `backend.main:app` ASGI entry point
tests/
  unit/                    API and deterministic validation tests
  integration/             Opt-in Bedrock and A2A tests
infrastructure/
  cloudformation/          AWS VPC, ECS, Cognito, PostgreSQL, Redis, S3, and Bedrock stack
  README.md                Deployment prerequisites and safe rollout sequence
```

## Current scope

The API now supports PostgreSQL persistence through Alembic/SQLAlchemy,
optional Redis duplicate-request reservations, owner-scoped app/state/mutation
and repair endpoints, run/diagnostic records, and bounded private S3 artifacts.
Without `DATABASE_URL`, the local repositories are in-memory. Readiness checks
AWS region/credentials plus any configured PostgreSQL/Redis dependencies; it
does not make a billable Bedrock inference request. Cognito auth is disabled
only for local development by default; production must set `AUTH_ENABLED=true`
and configure a Cognito user pool and A2A service token.

The mutation service applies typed changes to validated AppSpecs with
optimistic version checks and keeps bounded rollback snapshots; it does not
execute DOM changes itself. The repair service requires explicit confirmation
and applies proposals through the same validated mutation path. Generated code
is never evaluated; a production sandboxed runtime remains future work. The
CloudFormation deployment template is authored but has not passed dedicated
CloudFormation lint/compliance validation and has not been deployed. No live
AWS resources have been created or changed by this repository work.
