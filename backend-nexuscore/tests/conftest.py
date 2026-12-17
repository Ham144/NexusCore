import pytest

from app.config import get_settings
from app.db import connect, reset_pool


@pytest.fixture(autouse=True)
def postgres_test_db(monkeypatch):
    get_settings.cache_clear()
    base = get_settings().database_url.strip()
    if not base:
        pytest.fail("DATABASE_URL kosong")
    test_url = base.rsplit("/", 1)[0] + "/nexuscore_test"
    monkeypatch.setenv("DATABASE_URL", test_url)
    get_settings.cache_clear()
    reset_pool()
    with connect() as conn:
        conn.execute(
            """
            truncate table ai_usage, sessions, staff, rooms, room_tombstones, knowledge_docs, feedback, app_setting
            restart identity cascade
            """
        )
    yield
    reset_pool()
    get_settings.cache_clear()
