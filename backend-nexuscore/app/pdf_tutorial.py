from __future__ import annotations

import time
import uuid
from pathlib import Path

from app.knowledge_store import UPLOADS

MAX_PDF_PAGES = 20
MAX_CONTENT_CHARS = 80_000
RASTER_SCALE = 1.7


def draft_from_pdf(name: str, raw: bytes) -> dict:
    try:
        import fitz
    except ImportError as exc:
        raise ValueError("Pembaca PDF belum terpasang") from exc

    try:
        pdf = fitz.open(stream=raw, filetype="pdf")
    except Exception as exc:
        raise ValueError("PDF tidak bisa dibaca") from exc

    try:
        if pdf.page_count < 1:
            raise ValueError("PDF kosong")
        if pdf.page_count > MAX_PDF_PAGES:
            raise ValueError(f"PDF lebih dari {MAX_PDF_PAGES} halaman. Pecah tutorial, jangan dump arsip.")

        UPLOADS.mkdir(parents=True, exist_ok=True)
        stamp = f"{int(time.time())}-{uuid.uuid4().hex[:8]}"
        source_name = f"{stamp}-source.pdf"
        (UPLOADS / source_name).write_bytes(raw)

        label = Path(name).stem.replace("_", " ").strip() or "Tutorial"
        page_images: list[dict] = []
        text_parts: list[str] = []
        matrix = fitz.Matrix(RASTER_SCALE, RASTER_SCALE)

        for index, page in enumerate(pdf, start=1):
            extracted = str(page.get_text("text") or "").strip()
            if extracted:
                text_parts.append(f"Halaman {index}\n{extracted}")
            png_name = f"{stamp}-p{index}.png"
            pixmap = page.get_pixmap(matrix=matrix, alpha=False)
            pixmap.save(str(UPLOADS / png_name))
            page_images.append(
                {
                    "page": index,
                    "url": f"/uploads/{png_name}",
                    "alt": f"{label} halaman {index}",
                }
            )
    finally:
        pdf.close()

    extracted = "\n\n".join(text_parts).strip()
    figures = "\n\n".join(f"![{row['alt']}]({row['url']})" for row in page_images)
    content = "\n\n".join(part for part in (extracted, figures) if part).strip()
    if not content:
        raise ValueError("Berkas kosong")
    if len(content) > MAX_CONTENT_CHARS:
        content = content[:MAX_CONTENT_CHARS].rstrip()

    title = label[:140]
    summary = ""
    for line in extracted.splitlines():
        cleaned = line.strip()
        if cleaned and not cleaned.lower().startswith("halaman "):
            summary = cleaned[:180]
            break

    return {
        "title": title,
        "summary": summary,
        "content": content,
        "docType": "howto",
        "sourceKind": "pdf-tutorial",
        "pageImages": page_images,
        "sourceFile": f"/uploads/{source_name}",
        "imageCount": len(page_images),
    }


def finder_text(doc: dict) -> str:
    from app.retrieve import IMAGE_MD

    title = str(doc.get("title") or "").strip()
    content = IMAGE_MD.sub(" ", str(doc.get("content") or ""))
    content = " ".join(content.split())
    return f"{title}\n\n{content}".strip() if title else content


def is_pdf_tutorial(doc: dict | None) -> bool:
    if not isinstance(doc, dict):
        return False
    if str(doc.get("sourceKind") or "") == "pdf-tutorial":
        return True
    pages = doc.get("pageImages")
    return isinstance(pages, list) and any(isinstance(row, dict) and row.get("url") for row in pages)
