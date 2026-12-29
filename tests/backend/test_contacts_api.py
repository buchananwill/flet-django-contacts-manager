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
    pytest.param({"name": "Ada", "email": "a\x00@example.com"}, "email", id="nul-in-email"),
    pytest.param({"name": None}, "name", id="null-name"),
    pytest.param({"name": "Ada", "email": None}, "email", id="null-email"),
    pytest.param({"name": "Ada", "phone": None}, "phone", id="null-phone"),
    pytest.param({"name": "n" * (3 * 1024 * 1024)}, "body", id="oversized-body"),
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


def refused_fields(response):
    return [error["loc"][-1] for error in response.json()["detail"]]


def test_list_of_no_contacts(client):
    response = client.get(URL)

    assert response.status_code == 200
    assert response.json() == {"items": [], "total": 0}


def test_list_orders_by_name_ignoring_case_then_id(client):
    # A plain name sort would put "bob" before "Bob", and the two alices are stored against id order.
    for contact_id, name in [(5, "carol"), (2, "Bob"), (3, "bob"), (4, "Alice"), (1, "alice")]:
        Contact.objects.create(id=contact_id, name=name)

    items = client.get(URL).json()["items"]

    assert [(item["id"], item["name"]) for item in items] == [
        (1, "alice"),
        (4, "Alice"),
        (2, "Bob"),
        (3, "bob"),
        (5, "carol"),
    ]
    assert items[0] == {"id": 1, "name": "alice", "email": "", "phone": "", "version": 1}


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


@pytest.mark.parametrize(
    ("body", "field"), [*INVALID_FIELDS, pytest.param({}, "name", id="no-name")]
)
def test_create_refuses_invalid_values(client, body, field):
    response = post(client, body)

    assert response.status_code == 422
    assert refused_fields(response) == [field]
    assert rows() == []


@pytest.mark.parametrize("version", [1, 7])
def test_update_writes_and_raises_the_version(client, version):
    contact = make_contact(email="ada@example.com", phone="123", version=version)

    response = put(client, contact.id, {"name": " Grace ", "phone": "456", "version": version})

    expected = {"name": "Grace", "email": "", "phone": "456", "version": version + 1}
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
    assert response.json() == {"detail": "Contact has changed since this version."}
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
    assert refused_fields(response) == [field]
    assert rows() == before


@pytest.mark.parametrize("version", [{}, {"version": None}], ids=["missing", "null"])
def test_update_requires_a_version(client, version):
    contact = make_contact()
    before = rows()

    response = put(client, contact.id, {"name": "Grace", **version})

    assert response.status_code == 422
    assert refused_fields(response) == ["version"]
    assert rows() == before


@pytest.mark.parametrize("contact_id", [999_999, 10**20])
def test_delete_of_a_missing_contact(client, contact_id):
    make_contact()
    before = rows()

    response = client.delete(f"{URL}/{contact_id}")

    assert response.status_code == 404
    assert response.json() == {"detail": "Contact not found."}
    assert rows() == before


@pytest.mark.parametrize("method", ["get", "delete"])
def test_a_request_under_a_foreign_host_name_is_refused(client, method):
    contact = make_contact()
    before = rows()
    url = URL if method == "get" else f"{URL}/{contact.id}"

    response = getattr(client, method)(url, headers={"host": "evil.example"})

    assert response.status_code == 400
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
