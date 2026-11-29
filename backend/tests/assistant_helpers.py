"""Helpers for driving the assistant API in tests."""

from typing import Any

from fastapi.testclient import TestClient


class Chat:
    def __init__(self, client: TestClient, shop: int | None = None) -> None:
        self.client = client
        self.headers = {"X-Shop-Id": str(shop)} if shop is not None else {}
        response = client.post("/api/assistant/conversations", headers=self.headers)
        assert response.status_code == 201, response.text
        self.id = response.json()["id"]
        self.last: dict[str, Any] = response.json()

    def send(self, text: str, expect: int = 200) -> dict[str, Any]:
        response = self.client.post(
            f"/api/assistant/conversations/{self.id}/messages", json={"text": text}, headers=self.headers
        )
        assert response.status_code == expect, response.text
        body = response.json()
        if expect == 200:
            self.last = body["conversation"]
        return body

    def select(self, kind: str, customer_id: int, offer_id: str | None = None, expect: int = 200) -> dict[str, Any]:
        offer_id = offer_id or self.last["offer"]["offer_id"]
        response = self.client.post(
            f"/api/assistant/conversations/{self.id}/messages",
            json={"selection": {"offer_id": offer_id, "type": kind, "customer_id": customer_id}},
            headers=self.headers,
        )
        assert response.status_code == expect, response.text
        body = response.json()
        if expect == 200:
            self.last = body["conversation"]
        return body

    def confirm(self, action_id: int | None = None, expect: int = 200) -> dict[str, Any]:
        action_id = action_id or self.action_id
        response = self.client.post(f"/api/assistant/actions/{action_id}/confirm", headers=self.headers)
        assert response.status_code == expect, response.text
        return response.json()

    def cancel(self, action_id: int | None = None, expect: int = 200) -> dict[str, Any]:
        action_id = action_id or self.action_id
        response = self.client.post(f"/api/assistant/actions/{action_id}/cancel", headers=self.headers)
        assert response.status_code == expect, response.text
        return response.json()

    def refresh(self) -> dict[str, Any]:
        self.last = self.client.get(f"/api/assistant/conversations/{self.id}", headers=self.headers).json()
        return self.last

    @property
    def action(self) -> dict[str, Any] | None:
        return self.last["pending_action"]

    @property
    def action_id(self) -> int:
        assert self.action is not None, self.reply
        return self.action["id"]

    @property
    def reply(self) -> str:
        """All assistant messages produced by the most recent turn."""
        turns = self.last["turns"]
        out: list[str] = []
        for turn in reversed(turns):
            if turn["role"] == "user":
                break
            out.append(turn["text"])
        return "\n".join(reversed(out))

    @property
    def step(self) -> str:
        return self.last["step"]


def ledger_count(client: TestClient, shop: int | None = None) -> int:
    headers = {"X-Shop-Id": str(shop)} if shop is not None else {}
    return len(client.get("/api/ledger/transactions?limit=200", headers=headers).json())
