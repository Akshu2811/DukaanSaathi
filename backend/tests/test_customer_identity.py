"""Canonical English names, verified aliases, cross-script identification, customer updates,
and the block on transactions for customers who can't be told apart by name."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from tests.api import (
    balance,
    error_code,
    new_key,
    post_repayment,
    post_sale,
    register,
    sale,
    transaction_count,
)


def identify(client: TestClient, **body: Any) -> dict[str, Any]:
    response = client.post("/api/customers/identify", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def register_native(
    client: TestClient,
    native_first: str,
    native_last: str,
    *,
    mobile: str | None = None,
    first: str | None = None,
    last: str | None = None,
) -> dict[str, Any]:
    """The client flow: get a proposal, (optionally) edit it, then register with confirmation."""
    proposal = client.post(
        "/api/customers/transliterate", json={"first_name": native_first, "last_name": native_last}
    ).json()
    response = client.post(
        "/api/customers",
        json={
            "first_name": first or proposal["first_name"]["proposal"],
            "last_name": last or proposal["last_name"]["proposal"],
            "mobile": mobile,
            "native_first_name": native_first,
            "native_last_name": native_last,
            "transliteration_confirmed": True,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["customer"]


def add_alias(client: TestClient, customer_id: int, part: str, alias: str, confirmed: Any = True) -> Any:
    return client.post(
        f"/api/customers/{customer_id}/aliases",
        json={"name_part": part, "alias": alias, "confirmed": confirmed},
    )


# --- Registration --------------------------------------------------------------------------


def test_english_registration_has_no_aliases(client: TestClient) -> None:
    customer = register(client, "Ramesh", "Kumar")
    assert customer["aliases"] == []
    assert customer["name_needs_review"] is False


def test_transliteration_proposals(client: TestClient) -> None:
    body = client.post(
        "/api/customers/transliterate", json={"first_name": "రమేష్", "last_name": "कुमार"}
    ).json()
    assert body["needs_confirmation"] is True
    assert body["first_name"] == {
        "input": "రమేష్",
        "script": "telugu",
        "language": "te",
        "proposal": "Ramesh",
        "needs_confirmation": True,
    }
    assert body["last_name"]["script"] == "devanagari"
    assert body["last_name"]["language"] == "hi"
    assert body["last_name"]["proposal"] == "Kumar"

    english = client.post(
        "/api/customers/transliterate", json={"first_name": "Ramesh", "last_name": "Kumar"}
    ).json()
    assert english["needs_confirmation"] is False
    assert english["first_name"]["proposal"] == "Ramesh"


def test_transliterate_saves_nothing(client: TestClient) -> None:
    client.post("/api/customers/transliterate", json={"first_name": "రమేష్", "last_name": "కుమార్"})
    assert client.get("/api/customers").json() == []


@pytest.mark.parametrize(
    ("native_first", "native_last", "script", "language"),
    [("రమేష్", "కుమార్", "telugu", "te"), ("रमेश", "कुमार", "devanagari", "hi")],
)
def test_native_registration_stores_english_canonical_and_verified_aliases(
    client: TestClient, native_first: str, native_last: str, script: str, language: str
) -> None:
    customer = register_native(client, native_first, native_last)
    assert (customer["first_name"], customer["last_name"]) == ("Ramesh", "Kumar")
    assert customer["name_needs_review"] is False
    aliases = {(a["name_part"], a["alias"]): a for a in customer["aliases"]}
    assert set(aliases) == {("first", native_first), ("last", native_last)}
    first_alias = aliases[("first", native_first)]
    assert first_alias["script"] == script
    assert first_alias["language"] == language
    assert first_alias["normalized"] == native_first
    assert first_alias["verified_at"].startswith("2026-11-28")


def test_shopkeeper_can_correct_the_proposal_before_registering(client: TestClient) -> None:
    # The proposal for రెడ్డి is "Reddi"; the shopkeeper prefers "Reddy".
    customer = register_native(client, "సురేష్", "రెడ్డి", last="Reddy")
    assert customer["full_name"] == "Suresh Reddy"
    assert {a["alias"] for a in customer["aliases"]} == {"సురేష్", "రెడ్డి"}


def test_native_names_without_confirmation_are_not_saved(client: TestClient) -> None:
    response = client.post(
        "/api/customers",
        json={
            "first_name": "Ramesh",
            "last_name": "Kumar",
            "native_first_name": "రమేష్",
            "native_last_name": "కుమార్",
        },
    )
    assert response.status_code == 422
    assert error_code(response) == "TRANSLITERATION_NOT_CONFIRMED"
    assert client.get("/api/customers").json() == []


def test_non_latin_canonical_name_is_rejected_with_a_proposal(client: TestClient) -> None:
    response = client.post(
        "/api/customers", json={"first_name": "Ramesh", "last_name": "కుమార్"}
    )
    assert error_code(response) == "CANONICAL_NAME_NOT_LATIN"
    assert response.json()["error"]["details"] == {
        "field": "last_name",
        "script": "telugu",
        "proposal": "Kumar",
    }


# --- Aliases -------------------------------------------------------------------------------


def test_alias_requires_explicit_confirmation(client: TestClient) -> None:
    c = register(client, "Ramesh", "Kumar")
    for confirmed in (False, None, "true", 1):
        assert add_alias(client, c["id"], "first", "రమేష్", confirmed).status_code == 422
    assert client.get(f"/api/customers/{c['id']}").json()["aliases"] == []


def test_alias_create_list_and_delete_keep_the_canonical_name(client: TestClient) -> None:
    c = register(client, "Ramesh", "Kumar")
    response = add_alias(client, c["id"], "first", "रमेश")
    assert response.status_code == 201
    alias = response.json()
    assert (alias["script"], alias["language"], alias["name_part"]) == ("devanagari", "hi", "first")
    assert add_alias(client, c["id"], "first", " रमेश ").status_code == 409  # same normalized form
    assert error_code(add_alias(client, c["id"], "first", "RAMESH")) == "ALIAS_MATCHES_CANONICAL"

    stored = client.get(f"/api/customers/{c['id']}").json()
    assert stored["full_name"] == "Ramesh Kumar"
    assert [a["alias"] for a in stored["aliases"]] == ["रमेश"]

    assert client.delete(f"/api/customers/{c['id']}/aliases/{alias['id']}").status_code == 204
    stored = client.get(f"/api/customers/{c['id']}").json()
    assert stored["aliases"] == []
    assert stored["full_name"] == "Ramesh Kumar"


def test_english_alternative_spelling_alias(client: TestClient) -> None:
    c = register(client, "Lakshmi", "Devi")
    add_alias(client, c["id"], "first", "Laxmi")
    result = identify(client, first_name="laxmi")
    assert result["status"] == "matched"
    assert result["customer"]["id"] == c["id"]
    assert result["matched_via"] == "alias"


# --- Cross-script identification -----------------------------------------------------------


def test_verified_alias_identifies_across_scripts(client: TestClient) -> None:
    c = register_native(client, "రమేష్", "కుమార్")
    for first in ("Ramesh", "రమేష్"):
        result = identify(client, first_name=first)
        assert result["status"] == "matched"
        assert result["customer"]["id"] == c["id"]
    assert identify(client, first_name="రమేష్")["matched_via"] == "alias"
    assert identify(client, first_name="Ramesh")["matched_via"] == "canonical"


def test_mixed_script_full_name_via_alias(client: TestClient) -> None:
    kumar = register_native(client, "రమేష్", "కుమార్")
    register(client, "Ramesh", "Reddy")
    assert identify(client, first_name="రమేష్")["status"] == "matched"  # only Kumar has this alias
    result = identify(client, first_name="Ramesh", last_name="కుమార్")
    assert result["status"] == "matched"
    assert result["customer"]["id"] == kumar["id"]
    assert result["matched_via"] == "alias"


def test_unverified_other_script_is_only_a_suggestion(client: TestClient) -> None:
    c = register(client, "Ramesh", "Kumar")  # no aliases
    result = identify(client, first_name="रमेश")
    assert result["status"] == "not_found"
    assert result["customer"] is None
    assert result["not_found_at"] == "first_name"
    assert [s["id"] for s in result["suggestions"]] == [c["id"]]


def test_phonetic_similarity_never_selects(client: TestClient) -> None:
    c = register(client, "Ramesh", "Kumar")
    for near_miss in ("Rammesh", "Raamesh", "Ramessh"):
        result = identify(client, first_name=near_miss)
        assert result["status"] == "not_found"
        assert result["customer"] is None
        assert [s["id"] for s in result["suggestions"]] == [c["id"]]
    assert identify(client, first_name="Suresh")["suggestions"] == []


def test_surname_suggestions_do_not_select(client: TestClient) -> None:
    register(client, "Suresh", "Reddy")
    result = identify(client, first_name="Suresh", last_name="Reddi")
    assert result["status"] == "not_found"
    assert result["not_found_at"] == "last_name"
    assert result["customer"] is None
    assert len(result["suggestions"]) == 1


def test_shared_alias_asks_for_surname(client: TestClient) -> None:
    a = register_native(client, "రమేష్", "కుమార్")
    b = register_native(client, "రమేష్", "రెడ్డి", last="Reddy")
    result = identify(client, first_name="రమేష్")
    assert result["status"] == "needs_surname"
    assert {c["id"] for c in result["candidates"]} == {a["id"], b["id"]}
    resolved = identify(client, first_name="రమేష్", last_name="రెడ్డి")
    assert resolved["customer"]["id"] == b["id"]


def test_duplicate_full_names_need_mobile_or_explicit_selection(client: TestClient) -> None:
    register(client, "Ramesh", "Kumar")
    with_mobile = register(client, "Ramesh", "Kumar", "9876543210")
    result = identify(client, first_name="Ramesh", last_name="Kumar")
    assert result["status"] == "needs_mobile"
    assert result["requires_explicit_selection"] is True  # one candidate has no mobile
    resolved = identify(client, first_name="Ramesh", last_name="Kumar", mobile="98765 43210")
    assert resolved["customer"]["id"] == with_mobile["id"]


def test_duplicates_with_mobiles_do_not_require_list_selection(client: TestClient) -> None:
    register(client, "Ramesh", "Kumar", "9876543210")
    register(client, "Ramesh", "Kumar", "9123456780")
    result = identify(client, first_name="Ramesh", last_name="Kumar")
    assert result["status"] == "needs_mobile"
    assert result["requires_explicit_selection"] is False


# --- Customer updates ----------------------------------------------------------------------


def _all_transactions(db: Session) -> list[tuple[Any, ...]]:
    rows = [tuple(r) for r in db.execute(text("SELECT * FROM transactions ORDER BY id"))]
    db.rollback()  # every transaction takes the SQLite write lock; release it before more requests
    return rows


def test_update_keeps_id_and_never_touches_transactions(client: TestClient, db: Session) -> None:
    c = register(client, "Ramesh", "Kumar")
    sale(client, customer_id=c["id"], total=10_000, cash=0)
    before = _all_transactions(db)

    response = client.patch(
        f"/api/customers/{c['id']}",
        json={"first_name": "Rameshwar", "last_name": "Kumar", "mobile": "9876543210"},
    )
    assert response.status_code == 200, response.text
    updated = response.json()
    assert updated["id"] == c["id"]
    assert updated["code"] == c["code"]
    assert updated["full_name"] == "Rameshwar Kumar"
    assert updated["mobile"] == "9876543210"
    assert updated["balance_paise"] == 10_000

    assert _all_transactions(db) == before  # same rows, same customer_id, same amounts
    ledger = client.get(f"/api/customers/{c['id']}/ledger").json()
    assert ledger["customer"]["full_name"] == "Rameshwar Kumar"
    assert len(ledger["entries"]) == 1


def test_update_mobile_only_and_remove_mobile(client: TestClient) -> None:
    c = register(client, "Ramesh", "Kumar", "9876543210")
    assert client.patch(f"/api/customers/{c['id']}", json={"mobile": "9123456780"}).json()["mobile"] == "9123456780"
    removed = client.patch(f"/api/customers/{c['id']}", json={"mobile": None}).json()
    assert removed["mobile"] is None
    assert removed["full_name"] == "Ramesh Kumar"


def test_update_rejects_mobile_owned_by_another_customer(client: TestClient) -> None:
    register(client, "Ramesh", "Kumar", "9876543210")
    other = register(client, "Suresh", "Rao")
    response = client.patch(f"/api/customers/{other['id']}", json={"mobile": "+91 98765 43210"})
    assert response.status_code == 409
    assert error_code(response) == "MOBILE_ALREADY_REGISTERED"


def test_update_into_a_duplicate_full_name_requires_mobile(client: TestClient) -> None:
    register(client, "Ramesh", "Kumar")
    other = register(client, "Ramesh", "Reddy")
    response = client.patch(f"/api/customers/{other['id']}", json={"last_name": "Kumar"})
    assert error_code(response) == "MOBILE_REQUIRED_FOR_DUPLICATE_NAME"
    assert client.get(f"/api/customers/{other['id']}").json()["last_name"] == "Reddy"

    ok = client.patch(
        f"/api/customers/{other['id']}", json={"last_name": "Kumar", "mobile": "9876543210"}
    )
    assert ok.status_code == 200


def test_cannot_remove_mobile_that_separates_duplicates(client: TestClient) -> None:
    register(client, "Ramesh", "Kumar")
    second = register(client, "Ramesh", "Kumar", "9876543210")
    response = client.patch(f"/api/customers/{second['id']}", json={"mobile": None})
    assert error_code(response) == "MOBILE_REQUIRED_FOR_DUPLICATE_NAME"


def test_update_to_non_latin_name_is_rejected(client: TestClient) -> None:
    c = register(client, "Ramesh", "Kumar")
    response = client.patch(f"/api/customers/{c['id']}", json={"first_name": "రమేష్"})
    assert error_code(response) == "CANONICAL_NAME_NOT_LATIN"
    assert response.json()["error"]["details"]["proposal"] == "Ramesh"


def test_unknown_customer_update_is_404(client: TestClient) -> None:
    assert client.patch("/api/customers/999", json={"mobile": None}).status_code == 404


def test_legacy_native_name_can_be_confirmed_in_english(client: TestClient, db: Session) -> None:
    # A customer saved before canonical names existed, with a Telugu canonical name.
    db.execute(
        text(
            "INSERT INTO customers (id, shop_id, first_name, last_name, first_name_key, "
            "last_name_key, mobile, is_active, created_at) VALUES "
            "(7, 1, 'రమేష్', 'కుమార్', 'రమేష్', 'కుమార్', NULL, 1, '2026-11-01 06:00:00')"
        )
    )
    db.commit()
    sale(client, customer_id=7, total=10_000, cash=0)

    legacy = client.get("/api/customers/7").json()
    assert legacy["name_needs_review"] is True

    response = client.patch(
        "/api/customers/7",
        json={"first_name": "Ramesh", "last_name": "Kumar", "keep_previous_name_as_alias": True},
    )
    assert response.status_code == 200, response.text
    fixed = response.json()
    assert fixed["id"] == 7
    assert fixed["full_name"] == "Ramesh Kumar"
    assert fixed["name_needs_review"] is False
    assert {(a["name_part"], a["alias"], a["language"]) for a in fixed["aliases"]} == {
        ("first", "రమేష్", "te"),
        ("last", "కుమార్", "te"),
    }
    assert fixed["balance_paise"] == 10_000
    # The old Telugu spelling still finds the same customer, through the alias.
    assert identify(client, first_name="రమేష్")["customer"]["id"] == 7


# --- Transactions for customers who share a full name -------------------------------------


def _sale_body(customer_id: int, **extra: Any) -> dict[str, Any]:
    return {"customer_id": customer_id, "total_paise": 10_000, "cash_paise": 0, **extra}


def test_duplicate_name_sale_is_blocked_until_verified(client: TestClient) -> None:
    register(client, "Ramesh", "Kumar")
    second = register(client, "Ramesh", "Kumar", "9876543210")

    preview = client.post("/api/ledger/sales/preview", json=_sale_body(second["id"]))
    assert preview.status_code == 422
    assert error_code(preview) == "CUSTOMER_VERIFICATION_REQUIRED"
    assert preview.json()["error"]["details"]["customer_id"] == second["id"]

    commit = post_sale(client, customer_id=second["id"], total=10_000, cash=0)
    assert error_code(commit) == "CUSTOMER_VERIFICATION_REQUIRED"
    assert transaction_count(client) == 0

    verified = client.post(
        "/api/ledger/sales",
        json=_sale_body(
            second["id"], identity_confirmed=True, confirmed=True, idempotency_key=new_key()
        ),
    )
    assert verified.status_code == 201, verified.text
    assert verified.json()["transaction"]["customer"]["id"] == second["id"]
    assert balance(client, second["id"]) == 10_000


def test_duplicate_name_repayment_is_blocked_until_verified(client: TestClient) -> None:
    first = register(client, "Ramesh", "Kumar")
    register(client, "Ramesh", "Kumar", "9876543210")
    client.post(
        "/api/ledger/sales",
        json=_sale_body(first["id"], identity_confirmed=True, confirmed=True, idempotency_key=new_key()),
    )
    assert error_code(post_repayment(client, customer_id=first["id"], amount=1_000)) == (
        "CUSTOMER_VERIFICATION_REQUIRED"
    )
    ok = client.post(
        "/api/ledger/repayments",
        json={
            "customer_id": first["id"],
            "amount_paise": 1_000,
            "method": "cash",
            "identity_confirmed": True,
            "confirmed": True,
            "idempotency_key": new_key(),
        },
    )
    assert ok.status_code == 201
    assert balance(client, first["id"]) == 9_000


def test_unique_names_need_no_extra_verification(client: TestClient) -> None:
    c = register(client, "Ramesh", "Kumar")
    register(client, "Ramesh", "Reddy")  # same first name only
    assert post_sale(client, customer_id=c["id"], total=1_000, cash=0).status_code == 201


def test_inactive_namesake_does_not_block(client: TestClient, db: Session) -> None:
    old = register(client, "Ramesh", "Kumar")
    current = register(client, "Ramesh", "Kumar", "9876543210")
    db.execute(text("UPDATE customers SET is_active = 0 WHERE id = :id"), {"id": old["id"]})
    db.commit()
    assert post_sale(client, customer_id=current["id"], total=1_000, cash=0).status_code == 201
