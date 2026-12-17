from __future__ import annotations

import uuid

from qdrant_client import QdrantClient
from qdrant_client.http import models as qmodels

from app.config import Settings
from app.retrieve import _embed


def _chunks(text: str, size: int = 900) -> list[str]:
    parts = [block.strip() for block in text.split("\n\n") if block.strip()]
    if not parts:
        parts = [text.strip()]
    out: list[str] = []
    buf = ""
    for part in parts:
        if len(buf) + len(part) + 2 > size and buf:
            out.append(buf)
            buf = part
        else:
            buf = f"{buf}\n\n{part}".strip()
    if buf:
        out.append(buf)
    return out[:24]


def index_doc(settings: Settings, doc: dict) -> str | None:
    """Tulis cuplikan ke Qdrant. Gagal embedding tidak membatalkan simpan dokumen."""
    try:
        from app.pdf_tutorial import finder_text, is_pdf_tutorial

        source = finder_text(doc) if is_pdf_tutorial(doc) else str(doc.get("content") or "")
        chunks = _chunks(source)
        if not chunks:
            return None
        client = QdrantClient(url=settings.qdrant_url, prefer_grpc=False)
        slug = str(doc.get("slug") or "")
        client.delete(
            collection_name=settings.qdrant_collection,
            points_selector=qmodels.FilterSelector(
                filter=qmodels.Filter(
                    must=[qmodels.FieldCondition(key="slug", match=qmodels.MatchValue(value=slug))]
                )
            ),
        )
        points = []
        for index, text in enumerate(chunks):
            vector = _embed(settings, text[:2000])
            points.append(
                qmodels.PointStruct(
                    id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"{slug}:{index}")),
                    vector=vector,
                    payload={
                        "slug": slug,
                        "title": doc.get("title") or "",
                        "docType": doc.get("docType") or "howto",
                        "visibility": doc.get("visibility") or "internal",
                        "text": text,
                        "appId": doc.get("appId") or "",
                        "appTitle": doc.get("appTitle") or "",
                        "sourceKind": doc.get("sourceKind") or "",
                    },
                )
            )
        client.upsert(collection_name=settings.qdrant_collection, points=points)
        return None
    except Exception as exc:
        return exc.__class__.__name__


def drop_doc(settings: Settings, slug: str) -> None:
    try:
        client = QdrantClient(url=settings.qdrant_url, prefer_grpc=False)
        client.delete(
            collection_name=settings.qdrant_collection,
            points_selector=qmodels.FilterSelector(
                filter=qmodels.Filter(
                    must=[qmodels.FieldCondition(key="slug", match=qmodels.MatchValue(value=slug))]
                )
            ),
        )
    except Exception:
        return
