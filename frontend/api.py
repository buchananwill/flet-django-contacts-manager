"""HTTP client for the contacts API. Every failure is raised as an ApiError."""

from dataclasses import asdict, dataclass
from typing import Annotated

import httpx
from pydantic import Field, TypeAdapter

TIMEOUT_SECONDS = 10.0
CONTACTS_PATH = "/api/contacts"


@dataclass(frozen=True)
class ContactDraft:
    name: str = ""
    email: str = ""
    phone: str = ""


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

    @property
    def is_truncated(self) -> bool:
        return self.total > len(self.items)


class ApiError(Exception):
    pass


class OutcomeUnknown(ApiError):
    """A write may have been made. Only a known refusal or an unsent request rules it out."""


class TimedOut(OutcomeUnknown):
    pass


class ConnectionLost(OutcomeUnknown):
    pass


class Unreachable(ApiError):
    pass


class UnexpectedResponse(OutcomeUnknown):
    pass


class NotFound(ApiError):
    pass


class Conflict(ApiError):
    pass


class Invalid(ApiError):
    def __init__(self, fields: tuple[str, ...]) -> None:
        super().__init__(fields)
        self.fields = fields


@dataclass(frozen=True)
class _Refusal:
    loc: Annotated[tuple[str | int, ...], Field(min_length=1)]


@dataclass(frozen=True)
class _Refusals:
    detail: tuple[_Refusal, ...]


_CONTACT = TypeAdapter(Contact)
_CONTACT_LIST = TypeAdapter(ContactList)
_REFUSALS = TypeAdapter(_Refusals)


def _parse[T](response: httpx.Response, adapter: TypeAdapter[T]) -> T:
    try:
        return adapter.validate_json(response.content, strict=True)
    except ValueError as error:
        raise UnexpectedResponse from error


def _refused_fields(response: httpx.Response) -> tuple[str, ...]:
    try:
        errors = _parse(response, _REFUSALS).detail
    except UnexpectedResponse:
        # The status alone says nothing was written, so this is still a refusal.
        return ()
    return tuple(str(error.loc[-1]) for error in errors)


class ContactsApi:
    """One instance, and its one HTTP client, serves every session until it is closed.

    Building a client stops the whole server for about half a second. This one must hold nothing of
    a session: a cookie or a credential set on it would go out with every user's requests.
    """

    def __init__(self, base_url: str, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._client = httpx.AsyncClient(
            base_url=base_url, transport=transport, timeout=TIMEOUT_SECONDS
        )

    async def close(self) -> None:
        await self._client.aclose()

    async def list_contacts(self) -> ContactList:
        response = await self._send("GET", CONTACTS_PATH, expected=200)
        return _parse(response, _CONTACT_LIST)

    async def create_contact(self, draft: ContactDraft) -> Contact:
        response = await self._send(
            "POST", CONTACTS_PATH, expected=201, refusals=(422,), body=asdict(draft)
        )
        return _parse(response, _CONTACT)

    async def update_contact(self, contact_id: int, version: int, draft: ContactDraft) -> Contact:
        response = await self._send(
            "PUT",
            f"{CONTACTS_PATH}/{contact_id}",
            expected=200,
            refusals=(404, 409, 422),
            body=asdict(draft) | {"version": version},
        )
        return _parse(response, _CONTACT)

    async def delete_contact(self, contact_id: int) -> None:
        await self._send("DELETE", f"{CONTACTS_PATH}/{contact_id}", expected=204, refusals=(404,))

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
            response = await self._client.request(method, path, json=body)
        except (
            # The request was never sent.
            httpx.ConnectError,
            httpx.ConnectTimeout,
            httpx.PoolTimeout,
            httpx.UnsupportedProtocol,
        ) as error:
            raise Unreachable from error
        except httpx.TimeoutException as error:
            raise TimedOut from error
        except httpx.TransportError as error:
            raise ConnectionLost from error
        except httpx.HTTPError as error:
            raise UnexpectedResponse from error

        status = response.status_code
        if status == expected:
            return response
        if status in refusals:
            match status:
                case 404:
                    raise NotFound
                case 409:
                    raise Conflict
                case 422:
                    raise Invalid(_refused_fields(response))
        raise UnexpectedResponse(status)
