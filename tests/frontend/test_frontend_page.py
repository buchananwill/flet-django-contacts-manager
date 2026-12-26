"""The page's handlers, driven against a stand-in for ft.Page and a fake API."""

import asyncio

from frontend.api import (
    Conflict,
    Contact,
    ContactList,
    Invalid,
    NotFound,
    TimedOut,
    UnexpectedResponse,
)
from frontend.contacts_page import (
    CHANGED,
    DELETED_ON_SAVE,
    TIMED_OUT_WRITE,
    UNEXPECTED,
    ContactsPage,
    describe,
)

ADA = Contact(id=1, name="Ada", email="", phone="", version=1)


class FakePage:
    def __init__(self):
        self.dialogs = []

    def add(self, *controls):
        pass

    def update(self):
        pass

    def show_dialog(self, dialog):
        dialog.open = True
        self.dialogs.append(dialog)

    def pop_dialog(self):
        self.dialogs[-1].open = False


class FakeApi:
    def __init__(self, items=(ADA,), total=None, failure=None):
        self.items = items
        self.total = len(items) if total is None else total
        self.failure = failure
        self.writes = []

    async def list_contacts(self):
        return ContactList(tuple(self.items), self.total)

    async def _write(self, *call):
        self.writes.append(call)
        await asyncio.sleep(0)
        if self.failure:
            raise self.failure

    async def create_contact(self, draft):
        await self._write("create", draft.name)

    async def update_contact(self, contact_id, version, draft):
        await self._write("update", contact_id, version, draft.name)

    async def delete_contact(self, contact_id):
        await self._write("delete", contact_id)


async def started(api):
    view = ContactsPage(FakePage(), api)
    await view.start()
    return view


def edit_ada(view):
    row = view.list_area.controls[-1]
    row.trailing.controls[0].on_click()
    view.name_field.value = "Ada L"


def ask_delete(view):
    view.list_area.controls[-1].trailing.controls[1].on_click()


def test_sessions_do_not_share_form_or_list():
    async def scenario():
        api = FakeApi()
        first, second = await started(api), await started(api)
        edit_ada(first)
        assert second.name_field.value in (None, "")
        assert second.save_button.content == "Add contact"
        assert first.list_area.controls[0] is not second.list_area.controls[0]

    asyncio.run(scenario())


def test_double_save_sends_once():
    async def scenario():
        api = FakeApi()
        view = await started(api)
        view.name_field.value = "Bo"
        await asyncio.gather(view.save_button.on_click(), view.save_button.on_click())
        assert api.writes == [("create", "Bo")]
        assert view.name_field.value == ""
        assert view.root.disabled is False

    asyncio.run(scenario())


def test_double_delete_sends_once():
    async def scenario():
        api = FakeApi()
        view = await started(api)
        ask_delete(view)
        ask_delete(view)
        [dialog] = view._page.dialogs
        confirm = dialog.actions[1].on_click
        await asyncio.gather(confirm(), confirm())
        await confirm()
        assert api.writes == [("delete", 1)]

    asyncio.run(scenario())


def test_refused_save_keeps_typed_values():
    async def scenario():
        view = await started(FakeApi(failure=Invalid(("name",))))
        edit_ada(view)
        await view.save_button.on_click()
        assert view.name_field.value == "Ada L"
        assert view.notice.visible
        assert view.save_button.content == "Save"

    asyncio.run(scenario())


def test_conflict_offers_and_loads_current_values():
    async def scenario():
        api = FakeApi(failure=Conflict())
        view = await started(api)
        edit_ada(view)
        await view.save_button.on_click()
        assert view.notice.value == CHANGED
        assert view.load_current_button.visible
        assert view.name_field.value == "Ada L"

        api.items = (Contact(id=1, name="Ada Byron", email="", phone="", version=2),)
        api.failure = None
        await view.load_current_button.on_click()
        assert view.name_field.value == "Ada Byron"
        assert not view.load_current_button.visible
        await view.save_button.on_click()
        assert api.writes[-1] == ("update", 1, 2, "Ada Byron")

    asyncio.run(scenario())


def test_save_of_deleted_contact_becomes_a_new_contact():
    async def scenario():
        api = FakeApi(failure=NotFound())
        view = await started(api)
        edit_ada(view)
        api.items, api.total = (), 0
        await view.save_button.on_click()
        assert view.notice.value == DELETED_ON_SAVE
        assert view.name_field.value == "Ada L"
        api.failure = None
        await view.save_button.on_click()
        assert api.writes[-1] == ("create", "Ada L")

    asyncio.run(scenario())


def test_delete_of_deleted_contact_says_so_and_clears_its_form():
    async def scenario():
        api = FakeApi(failure=NotFound())
        view = await started(api)
        edit_ada(view)
        ask_delete(view)
        api.items, api.total = (), 0
        await view._page.dialogs[-1].actions[1].on_click()
        assert view.notice.value == "Someone else had already deleted Ada."
        assert view.name_field.value == ""
        assert view.list_area.controls[0].value == "No contacts yet."

    asyncio.run(scenario())


def test_timed_out_save_warns_and_keeps_typed_values():
    async def scenario():
        view = await started(FakeApi(failure=TimedOut()))
        view.name_field.value = "Bo"
        await view.save_button.on_click()
        assert view.notice.value == TIMED_OUT_WRITE
        assert view.name_field.value == "Bo"

    asyncio.run(scenario())


def test_failed_load_retries():
    async def scenario():
        api = FakeApi()
        working = api.list_contacts

        async def broken():
            raise UnexpectedResponse("secret server text")

        api.list_contacts = broken
        view = await started(api)
        message, retry = view.list_area.controls
        assert message.value == f"Could not load contacts. {UNEXPECTED}"
        api.list_contacts = working
        await retry.on_click()
        assert view.list_area.controls[0].title.value == "Ada"

    asyncio.run(scenario())


def test_truncated_list_says_so():
    async def scenario():
        view = await started(FakeApi(total=201))
        assert view.list_area.controls[0].value == "Showing 1 of 201 contacts."

    asyncio.run(scenario())


def test_unknown_refused_field_shows_fixed_text():
    assert describe(Invalid(("secret",))) == "The server refused these details."
