# Buddy backend

The Python backend uses AWS Strands Agents for agent execution, Amazon Bedrock
for inference, FastAPI for HTTP APIs, and A2A for communication with separately
deployed specialist agents. Inference uses Amazon Bedrock exclusively.

## Local setup

Use Python 3.11 or later and install the backend dependencies:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Configure AWS credentials through the normal Boto3 credential chain (for
example, an AWS CLI profile or an attached AWS role), then set the inference
region and a model/profile available in that region:

```powershell
$env:AWS_REGION = "ap-south-1"
$env:BEDROCK_MODEL_ID = "apac.amazon.nova-micro-v1:0"
```

For execution traces, set `OTEL_EXPORTER_OTLP_ENDPOINT` to an OpenTelemetry
collector endpoint. In AWS, route the collector's OTLP pipeline to the
CloudWatch/X-Ray destinations selected for the deployment. Tracing is otherwise
disabled by default.

For local A2A development, run a specialist in one terminal:

```powershell
$env:STRANDS_AGENT_ROLE = "compiler"
$env:A2A_PUBLIC_URL = "http://127.0.0.1:8001"
.\.venv\Scripts\python.exe -m uvicorn backend.a2a_server:app --port 8001
```

Run the API in a second terminal and point it at that service:

```powershell
$env:A2A_COMPILER_URL = "http://127.0.0.1:8001"
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload
```

Deploy `backend.a2a_server:app` as four independent services by setting
`STRANDS_AGENT_ROLE` to `compiler`, `state`, `mutation`, or `repair` and setting
each service's externally reachable `A2A_PUBLIC_URL`. Configure the matching
`A2A_COMPILER_URL`, `A2A_STATE_URL`, `A2A_MUTATION_URL`, and `A2A_REPAIR_URL`
on the API service. Keep these endpoints private and use network policy and
service authentication in production. For local root-orchestrator requests,
run all four roles on separate ports and configure all four endpoint variables.
Use HTTPS for remote A2A endpoints in production.

## API

- `GET /health` checks that the process is responding.
- `GET /ready` checks AWS region and credential-chain configuration; it does not
  invoke a model.
- `GET /agents` lists the configured A2A specialists.
- `POST /v1/agent/generate` delegates a request to the Compiler Agent over A2A.
- `POST /v1/orchestrator/execute` asks the Strands root orchestrator to select
  and call a specialist through its A2A tool.

Example:

```powershell
Invoke-RestMethod -Method Post `
  -Uri http://127.0.0.1:8000/v1/agent/generate `
  -ContentType "application/json" `
  -Body '{"prompt":"Create a small welcome screen with a start button."}'
```

PostgreSQL persistence, S3 artifact storage, CloudWatch deployment/telemetry,
and production A2A authentication are not part of this backend foundation yet.
