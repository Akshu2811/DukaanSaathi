"""Every `result` a chat turn sends must be one the frontend's result card can draw.

`frontend/src/features/assistant/AssistantResultCard.tsx` has a branch per known type and draws
anything else as the daily-summary card, which throws on a result without its fields (seen with
Business Brain and memory results, 2026-12-11). Until the Sunday UI adds cards, new read-only answers
reply in text and send no `result`. This test reads the known types from the frontend file itself.
"""

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.api import create_product, register, sale
from tests.assistant_helpers import Chat

CARD = Path(__file__).resolve().parents[2] / "frontend" / "src" / "features" / "assistant" / "AssistantResultCard.tsx"


def drawable_types() -> set[str]:
    source = CARD.read_text(encoding="utf-8")
    known = set(re.findall(r"result\.type === '(\w+)'", source))
    return known | {"summary"}  # the card's last branch


QUESTIONS = [
    "How much does Ravi Teja owe me?",
    "Show Ravi Teja's history",
    "How much did I sell today?",
    "How many Maggi are left?",
    "What is running low?",
    "How much did I sell this week?",
    "What were my expenses this week?",
    "Which product sold the most?",
    "How much do customers owe me?",
    "Did I make a profit this week?",
    "Did I make a profit last month?",
    "What do you remember?",
    "इस हफ्ते कितनी बिक्री हुई?",
    "ఈ వారం లాభం వచ్చిందా?",
]


def test_the_card_file_is_found() -> None:
    assert {"balance", "history", "stock", "low_stock"} <= drawable_types()


@pytest.mark.parametrize("question", QUESTIONS)
def test_every_chat_result_is_drawable(client: TestClient, question: str) -> None:
    ravi = register(client, "Ravi", "Teja")
    sale(client, total=30_000, cash=0, customer_id=ravi["id"])
    create_product(client, "Maggi", "packet")
    body = Chat(client).send(question)
    result = body["result"]
    assert result is None or result["type"] in drawable_types(), (question, result)
