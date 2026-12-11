from __future__ import annotations

import re
import time

import httpx
from qdrant_client import QdrantClient
from qdrant_client.http import models as qmodels

from app.config import Settings
from app.schemas import Passage, RetrieveResponse

# Table-heavy knowledge needs several rows back, not one howto blurb.
CHUNKS_PER_DOC = {"howto": 8, "technical": 8}

EMAIL_RE = re.compile(r"\b[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}\b", re.I)
ASSET_CODE_RE = re.compile(r"\bE0\d{3,}\b", re.I)


def _embed(settings: Settings, text: str) -> list[float]:
    # Kosong = ikut LLM_* (satu host/key untuk chat + embedding).
    base = (settings.embedding_base_url or settings.llm_base_url or "").rstrip("/")
    key = settings.embedding_api_key or settings.llm_api_key or ""
    if not base or not key:
        raise RuntimeError("embedding belum dikonfigurasi")
    response = httpx.post(
        f"{base}/embeddings",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        json={"model": settings.embedding_model, "input": text},
        timeout=60.0,
    )
    response.raise_for_status()
    data = response.json().get("data") or []
    if not data or not data[0].get("embedding"):
        raise RuntimeError("embedding kosong")
    return data[0]["embedding"]


def exact_needles(q: str) -> list[str]:
    source = str(q or "").strip()
    if not source:
        return []
    out: list[str] = []
    for match in EMAIL_RE.finditer(source):
        out.append(match.group(0))
    for match in ASSET_CODE_RE.finditer(source):
        out.append(match.group(0))
    # Unique-ish tokens (sku-like) when query is short / lookup-shaped.
    if len(source) <= 80 and ("@" in source or ASSET_CODE_RE.search(source)):
        return out
    return out


def _collapse(hits: list[dict], top_k: int) -> list[dict]:
    by_slug: dict[str, list[dict]] = {}
    for hit in hits:
        slug = str(hit.get("slug") or "")
        by_slug.setdefault(slug, []).append(hit)
    docs = []
    for slug, group in by_slug.items():
        group.sort(key=lambda row: (-float(row.get("score") or 0), -len(str(row.get("text") or ""))))
        # Prefer exact rows: keep all exact-scored chunks up to allowed.
        allowed = CHUNKS_PER_DOC.get(group[0].get("docType") or "howto", 6)
        docs.append({"best": float(group[0].get("score") or 0), "chunks": group[:allowed]})
    docs.sort(key=lambda row: -row["best"])
    out = []
    for doc in docs[:top_k]:
        out.extend(doc["chunks"])
    return out


IMAGE_MD = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"([^\"]*)\")?\)")


def markdown_images(text: str) -> list[dict]:
    out = []
    seen: set[str] = set()
    for match in IMAGE_MD.finditer(text or ""):
        url = (match.group(2) or "").strip()
        if not url or url in seen:
            continue
        seen.add(url)
        out.append({"alt": (match.group(1) or "").strip(), "url": url})
    return out[:8]


def _payload_hit(payload: dict, score: float) -> dict:
    text = str(payload.get("text") or "")
    images = markdown_images(text)
    clipped = text[:1200]
    missing = [row for row in images if row["url"] not in clipped]
    if missing:
        extra = "\n\nGambar:\n" + "\n".join(f"![{row['alt']}]({row['url']})" for row in missing)
        clipped = (clipped + extra)[:2800]
    return {
        "slug": payload.get("slug") or "",
        "title": payload.get("title") or "",
        "docType": payload.get("docType") or "howto",
        "visibility": payload.get("visibility"),
        "score": score,
        "text": clipped,
        "appId": payload.get("appId") or "",
        "appTitle": payload.get("appTitle") or "",
        "images": images,
    }


def _query_filter(visibility: str | None, app_id: str | None):
    must = []
    if visibility:
        must.append(qmodels.FieldCondition(key="visibility", match=qmodels.MatchValue(value=visibility)))
    if app_id:
        must.append(qmodels.FieldCondition(key="appId", match=qmodels.MatchValue(value=app_id)))
    if not must:
        return None
    return qmodels.Filter(must=must)


def _exact_scroll(
    client: QdrantClient,
    collection: str,
    needles: list[str],
    visibility: str | None,
    app_id: str | None = None,
    limit: int = 2000,
) -> list[dict]:
    if not needles:
        return []
    query_filter = _query_filter(visibility, app_id)
    needles_l = [n.lower() for n in needles]
    hits: list[dict] = []
    offset = None
    scanned = 0
    while scanned < limit:
        records, offset = client.scroll(
            collection_name=collection,
            scroll_filter=query_filter,
            limit=min(256, limit - scanned),
            offset=offset,
            with_payload=True,
            with_vectors=False,
        )
        if not records:
            break
        scanned += len(records)
        for point in records:
            payload = point.payload or {}
            text = str(payload.get("text") or "")
            text_l = text.lower()
            if any(n in text_l for n in needles_l):
                hits.append(_payload_hit(payload, 10.0))
        if offset is None:
            break
    return hits


def _stored_retrieve(
    q: str,
    top_k: int,
    visibility: str | None,
    app_id: str | None,
    started: float,
) -> RetrieveResponse:
    from app.knowledge_store import list_docs

    words = [word for word in re.findall(r"[a-z0-9]{3,}", q.lower())]
    scored: list[tuple[int, dict]] = []
    for doc in list_docs(app_id or "", ""):
        if visibility and str(doc.get("visibility") or "internal") != visibility:
            continue
        hay = f"{doc.get('title') or ''} {doc.get('summary') or ''} {doc.get('content') or ''}".lower()
        score = sum(1 for word in words if word in hay) if words else 0
        if words and score == 0:
            continue
        scored.append((score, doc))
    scored.sort(key=lambda item: -item[0])
    passages = [
        Passage(
            slug=str(doc.get("slug") or ""),
            title=str(doc.get("title") or ""),
            visibility=doc.get("visibility"),
            score=float(score),
            text=str(doc.get("content") or "")[:1200],
            appId=str(doc.get("appId") or ""),
            appTitle=str(doc.get("appTitle") or ""),
            images=markdown_images(str(doc.get("content") or "")),
        )
        for score, doc in scored[:top_k]
        if doc.get("slug")
    ]
    return RetrieveResponse(
        query=q,
        mode="text" if passages else "empty",
        data=passages,
        note="Cuplikan dari dokumen NexusCore. Indeks vektor belum siap." if passages else "Tidak ada cuplikan.",
        latency_ms=int((time.perf_counter() - started) * 1000),
    )


def retrieve(
    settings: Settings,
    q: str,
    top_k: int = 5,
    visibility: str | None = None,
    app_id: str | None = None,
) -> RetrieveResponse:
    started = time.perf_counter()
    try:
        return _indexed_retrieve(settings, q, top_k, visibility, app_id, started)
    except Exception:
        return _stored_retrieve(q, top_k, visibility, app_id, started)


def _indexed_retrieve(
    settings: Settings,
    q: str,
    top_k: int,
    visibility: str | None,
    app_id: str | None,
    started: float,
) -> RetrieveResponse:
    client = QdrantClient(url=settings.qdrant_url, prefer_grpc=False)
    needles = exact_needles(q)
    exact_hits = []
    try:
        exact_hits = _exact_scroll(client, settings.qdrant_collection, needles, visibility, app_id)
    except Exception:
        exact_hits = []

    vector = _embed(settings, q)
    vector_hits: list[dict] = []
    query_filter = _query_filter(visibility, app_id)
    result = client.query_points(
        collection_name=settings.qdrant_collection,
        query=vector,
        query_filter=query_filter,
        limit=max(top_k * 12, 24),
        with_payload=True,
    )
    for point in result.points:
        vector_hits.append(_payload_hit(point.payload or {}, float(point.score or 0)))

    # Exact rows first so collapse keeps them despite weak embedding scores.
    collapsed = _collapse([*exact_hits, *vector_hits], top_k)
    # Dedupe identical text
    seen = set()
    unique = []
    for row in collapsed:
        key = f"{row.get('slug')}:{str(row.get('text') or '')[:96]}"
        if key in seen:
            continue
        seen.add(key)
        unique.append(row)

    by_slug: dict[str, list[dict]] = {}
    for row in unique:
        by_slug.setdefault(str(row.get("slug") or ""), []).append(row)
    for group in by_slug.values():
        merged: list[dict] = []
        seen_url: set[str] = set()
        for row in group:
            for image in row.get("images") or []:
                url = str(image.get("url") or "")
                if not url or url in seen_url:
                    continue
                seen_url.add(url)
                merged.append(image)
        for row in group:
            row["images"] = merged
            missing = [image for image in merged if image["url"] not in str(row.get("text") or "")]
            if missing:
                extra = "\n\nGambar:\n" + "\n".join(f"![{image['alt']}]({image['url']})" for image in missing)
                row["text"] = f"{row.get('text') or ''}{extra}"

    passages = [
        Passage(
            slug=row["slug"],
            title=row["title"],
            visibility=row.get("visibility"),
            score=round(float(row.get("score") or 0), 4),
            text=row.get("text") or "",
            appId=row.get("appId") or "",
            appTitle=row.get("appTitle") or "",
            images=row.get("images") or [],
        )
        for row in unique
        if row.get("slug")
    ]
    if passages:
        mode = "vector"
        note = (
            "Cuplikan exact + semantik dari Knowledge. Salin markdown gambar ke jawaban jika ada."
            if exact_hits
            else "Cuplikan panduan dari retrieval semantik. Salin markdown gambar ke jawaban jika ada."
        )
    else:
        mode = "empty"
        note = "Tidak ada cuplikan."
    return RetrieveResponse(
        query=q,
        mode=mode,
        data=passages,
        note=note,
        latency_ms=int((time.perf_counter() - started) * 1000),
    )
