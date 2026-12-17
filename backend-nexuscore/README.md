# NexusCore

Copilot staf. Login LDAP, sesi, katalog aplikasi, dan Knowledge ada di Postgres NexusCore (`DATABASE_URL`). Setiap aplikasi adalah tool HTTP dengan env sendiri (`MIDCSI_BASE_URL`, `PETTY_CASH_BASE_URL`, `SBIT_BASE_URL`, dan seterusnya). URL kosong tidak dialihkan ke MIDCSI. Proses ini tidak mengimpor route atau database MIDCSI. Tombol Kirim hanya meneruskan `POST /api/v1/salesOrder/new` ke MIDCSI.

```bash
# sekali: python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
# Isi .env di folder ini. Jangan mengandalkan .env Hub.

npm run dev
# = .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

| Method | Path | Role |
|---|---|---|
| GET | `/api/org/getAllOrg` | Organisasi tetap NexusCore |
| POST | `/api/auth/login/ldap` | Bind Active Directory, sesi di Postgres |
| POST | `/api/v1/agent/chat` | SSE chat staf |
| GET | `/api/v1/catalog/apps` | Katalog aplikasi dan ruang Knowledge |
| POST | `/api/v1/salesOrder/new` | Teruskan ke MIDCSI. Gagal jika MIDCSI mati |
| GET | `/health` | Qdrant + LLM key (ringan, PM2) |
| GET | `/v1/deps` | Probe app HTTP + Qdrant + LLM (header `X-AI-Service-Key`, cache 30s) |
| GET | `/v1/apps` | Katalog tool |
| POST | `/v1/retrieve` | embed query, search `hub_knowledge` |
| POST | `/v1/turn` | JSON turn |
| POST | `/v1/turn/stream` | SSE `token` / `tool` / `done` |

Rahasia proses: header `X-AI-Service-Key` = `AI_SERVICE_KEY`. Bukan `CSIOPEN_` Integrasi.

Katalog aplikasi (`recommend_apps`) dan Knowledge hidup di proses ini. App `enabled: false` di `/v1/deps` = `not_wired`.
