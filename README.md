# NexusCore (harness)

Rangka model + tool HTTP + Qdrant. Bukan repo MIDCSI. Staff RAG; tidak ada channel toko/WhatsApp.

Remote yang dituju: `git@github.com:Ham144/NexusCore.git` (push hanya jika diminta).

## Isi yang ikut repo NexusCore

- `backend-nexuscore/` — FastAPI: login LDAP, sesi, Knowledge (Postgres `DATABASE_URL`), plus `/health`, `/v1/turn/stream`
- `frontend-nexuscore/` — UI chat staf
- `infra/qdrant/`
- `scripts/start-qdrant.sh`, `scripts/deploy_ai.sh`, `scripts/check-ai.mjs`
- `data/qdrant/` dan `backend-nexuscore/data/` tidak di-git

Pintu staf (login, sesi, Knowledge) hidup di pohon NexusCore. MIDCSI hanya dipanggil sebagai HTTP tool (`backend-midsci/tools/`).

## Env dua host

Hub (`backend-midsci/.env`): `AI_SERVICE_URL=http://AI_HOST:7080`, `QDRANT_URL=http://AI_HOST:6333`, `AI_SERVICE_KEY` (sama).

NexusCore (`backend-nexuscore/.env`): `JWT_SECRET`, `AD_HOST`, `AD_PORT`, `AD_DOMAIN`, `AD_SEARCH_BASE`, `LLM_*`, `AI_SERVICE_KEY`, `MIDCSI_BASE_URL=http://192.168.169.3:7047`, `PETTY_CASH_BASE_URL`, `QDRANT_URL=http://127.0.0.1:6333`. File ini milik NexusCore, bukan salinan hidup dari `.env` Hub.

## Isolasi deploy

`scripts/deploy_ai.sh` rsync ke `AI_HOST:/home/ham/nexuscore`, `pm2` name `ai-service` saja. Tidak SSH `/home/ham/midcsi`, tidak `pm2 restart backend`.

`backend-midsci/deploy_backend.sh` hanya Node + konsol. Bukti: `bash scripts/assert-isolation.sh`.
