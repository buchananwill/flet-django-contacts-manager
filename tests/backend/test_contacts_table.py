import pytest
from django.db import IntegrityError, connection
from django.utils import timezone

from contacts.models import Contact

pytestmark = pytest.mark.django_db


def test_columns_match_the_specified_table():
    with connection.cursor() as cursor:
        cursor.execute(
            """
            select column_name, data_type, character_maximum_length, is_nullable, identity_generation
            from information_schema.columns
            where table_schema = 'public' and table_name = 'contacts_contact'
            order by ordinal_position
            """
        )
        columns = cursor.fetchall()

    timestamp = "timestamp with time zone"
    assert columns == [
        ("id", "bigint", None, "NO", "BY DEFAULT"),
        ("name", "character varying", 200, "NO", None),
        ("email", "character varying", 254, "NO", None),
        ("phone", "character varying", 40, "NO", None),
        ("version", "integer", None, "NO", None),
        ("created_at", timestamp, None, "NO", None),
        ("updated_at", timestamp, None, "NO", None),
    ]


@pytest.mark.parametrize("name", ["", "   "])
def test_database_refuses_a_blank_name(name):
    now = timezone.now()

    with pytest.raises(IntegrityError, match="contact_name_not_blank"):
        Contact.objects.bulk_create(
            [Contact(name=name, version=1, created_at=now, updated_at=now)]
        )
