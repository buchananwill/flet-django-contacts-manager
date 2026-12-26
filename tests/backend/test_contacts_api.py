from datetime import UTC, datetime

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from contacts.models import Contact

pytestmark = pytest.mark.django_db

URL = "/api/contacts"
LONG_AGO = datetime(2000, 1, 1, tzinfo=UTC)

# 64 + "@" + 63 + "." + 63 + "." + 57 + ".com" is 254 characters.
LONGEST_EMAIL = f"{'a' * 64}@{'b' * 63}.{'c' * 63}.{'d' * 57}.com"
TOO_LONG_EMAIL = f"{'a' * 64}@{'b' * 63}.{'c' * 63}.{'d' * 58}.com"

INVALID_FIELDS = [
    pytest.param({"name": ""}, "name", id="empty-name"),
    pytest.param({"name": " \t\n "}, "name", id="blank-name"),
    pytest.param({"name": "n" * 201}, "name", id="long-name"),
    pytest.param({"name": "a\x00b"}, "name", id="nul-in-name"),
    pytest.param({"name": "Ada", "email": "not-an-email"}, "email", id="bad-email"),
    pytest.param({"name": "Ada", "email": TOO_LONG_EMAIL}, "email", id="long-email"),
    pytest.param({"name": "Ada", "phone": "1" * 41}, "phone", id="long-phone"),
    pytest.param({"name": "Ada", "phone": "1\x002"}, "phone", id="nul-in-phone"),
]


def post(client, body):
    return client.post(URL, body, content_type="application/json")


def put(client, contact_id, body):
    return client.put(f"{URL}/{contact_id}", body, content_type="application/json")


def make_contact(**fields):
    contact = Contact.objects.create(**{"name": "Ada", **fields})
    Contact.objects.filter(id=contact.id).update(created_at=LONG_AGO, updated_at=LONG_AGO)
    return Contact.objects.get(id=contact.id)


def rows():
    return list(Contact.objects.order_by("id").values())


def test_list_of_no_contacts(client):
    response = client.get(URL)

    assert response.status_code == 200
    assert response.json() == {"items": [], "total": 0}


def test_list_orders_by_name_ignoring_case_then_id(client):
    carol, lower_alice, bob, upper_alice = [
        make_contact(name=name) for name in ("carol", "alice", "Bob", "Alice")
    ]

    items = client.get(URL).json()["items"]

    assert [item["id"] for item in items] == [lower_alice.id, upper_alice.id, bob.id, carol.id]
    assert items[0] == {
        "id": lower_alice.id,
        "name": "alice",
        "email": "",
        "phone": "",
        "version": 1,
    }


@pytest.mark.parametrize(("stored", "shown"), [(200, 200), (201, 200)])
def test_list_is_capped_and_reports_the_true_total(client, stored, shown):
    Contact.objects.bulk_create(Contact(name=f"Contact {n:03}") for n in reversed(range(stored)))

    body = client.get(URL).json()

    assert body["total"] == stored
    assert [item["name"] for item in body["items"]] == [f"Contact {n:03}" for n in range(shown)]


def test_create_trims_and_stores_at_version_one(client):
    response = post(
        client,
        {"name": "  Ada Lovelace ", "email": " ada@example.com\n", "phone": "\t+44 20 7946 0000 "},
    )

    contact = Contact.objects.get()
    expected = {"name": "Ada Lovelace", "email": "ada@example.com", "phone": "+44 20 7946 0000"}
    assert response.status_code == 201
    assert response.json() == {"id": contact.id, **expected, "version": 1}
    assert Contact.objects.values("name", "email", "phone", "version").get() == {
        **expected,
        "version": 1,
    }


def test_create_needs_only_a_name(client):
    response = post(client, {"name": "Ada", "email": "   "})

    assert response.status_code == 201
    assert response.json()["email"] == ""
    assert response.json()["phone"] == ""


def test_create_accepts_the_longest_values_after_trimming(client):
    body = {"name": "n" * 200, "email": LONGEST_EMAIL, "phone": "1" * 40}

    response = post(client, {field: f"  {value}  " for field, value in body.items()})

    assert response.status_code == 201
    assert Contact.objects.values("name", "email", "phone").get() == body


def test_contacts_may_share_every_value(client):
    body = {"name": "Ada", "email": "ada@example.com", "phone": "123"}

    assert post(client, body).status_code == 201
    assert post(client, body).status_code == 201
    assert Contact.objects.count() == 2


@pytest.mark.parametrize(("body", "field"), [*INVALID_FIELDS, pytest.param({}, "name", id="no-name")])
def test_create_refuses_invalid_values(client, body, field):
    response = post(client, body)

    assert response.status_code == 422
    assert [error["loc"][-1] for error in response.json()["detail"]] == [field]
    assert rows() == []


def test_update_writes_and_raises_the_version(client):
    contact = make_contact(email="ada@example.com", phone="123")

    response = put(client, contact.id, {"name": " Grace ", "phone": "456", "version": 1})

    expected = {"name": "Grace", "email": "", "phone": "456", "version": 2}
    assert response.status_code == 200
    assert response.json() == {"id": contact.id, **expected}
    stored = Contact.objects.values().get()
    assert {key: stored[key] for key in expected} == expected
    assert stored["created_at"] == LONG_AGO
    assert stored["updated_at"] > LONG_AGO


def test_update_checks_the_version_in_the_writing_statement(client):
    contact = make_contact()

    with CaptureQueriesContext(connection) as queries:
        put(client, contact.id, {"name": "Grace", "version": 1})

    (query,) = queries.captured_queries
    assert query["sql"].startswith("UPDATE")
    assert '"version" = 1' in query["sql"].partition(" WHERE ")[2]


@pytest.mark.parametrize("version", [1, 3, 10**20])
def test_update_with_another_version_is_a_conflict(client, version):
    contact = make_contact(version=2)
    before = rows()

    response = put(client, contact.id, {"name": "Grace", "version": version})

    assert response.status_code == 409
    assert response.json() == {"detail": "Contact was changed by someone else."}
    assert rows() == before


@pytest.mark.parametrize("contact_id", [999_999, 10**20])
def test_update_of_a_missing_contact(client, contact_id):
    response = put(client, contact_id, {"name": "Grace", "version": 1})

    assert response.status_code == 404
    assert response.json() == {"detail": "Contact not found."}
    assert rows() == []


@pytest.mark.parametrize(("body", "field"), INVALID_FIELDS)
def test_update_refuses_invalid_values(client, body, field):
    contact = make_contact()
    before = rows()

    response = put(client, contact.id, {**body, "version": 1})

    assert response.status_code == 422
    assert [error["loc"][-1] for error in response.json()["detail"]] == [field]
    assert rows() == before


def test_update_requires_a_version(client):
    contact = make_contact()
    before = rows()

    response = put(client, contact.id, {"name": "Grace"})

    assert response.status_code == 422
    assert [error["loc"][-1] for error in response.json()["detail"]] == ["version"]
    assert rows() == before


def test_delete_removes_only_that_contact(client):
    doomed = make_contact()
    kept = make_contact(name="Grace")

    response = client.delete(f"{URL}/{doomed.id}")

    assert response.status_code == 204
    assert response.content == b""
    assert [row["id"] for row in rows()] == [kept.id]

    again = client.delete(f"{URL}/{doomed.id}")

    assert again.status_code == 404
    assert again.json() == {"detail": "Contact not found."}
