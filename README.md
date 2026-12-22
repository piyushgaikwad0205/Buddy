# Buddy

**An AI-powered research notebook, dynamic interactive micro-app & simulation compiler, and multimedia Studio built with Tauri v2, React 19, FastAPI, AWS Strands Agents, and Amazon Bedrock.**

[![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React 19](https://img.shields.io/badge/Frontend-React_19-61DAFB?style=flat-square&logo=react&logoColor=black)](https://react.dev/)
[![Tauri v2](https://img.shields.io/badge/Desktop-Tauri_v2-FFC131?style=flat-square&logo=tauri&logoColor=black)](https://tauri.app/)
[![AWS Strands](https://img.shields.io/badge/Agents-AWS_Strands-FF9900?style=flat-square&logo=amazonaws&logoColor=white)](https://aws.amazon.com/bedrock/)
[![Three.js](https://img.shields.io/badge/3D-Three.js_%2B_R3F-000000?style=flat-square&logo=three.js&logoColor=white)](https://threejs.org/)

> Buddy combines grounded source-backed chat (NotebookLM-style RAG), a real-time **Canvas** that compiles interactive 2D micro-apps, physics/math simulations, and 3D `.glb` scenes, **Human-in-the-Loop (HITL) AI mutations**, and a full **Studio** for Audio/Video Overviews, 16:9 Slide Decks (`.pptx`), Mind Maps, Flashcards, and Quizzes.

---

## Table of Contents

- [Features](#features)
- [Architecture](#architecture)
- [Tech Stack](#tech-stack)
- [Prerequisites](#prerequisites)
- [Quick Start](#quick-start)
- [Configuration](#configuration)
- [API Overview](#api-overview)
- [Testing](#testing)
- [Docker](#docker)
- [Security & Guardrails](#security--guardrails)
- [Project Structure](#project-structure)
- [Contributing](#contributing)

---

## Features

### Grounded Notebooks & Hybrid RAG
- Create, search, rename, and delete persistent study notebooks.
- Attach **documents** (`.pdf`, `.doc`, `.docx`, `.txt`, `.md`, `.html`, `.csv`, `.xls`, `.xlsx`), **images** (`.jpg`, `.jpeg`, `.png`), **website URLs**, and **copied text**.
- **Two-tier RAG**: Vector retrieval via **Amazon S3 + Bedrock Knowledge Bases** (`bedrock-agent-runtime`) with automatic fallback to local database source storage (`LocalSourceContentRecord`) and inline `[1]`, `[2]` citations.
- Real-time voice input (**Amazon Transcribe Streaming**) and spoken replies (**Amazon Polly**).

### Smart Intent Router & Interactive Canvas Compiler
- **Smart Intent Router (`buddy_intent_router`)**: Automatically routes creation, simulation, 3D, diagram, math, and code prompts to **Canvas**, while keeping Q&A, definitions, and summaries in **Notebook Chat**.
- **Cascade + Strands GraphBuilder Pipeline**:
  - **Tier 1 (<50 ms)**: Deterministic calibrated simulators (e.g., Angle of Banking, Ohm's Law, Snell's Law, Ideal Gas Law, Two Sum, Merge Sort, Pendulum, RC Circuit, Beam Analysis).
  - **Universal Simulation Artifacts**: Bespoke, sandboxed HTML5 `<canvas>` / `<svg>` simulations with Play/Pause, Reset, sliders, and live KPI readouts.
  - **3D Web Graphics (Three.js + React Three Fiber)**: Renders curated and **on-demand web-scraped `.glb` models** (NASA, Three.js, Khronos, Human Organ & Brain atlases) with live controls and anatomical/component labels.
  - **Math & Code**: Step-by-step calculus/equation solver (**SymPy**) and runnable isolated Python code blocks.

### Human-in-the-Loop (HITL) Live Mutation Engine
- Modify an existing Canvas app, 3D scene, or simulation via natural language in **Canvas AI Chat** without regenerating the entire app.
- **`buddy_typed_mutator`** proposes atomic, schema-validated operations (`add_component`, `update_properties`, `remove_component`, `update_state_field`).
- **`buddy_mutation_checker`** (`nvidia.nemotron-nano-3-30b`) verifies proposals before showing a **Review Proposed Change** card with a plain-English explanation, bulleted diff, contextual follow-up suggestions, and **`Approve & Apply` / `Reject`** controls.
- Full **Undo / Redo** and per-field optimistic concurrency control (OCC).

### Multimedia Studio
Every Studio generator is grounded in the active notebook's chat history and checked sources:
- **Audio Overview**: Natural spoken-word episode summaries synthesized via Amazon Polly (with speed control, transcript toggle, and MP3 download).
- **Video Overview**: Multi-chapter animated **720p H.264 MP4** explainer videos with Buddy-themed diagrams (`concept_diagram`, `process_flow`, `metrics_bars`, `three_pillars`, `takeaways`), kinetic pop-up captions, **Amazon Polly Generative** narration, chapter timeline, playback speed, and MP4 download.
- **Slide Deck**: Full-screen 16:9 presentation studio with structured layouts, thumbnails, speaker notes, and real **`.pptx` export** (`python-pptx`).
- **Mind Map**: Interactive hierarchical concept map with expandable branches and source-grounded nodes.
- **Flashcards**: Active-recall flip cards with hints, mastery tracking (`Got It` / `Still Learning`), shuffle, reset, and CSV export.
- **Quiz**: Interactive 4-option multiple-choice quizzes with keyboard shortcuts (`1`–`4`, arrow keys), hints, instant explanations, and score summary.

---

## Architecture

```mermaid
flowchart LR
    U["User (Tauri v2 / React 19 Desktop)"] --> API["FastAPI API (:8000)"]
    API --> Router["Smart Intent Router\n(Nova Lite / Pro)"]
    Router -->|chat| RAG["Notebook Chat + Hybrid RAG\n(Gemma 3 12B IT)"]
    Router -->|canvas_create| A2A["A2A Server (:8001)\nStrands Compiler & GraphBuilder"]
    A2A --> Sim["Tier 1 Simulators /\nSimulation Artifacts / 3D .glb"]
    API --> Mut["HITL Live Mutation\n(Mutator + Nemotron Checker)"]
    API --> Studio["Studio Agents\n(Audio, Video MP4, PPTX, Mind Map, Flashcards, Quiz)"]
    RAG --> Store["S3 + Bedrock KB / DB"]
    Studio --> Media["Amazon Polly + FFmpeg + python-pptx"]
```

---

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Desktop & UI** | Tauri v2 (Rust), React 19, TypeScript 5.7, Vite 7, Tailwind CSS v4, Lucide Icons, Framer Motion |
| **State & 3D** | Zustand 5, Three.js, React Three Fiber, Drei |
| **Backend & Protocol** | Python 3.11+, FastAPI, Pydantic v2, A2A Protocol, SQLAlchemy (async), Alembic |
| **Multi-Agent AI** | AWS Strands Agents (`strands-agents` + `GraphBuilder`), Amazon Bedrock |
| **LLMs (Amazon Bedrock)** | `google.gemma-3-12b-it` (chat default), `apac.amazon.nova-pro-v1:0` / `nova-lite-v1:0` / `nova-micro-v1:0` (Canvas, router, Studio), `nvidia.nemotron-nano-3-30b` (code & mutation verification) |
| **Speech & Media** | Amazon Polly (`generative` & `neural`), Amazon Transcribe Streaming, Pillow, FFmpeg, `python-pptx` |
| **Compute & Storage** | SymPy, Amazon S3, Bedrock Knowledge Bases, PostgreSQL / SQLite, Redis (optional) |
| **Testing** | `unittest` (Python), Vitest, React Testing Library, jsdom |

---

## Prerequisites

- **Python** 3.11+
- **Node.js** 18+ and `npm`
- **Rust / Cargo** (only required for Tauri desktop builds via `tauri dev`)
- **FFmpeg** on `PATH` (required for Video Overview MP4 rendering)
- **AWS Credentials** with Amazon Bedrock access (configured via `AWS_PROFILE`, `~/.aws/credentials`, or IAM role in production)

---

## Quick Start

### 1. Clone and install backend dependencies

```powershell
git clone https://github.com/piyushgaikwad0205/Buddy.git
cd Buddy

python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Install frontend dependencies:

```powershell
npm --prefix frontend install
```

### 2. Configure `.env`

Edit `.env` to set your AWS region and preferred Bedrock model (see [Configuration](#configuration)).  
For persistent PostgreSQL + Redis, set `DATABASE_URL` and `REDIS_URL`, then run migrations:

```powershell
.\.venv\Scripts\python.exe -m alembic -c backend\alembic.ini upgrade head
```

### 3. Run the 3 processes (in separate PowerShell terminals)

**Terminal 1 — FastAPI Backend (`:8000`):**
```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --port 8000 --reload
```

**Terminal 2 — A2A Compiler Agent Server (`:8001`):**
```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.a2a.server:app --port 8001 --reload
```

**Terminal 3 — Tauri Desktop Frontend:**
```powershell
npm --prefix frontend run tauri dev
```
*(For browser-only UI preview without Tauri IPC: `npm --prefix frontend run dev`.)*

---

## Configuration

See [`.env.example`](.env.example) for the complete list of environment variables.

| Variable | Description | Default / Example |
| :--- | :--- | :--- |
| `AWS_REGION` | AWS region for Bedrock, S3, Polly, and Transcribe | `ap-south-1` |
| `BEDROCK_MODEL_ID` | Default Bedrock model for chat & orchestration | `google.gemma-3-12b-it` (or `global.anthropic.claude-opus-4-6-v1`) |
| `A2A_COMPILER_URL` | Private URL for the A2A Compiler Agent | `http://127.0.0.1:8001` |
| `DATABASE_URL` | Async SQLAlchemy URL (PostgreSQL or SQLite) | Optional (in-memory if unset) |
| `REDIS_URL` | Redis URL for readiness & 24h idempotency keys | Optional |
| `S3_NOTEBOOK_SOURCE_BUCKET` | S3 bucket for AES-256 notebook source storage | Optional |
| `BEDROCK_KNOWLEDGE_BASE_ID` | Bedrock Knowledge Base ID for vector RAG | Optional |
| `BEDROCK_S3_DATA_SOURCE_ID` | Bedrock KB S3 data source ID | Optional |
| `AUTH_ENABLED` | Enable Cognito RS256 JWT validation (must be `true` in prod) | `false` |
| `LOG_LEVEL` | Structured JSON log level | `INFO` |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | Optional OTLP trace collector endpoint | Optional |

> **Cost Tip:** Standard `google.gemma-3-12b-it` and `amazon.nova-lite-v1:0` are significantly cheaper than Opus 4.6. Review [Bedrock pricing](https://aws.amazon.com/bedrock/pricing/), [Polly pricing](https://aws.amazon.com/polly/pricing/), and [S3 pricing](https://aws.amazon.com/s3/pricing/) before deploying large workloads.

---

## API Overview

Interactive Swagger/OpenAPI docs are available at `http://127.0.0.1:8000/docs`.

| Group | Endpoints |
| :--- | :--- |
| **System & Health** | `GET /health`, `GET /ready`, `GET /api/v1/system/info`, `GET /api/v1/agents`, `GET /metrics` |
| **Routing & Canvas AI** | `POST /api/v1/agent/route-intent`, `POST /api/v1/agent/generate`, `POST /api/v1/agent/propose-mutation`, `POST /api/v1/agent/chat`, `POST /api/v1/orchestrator/execute`, `POST /api/v1/canvas/run-code` |
| **Voice (AWS)** | `POST /api/v1/agent/tts` (Amazon Polly), `POST /api/v1/agent/stt` (Amazon Transcribe Streaming) |
| **Apps & State** | `POST/GET /api/v1/apps`, `GET /api/v1/apps/{app_id}`, `GET/PUT /api/v1/apps/{app_id}/state`, `POST /api/v1/apps/{app_id}/mutations`, `/rollback`, `/repair`, `GET /api/v1/runs/{run_id}` |
| **Notebooks & RAG** | `POST/GET /api/v1/notebooks`, `PATCH/DELETE /api/v1/notebooks/{id}`, `/sources/files`, `/sources/urls`, `/sources/text`, `/messages`, `POST /api/v1/notebooks/{id}/chat` |
| **Studio** | `POST /api/v1/notebooks/{id}/studio/audio-overview`, `/video-overview`, `/slide-deck`, `/slide-deck/export-pptx`, `/mind-map`, `/flashcards`, `/quiz` |

---

## Testing

**Frontend unit tests (Vitest):**
```powershell
npm --prefix frontend test
```

**Frontend type-check & production build:**
```powershell
npm --prefix frontend run build
```

**Backend unit tests:**
```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

**Opt-in Bedrock & A2A integration tests** *(incurs AWS billing)*:
```powershell
$env:RUN_BEDROCK_INTEGRATION_TESTS = "1"
.\.venv\Scripts\python.exe -m unittest tests.integration.test_bedrock -v
.\.venv\Scripts\python.exe -m unittest tests.integration.test_a2a_compiler -v
```

---

## Docker

Build the backend container image (runs as non-root with a `/health` health check):

```powershell
docker build -t buddy-backend .
```

Inject AWS credentials at runtime using IAM roles or environment variables — never bake credentials into the image.

---

## Security & Guardrails

- **No committed secrets**: `.env`, `*.env.*`, and `*.db` are excluded via `.gitignore`; AWS credentials resolve via Boto3's standard credential chain.
- **Strict AppSpec Validation**: Deterministic schema, property-type, layout-hierarchy, and state-binding validation in `backend/services/validation_service.py`.
- **Sandboxed Execution**:
  - `simulation_artifact` HTML5 simulations run in `<iframe sandbox="allow-scripts">` with a strict CSP (`default-src 'none'`) and zero `allow-same-origin`.
  - `/api/v1/canvas/run-code` runs Python in isolated mode (`-I`) inside a temp directory with a 5-second timeout.
- **HITL Mutation Gate**: Proposed Canvas edits pass the Nemotron verification agent and require explicit user approval before applying with OCC.
- **Production Auth**: Enable `AUTH_ENABLED=true` with Amazon Cognito RS256 JWT validation and `A2A_SERVICE_TOKEN` before public deployment.

---

## Project Structure

```text
Buddy/
├── backend/
│   ├── a2a/                  # A2A JSON-RPC server & client for specialist agents
│   ├── agents/               # Strands orchestrator, GraphBuilder, Cascade router, HITL mutator
│   ├── api/routes/           # FastAPI endpoints (agents, apps, notebooks, studio, health)
│   ├── catalog/              # Deterministic DSA & 3D assembly presets
│   ├── core/                 # Auth (Cognito), settings, Redis coordination, logging, OTel
│   ├── data/models/          # Locally cached open-licensed 3D .glb models
│   ├── db/                   # SQLAlchemy models, repositories, Alembic migrations
│   ├── schemas/              # Pydantic contracts (AppSpec, mutations, notebooks, state)
│   ├── services/             # RAG, 3D model scraper, simulation artifacts, Studio agents, SymPy
│   └── main.py               # FastAPI ASGI entry point
├── frontend/
│   ├── src/
│   │   ├── canvas/           # Renderer, component registry, 3D Three.js, mutation engine, sandbox
│   │   ├── components/       # BuddyNotebooksApp, CanvasWorkspace, Studio workspaces
│   │   ├── store/            # Zustand Canvas & HITL state store
│   │   └── types/            # TypeScript AppSpec & contract types
│   └── src-tauri/            # Tauri v2 Rust desktop shell
├── infrastructure/           # AWS CloudFormation templates & rollout notes
├── tests/                    # Unit and opt-in Bedrock/A2A integration tests
├── Dockerfile
├── .env.example
└── requirements.txt
```

---

## Contributing

1. Fork the repository and create a feature branch.
2. Keep changes focused and ensure both `npm --prefix frontend test`, `npm --prefix frontend run build`, and backend unit tests pass.
3. Never commit `.env` files, API keys, or AWS credentials.
4. Open a pull request describing what changed and how you verified it.

---

*Add a `LICENSE` file (e.g., MIT or Apache-2.0) when you publish this repository.*
