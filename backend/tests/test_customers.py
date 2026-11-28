from fastapi.testclient import TestClient

from tests.api import error_code, register, sale


def test_register_customer(client: TestClient) -> None:
    response = client.post(
        "/api/customers",
        json={"first_name": " Ramesh ", "last_name": "Kumar", "mobile": "+91 98765 43210"},
    )
    assert response.status_code == 201
    body = response.json()
    customer = body["customer"]
    assert customer["first_name"] == "Ramesh"
    assert customer["last_name"] == "Kumar"
    assert customer["full_name"] == "Ramesh Kumar"
    assert customer["mobile"] == "9876543210"
    assert customer["is_active"] is True
    assert customer["code"] == f"C-{customer['id']:04d}"
    assert customer["created_at"].startswith("2026-11-28T06:00:00")
    assert body["warnings"] == []


def test_mobile_is_optional(client: TestClient) -> None:
    assert register(client, "Lakshmi", "Devi")["mobile"] is None


def test_every_customer_gets_a_unique_id(client: TestClient) -> None:
    ids = {register(client, "Suresh", f"Name{n}".replace("0", "o"))["id"] for n in "abc"}
    assert len(ids) == 3


def test_first_and_last_name_are_mandatory(client: TestClient) -> None:
    missing = client.post("/api/customers", json={"first_name": "Ramesh"})
    assert missing.status_code == 422

    blank = client.post("/api/customers", json={"first_name": "Ramesh", "last_name": "   "})
    assert blank.status_code == 422
    assert error_code(blank) == "NAME_REQUIRED"
    assert blank.json()["error"]["details"]["field"] == "last_name"


def test_names_with_digits_rejected(client: TestClient) -> None:
    response = client.post("/api/customers", json={"first_name": "Ramesh2", "last_name": "K"})
    assert error_code(response) == "NAME_INVALID_CHARACTERS"


def test_telugu_and_hindi_canonical_names_need_a_confirmed_english_spelling(
    client: TestClient,
) -> None:
    # Canonical names are stored in Latin script; see test_customer_identity.py for the full flow.
    for first, last in (("రమేష్", "కుమార్"), ("रमेश", "कुमार")):
        response = client.post("/api/customers", json={"first_name": first, "last_name": last})
        assert response.status_code == 422
        assert error_code(response) == "CANONICAL_NAME_NOT_LATIN"
        assert response.json()["error"]["details"]["proposal"] == "Ramesh"
    assert client.get("/api/customers").json() == []


def test_duplicate_first_names_allowed_with_different_surnames(client: TestClient) -> None:
    a = register(client, "Ramesh", "Kumar")
    b = register(client, "Ramesh", "Reddy")
    assert a["id"] != b["id"]


def test_duplicate_full_name_requires_mobile(client: TestClient) -> None:
    first = register(client, "Ramesh", "Kumar")
    # Matching is case- and space-insensitive, so this is the same full name.
    response = client.post("/api/customers", json={"first_name": " ramesh", "last_name": "KUMAR "})
    assert response.status_code == 422
    assert error_code(response) == "MOBILE_REQUIRED_FOR_DUPLICATE_NAME"
    assert response.json()["error"]["details"]["existing_customer_ids"] == [first["id"]]
    assert len(client.get("/api/customers").json()) == 1


def test_duplicate_full_name_with_mobile_is_registered_with_warning(client: TestClient) -> None:
    register(client, "Ramesh", "Kumar")
    response = client.post(
        "/api/customers",
        json={"first_name": "Ramesh", "last_name": "Kumar", "mobile": "9876543210"},
    )
    assert response.status_code == 201
    assert response.json()["warnings"] == ["SAME_NAME_CUSTOMER_WITHOUT_MOBILE"]


def test_duplicate_full_name_both_with_mobiles_has_no_warning(client: TestClient) -> None:
    register(client, "Ramesh", "Kumar", "9876543210")
    response = client.post(
        "/api/customers",
        json={"first_name": "Ramesh", "last_name": "Kumar", "mobile": "9123456780"},
    )
    assert response.status_code == 201
    assert response.json()["warnings"] == []


def test_duplicate_mobile_rejected_in_any_format(client: TestClient) -> None:
    owner = register(client, "Ramesh", "Kumar", "9876543210")
    response = client.post(
        "/api/customers",
        json={"first_name": "Suresh", "last_name": "Rao", "mobile": "+91 98765-43210"},
    )
    assert response.status_code == 409
    assert error_code(response) == "MOBILE_ALREADY_REGISTERED"
    assert response.json()["error"]["details"]["customer_id"] == owner["id"]


def test_invalid_mobile_rejected(client: TestClient) -> None:
    response = client.post(
        "/api/customers", json={"first_name": "Ramesh", "last_name": "Kumar", "mobile": "12345"}
    )
    assert response.status_code == 422
    assert error_code(response) == "INVALID_MOBILE"


def test_list_customers_sorted_with_balances(client: TestClient) -> None:
    zara = register(client, "Zara", "Khan")
    anil = register(client, "Anil", "Shah")
    sale(client, customer_id=zara["id"], total=50_000, cash=10_000)

    rows = client.get("/api/customers").json()
    assert [r["first_name"] for r in rows] == ["Anil", "Zara"]
    assert {r["id"]: r["balance_paise"] for r in rows} == {anil["id"]: 0, zara["id"]: 40_000}


def test_list_customers_search_is_a_prefix_filter(client: TestClient) -> None:
    register(client, "Ramesh", "Kumar", "9876543210")
    register(client, "Suresh", "Rao")
    assert [r["first_name"] for r in client.get("/api/customers?q=RAM").json()] == ["Ramesh"]
    assert [r["first_name"] for r in client.get("/api/customers?q=rao").json()] == ["Suresh"]
    assert [r["first_name"] for r in client.get("/api/customers?q=98765").json()] == ["Ramesh"]
    assert client.get("/api/customers?q=xyz").json() == []


def test_get_unknown_customer_is_404(client: TestClient) -> None:
    response = client.get("/api/customers/999")
    assert response.status_code == 404
    assert error_code(response) == "CUSTOMER_NOT_FOUND"
