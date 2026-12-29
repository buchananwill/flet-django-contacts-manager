import asyncio
import json

import httpx
import pytest

from frontend.api import (
    Conflict,
    ConnectionLost,
    Contact,
    ContactDraft,
    ContactList,
    ContactsApi,
    Invalid,
    NotFound,
    OutcomeUnknown,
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


def test_every_call_shares_one_client_until_it_is_closed():
    class Transport(httpx.MockTransport):
        closed = 0

        async def aclose(self):
            self.closed += 1

    transport = Transport(answer(200, json={"items": [], "total": 0}))

    async def scenario():
        api = ContactsApi("http://api.test", transport)
        await api.list_contacts()
        await api.list_contacts()
        assert transport.closed == 0
        await api.close()
        assert transport.closed == 1

    asyncio.run(scenario())


def answer(status: int, **kwargs):
    return lambda request: httpx.Response(status, **kwargs)


@pytest.mark.parametrize(
    ("call", "status", "body", "method", "path", "sent", "expected"),
    [
        (
            "list",
            200,
            {"items": [ADA], "total": 3},
            "GET",
            "/api/contacts",
            None,
            ContactList((Contact(**ADA),), 3),
        ),
        (
            "create",
            201,
            ADA,
            "POST",
            "/api/contacts",
            {"name": "Ada", "email": "ada@example.com", "phone": ""},
            Contact(**ADA),
        ),
        (
            "update",
            200,
            ADA,
            "PUT",
            "/api/contacts/7",
            {"name": "Ada", "email": "ada@example.com", "phone": "", "version": 1},
            Contact(**ADA),
        ),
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
        ("update", 200, b""),
    ],
)
def test_malformed_body(call, status, content):
    with pytest.raises(UnexpectedResponse):
        run(call, answer(status, content=content))


@pytest.mark.parametrize(
    ("call", "content"),
    [
        ("create", b'{"detail": "text"}'),
        ("update", b'{"detail": [{"loc": []}]}'),
        ("update", b"<html>"),
    ],
)
def test_unreadable_422_is_still_a_refusal(call, content):
    with pytest.raises(Invalid) as raised:
        run(call, answer(422, content=content))
    assert raised.value.fields == ()


@pytest.mark.parametrize(
    ("call", "status", "unknown"),
    [
        ("create", 500, True),
        ("create", 400, True),
        ("update", 403, True),
        ("delete", 503, True),
        ("update", 404, False),
        ("update", 409, False),
        ("create", 422, False),
        ("delete", 404, False),
    ],
)
def test_only_a_known_refusal_rules_out_a_write(call, status, unknown):
    with pytest.raises((NotFound, Conflict, Invalid, UnexpectedResponse)) as raised:
        run(call, answer(status, json={"detail": []}))
    assert isinstance(raised.value, OutcomeUnknown) is unknown


@pytest.mark.parametrize("call", CALLS)
@pytest.mark.parametrize(
    ("raised", "expected"),
    [
        (httpx.ReadTimeout, TimedOut),
        (httpx.WriteTimeout, TimedOut),
        (httpx.ConnectTimeout, Unreachable),
        (httpx.ConnectError, Unreachable),
        (httpx.PoolTimeout, Unreachable),
        (httpx.UnsupportedProtocol, Unreachable),
        (httpx.CloseError, ConnectionLost),
        (httpx.ReadError, ConnectionLost),
        (httpx.WriteError, ConnectionLost),
        (httpx.RemoteProtocolError, ConnectionLost),
    ],
)
def test_transport_failure(call, raised, expected):
    def handler(request):
        raise raised("boom", request=request)

    with pytest.raises(expected):
        run(call, handler)


@pytest.mark.parametrize(("total", "truncated"), [(0, False), (1, False), (2, True)])
def test_list_is_truncated_only_when_contacts_are_missing(total, truncated):
    items = (Contact(**ADA),) if total else ()
    assert ContactList(items, total).is_truncated is truncated
