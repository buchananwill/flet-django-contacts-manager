from django.core.exceptions import RequestDataTooBig
from django.urls import path
from ninja import NinjaAPI
from ninja.errors import ValidationError

from contacts.api import router

# The interactive docs page needs a template engine, which this project does not configure.
api = NinjaAPI(docs_url=None)
api.add_router("", router)


# An over-long value can exceed Django's body limit before any field is validated.
def refuse_oversized_body(request, exc):
    error = {"type": "too_long", "loc": ["body"], "msg": "Request body is too large."}
    return api.on_exception(request, ValidationError([error]))


api.add_exception_handler(RequestDataTooBig, refuse_oversized_body)

urlpatterns = [path("api/", api.urls)]
