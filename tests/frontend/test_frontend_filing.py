import pytest

from frontend.api import Contact
from frontend.filing import initial_of, places_of


@pytest.mark.parametrize(
    ("name", "letter"),
    [
        ("ada", "A"),
        ("Édith", "E"),
        ("(Amy)", "A"),
        ("@home", "H"),
        ("'Tis", "T"),
        ("🙂 Smile", "S"),
        ("Ørsted", "O"),
        ("Łukasz", "L"),
        ("Đorđe", "D"),
        ("Ðavid", "D"),
        ("Ægir", "A"),
        ("œuvre", "O"),
        ("ßen", "S"),
        ("ıan", "I"),
        ("Ｂig", "B"),
        ("Þór", "Þ"),
        ("Жанна", "Ж"),
        ("万里", "万"),
        ("7 Oaks", "#"),
        ("(7)", "#"),
        ("½ Pint", "#"),
        ("$Cash", "#"),
        ("!!!", "#"),
    ],
)
def test_a_name_is_filed_as_the_database_sorts_it(name, letter):
    assert initial_of(name) == letter


# Each list is in the order in which the development database returned it.
@pytest.mark.parametrize(
    ("names", "letters"),
    [
        (["!!!", "$Cash", "½ Pint", "(7)", "7 Oaks", "ªb", "Adams", "(Amy)", "Avery"], "#A"),
        (["Hill", "@home", "Hyde", "Ian", "ıan", "Łuk", "Lum", "Noma", "ŋoma"], "HILN"),
        (["Oates", "Œuvre", "Ørsted", "Ozu", "Sen", "🙂 Smile", "ßen", "'Tis"], "OST"),
        (["_under", "Under", "Zed", "Þór", "Ωmega", "Жанна", "李"], "UZÞΩЖ李"),
    ],
)
def test_each_letter_heads_one_group(names, letters):
    contacts = [Contact(i, name, "", "", 1) for i, name in enumerate(names)]
    beside = list(places_of(contacts, plates=True))
    assert "".join(place.letter for place in beside if place.contact is None) == letters
    on_tiles = list(places_of(contacts, plates=False))
    assert "".join(place.letter for place in on_tiles if place.leads_letter) == letters
    assert [place.contact for place in on_tiles] == contacts
