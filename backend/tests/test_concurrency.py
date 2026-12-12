"""Two simultaneous repayments must not jointly overpay a balance."""

import threading
import uuid

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.errors import DomainError
from app.modules.ledger import service
from tests.api import balance, register, sale
from tests.conftest import FakeClock


def test_concurrent_repayments_cannot_overpay(client: TestClient, app: FastAPI, clock: FakeClock) -> None:
    customer = register(client, "Ramesh", "Kumar")
    sale(client, customer_id=customer["id"], total=40_000, cash=0)

    barrier = threading.Barrier(2)
    outcomes: list[str] = []
    lock = threading.Lock()

    def pay() -> None:
        with app.state.session_factory() as db:
            barrier.wait()
            try:
                service.record_repayment(
                    db,
                    1,
                    customer_id=customer["id"],
                    amount_paise=30_000,
                    method="cash",
                    note=None,
                    idempotency_key=uuid.uuid4().hex,
                    now=clock(),
                )
                result = "saved"
            except DomainError as exc:
                result = exc.code
        with lock:
            outcomes.append(result)

    threads = [threading.Thread(target=pay) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)

    assert sorted(outcomes) == ["REPAYMENT_EXCEEDS_BALANCE", "saved"]
    assert balance(client, customer["id"]) == 10_000
