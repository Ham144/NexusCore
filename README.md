# NexusCore

**Enterprise staff copilot with tool-calling RAG — not a chatbot wrapper.**

NexusCore is the AI control plane for internal operations: Active Directory login, streaming agent turns, curated Knowledge rooms, and **safe HTTP tool calls** into existing business systems. It never owns ERP data. It never posts WhatsApp. It never bypasses the systems of record.

Built for people who ship real internal AI — not demo notebooks.

---

## Why this exists

Most “company GPT” projects collapse into one of two traps:

1. **Dump everything into the prompt** — no tools, stale answers, hallucinated numbers.
2. **Give the model raw database access** — impressive until something deletes a sales order.

NexusCore chooses a third path:

> The LLM reasons. **HTTP tools act.** Systems of record stay authoritative.

```text
Staff UI ──► NexusCore (FastAPI)
                │
                ├─► LLM (OpenAI-compatible)     streaming tokens
                ├─► Qdrant                      Knowledge retrieval
                ├─► Postgres                    sessions + Knowledge metadata
                └─► HTTP tools
                      ├─ MIDCSI       (NAV / SOAP / REST)
                      └─ Petty Cash  (Nest)
```

---

## What recruiters (and reviewers) should notice

| Capability | What it actually means |
|---|---|
| **Agentic tool loop** | Multi-step turns: retrieve → call tools → synthesize → stream. Not single-shot completion. |
| **SSE streaming** | Token, tool, and done events over `/v1/turn/stream` and staff chat. |
| **Registry-driven tools** | Apps/tools declared in JSON (`registry/catalog.json`), not hard-coded if-else sprawl. |
| **Guardrails** | Capability answers, empty-tool handling, sales-order draft UX, anti markup leaks. |
| **LDAP / AD auth** | Real enterprise identity — bind against Active Directory, JWT sessions in Postgres. |
| **Deploy isolation** | AI host ≠ Hub host. Separate PM2 process, separate rsync, assert script to prove it. |
| **RAG that stays honest** | Qdrant for Knowledge; stock/price/customer truth still comes from MIDCSI tools. |

---

## Repository layout

```text
NexusCore/
├── backend-nexuscore/     FastAPI agent runtime + staff door + Knowledge API
├── frontend-nexuscore/    React staff console (Vite + Tailwind)
├── infra/qdrant/          Docker Compose for vector store
├── scripts/               deploy_ai · start-qdrant · health checks · isolation assert
└── data/qdrant/           local storage (gitignored)
```

---

## Architecture (short)

### Backend (`backend-nexuscore`)

- **FastAPI** orchestration: `run_turn` selects tools, calls the LLM, dispatches HTTP tools, streams results.
- **Staff door**: LDAP login, org list, JWT sessions, staff app catalog (`recommend_apps`) — owned here, not by MIDCSI.
- **Knowledge**: Postgres metadata + Qdrant vectors (`hub_knowledge` collection).
- **Tool client**: typed HTTP calls to enabled apps (`midcsi`, `petty-cash`, …) plus local catalog/Knowledge tools.
- **Deps probe**: `/v1/deps` reports which apps are wired vs registered-but-disabled.

### Frontend (`frontend-nexuscore`)

- React 19 + Vite + Zustand staff UI.
- Chat with streaming replies, Knowledge base rooms, Daftar Ruang catalog, agent settings, sales-order draft confirmation (human still presses **Kirim** — MIDCSI writes to NAV).

### Hard boundaries

- NexusCore **does not** import MIDCSI routes or MIDCSI Mongo.
- MIDCSI is **one HTTP tool surface** (`MIDCSI_BASE_URL`).
- Service auth uses `X-AI-Service-Key` — never shop Integration keys (`CSIOPEN_…`).

---

## Stack

**Backend:** Python 3.10+ · FastAPI · httpx · ldap3 · psycopg · Qdrant Client · Pydantic Settings · Uvicorn  

**Frontend:** React 19 · Vite 7 · Tailwind 4 · Zustand · pnpm  

**Infra:** Qdrant · Postgres · PM2 (AI host) · rsync deploy  

---

## Quick start

```bash
git clone git@github.com:Ham144/NexusCore.git
cd NexusCore

# Vector store
./scripts/start-qdrant.sh

# Backend
cd backend-nexuscore
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
cp .env.example .env   # fill JWT, AD, LLM, DATABASE_URL, tool base URLs
npm run dev            # uvicorn :8000 --reload

# Frontend (another terminal)
cd ../frontend-nexuscore
pnpm install
pnpm dev               # :5173
```

Keep the local stack running with PM2:

```bash
pm2 start ecosystem.config.cjs
pm2 save
```

`nexuscore-api` starts Postgres `:5433` and Qdrant if they are down, then uvicorn `:8000`. `nexuscore-ui` serves Vite on `:5173`. After reboot, user cron runs `scripts/pm2-nexuscore-boot.sh`.

### Core endpoints

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/auth/login/ldap` | AD bind → JWT session |
| `POST` | `/api/v1/agent/chat` | Staff SSE chat |
| `POST` | `/v1/turn/stream` | Low-level agent turn (SSE) |
| `POST` | `/v1/retrieve` | Embed + Qdrant Knowledge search |
| `GET` | `/api/v1/catalog/apps` | Staff app catalog |
| `GET` | `/v1/apps` | Tool catalog |
| `GET` | `/v1/deps` | Wired apps / LLM / Qdrant probe |
| `GET` | `/health` | Lightweight liveness for PM2 |

---

## Design principles

1. **Tools over memory** — operational facts come from live APIs, not vibes.
2. **Human confirmation for writes** — draft in chat; MIDCSI endpoints perform the write.
3. **Process isolation** — AI deploy never restarts the MIDCSI Node process.
4. **Least privilege between hosts** — MIDCSI and NexusCore share a service key, not a database.
5. **Catalog as code** — enabling an app is a registry + env change, not a rewrite.

---

## Deploy

```bash
AI_HOST=<ai-machine> ./scripts/deploy_ai.sh
```

Rsyncs to `$AI_HOST:/home/ham/nexuscore`, builds the UI, restarts **`ai-service` only**.

Prove Hub isolation:

```bash
bash scripts/assert-isolation.sh
```

---

## Environment (high level)

See `backend-nexuscore/.env.example`.

| Area | Variables |
|---|---|
| Service | `AI_SERVICE_KEY` |
| LLM | `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` |
| Vectors | `QDRANT_URL`, `QDRANT_COLLECTION` |
| Staff door | `DATABASE_URL`, `JWT_SECRET`, `AD_*` |
| Tools | `MIDCSI_BASE_URL`, `PETTY_CASH_BASE_URL` |

---

## Status

Active internal platform for CSI operations staff. Built to be extended — new tools are registry entries, not new frameworks.

If you are hiring for **systems that glue LLMs to real ERP / finance / ops APIs without losing control**, this repo is the portfolio piece.
