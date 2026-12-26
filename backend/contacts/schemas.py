from typing import Annotated

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from ninja import Schema
from pydantic import AfterValidator, StringConstraints

from contacts.models import EMAIL_MAX_LENGTH, NAME_MAX_LENGTH, PHONE_MAX_LENGTH


def _refuse_nul(value: str) -> str:
    # Postgres cannot store NUL, so without this the write fails with a 500.
    if "\x00" in value:
        raise ValueError("Null characters are not allowed.")
    return value


def _check_email(value: str) -> str:
    if value:
        try:
            validate_email(value)
        except ValidationError as error:
            raise ValueError(error.messages[0]) from error
    return value


def _trimmed(**limits: int) -> StringConstraints:
    return StringConstraints(strip_whitespace=True, **limits)


Name = Annotated[
    str, _trimmed(min_length=1, max_length=NAME_MAX_LENGTH), AfterValidator(_refuse_nul)
]
Email = Annotated[
    str,
    _trimmed(max_length=EMAIL_MAX_LENGTH),
    AfterValidator(_refuse_nul),
    AfterValidator(_check_email),
]
Phone = Annotated[str, _trimmed(max_length=PHONE_MAX_LENGTH), AfterValidator(_refuse_nul)]


class ContactIn(Schema):
    name: Name
    email: Email = ""
    phone: Phone = ""


class ContactUpdate(ContactIn):
    version: int


class ContactOut(Schema):
    id: int
    name: str
    email: str
    phone: str
    version: int


class ContactList(Schema):
    items: list[ContactOut]
    total: int
