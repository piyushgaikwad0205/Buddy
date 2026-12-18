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

Edit `.env` to select a Bedrock model/profile available in your region. Local
credentials can come from an AWS CLI profile (`AWS_PROFILE`) or another
standard Boto3 provider. AWS deployments should use an IAM task role.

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
AWS deployment.

Build the API image with:

```powershell
docker build -t buddy-backend .
```

The image runs as a non-root user and has a `/health` container health check.
Inject AWS credentials using the standard chain at runtime, never during build.

Run Phase 1 tests with:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## Project structure

```text
backend/
  api/
    app.py                 FastAPI setup, middleware, and exception handling
    routes/                Health, system, and agent HTTP endpoints
  agents/
    model_factory.py       Native Strands Bedrock model configuration
    specialist.py          Compiler, state, mutation, and repair agents
    orchestrator.py        Strands root orchestrator
  a2a/
    client.py              A2A client for remote specialists
    server.py              A2A server and specialist executor
  core/
    settings.py            Environment and AWS configuration
    logging_config.py      JSON logging and request correlation
    telemetry.py           Optional Strands OTLP tracing
  schemas/
    agents.py              Agent roles and structured outputs
    api.py                 HTTP request schemas
  main.py                  Stable `backend.main:app` ASGI entry point
tests/
  test_phase1_api.py       Foundation/API tests
```

## Current scope

The application currently provides Strands agent/A2A foundations and typed
agent plans. PostgreSQL/Redis persistence, S3 artifact storage, CloudWatch
infrastructure, API authentication, production A2A authentication, UI mutation
execution, and a sandboxed runtime remain future phases.
