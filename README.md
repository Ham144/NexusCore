# NexusCore

**Enterprise staff copilot with framework-free tool-calling and RAG. The LLM reasons, HTTP tools act, systems of record stay authoritative.**

NexusCore is the internal AI copilot ("CSI BOT") for CSI WORK staff. Staff log in with Active Directory, chat in Indonesian, and the agent answers from three sources only: live HTTP tools into existing business systems, a curated Knowledge base (SOPs, work instructions, sheets), and the internal app catalog. It does not own ERP data, does not import MIDCSI routes or its database, and never writes to NAV by itself: a sales order is drafted in chat and only created after staff press **Kirim**, which forwards the request to MIDCSI.

```mermaid
flowchart LR
    UI[React staff console] -->|LDAP login, SSE chat| API[FastAPI backend]
    API --> LLM[OpenAI-compatible LLM<br/>streaming, model modes]
    API --> Q[Qdrant<br/>hub_knowledge]
    API --> PG[(Postgres<br/>staff, sessions, Knowledge metadata, usage)]
    API -->|registry-driven HTTP tools| MID[MIDCSI<br/>Dynamics NAV via SOAP/REST]
    API -->|read-only tools| APPS[Petty Cash · Claim Service<br/>+ registered apps, wave-gated]
```

## What is actually in here

- **Agent runtime** (`app/orchestrator.py`): multi-step turns, tool selection from a JSON registry, streaming SSE events (`token` / `tool` / `done` / `error`), model modes (default, fallback, hemat, precise) resolved per turn.
- **Registry-driven tools** (`registry/catalog.json`): 16 internal apps registered, each with typed tool schemas and a rollout wave. Currently enabled: `midcsi` (live NAV stock, price, customer, overdue, sales orders, SO draft, Mongo-copy aggregate queries, human handoff), `petty-cash` (read-only), `claim-service` (read-only), and `nexus-knowledge` (app recommendation + Knowledge search). The rest (s-bit, e-form, warehouse queue, invoice scanning CSI/RIL, stock opname, service log, TaxSync, usage recap, POS) are registered but disabled until wired. Enabling an app is a registry flag plus its base-URL env var, not a rewrite.
- **Guardrails** (`app/guardrails.py`): capability answers without tool calls, empty-tool and Knowledge-miss handling, live-NAV redirect (stock/price must come from live tools, never the Mongo copy or RAG), markup-leak cleanup, tutorial answers that reproduce every step with page images instead of summarizing.
- **Knowledge rooms**: IT-managed rooms (`/room-id` mention routing in chat), documents indexed into Qdrant with Postgres metadata, PDF work instructions (IK) rendered page-by-page with images via PyMuPDF.
- **Staff door**: LDAP/AD bind login, JWT sessions, staff records in Postgres, org endpoint, app catalog with live link health checks.
- **In-chat app forms**: TaxSync tax-invoice sending and cross-app usage recap run as chat cards; staff confirm explicitly, recap files download from the assistant message.
- **Availability honesty**: when a tool app is down, the agent says so and tells staff to report to IT instead of inventing data.
- **Usage tracking**: every turn/retrieve records model, tokens, tools, latency; staff UI has a usage page.
- **Tests**: 16 pytest files covering orchestrator, guardrails, registry, catalog, knowledge API, staff door, forms, availability, usage, and schemas.

## Repository layout

```text
NexusCore/
├── backend-nexuscore/     FastAPI agent runtime, staff door, Knowledge API
│   ├── app/               orchestrator, guardrails, registry, http_tools,
│   │                      staff_auth/door/store, knowledge_*, app_forms,
│   │                      availability, usage, pdf_tutorial, llm, retrieve
│   ├── registry/          catalog.json (apps + tool schemas + waves)
│   ├── tests/             pytest suite
│   └── Dockerfile
├── frontend-nexuscore/    React 19 + Vite 7 + Tailwind 4 + Zustand staff console
│                          pages: Login, Chat, Daftar Ruang, Knowledge Base,
│                          Pengaturan Agent, Penggunaan AI, Playground, Masukan
├── infra/qdrant/          Docker Compose for the vector store
├── scripts/               deploy_ai, start-qdrant, start-postgres,
│                          ensure-nexuscore-data, pm2 boot/api, check-ai,
│                          assert-isolation
├── ecosystem.config.cjs   PM2: nexuscore-api + nexuscore-ui
└── data/                  local Qdrant/Postgres storage (gitignored)
```

## Stack

- **Backend:** Python 3.10+, FastAPI, httpx, ldap3, psycopg + psycopg-pool, qdrant-client, pydantic-settings, PyMuPDF, uvicorn
- **Frontend:** React 19, Vite 7, Tailwind CSS 4, Zustand, pnpm
- **Infra:** Qdrant, Postgres, PM2, rsync deploy to a separate AI host

## Quick start

```bash
git clone https://github.com/Ham144/NexusCore.git
cd NexusCore

# Vector store (and Postgres if needed)
./scripts/start-qdrant.sh
./scripts/start-postgres.sh

# Backend
cd backend-nexuscore
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
# create .env in this folder (variables below; no example file ships)
npm run dev            # uvicorn app.main:app on 127.0.0.1:8000 --reload

# Frontend (another terminal)
cd ../frontend-nexuscore
pnpm install
pnpm dev               # Vite on :5173
```

Or run both under PM2: `pm2 start ecosystem.config.cjs`. `nexuscore-api` ensures Postgres and Qdrant are up before uvicorn; `nexuscore-ui` serves Vite on `:5173`.

Tests: `cd backend-nexuscore && .venv/bin/pytest`

## Core endpoints

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/org/getAllOrg` | Fixed org list for the staff door |
| `POST` | `/api/auth/login/ldap` | AD bind, JWT session |
| `POST` | `/api/v1/agent/chat` | Staff SSE chat |
| `GET` | `/api/v1/catalog/apps` | App catalog / Knowledge rooms (IT writes) |
| `GET` | `/api/v1/catalog/links` | Catalog link health |
| `GET` | `/api/v1/knowledge/docs` | Knowledge documents |
| `POST` | `/api/v1/salesOrder/new` | Forward confirmed SO draft to MIDCSI |
| `POST` | `/v1/turn` | Agent turn, JSON |
| `POST` | `/v1/turn/stream` | Agent turn, SSE |
| `POST` | `/v1/retrieve` | Embed query, search `hub_knowledge` |
| `GET` | `/v1/apps` | Registered apps and enabled tools |
| `GET` | `/v1/deps` | Wired vs registered-but-disabled probe |
| `GET` | `/health` | Liveness plus Qdrant and enabled-apps probe |

Service-to-service calls use the `X-AI-Service-Key` header (`AI_SERVICE_KEY`), never shop integration keys.

## Environment

Set in `backend-nexuscore/.env`. Names only; values stay on the host.

| Area | Variables |
|---|---|
| Service | `AI_SERVICE_KEY`, `APP_URL`, `TOOL_CALLBACK_URL` |
| LLM | `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`, `LLM_FALLBACK_MODEL`, `LLM_HEMAT_MODEL`, `LLM_PRECISE_MODEL` |
| Embeddings | `EMBEDDING_BASE_URL`, `EMBEDDING_API_KEY`, `EMBEDDING_MODEL` |
| Vectors | `QDRANT_URL`, `QDRANT_COLLECTION`, `TOP_K` |
| Staff door | `DATABASE_URL`, `JWT_SECRET`, `JWT_SECRET_REFRESH`, `AD_HOST`, `AD_PORT`, `AD_DOMAIN`, `AD_SEARCH_BASE` |
| Tool apps | `MIDCSI_BASE_URL`, `PETTY_CASH_BASE_URL`, `SBIT_BASE_URL`, `EFORM_BASE_URL`, `ANTRIAN_BASE_URL`, `INVOICE_CSI_BASE_URL`, `INVOICE_RIL_BASE_URL`, `STOK_OPNAME_BASE_URL`, `SERVICE_LOG_BASE_URL`, `CLAIM_SERVICE_BASE_URL` |
| Forms | `N8N_RECAP_FORM_URL`, `N8N_WEBHOOK_BASE`, `TAXSYNC_CSI_URL`, `TAXSYNC_RIL_URL` |

An empty base URL means that app is not wired; it is never silently redirected to MIDCSI.

## Design principles (as implemented)

1. **Tools over memory.** Stock, price, customer, and order facts come from live APIs. RAG is for SOPs and documents, never operational truth.
2. **Human confirmation for writes.** The agent drafts; staff press Kirim; MIDCSI performs the write. Read-only tools stay read-only, including petty cash and claim service.
3. **Catalog as code.** Apps and tools are declared in `registry/catalog.json` with waves; rollout is configuration, not new frameworks.
4. **Process and host isolation.** The AI service deploys separately from the MIDCSI hub; `scripts/assert-isolation.sh` proves a deploy does not restart the hub process.
5. **Honest failure.** Down apps, empty Knowledge, and missing data are reported as such. The agent does not invent operational data.

## Deploy

```bash
AI_HOST=<ai-machine> ./scripts/deploy_ai.sh
bash scripts/assert-isolation.sh
```

Rsyncs to the AI host, builds the UI, restarts the AI service only.

## Status

Active internal platform for CSI operations staff, extended app by app through the registry. Built by [Yafizham Batubara](https://github.com/Ham144).
