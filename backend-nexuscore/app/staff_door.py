from __future__ import annotations

import asyncio
import json

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse

from app.config import Settings, get_settings
from app.deps import collect_deps
from app.orchestrator import run_turn
from app.schemas import ChatMessage, LlmOverride, TurnRequest
from app.staff_auth import bearer, ldap_profile, read_jwt, sign_jwt
from app import staff_store

router = APIRouter()

STAFF_PROMPT = (
    "Kamu copilot staf NexusCore. MIDCSI hanyalah salah satu tool HTTP (SOAP/NAV), "
    "bukan pemilik percakapan ini. Jawab stok, harga, piutang, dan order hanya dari hasil tool. "
    "Kalau tool gagal atau MIDCSI mati, katakan data itu tidak tersedia. Jangan mengarang. "
    "Knowledge dan SOP dari search_knowledge. Jangan mengirim sales order sendiri."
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
        "data": [{"_id": "nexus", "organizationName": "NexusCore"}],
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
            await queue.put(_sse("done", {"sessionId": sid, "reply": result.reply, "action": result.action}))
        except Exception as exc:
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
