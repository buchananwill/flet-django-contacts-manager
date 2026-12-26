from django.urls import path
from ninja import NinjaAPI

from contacts.api import router

# The interactive docs page needs a template engine, which this project does not configure.
api = NinjaAPI(docs_url=None)
api.add_router("", router)

urlpatterns = [path("api/", api.urls)]
