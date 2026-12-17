from app.availability import chat_down_reply, message_targets_app, unavailable_from_tools, unavailable_sentence
from app.guardrails import wrap_tool_result


PETTY_DOWN = {
    "items": [
        {
            "id": "petty-cash",
            "title": "petty cash",
            "tags": ["RAG", "API"],
            "api": "down",
            "form": None,
        },
        {
            "id": "claim-service",
            "title": "claim service",
            "tags": ["RAG", "API"],
            "api": "live",
            "form": None,
        },
        {
            "id": "midcsi",
            "title": "midcsi",
            "tags": ["RAG", "API"],
            "api": "live",
            "form": None,
        },
        {
            "id": "stok-opname",
            "title": "stok opname",
            "tags": ["RAG", "API"],
            "api": "catalog",
            "form": None,
        },
    ]
}


def test_unavailable_sentence_joins_titles():
    assert unavailable_sentence(["petty cash"]) == "petty cash sedang tidak tersedia. Laporkan ke IT."
    assert unavailable_sentence(["petty cash", "claim service"]) == (
        "petty cash dan claim service sedang tidak tersedia. Laporkan ke IT."
    )


def test_down_petty_cash_matches_kas_kecil_not_stock_question():
    petty = PETTY_DOWN["items"][0]
    assert message_targets_app("berapa kas kecil gudang?", petty)
    assert message_targets_app("petty cash aplikasi apa", petty)
    assert not message_targets_app("stok kipas", petty)
    assert chat_down_reply("berapa kas kecil gudang?", PETTY_DOWN) == (
        "petty cash sedang tidak tersedia. Laporkan ke IT."
    )
    assert chat_down_reply("stok kipas", PETTY_DOWN) == ""
    assert chat_down_reply("berapa claim proses WL", PETTY_DOWN) == ""
    assert chat_down_reply("SOP petty cash bagaimana?", PETTY_DOWN) == ""


def test_staff_can_ask_which_apps_are_down():
    assert chat_down_reply("aplikasi mana yang down?", PETTY_DOWN) == (
        "petty cash sedang tidak tersedia. Laporkan ke IT."
    )


def test_tool_failure_becomes_report_it_reply():
    messages = [
        {"role": "user", "content": "daftar claim"},
        {
            "role": "tool",
            "toolName": "claim_list",
            "content": wrap_tool_result(
                "claim_list",
                {
                    "error": "aplikasi tidak tersedia",
                    "unavailable": True,
                    "appId": "claim-service",
                    "title": "claim service",
                },
            ),
        },
    ]
    assert unavailable_from_tools(messages, "daftar claim") == (
        "claim service sedang tidak tersedia. Laporkan ke IT."
    )
