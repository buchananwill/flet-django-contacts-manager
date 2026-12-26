import asyncio
import json

import httpx
import pytest

from frontend.api import (
    Conflict,
    Contact,
    ContactDraft,
    ContactList,
    ContactsApi,
    Invalid,
    NotFound,
    TimedOut,
    UnexpectedResponse,
    Unreachable,
)

ADA = {"id": 7, "name": "Ada", "email": "ada@example.com", "phone": "", "version": 2}
DRAFT = ContactDraft(name="Ada", email="ada@example.com", phone="")

CALLS = {
    "list": lambda api: api.list_contacts(),
    "create": lambda api: api.create_contact(DRAFT),
    "update": lambda api: api.update_contact(7, 1, DRAFT),
    "delete": lambda api: api.delete_contact(7),
}


def run(call: str, handler):
    api = ContactsApi("http://api.test", httpx.MockTransport(handler))
    return asyncio.run(CALLS[call](api))


def answer(status: int, **kwargs):
    return lambda request: httpx.Response(status, **kwargs)


@pytest.mark.parametrize(
    ("call", "status", "body", "method", "path", "sent", "expected"),
    [
        ("list", 200, {"items": [ADA], "total": 3}, "GET", "/api/contacts", None,
         ContactList((Contact(**ADA),), 3)),
        ("create", 201, ADA, "POST", "/api/contacts",
         {"name": "Ada", "email": "ada@example.com", "phone": ""}, Contact(**ADA)),
        ("update", 200, ADA, "PUT", "/api/contacts/7",
         {"name": "Ada", "email": "ada@example.com", "phone": "", "version": 1}, Contact(**ADA)),
        ("delete", 204, None, "DELETE", "/api/contacts/7", None, None),
    ],
)
def test_success(call, status, body, method, path, sent, expected):
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(status) if body is None else httpx.Response(status, json=body)

    assert run(call, handler) == expected
    [request] = seen
    assert (request.method, request.url.path) == (method, path)
    assert (json.loads(request.content) if request.content else None) == sent


@pytest.mark.parametrize(
    ("call", "status", "error"),
    [
        ("update", 404, NotFound),
        ("delete", 404, NotFound),
        ("update", 409, Conflict),
        ("list", 404, UnexpectedResponse),
        ("create", 409, UnexpectedResponse),
        ("list", 500, UnexpectedResponse),
        ("create", 200, UnexpectedResponse),
        ("update", 500, UnexpectedResponse),
        ("delete", 200, UnexpectedResponse),
        ("list", 302, UnexpectedResponse),
    ],
)
def test_error_status(call, status, error):
    with pytest.raises(error):
        run(call, answer(status, json={"detail": "nope"}))


@pytest.mark.parametrize("call", ["create", "update"])
def test_422_names_the_refused_fields(call):
    detail = [{"type": "value_error", "loc": ["body", "payload", "email"], "msg": "bad"}]
    with pytest.raises(Invalid) as raised:
        run(call, answer(422, json={"detail": detail}))
    assert raised.value.fields == ("email",)


@pytest.mark.parametrize(
    ("call", "status", "content"),
    [
        ("list", 200, b"<html>Traceback</html>"),
        ("list", 200, b"[]"),
        ("list", 200, b'{"items": [{}], "total": 1}'),
        ("create", 201, json.dumps(ADA | {"version": "2"}).encode()),
        ("create", 422, b'{"detail": "text"}'),
        ("update", 422, b'{"detail": [{"loc": []}]}'),
    ],
)
def test_malformed_body(call, status, content):
    with pytest.raises(UnexpectedResponse):
        run(call, answer(status, content=content))


@pytest.mark.parametrize("call", CALLS)
@pytest.mark.parametrize(
    ("raised", "expected"),
    [
        (httpx.ReadTimeout, TimedOut),
        (httpx.ConnectTimeout, TimedOut),
        (httpx.ConnectError, Unreachable),
        (httpx.RemoteProtocolError, Unreachable),
    ],
)
def test_transport_failure(call, raised, expected):
    def handler(request):
        raise raised("boom", request=request)

    with pytest.raises(expected):
        run(call, handler)
