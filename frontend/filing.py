"""Which letter a contact is filed under.

The database sorts the list and the page never reorders it, so this follows the database: it looks
past punctuation, and files accented, stroked and joined letters under their base letter. A letter
then heads one group.
"""

import re
import unicodedata
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from itertools import groupby

from frontend.api import Contact

# Digits, and names with no letter at all, share one.
OTHER_INITIAL = "#"
# Letters whose Unicode name does not give the letter they sort among.
BASE_LETTERS = {"Æ": "A", "Œ": "O", "Ð": "D", "Ŋ": "N", "Ə": "E", "Ɛ": "E", "Ɔ": "O", "Ɣ": "G"}
MODIFIED = re.compile(r"LATIN CAPITAL LETTER ([A-Z]) WITH ")


@dataclass(frozen=True)
class Place:
    """One tile of the pages: a contact, or the plate of its letter."""

    letter: str
    contact: Contact | None
    leads_letter: bool = False


def initial_of(name: str) -> str:
    for char in unicodedata.normalize("NFKD", name):
        # The database does not look past a currency sign: it sorts it before the digits.
        if unicodedata.category(char) in {"Nd", "Nl", "No", "Sc"}:
            return OTHER_INITIAL
        if char.isalpha():
            letter = char.casefold()[0].upper()[0]
            modified = MODIFIED.match(unicodedata.name(letter, ""))
            return modified[1] if modified else BASE_LETTERS.get(letter, letter)
    return OTHER_INITIAL


def places_of(contacts: Iterable[Contact], *, plates: bool) -> Iterator[Place]:
    """The contacts in their order, with each letter on its own plate or on its first contact."""
    for letter, group in groupby(contacts, key=lambda contact: initial_of(contact.name)):
        if plates:
            yield Place(letter, None)
        for index, contact in enumerate(group):
            yield Place(letter, contact, leads_letter=index == 0 and not plates)
