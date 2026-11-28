"""Progressive identification: first name, then surname, then mobile. It never guesses."""

from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.modules.customers.models import Customer
from tests.api import error_code, register


def identify(client: TestClient, **body: Any) -> dict[str, Any]:
    response = client.post("/api/customers/identify", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def test_unique_first_name_matches(client: TestClient) -> None:
    ramesh = register(client, "Ramesh", "Kumar")
    register(client, "Suresh", "Rao")
    result = identify(client, first_name="  RAMESH ")
    assert result["status"] == "matched"
    assert result["customer"]["id"] == ramesh["id"]


def test_unknown_first_name_is_not_found(client: TestClient) -> None:
    register(client, "Ramesh", "Kumar")
    result = identify(client, first_name="Mahesh")
    assert result == {
        "status": "not_found",
        "customer": None,
        "matched_via": None,
        "candidates": [],
        "requires_explicit_selection": False,
        "not_found_at": "first_name",
        "suggestions": [],
    }


def test_duplicate_first_names_ask_for_surname(client: TestClient) -> None:
    kumar = register(client, "Ramesh", "Kumar")
    reddy = register(client, "Ramesh", "Reddy")
    result = identify(client, first_name="Ramesh")
    assert result["status"] == "needs_surname"
    assert result["customer"] is None
    assert {c["id"] for c in result["candidates"]} == {kumar["id"], reddy["id"]}

    resolved = identify(client, first_name="ramesh", last_name="REDDY")
    assert resolved["status"] == "matched"
    assert resolved["customer"]["id"] == reddy["id"]


def test_wrong_surname_is_not_found(client: TestClient) -> None:
    register(client, "Ramesh", "Kumar")
    register(client, "Ramesh", "Reddy")
    result = identify(client, first_name="Ramesh", last_name="Sharma")
    assert result["status"] == "not_found"
    assert result["not_found_at"] == "last_name"


def test_surname_must_agree_even_with_a_single_first_name_match(client: TestClient) -> None:
    register(client, "Ramesh", "Kumar")
    assert identify(client, first_name="Ramesh", last_name="Reddy")["status"] == "not_found"


def test_duplicate_full_names_ask_for_mobile(client: TestClient) -> None:
    a = register(client, "Ramesh", "Kumar", "9876543210")
    b = register(client, "Ramesh", "Kumar", "9123456780")
    result = identify(client, first_name="Ramesh", last_name="Kumar")
    assert result["status"] == "needs_mobile"
    assert {c["id"] for c in result["candidates"]} == {a["id"], b["id"]}

    resolved = identify(client, first_name="Ramesh", last_name="Kumar", mobile="+91 91234 56780")
    assert resolved["status"] == "matched"
    assert resolved["customer"]["id"] == b["id"]


def test_mobile_disambiguates_when_one_duplicate_has_no_mobile(client: TestClient) -> None:
    register(client, "Ramesh", "Kumar")
    with_mobile = register(client, "Ramesh", "Kumar", "9876543210")
    assert identify(client, first_name="Ramesh", last_name="Kumar")["status"] == "needs_mobile"
    resolved = identify(client, first_name="Ramesh", last_name="Kumar", mobile="9876543210")
    assert resolved["customer"]["id"] == with_mobile["id"]


def test_wrong_mobile_is_not_found(client: TestClient) -> None:
    register(client, "Ramesh", "Kumar", "9876543210")
    register(client, "Ramesh", "Kumar", "9123456780")
    result = identify(client, first_name="Ramesh", last_name="Kumar", mobile="9000000000")
    assert result["status"] == "not_found"
    assert result["not_found_at"] == "mobile"


def test_contradicting_mobile_never_matches_a_single_candidate(client: TestClient) -> None:
    register(client, "Ramesh", "Kumar", "9876543210")
    result = identify(client, first_name="Ramesh", mobile="9123456780")
    assert result["status"] == "not_found"
    assert result["not_found_at"] == "mobile"


def test_invalid_mobile_in_identify_is_rejected(client: TestClient) -> None:
    register(client, "Ramesh", "Kumar", "9876543210")
    register(client, "Ramesh", "Kumar", "9123456780")
    response = client.post(
        "/api/customers/identify",
        json={"first_name": "Ramesh", "last_name": "Kumar", "mobile": "123"},
    )
    assert response.status_code == 422
    assert error_code(response) == "INVALID_MOBILE"


def test_no_fuzzy_or_cross_script_matching(client: TestClient) -> None:
    register(client, "Ramesh", "Kumar")
    for near_miss in ["Rames", "Rammesh", "रमेश", "రమేష్"]:
        assert identify(client, first_name=near_miss)["status"] == "not_found"


def test_inactive_customers_are_not_identified(client: TestClient, db: Session) -> None:
    active = register(client, "Ramesh", "Kumar")
    inactive = register(client, "Ramesh", "Reddy")
    db.execute(update(Customer).where(Customer.id == inactive["id"]).values(is_active=False))
    db.commit()
    result = identify(client, first_name="Ramesh")
    assert result["status"] == "matched"
    assert result["customer"]["id"] == active["id"]


def test_blank_first_name_rejected(client: TestClient) -> None:
    response = client.post("/api/customers/identify", json={"first_name": "  "})
    assert response.status_code == 422
    assert error_code(response) == "NAME_REQUIRED"
