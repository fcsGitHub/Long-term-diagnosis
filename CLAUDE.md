# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

AI-assisted system for neurologists doing long-term follow-up of complex neurological disease patients. The system analyzes visit records, extracts evidence, detects conflicts between visits, identifies missing information, and generates follow-up questions. **The system assists doctors, it does not auto-diagnose.**

## Commands

### Docker (recommended)
```bash
# Start all services (builds if needed)
docker compose up -d --build

# Stop (keep data)
docker compose down

# Stop (delete data)
docker compose down -v
```

Services: frontend at http://localhost:3000, backend API at http://localhost:8000, API docs at http://localhost:8000/docs

### Backend local development (Python 3.12+)
```bash
cd backend
pip install -r requirements.txt
alembic upgrade head          # run DB migrations
python scripts/seed_data.py   # load sample patients
uvicorn app.main:app --reload  # starts at http://localhost:8000
```

### Frontend local development (Node 20+)
```bash
cd frontend
npm install
npm run dev    # starts at http://localhost:5173 with hot reload
npm run build  # production build (tsc + vite)
```

### Tests
```bash
cd backend
pytest                                    # all tests
pytest tests/test_analysis_orchestrator.py  # single file
pytest tests/ -k "test_health"           # single test by name
```

Tests use SQLite in-memory (not PostgreSQL) — the conftest creates the schema via SQLAlchemy.

## Architecture

### Backend (`backend/app/`)

Layered FastAPI application with async PostgreSQL (asyncpg):

- **`api/v1/`** — FastAPI routers. Each file maps to a domain: `patients`, `visits`, `analysis`, `questions`, `evidence`, `gaps`, `consistency`, `exam_recommendations`, `knowledge`, `seed`, `health`. All mounted under `api/v1/router.py`.
- **`services/`** — Business logic. `analysis_orchestrator.py` is the core: it runs all AI analysis steps concurrently using `asyncio.gather`, handles partial failures gracefully (each step is wrapped in `_safe()`), and stores the result in `AnalysisResult`. Individual services: `evidence_extraction`, `evidence_merge`, `conflict_detection`, `missing_info`, `question_generation`, `exam_recommendation`, `consistency_check`.
- **`services/llm_service.py`** — `LiteLLMAdapter` wraps LiteLLM to support multiple providers (OpenAI/Claude/Qwen/DeepSeek). Has disk-based response caching in `backend/.llm_cache/` (keyed by SHA256 of prompt+system). Parses structured responses into Pydantic models with retry logic.
- **`services/prompt_loader.py`** — Loads YAML prompt templates from `backend/prompts/`.
- **`models/`** — SQLAlchemy ORM models (async). `base.py` defines `Base` and a `TimestampMixin`.
- **`schemas/`** — Pydantic v2 schemas for request/response validation.
- **`repositories/`** — Data access layer with async session handling.
- **`core/config.py`** — `Settings` via pydantic-settings, reads from `.env`. Key settings: `LLM_PROVIDER`, `LLM_API_KEY`, `LLM_MODEL`, `LLM_CACHE_ENABLED`, `DATABASE_URL`.

### Frontend (`frontend/src/`)

React 18 + TypeScript + Vite + Ant Design (zh_CN locale):

- **`App.tsx`** — Root layout with Ant Design Sider + Header. Routes: `/patients`, `/patients/:id`, `/patients/:id/analysis`, `/patients/:id/questions`, `/patients/:id/visits/new`.
- **`pages/`** — One directory per route: `PatientList`, `PatientDetail`, `Analysis`, `Questions`, `VisitEntry`.
- **`services/api.ts`** — Axios-based API client pointing to `http://localhost:8000`.
- **`types/index.ts`** — Shared TypeScript types.

Dev server (`:5173`) proxies are not configured — the backend URL is hardcoded in `api.ts`. The production build is served by nginx in Docker on port 3000.

### Knowledge Base (`knowledge/`)

YAML files defining neurological diseases and diagnostic rules:
- `diseases/` — Disease definitions (degenerative, demyelinating, motor_neuron)
- `rules/` — Conflict rules, gap rules, common checks
- `schema.yaml` — Schema for the YAML knowledge format

Loaded at runtime by `services/knowledge_base.py`.

### Database Migrations

```bash
cd backend
alembic revision --autogenerate -m "description"  # create migration
alembic upgrade head                               # apply migrations
alembic downgrade -1                               # rollback one
```

The `DATABASE_URL` env var is read in `alembic/env.py` to override the default.

## Configuration

Copy `.env.example` to `.env` and set:
- `LLM_API_KEY` — required for AI analysis features
- `LLM_PROVIDER` — `openai` (default), `anthropic`, `qwen`, `deepseek`
- `LLM_MODEL` — model name matching the provider (e.g. `gpt-4o`, `claude-3-5-sonnet-20241022`)
- `LLM_CACHE_ENABLED` — set `false` during development to always get fresh LLM responses

LLM cache is stored in `backend/.llm_cache/` and is gitignored. Delete this directory to force fresh LLM calls.
