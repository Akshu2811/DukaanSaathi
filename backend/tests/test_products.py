"""Round 3 Module 1: the product catalogue (create, edit, aliases, audit, shop isolation)."""

import pytest
from fastapi.testclient import TestClient

from tests.api import new_shop
from tests.api import create_product, error_code, headers, opening_stock


@pytest.fixture
def other_shop(client: TestClient) -> int:
    return new_shop(client, "Second Shop")


def audit(client: TestClient, product_id: int, shop: int | None = None) -> list[dict]:
    response = client.get(
        f"/api/audit-events?entity_type=product&entity_id={product_id}", headers=headers(shop)
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_create_product_with_defaults(client: TestClient) -> None:
    p = create_product(client, "  Maggi   Noodles ", "packet", selling_price_paise=1500, sku="mg-70g")
    assert p["code"] == f"P-{p['id']:04d}"
    assert p["name"] == "Maggi Noodles"
    assert p["sku"] == "MG-70G"
    assert p["whole_units_only"] is True  # packets are whole units
    assert p["track_stock"] is True and p["is_active"] is True
    assert p["stock_milli"] == 0 and p["stock_status"] == "out"
    assert p["aliases"] == []


@pytest.mark.parametrize(
    ("unit", "whole"), [("kg", False), ("litre", False), ("g", False), ("piece", True), ("dozen", True)]
)
def test_whole_units_default_follows_the_unit(client: TestClient, unit: str, whole: bool) -> None:
    assert create_product(client, f"Item {unit}", unit)["whole_units_only"] is whole


def test_whole_units_can_be_overridden(client: TestClient) -> None:
    assert create_product(client, "Loose biscuits", "packet", whole_units_only=False)["whole_units_only"] is False


def test_names_are_unique_per_shop_ignoring_case_and_punctuation(client: TestClient, other_shop: int) -> None:
    first = create_product(client, "Parle-G")
    response = client.post("/api/products", json={"name": "parle g", "unit": "packet"})
    assert response.status_code == 409
    assert error_code(response) == "PRODUCT_NAME_EXISTS"
    assert response.json()["error"]["details"]["product_id"] == first["id"]
    # Another shop may use the same name.
    assert create_product(client, "Parle-G", shop=other_shop)["name"] == "Parle-G"


def test_sku_is_unique_per_shop(client: TestClient) -> None:
    create_product(client, "Tea 250g", sku="T250")
    response = client.post("/api/products", json={"name": "Tea 500g", "unit": "packet", "sku": "t250"})
    assert response.status_code == 409
    assert error_code(response) == "SKU_EXISTS"


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"name": "   ", "unit": "kg"}, "PRODUCT_NAME_REQUIRED"),
        ({"name": "Rice <script>", "unit": "kg"}, "PRODUCT_NAME_INVALID_CHARACTERS"),
        ({"name": "x" * 81, "unit": "kg"}, "PRODUCT_NAME_TOO_LONG"),
        ({"name": "Rice", "unit": "kg", "sku": "bad sku!"}, "INVALID_SKU"),
        ({"name": "Soap", "unit": "piece", "low_stock_threshold_milli": 2500}, "QUANTITY_NOT_WHOLE"),
    ],
)
def test_invalid_products_are_refused(client: TestClient, body: dict, code: str) -> None:
    response = client.post("/api/products", json=body)
    assert response.status_code == 422
    assert error_code(response) == code


@pytest.mark.parametrize(
    "body",
    [
        {"name": "Rice", "unit": "sack"},
        {"name": "Rice", "unit": "kg", "selling_price_paise": 45.5},
        {"name": "Rice", "unit": "kg", "selling_price_paise": -1},
        {"name": "Rice", "unit": "kg", "low_stock_threshold_milli": "5"},
        {"name": "Rice", "unit": "kg", "stock_milli": 5},
    ],
)
def test_schema_rejects_floats_strings_and_unknown_fields(client: TestClient, body: dict) -> None:
    assert client.post("/api/products", json=body).status_code == 422


def test_telugu_and_hindi_product_names_are_allowed(client: TestClient) -> None:
    assert create_product(client, "బియ్యం", "kg")["name"] == "బియ్యం"
    assert create_product(client, "चीनी", "kg")["name"] == "चीनी"


def test_update_changes_only_sent_fields_and_is_audited(client: TestClient) -> None:
    p = create_product(client, "Sugar", "kg", selling_price_paise=4500, category="Grocery")
    response = client.patch(f"/api/products/{p['id']}", json={"selling_price_paise": 4800, "category": None})
    assert response.status_code == 200, response.text
    updated = response.json()
    assert updated["selling_price_paise"] == 4800
    assert updated["category"] is None
    assert updated["name"] == "Sugar" and updated["unit"] == "kg"

    events = audit(client, p["id"])
    assert [e["action"] for e in events] == ["product.updated", "product.created"]
    assert events[0]["before"] == {"selling_price_paise": 4500, "category": "Grocery"}
    assert events[0]["after"] == {"selling_price_paise": 4800, "category": None}
    assert events[1]["after"]["name"] == "Sugar"


def test_an_update_that_changes_nothing_writes_no_audit_row(client: TestClient) -> None:
    p = create_product(client, "Salt", "kg")
    assert client.patch(f"/api/products/{p['id']}", json={"name": "Salt"}).status_code == 200
    assert [e["action"] for e in audit(client, p["id"])] == ["product.created"]


@pytest.mark.parametrize("field", ["name", "unit", "track_stock", "is_active", "whole_units_only"])
def test_required_fields_cannot_be_cleared(client: TestClient, field: str) -> None:
    p = create_product(client, "Oil", "litre")
    assert client.patch(f"/api/products/{p['id']}", json={field: None}).status_code == 422


def test_rename_to_an_existing_name_is_refused(client: TestClient) -> None:
    create_product(client, "Dal")
    p = create_product(client, "Toor Dal")
    response = client.patch(f"/api/products/{p['id']}", json={"name": "DAL"})
    assert response.status_code == 409
    assert error_code(response) == "PRODUCT_NAME_EXISTS"


def test_unit_is_locked_once_stock_history_exists(client: TestClient) -> None:
    p = create_product(client, "Rice", "kg")
    assert client.patch(f"/api/products/{p['id']}", json={"unit": "bag"}).json()["unit"] == "bag"
    opening_stock(client, p["id"], 5000)
    response = client.patch(f"/api/products/{p['id']}", json={"unit": "kg"})
    assert response.status_code == 422
    assert error_code(response) == "UNIT_LOCKED"


def test_switching_to_whole_units_needs_whole_stock(client: TestClient) -> None:
    p = create_product(client, "Peanuts", "packet", whole_units_only=False)
    opening_stock(client, p["id"], 2500)
    response = client.patch(f"/api/products/{p['id']}", json={"whole_units_only": True})
    assert response.status_code == 422
    assert error_code(response) == "STOCK_NOT_WHOLE"


def test_deactivated_products_are_hidden_unless_asked(client: TestClient) -> None:
    p = create_product(client, "Old soap", "piece")
    client.patch(f"/api/products/{p['id']}", json={"is_active": False})
    assert client.get("/api/products").json() == []
    assert [x["id"] for x in client.get("/api/products?include_inactive=true").json()] == [p["id"]]


def test_search_matches_name_sku_and_alias(client: TestClient) -> None:
    maggi = create_product(client, "Maggi Noodles", sku="MG70")
    create_product(client, "Rice", "kg")
    client.post(f"/api/products/{maggi['id']}/aliases", json={"alias": "మ్యాగీ", "confirmed": True})
    for q in ("noodles", "mg7", "మ్యాగీ"):
        assert [x["id"] for x in client.get(f"/api/products?q={q}").json()] == [maggi["id"]], q


def test_aliases_need_confirmation_are_unique_and_audited(client: TestClient) -> None:
    p = create_product(client, "Maggi")
    assert client.post(f"/api/products/{p['id']}/aliases", json={"alias": "మ్యాగీ", "confirmed": False}).status_code == 422
    added = client.post(f"/api/products/{p['id']}/aliases", json={"alias": "మ్యాగీ", "confirmed": True})
    assert added.status_code == 201
    assert added.json()["script"] == "telugu" and added.json()["language"] == "te"
    for spelling in ("మ్యాగీ", "MAGGI"):
        again = client.post(f"/api/products/{p['id']}/aliases", json={"alias": spelling, "confirmed": True})
        assert again.status_code == 409
        assert error_code(again) == "ALIAS_ALREADY_KNOWN"

    alias_id = added.json()["id"]
    assert client.delete(f"/api/products/{p['id']}/aliases/{alias_id}").status_code == 204
    assert client.get(f"/api/products/{p['id']}").json()["aliases"] == []
    assert [e["action"] for e in audit(client, p["id"])] == [
        "product.alias_removed", "product.alias_added", "product.created",
    ]


def test_low_stock_lists_out_and_low_tracked_products(client: TestClient) -> None:
    maggi = create_product(client, "Maggi", low_stock_threshold_milli=5000)
    rice = create_product(client, "Rice", "kg", low_stock_threshold_milli=10000)
    eggs = create_product(client, "Eggs", "piece")
    create_product(client, "Matches", "box", track_stock=False)
    plenty = create_product(client, "Salt", "kg", low_stock_threshold_milli=1000)
    opening_stock(client, maggi["id"], 4000)
    opening_stock(client, rice["id"], 10000)
    opening_stock(client, plenty["id"], 9000)
    rows = client.get("/api/products/low-stock").json()
    assert [(r["name"], r["stock_status"]) for r in rows] == [("Eggs", "out"), ("Maggi", "low"), ("Rice", "low")]
    assert eggs["stock_status"] == "out"


def test_untracked_product_shows_no_stock(client: TestClient) -> None:
    p = create_product(client, "Matches", "box", track_stock=False)
    assert p["stock_milli"] is None and p["stock_status"] == "untracked"


def test_products_are_invisible_across_shops(client: TestClient, other_shop: int) -> None:
    mine = create_product(client, "Maggi")
    h = headers(other_shop)
    assert client.get("/api/products", headers=h).json() == []
    assert client.get(f"/api/products/{mine['id']}", headers=h).status_code == 404
    assert client.patch(f"/api/products/{mine['id']}", json={"name": "X"}, headers=h).status_code == 404
    alias = client.post(f"/api/products/{mine['id']}/aliases", json={"alias": "M", "confirmed": True}, headers=h)
    assert alias.status_code == 404
    assert client.get(f"/api/products/{mine['id']}/movements", headers=h).status_code == 404
    assert client.get("/api/products/low-stock", headers=h).json() == []
    assert client.get("/api/audit-events", headers=h).json() == []
    # Nothing changed in the owner's shop.
    assert client.get(f"/api/products/{mine['id']}").json()["name"] == "Maggi"
