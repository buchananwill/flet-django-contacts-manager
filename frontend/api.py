"""HTTP client for the contacts API. Every failure is raised as an ApiError."""

from dataclasses import asdict, dataclass

import httpx

TIMEOUT_SECONDS = 10.0


@dataclass(frozen=True)
class ContactDraft:
    name: str
    email: str
    phone: str


@dataclass(frozen=True)
class Contact:
    id: int
    name: str
    email: str
    phone: str
    version: int


@dataclass(frozen=True)
class ContactList:
    items: tuple[Contact, ...]
    total: int


class ApiError(Exception):
    pass


class TimedOut(ApiError):
    pass


class Unreachable(ApiError):
    pass


class UnexpectedResponse(ApiError):
    pass


class NotFound(ApiError):
    pass


class Conflict(ApiError):
    pass


class Invalid(ApiError):
    def __init__(self, fields: tuple[str, ...]) -> None:
        super().__init__(fields)
        self.fields = fields


def _value[T](data: object, key: str, kind: type[T]) -> T:
    value = data[key]
    if type(value) is not kind:
        raise TypeError(key)
    return value


def _contact(data: object) -> Contact:
    return Contact(
        id=_value(data, "id", int),
        name=_value(data, "name", str),
        email=_value(data, "email", str),
        phone=_value(data, "phone", str),
        version=_value(data, "version", int),
    )


def _contact_list(data: object) -> ContactList:
    items = tuple(_contact(item) for item in _value(data, "items", list))
    return ContactList(items=items, total=_value(data, "total", int))


def _invalid(data: object) -> Invalid:
    errors = _value(data, "detail", list)
    return Invalid(tuple(str(_value(error, "loc", list)[-1]) for error in errors))


def _parse(response: httpx.Response, parser):
    try:
        return parser(response.json())
    except (ValueError, KeyError, IndexError, TypeError) as error:
        raise UnexpectedResponse from error


class ContactsApi:
    """Holds only configuration, so one instance is safe to share between sessions."""

    def __init__(self, base_url: str, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._base_url = httpx.URL(base_url)
        self._transport = transport

    async def list_contacts(self) -> ContactList:
        response = await self._send("GET", "/api/contacts", expected=200)
        return _parse(response, _contact_list)

    async def create_contact(self, draft: ContactDraft) -> Contact:
        response = await self._send(
            "POST", "/api/contacts", expected=201, refusals=(422,), body=asdict(draft)
        )
        return _parse(response, _contact)

    async def update_contact(self, contact_id: int, version: int, draft: ContactDraft) -> Contact:
        response = await self._send(
            "PUT",
            f"/api/contacts/{contact_id}",
            expected=200,
            refusals=(404, 409, 422),
            body=asdict(draft) | {"version": version},
        )
        return _parse(response, _contact)

    async def delete_contact(self, contact_id: int) -> None:
        await self._send("DELETE", f"/api/contacts/{contact_id}", expected=204, refusals=(404,))

    async def _send(
        self,
        method: str,
        path: str,
        *,
        expected: int,
        refusals: tuple[int, ...] = (),
        body: dict[str, object] | None = None,
    ) -> httpx.Response:
        try:
            async with httpx.AsyncClient(
                base_url=self._base_url, transport=self._transport, timeout=TIMEOUT_SECONDS
            ) as client:
                response = await client.request(method, path, json=body)
        except httpx.TimeoutException as error:
            raise TimedOut from error
        except httpx.TransportError as error:
            raise Unreachable from error
        except httpx.HTTPError as error:
            raise UnexpectedResponse from error

        status = response.status_code
        if status == expected:
            return response
        if status not in refusals:
            raise UnexpectedResponse(status)
        if status == 404:
            raise NotFound
        if status == 409:
            raise Conflict
        raise _parse(response, _invalid)
