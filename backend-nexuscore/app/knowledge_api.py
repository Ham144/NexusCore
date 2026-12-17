from __future__ import annotations

import time
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from app.config import Settings, get_settings
from app.knowledge_index import drop_doc, index_doc
from app.knowledge_store import (
    UPLOADS,
    delete_doc,
    delete_room,
    draft_from_upload,
    get_doc,
    list_docs,
    list_rooms,
    save_doc,
    save_room,
)
from app.retrieve import retrieve
from app.staff_door import current_staff
from app.usage import record_usage

router = APIRouter()


def require_it(staff: dict = Depends(current_staff)) -> dict:
    if staff.get("description") != "IT":
        raise HTTPException(status_code=403, detail="Hanya IT")
    return staff


@router.get("/api/v1/catalog/apps")
@router.get("/api/v1/hub/apps")
def apps(all: str = "", _staff: dict = Depends(current_staff)):
    return {"message": "ok", "data": list_rooms(include_inactive=all == "1")}


@router.post("/api/v1/catalog/apps", status_code=201)
@router.post("/api/v1/hub/apps", status_code=201)
def create_app(body: dict, _staff: dict = Depends(require_it)):
    try:
        room = save_room(body)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"message": "created", "data": room}


@router.put("/api/v1/catalog/apps/{room_id}")
@router.put("/api/v1/hub/apps/{room_id}")
def update_app(room_id: str, body: dict, _staff: dict = Depends(require_it)):
    try:
        room = save_room({**body, "id": body.get("id") or room_id}, room_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"message": "updated", "data": room}


@router.delete("/api/v1/catalog/apps/{room_id}")
@router.delete("/api/v1/hub/apps/{room_id}")
def remove_app(room_id: str, _staff: dict = Depends(require_it)):
    try:
        deleted = delete_room(room_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not deleted:
        raise HTTPException(status_code=404, detail="not found")
    return {"message": "deleted"}


@router.get("/api/v1/catalog/links")
async def catalog_links(_staff: dict = Depends(current_staff), settings: Settings = Depends(get_settings)):
    from app.deps import collect_catalog_links

    return {"message": "ok", "data": await collect_catalog_links(settings)}


@router.get("/api/v1/knowledge/docs")
@router.get("/api/v1/hub/docs")
def docs(appId: str = "", tag: str = "", search: str = "", _staff: dict = Depends(current_staff)):
    return {"message": "ok", "data": list_docs(appId or tag, search)}


@router.get("/api/v1/knowledge/docs/by-id/{doc_id}")
@router.get("/api/v1/hub/docs/by-id/{doc_id}")
def doc_by_id(doc_id: str, _staff: dict = Depends(current_staff)):
    doc = get_doc(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="not found")
    return {"message": "ok", "data": doc}


@router.post("/api/v1/knowledge/docs/import")
@router.post("/api/v1/hub/docs/import")
async def import_doc(file: UploadFile = File(...), _staff: dict = Depends(require_it)):
    raw = await file.read()
    if len(raw) > 8 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Berkas lebih dari 8 MB")
    try:
        draft = draft_from_upload(file.filename or "dokumen.txt", raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"message": "draft", "data": draft}


@router.post("/api/v1/knowledge/docs", status_code=201)
@router.post("/api/v1/hub/docs", status_code=201)
def create_doc(body: dict, _staff: dict = Depends(require_it), settings: Settings = Depends(get_settings)):
    try:
        doc, replaced = save_doc(body)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    warning = index_doc(settings, doc)
    record_usage(staff=_staff, kind="knowledge_index", model=settings.embedding_model, ok=not warning)
    warnings = [f"Knowledge tersimpan. Indeks AI belum siap ({warning})."] if warning else []
    return {
        "message": "updated" if replaced else "created",
        "replaced": replaced,
        "data": doc,
        "warnings": warnings,
    }


@router.put("/api/v1/knowledge/docs/{doc_id}")
@router.put("/api/v1/hub/docs/{doc_id}")
def update_doc(doc_id: str, body: dict, _staff: dict = Depends(require_it), settings: Settings = Depends(get_settings)):
    if not get_doc(doc_id):
        raise HTTPException(status_code=404, detail="not found")
    try:
        doc, _replaced = save_doc(body, doc_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    warning = index_doc(settings, doc)
    record_usage(staff=_staff, kind="knowledge_index", model=settings.embedding_model, ok=not warning)
    warnings = [f"Knowledge tersimpan. Indeks AI belum siap ({warning})."] if warning else []
    return {"message": "updated", "data": doc, "warnings": warnings}


@router.delete("/api/v1/knowledge/docs/{doc_id}")
@router.delete("/api/v1/hub/docs/{doc_id}")
def remove_doc(doc_id: str, _staff: dict = Depends(require_it), settings: Settings = Depends(get_settings)):
    doc = delete_doc(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="not found")
    drop_doc(settings, str(doc.get("slug") or ""))
    return {"message": "deleted"}


@router.get("/api/v1/knowledge/search")
@router.get("/api/v1/hub/rag/search")
def rag_search(q: str = "", limit: int = 8, settings: Settings = Depends(get_settings), _staff: dict = Depends(current_staff)):
    if len(q.strip()) < 2:
        return {"message": "ok", "data": []}
    started = time.perf_counter()
    try:
        result = retrieve(settings, q.strip(), top_k=min(limit, 30))
    except Exception as exc:
        record_usage(
            staff=_staff,
            kind="knowledge_search",
            model=settings.embedding_model,
            latency_ms=int((time.perf_counter() - started) * 1000),
            ok=False,
        )
        raise HTTPException(status_code=502, detail=exc.__class__.__name__) from exc
    record_usage(
        staff=_staff,
        kind="knowledge_search",
        model=settings.embedding_model,
        latency_ms=result.latency_ms or int((time.perf_counter() - started) * 1000),
        ok=True,
    )
    return {"message": "ok", "data": [row.model_dump(by_alias=True) for row in result.data]}


@router.post("/api/file/upload/img")
async def upload_img(file: UploadFile = File(...), _staff: dict = Depends(require_it)):
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="No file uploaded")
    if len(raw) > 8 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Berkas lebih dari 8 MB")
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in {".png", ".jpg", ".jpeg", ".gif", ".webp"}:
        suffix = ".bin"
    UPLOADS.mkdir(parents=True, exist_ok=True)
    name = f"{int(time.time())}-{uuid.uuid4().hex[:8]}{suffix}"
    (UPLOADS / name).write_bytes(raw)
    url = f"/uploads/{name}"
    return {"message": "ok", "url": url, "data": {"url": url}}
