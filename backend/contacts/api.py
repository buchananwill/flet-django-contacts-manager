from django.db.models import Count, F, Window
from django.db.models.functions import Lower
from django.utils import timezone
from ninja import Router, Status
from ninja.errors import HttpError

from contacts.models import Contact
from contacts.schemas import ContactIn, ContactList, ContactOut, ContactUpdate

LIST_LIMIT = 200
NOT_FOUND = "Contact not found."
STALE_VERSION = "Contact has changed since this version."

router = Router()


@router.get("/contacts", response=ContactList)
def list_contacts(request):
    # The window count is taken before the limit, in the same statement as the items.
    items = list(
        Contact.objects.annotate(total=Window(Count("*"))).order_by(Lower("name"), "id")[
            :LIST_LIMIT
        ]
    )
    return {"items": items, "total": items[0].total if items else 0}


@router.post("/contacts", response={201: ContactOut})
def create_contact(request, payload: ContactIn):
    return Status(201, Contact.objects.create(**payload.model_dump()))


@router.put("/contacts/{int:contact_id}", response=ContactOut)
def update_contact(request, contact_id: int, payload: ContactUpdate):
    fields = payload.model_dump(exclude={"version"})
    # One UPDATE checks the version and writes. QuerySet.update skips auto_now.
    updated = Contact.objects.filter(id=contact_id, version=payload.version).update(
        **fields, version=F("version") + 1, updated_at=timezone.now()
    )
    if not updated:
        # Nothing was written; this read only chooses which refusal to report.
        if Contact.objects.filter(id=contact_id).exists():
            raise HttpError(409, STALE_VERSION)
        raise HttpError(404, NOT_FOUND)
    # Built from what was written: a re-read could return a later writer's values.
    return ContactOut(id=contact_id, version=payload.version + 1, **fields)


@router.delete("/contacts/{int:contact_id}", response={204: None})
def delete_contact(request, contact_id: int):
    deleted, _ = Contact.objects.filter(id=contact_id).delete()
    if not deleted:
        raise HttpError(404, NOT_FOUND)
    return Status(204, None)
