from __future__ import annotations

import asyncio
import json
import re

import httpx
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse

from app.config import Settings, get_settings
from app.deps import collect_deps
from app.orchestrator import run_turn
from app.schemas import ChatMessage, LlmOverride, TurnRequest
from app.staff_auth import bearer, ldap_profile, read_jwt, sign_jwt
from app import staff_store
from app.app_forms import (
    download_recap,
    load_recap_file,
    parse_recap_request,
    recap_app_labels,
    recap_fail_message,
    recap_ready_message,
    save_recap_file,
    taxsync_customers,
    taxsync_failed_zip,
    taxsync_history,
    taxsync_upload,
)
from app.usage import record_usage, usage_dashboard

router = APIRouter()

MENTION_RE = re.compile(r"(?:^|\s)/([A-Za-z0-9_-]+)")


def active_knowledge_room(message: str, requested: str | None = None) -> str | None:
    from app.knowledge_store import room_is_active

    ids: list[str] = []
    wanted = str(requested or "").strip()
    if wanted:
        ids.append(wanted)
    ids.extend(match.group(1) for match in MENTION_RE.finditer(message or ""))
    for room_id in ids:
        if room_is_active(room_id):
            return room_id
    return None


STAFF_PROMPT = (
    "Kamu CSI BOT untuk staf CSI WORK. Yang menjawab adalah CSI BOT, bukan MIDCSI. "
    "Identitas aplikasi internal (buktiScan, invoice CSI/RIL, s-bit, e-form, antrian, stok opname, petty cash, service log, claim, POS, TaxSync faktur pajak, rekap penggunaan aplikasi) hanya dari recommend_apps dan katalog CSI WORK. "
    "Pertanyaan 'aplikasi apa / itu aplikasi apa / bukti scan aplikasi apaan / pakai aplikasi' jawab dari recommend_apps. Jangan memanggil tool MIDCSI untuk identitas aplikasi. "
    "Faktur pajak, kirim PDF faktur, TaxSync, TaxSync CSI, TaxSync RIL, NIK faktur, atau email blast faktur: TaxSync / n8n-email-formater. CSI di /csi, RIL di /ril. Bukan scan invoice gudang dan bukan customer_lookup NAV. "
    "Rekap penggunaan aplikasi, aktivitas user, siapa memakai s-bit/e-form/invoice/antrian: Rekap penggunaan aplikasi / n8n-penggunaan-app. Bukan sales_orders, eform_my_tasks, atau sbit_visits untuk laporan pemakaian. "
    "Jangan arahkan staf ke editor n8n. Form rekap dan TaxSync muncul di kartu chat. Staf menekan Siapkan rekap atau Kirim faktur. Hasil rekap jadi pesan asisten; file diunduh dari pesan itu. Jangan kirim staf ke form n8n yang hanya menampilkan Form Submitted. "
    "Knowledge (SOP, panduan, email, NPWP sheet) hanya dari search_knowledge. "
    "Jika satu IK PDF tutorial cocok, tulis semua langkah berurutan dan sertakan setiap gambar halaman. Jangan merangkum tutorial. "
    "Jika beberapa IK cocok, sebutkan judulnya dan minta staf pilih. Jangan gabungkan prosedur. "
    "Kosong di Knowledge bukan jawaban untuk data operasional. "
    "Jika tool MIDCSI aktif: stok, harga, SKU, dan ketersediaan live NAV memakai search_products, product_detail, atau stock_by_location. "
    "Jangan pakai midcsi_data_query untuk stok atau harga live. "
    "midcsi_data_query hanya baca salinan Mongo MIDCSI (hitung, filter, agregat) bila tidak ada tool khusus. "
    "Customer toko NAV: customer_lookup. Piutang: overdue_lookup. Order: sales_orders. "
    "Draf sales order: propose_sales_order. Jangan mengirim sales order sendiri. SO baru dibuat di s-bit setelah staf tekan Kirim. "
    "Data baca aplikasi lain memakai tool HTTP aplikasi itu (petty cash, s-bit, e-form, antrian, invoice, stok opname, service log, claim) bila tool itu aktif. "
    "Daftar claim, TTB claim, status claim, atau ringkasan claim: claim_list dan claim_status_summary. Bukan service_returns. "
    "Kalau aplikasi API atau Form Down, tool gagal terhubung, atau layanan aplikasi tidak terhubung, katakan aplikasi itu sedang tidak tersedia. Laporkan ke IT. Jangan mengarang data aplikasi itu. "
    "Kalau tool gagal karena data kosong, katakan data itu tidak tersedia. Jangan mengarang. CSI BOT tetap menjawab katalog meski MIDCSI mati."
)


def current_staff(request: Request, settings: Settings = Depends(get_settings)) -> dict:
    token = bearer(request)
    if not token:
        raise HTTPException(status_code=401, detail="token tidak ditemukan")
    payload = read_jwt(token, settings.jwt_secret)
    staff = staff_store.staff_by_id(str(payload.get("sub") or ""))
    if not staff:
        raise HTTPException(status_code=401, detail="invalid or expired token")
    return staff


def _public_staff(staff: dict) -> dict:
    return {
        "_id": staff["_id"],
        "username": staff["username"],
        "name": staff["name"],
        "description": staff["description"],
        "org": "nexus",
    }


@router.get("/api/org/getAllOrg")
def list_orgs():
    return {
        "message": "berhasil ambil data",
        "data": [{"_id": "nexus", "organizationName": "CSI WORK"}],
    }


@router.post("/api/auth/login/ldap")
def login_ldap(body: dict, response: Response, settings: Settings = Depends(get_settings)):
    username = str(body.get("username") or "").strip().lower()
    password = str(body.get("password") or "")
    if not username or not password or str(body.get("selectedOrg") or "") != "nexus":
        raise HTTPException(status_code=400, detail="perlu melengkapi semua credentials")
    profile = ldap_profile(username, password, settings)
    if not str(profile.get("description") or "").strip():
        raise HTTPException(
            status_code=400,
            detail="user tidak memiliki description, hubungi IT untuk update description.",
        )
    staff = staff_store.upsert_staff(profile)
    access = sign_jwt(
        {"sub": staff["_id"], "username": staff["username"], "description": staff["description"]},
        settings.jwt_secret,
        60 * 60 * 12,
    )
    refresh_secret = settings.jwt_secret_refresh or settings.jwt_secret
    refresh = sign_jwt({"sub": staff["_id"], "kind": "refresh"}, refresh_secret, 60 * 60 * 24 * 7)
    staff_store.set_refresh(staff["_id"], refresh)
    response.set_cookie("refresh_token", refresh, httponly=True, samesite="lax", max_age=7 * 24 * 3600)
    response.set_cookie("access_token", access, httponly=True, samesite="lax", max_age=12 * 3600)
    return {
        "success": True,
        "message": "Selamat datang kembali.",
        "data": _public_staff(staff),
        "access_token": access,
        "refresh_token": refresh,
    }


@router.post("/api/auth/refresh-token")
def refresh_token(request: Request, settings: Settings = Depends(get_settings)):
    token = request.cookies.get("refresh_token") or ""
    refresh_secret = settings.jwt_secret_refresh or settings.jwt_secret
    payload = read_jwt(token, refresh_secret) if token else {}
    staff = staff_store.staff_by_refresh(token) if token else None
    if not staff or payload.get("sub") != staff["_id"]:
        raise HTTPException(status_code=401, detail="invalid or expired token")
    access = sign_jwt(
        {"sub": staff["_id"], "username": staff["username"], "description": staff["description"]},
        settings.jwt_secret,
        60 * 60 * 12,
    )
    return {"access_token": access}


@router.get("/api/auth/getUserInfo")
def user_info(staff: dict = Depends(current_staff)):
    return {"success": True, "userInfo": _public_staff(staff)}


@router.post("/api/v1/agent/demo/token")
def demo_token(staff: dict = Depends(current_staff), settings: Settings = Depends(get_settings)):
    token = sign_jwt({"sub": staff["_id"], "username": staff["username"]}, settings.jwt_secret, 900)
    return {"chatToken": token, "expiresIn": 900}


@router.get("/api/v1/agent/model-modes")
def model_modes(staff: dict = Depends(current_staff), settings: Settings = Depends(get_settings)):
    modes = [
        {"id": "hemat", "label": "Hemat", "description": "Model hemat", "available": bool(settings.llm_hemat_model), "model": settings.llm_hemat_model},
        {"id": "pas", "label": "Pas", "description": "Default staf", "available": True, "model": settings.llm_model},
        {"id": "kuat", "label": "Kuat", "description": "Model lebih kuat", "available": bool(settings.llm_precise_model), "model": settings.llm_precise_model},
    ]
    can = staff.get("description") == "IT"
    return {"modes": modes if can else [row for row in modes if row["id"] == "pas"], "canSelect": can}


@router.get("/api/v1/agent/sessions")
def sessions(staff: dict = Depends(current_staff)):
    return {"sessions": staff_store.list_sessions(staff["_id"])}


@router.get("/api/v1/agent/usage")
def agent_usage(range: str = "7d", staff: dict = Depends(current_staff)):
    return {"data": usage_dashboard(staff, range)}


@router.get("/api/v1/agent/sessions/{session_id}")
def session_detail(session_id: str, staff: dict = Depends(current_staff)):
    row = staff_store.get_session(staff["_id"], session_id)
    if not row:
        raise HTTPException(status_code=404, detail="Sesi tidak ditemukan")
    visible = [
        {"role": item["role"], "content": item.get("content") or "", "action": item.get("action"), "sources": item.get("sources") or []}
        for item in row["messages"]
        if item.get("role") in {"user", "assistant"}
    ]
    return {"sessionId": row["sessionId"], "modelMode": row["modelMode"], "messages": visible}


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _it(staff: dict) -> dict:
    if staff.get("description") != "IT":
        raise HTTPException(status_code=403, detail="Hanya IT")
    return staff


@router.get("/api/v1/agent/admin/tenant")
def get_admin_tenant(staff: dict = Depends(current_staff), settings: Settings = Depends(get_settings)):
    _it(staff)
    return {"data": staff_store.public_tenant(settings.llm_model, bool(settings.llm_api_key))}


@router.put("/api/v1/agent/admin/tenant")
def put_admin_tenant(body: dict, staff: dict = Depends(current_staff), settings: Settings = Depends(get_settings)):
    _it(staff)
    staff_store.save_tenant_llm(body.get("llm") if isinstance(body.get("llm"), dict) else {})
    return {"data": staff_store.public_tenant(settings.llm_model, bool(settings.llm_api_key))}


@router.get("/api/v1/agent/admin/deps")
async def admin_deps(staff: dict = Depends(current_staff), settings: Settings = Depends(get_settings)):
    _it(staff)
    return {"data": await collect_deps(settings)}


@router.post("/api/v1/agent/feedback", status_code=201)
def post_feedback(body: dict, staff: dict = Depends(current_staff)):
    if not str(body.get("question") or "").strip() or not str(body.get("reply") or "").strip():
        raise HTTPException(status_code=400, detail="Pertanyaan dan jawaban wajib")
    row = staff_store.add_feedback(staff, body)
    return {"ok": True, "id": row["_id"]}


@router.get("/api/v1/agent/admin/feedback")
def get_feedback(status: str = "open", staff: dict = Depends(current_staff)):
    _it(staff)
    return {"data": staff_store.list_feedback(status)}


@router.patch("/api/v1/agent/admin/feedback/{feedback_id}")
def patch_feedback(feedback_id: str, body: dict, staff: dict = Depends(current_staff)):
    _it(staff)
    row = staff_store.mark_feedback(feedback_id, str(body.get("status") or "open"))
    if not row:
        raise HTTPException(status_code=404, detail="Masukan tidak ditemukan")
    return {"data": row}


@router.post("/api/v1/salesOrder/new")
async def forward_sales_order(
    body: dict,
    request: Request,
    _staff: dict = Depends(current_staff),
    settings: Settings = Depends(get_settings),
):
    base = str(settings.midcsi_base_url or "").rstrip("/")
    if not base.startswith("http://") and not base.startswith("https://"):
        raise HTTPException(status_code=502, detail="Sales order tidak terkirim. MIDCSI tidak menjawab.")
    headers = {"Content-Type": "application/json"}
    incoming = request.headers.get("authorization")
    if incoming:
        headers["Authorization"] = incoming
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            upstream = await client.post(f"{base}/api/v1/salesOrder/new", json=body, headers=headers)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Sales order tidak terkirim. MIDCSI tidak menjawab.") from exc
    try:
        payload = upstream.json()
    except Exception:
        payload = {"message": "Sales order tidak terkirim."}
    if not isinstance(payload, dict):
        payload = {"message": "Sales order tidak terkirim."}
    return JSONResponse(status_code=upstream.status_code, content=payload)


def _append_recap_outcome(staff: dict, session_id: str, message: dict) -> None:
    sid = str(session_id or "").strip()
    if not sid:
        return
    staff_store.append_session_message(staff["_id"], sid, message)


@router.post("/api/v1/app-forms/recap")
async def recap_prepare(body: dict, staff: dict = Depends(current_staff), settings: Settings = Depends(get_settings)):
    session_id = str(body.get("sessionId") or "").strip()
    try:
        start, until, apps = parse_recap_request(body)
        content, content_type, filename = await download_recap(settings, start, until, apps)
        download_id = save_recap_file(staff["_id"], content, content_type, filename)
    except ValueError as exc:
        message = recap_fail_message(str(exc))
        _append_recap_outcome(staff, session_id, {"role": "assistant", "content": message})
        raise HTTPException(status_code=400, detail=message) from exc
    except Exception as exc:
        message = recap_fail_message(str(exc) or "Rekap tidak tersedia")
        _append_recap_outcome(staff, session_id, {"role": "assistant", "content": message})
        raise HTTPException(status_code=502, detail=message) from exc
    reply = recap_ready_message(start, until, apps, filename)
    action = {
        "kind": "usage_recap_ready",
        "downloadId": download_id,
        "filename": filename,
        "from": start,
        "until": until,
        "apps": recap_app_labels(apps),
    }
    _append_recap_outcome(staff, session_id, {"role": "assistant", "content": reply, "action": action})
    return {
        "ok": True,
        "message": reply,
        "filename": filename,
        "downloadId": download_id,
        "from": start,
        "until": until,
        "apps": recap_app_labels(apps),
        "action": action,
        "sessionId": session_id,
    }


@router.get("/api/v1/app-forms/recap/{download_id}")
def recap_file(download_id: str, staff: dict = Depends(current_staff)):
    try:
        content, content_type, filename = load_recap_file(staff["_id"], download_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return Response(
        content=content,
        media_type=content_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/api/v1/app-forms/taxsync/history")
async def taxsync_history_route(
    company: str = "CSI",
    skip: int = 0,
    limit: int = 20,
    _staff: dict = Depends(current_staff),
    settings: Settings = Depends(get_settings),
):
    try:
        rows = await taxsync_history(settings, company, skip, limit)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail="Riwayat faktur tidak tersedia") from exc
    return {"data": rows}


@router.get("/api/v1/app-forms/taxsync/customers")
async def taxsync_customers_route(
    company: str = "CSI",
    searchKey: str = "",
    skip: int = 0,
    limit: int = 20,
    _staff: dict = Depends(current_staff),
    settings: Settings = Depends(get_settings),
):
    try:
        rows = await taxsync_customers(settings, company, searchKey, skip, limit)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail="Customer faktur tidak tersedia") from exc
    return {"data": rows}


@router.post("/api/v1/app-forms/taxsync/upload")
async def taxsync_upload_route(
    company: str = Form("CSI"),
    blastId: str = Form(""),
    files: list[UploadFile] = File(...),
    _staff: dict = Depends(current_staff),
    settings: Settings = Depends(get_settings),
):
    packed: list[tuple[str, bytes]] = []
    for item in files:
        packed.append((item.filename or "faktur.pdf", await item.read()))
    blast = blastId.strip() or "csi-bot"
    try:
        rows = await taxsync_upload(settings, company, packed, blast)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail="Unggah faktur tidak tersedia") from exc
    return {"data": rows}


@router.post("/api/v1/app-forms/taxsync/failed-zip")
async def taxsync_failed_zip_route(
    body: dict,
    _staff: dict = Depends(current_staff),
    settings: Settings = Depends(get_settings),
):
    try:
        content, name_or_note = await taxsync_failed_zip(
            settings,
            str(body.get("company") or "CSI"),
            body.get("urls") if isinstance(body.get("urls"), list) else [],
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail="ZIP gagal terkirim tidak tersedia") from exc
    if content is None:
        return {"empty": True, "message": name_or_note}
    return Response(
        content=content,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{name_or_note}"'},
    )


@router.post("/api/v1/agent/chat")
async def chat(body: dict, staff: dict = Depends(current_staff), settings: Settings = Depends(get_settings)):
    message = str(body.get("message") or "").strip()
    if not message:
        raise HTTPException(status_code=400, detail="message wajib")
    mode = body.get("modelMode") if body.get("modelMode") in {"hemat", "pas", "kuat"} else "pas"
    if mode != "pas" and staff.get("description") != "IT":
        mode = "pas"
    prior = staff_store.get_session(staff["_id"], str(body.get("sessionId") or "")) if body.get("sessionId") else None
    history_rows = list(prior["messages"]) if prior else []
    history = [
        ChatMessage(role=item["role"], content=item.get("content") or "")
        for item in history_rows
        if item.get("role") in {"user", "assistant"} and item.get("content")
    ]
    queue: asyncio.Queue[str | None] = asyncio.Queue()

    async def on_event(event: str, data: dict) -> None:
        await queue.put(_sse(event, data))

    async def run() -> None:
        try:
            override = staff_store.llm_override(settings.llm_model)
            result = await run_turn(
                TurnRequest(
                    message=message,
                    history=history,
                    system_prompt=STAFF_PROMPT,
                    model_mode=mode,
                    visibility="internal",
                    knowledge_app_id=active_knowledge_room(message, body.get("knowledgeAppId")),
                    llm=LlmOverride.model_validate(override) if override else None,
                ),
                settings,
                on_event=on_event,
            )
            title = (prior and prior.get("title")) or message[:80]
            stored = history_rows + [
                {"role": "user", "content": message},
                {"role": "assistant", "content": result.reply, "action": result.action},
            ]
            sid = staff_store.save_session(staff["_id"], prior["sessionId"] if prior else None, title, mode, stored)
            record_usage(
                staff=staff,
                session_id=sid,
                kind="chat",
                model=result.model,
                model_mode=mode,
                prompt_tokens=result.prompt_tokens,
                completion_tokens=result.completion_tokens,
                total_tokens=result.tokens_used,
                tools=[call.name for call in result.tool_calls_used],
                latency_ms=result.latency_ms,
                ok=not result.llm_error,
            )
            await queue.put(_sse("done", {"sessionId": sid, "reply": result.reply, "action": result.action}))
        except Exception as exc:
            record_usage(
                staff=staff,
                session_id=str(body.get("sessionId") or ""),
                kind="chat",
                model_mode=mode,
                ok=False,
            )
            await queue.put(_sse("error", {"message": str(exc)[:300]}))
        finally:
            await queue.put(None)

    async def generate():
        task = asyncio.create_task(run())
        try:
            while True:
                chunk = await queue.get()
                if chunk is None:
                    break
                yield chunk
        finally:
            await task

    return StreamingResponse(generate(), media_type="text/event-stream")
