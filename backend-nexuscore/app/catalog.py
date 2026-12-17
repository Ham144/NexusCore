from __future__ import annotations

from typing import Any

from app.knowledge_store import list_rooms

STOPWORDS = {
    "saya",
    "kamu",
    "anda",
    "bisa",
    "dimana",
    "mana",
    "di",
    "ke",
    "dari",
    "untuk",
    "yang",
    "apa",
    "bagaimana",
    "mau",
    "pakai",
    "dengan",
    "ini",
    "itu",
    "ada",
    "tolong",
    "aplikasi",
    "app",
    "ya",
    "kan",
    "nya",
    "dan",
    "atau",
    "pada",
    "saat",
}


def _text(value: Any) -> str:
    import re

    return re.sub(r"[^a-z0-9]+", " ", str(value or "").lower()).strip()


def _tokens(value: Any) -> list[str]:
    return [token for token in dict.fromkeys(_text(value).split()) if len(token) >= 2 and token not in STOPWORDS]


def _score(app: dict, query: str, role: str) -> tuple[int, list[str]]:
    tokens = _tokens(query)
    role_text = _text(role)
    fields = [
        (app.get("id"), 9, "id"),
        (app.get("title"), 9, "nama"),
        (app.get("description"), 3, "deskripsi"),
        (" ".join(app.get("capabilities") or []), 7, "kemampuan"),
        (" ".join(app.get("useCases") or []), 7, "kebutuhan"),
        (" ".join(app.get("keywords") or []), 6, "kata kunci"),
        (" ".join(app.get("audiences") or []), 4, "pengguna"),
    ]
    score = 1 if not tokens else 0
    reasons: set[str] = set()
    full_query = _text(query)
    for raw, weight, reason in fields:
        text = _text(raw)
        if not text:
            continue
        if full_query and full_query in text:
            score += weight * 2
            reasons.add(reason)
        words = text.split()
        for token in tokens:
            if token in words:
                score += weight
                reasons.add(reason)
            elif len(token) >= 4 and token in text:
                score += max(1, weight // 2)
                reasons.add(reason)
    if role_text and any(role_text in _text(item) for item in (app.get("audiences") or [])):
        score += 8
        reasons.add("role")
    return score, sorted(reasons)


def _clauses(query: str) -> list[str]:
    import re

    text = str(query or "").strip()
    if not text:
        return []
    parts = [part.strip() for part in re.split(r"\s+(?:dan|serta|lalu|kemudian)\s+|[,;?]+\s*", text, flags=re.I) if _tokens(part)]
    return parts if len(parts) > 1 else [text]


def _rank_one(apps: list[dict], query: str, role: str, cap: int) -> list[dict]:
    ranked = []
    for app in apps:
        score, match_reason = _score(app, query, role)
        if score > 0:
            ranked.append({"app": app, "score": score, "matchReason": match_reason})
    ranked.sort(key=lambda row: (-row["score"], row["app"].get("sortOrder") or 0, str(row["app"].get("title") or "")))
    if not ranked:
        return []
    best = ranked[0]["score"]
    if best <= 1:
        return ranked[:cap]
    cutoff = max(8, int((best * 0.6) + 0.999))
    close = [row for row in ranked if row["score"] >= cutoff]
    return (close or ranked[:1])[:cap]


def rank_apps(apps: list[dict], query: str, role: str = "", limit: int = 5) -> list[dict]:
    cap = min(max(int(limit or 5), 1), 8)
    clauses = _clauses(query)
    if len(clauses) <= 1:
        return _rank_one(apps, query, role, cap)
    merged: dict[str, dict] = {}
    for clause in clauses:
        for entry in _rank_one(apps, clause, role, 2):
            app_id = str(entry["app"].get("id") or "")
            prev = merged.get(app_id)
            if not prev or entry["score"] > prev["score"]:
                merged[app_id] = entry
    return sorted(merged.values(), key=lambda row: (-row["score"], row["app"].get("sortOrder") or 0))[:cap]


def recommend_apps(args: dict) -> dict:
    query = str(args.get("query") or "").strip()
    role = str(args.get("role") or "").strip()
    limit = min(max(int(args.get("limit") or 5), 1), 8)
    apps = [room for room in list_rooms() if room.get("kind") != "room"]
    ranked = rank_apps(apps, query, role, limit)
    mapped = []
    for entry in ranked:
        app = entry["app"]
        mapped.append(
            {
                "id": app.get("id"),
                "title": app.get("title"),
                "description": app.get("description") or "",
                "url": app.get("url") or "",
                "iconUrl": app.get("iconUrl") or None,
                "authRequired": app.get("authRequired") is not False,
                "capabilities": app.get("capabilities") or [],
                "useCases": app.get("useCases") or [],
                "audiences": app.get("audiences") or [],
                "limitations": app.get("limitations") or [],
                "prerequisites": app.get("prerequisites") or [],
                "deepLinks": app.get("deepLinks") or [],
                "score": entry["score"],
                "matchReason": entry["matchReason"],
            }
        )
    return {
        "data": {
            "query": query,
            "role": role or None,
            "apps": mapped,
            "returned": len(mapped),
            "note": "title adalah nama resmi aplikasi di katalog CSI WORK. SOP dan panduan dari search_knowledge.",
        }
    }
