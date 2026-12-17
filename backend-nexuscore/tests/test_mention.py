from app.staff_door import MENTION_RE, active_knowledge_room


def test_slash_mention_locks_active_room(monkeypatch):
    monkeypatch.setattr("app.knowledge_store.room_is_active", lambda room_id: room_id == "stok-opname")
    assert MENTION_RE.findall("/stok-opname cara hitung") == ["stok-opname"]
    assert active_knowledge_room("/stok-opname cara hitung") == "stok-opname"
    assert active_knowledge_room("cek /invoice-ril", "stok-opname") == "stok-opname"


def test_at_and_embedded_slash_are_not_mentions(monkeypatch):
    monkeypatch.setattr("app.knowledge_store.room_is_active", lambda room_id: room_id == "stok-opname")
    assert MENTION_RE.findall("@stok-opname") == []
    assert active_knowledge_room("@stok-opname") is None
    assert MENTION_RE.findall("SO/SMD-25/08-00027") == []
    assert active_knowledge_room("status NAV SO/SMD-25/08-00027") is None
    assert MENTION_RE.findall("CSI di /csi") == ["csi"]
    assert active_knowledge_room("CSI di /csi") is None
