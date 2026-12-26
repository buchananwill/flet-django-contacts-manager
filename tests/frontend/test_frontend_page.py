"""The page on a real Flet session, with a fake API and a stand-in for the browser.

Flet validates and encodes every update as for a real client, and clicks go through its event
dispatch. Nothing is rendered.
"""

import asyncio

import flet as ft
import msgpack
import pytest
from flet.messaging.connection import Connection
from flet.messaging.protocol import MessageAction, configure_encode_object_for_msgpack
from flet.messaging.session import Session
from flet.pubsub.pubsub_hub import PubSubHub

from frontend.api import (
    Conflict,
    ConnectionLost,
    Contact,
    ContactList,
    Invalid,
    NotFound,
    TimedOut,
    UnexpectedResponse,
    Unreachable,
)
from frontend.contacts_page import (
    CHANGED,
    DELETED_ON_SAVE,
    NOT_SHOWN,
    OWN_CHANGE_MADE,
    UNEXPECTED,
    ContactsPage,
    describe,
)

pytestmark = pytest.mark.anyio

ADA = Contact(id=1, name="Ada", email="", phone="", version=1)
BO = Contact(id=2, name="Bo", email="", phone="", version=1)
MADE = Contact(id=1, name="Ada L", email="", phone="", version=2)
TIMED_OUT_WRITE = (
    "The server took too long to answer. Your change may or may not have been made; check the list."
)


class FakeClient(Connection):
    def __init__(self):
        super().__init__()
        self.loop = asyncio.get_running_loop()
        self.pubsubhub = PubSubHub()
        self.session = Session(self)
        self.scrolls = []
        self.crashes = []

    def encode(self, value):
        msgpack.packb(value, default=configure_encode_object_for_msgpack(ft.BaseControl))

    def send_message(self, message):
        self.encode([message.action, message.body])
        if message.action == MessageAction.SESSION_CRASHED:
            self.crashes.append(message.body)
        elif message.action == MessageAction.INVOKE_METHOD:
            call = message.body
            assert call.name == "scroll_to"
            self.scrolls.append(call.args["offset"])
            self.loop.call_soon(
                self.session.handle_invoke_method_results,
                call.control_id,
                call.call_id,
                None,
                None,
            )


class FakeApi:
    def __init__(self, items=(ADA,), total=None, failure=None):
        self.items = items
        self.total = len(items) if total is None else total
        self.failure = failure
        self.list_failure = None
        self.writes = []

    async def list_contacts(self):
        if self.list_failure is not None:
            raise self.list_failure
        return ContactList(tuple(self.items), self.total)

    async def _write(self, *call):
        self.writes.append(call)
        await asyncio.sleep(0)
        if self.failure is not None:
            raise self.failure

    async def create_contact(self, draft):
        await self._write("create", draft.name)

    async def update_contact(self, contact_id, version, draft):
        await self._write("update", contact_id, version, draft.name)

    async def delete_contact(self, contact_id):
        await self._write("delete", contact_id)


async def started(api):
    client = FakeClient()
    client.encode(client.session.get_page_patch())
    view = ContactsPage(client.session.page, api)
    await view.start()
    return view


def client_of(view):
    return view._page.session.connection


def send(view, control, event="click"):
    """What the browser sends. Flet drops it if the control could not have raised it."""
    return view._page.session.dispatch_event(control._i, event, None)


async def click(view, control, event="click"):
    await send(view, control, event)
    assert client_of(view).crashes == []


def row_button(view, row, index):
    return view.list_area.controls[row].trailing.controls[index]


async def edit_ada(view):
    await click(view, row_button(view, 0, 0))
    view.name_field.value = "Ada L"


def dialogs(view, kind):
    return [dialog for dialog in view._page._dialogs.controls if isinstance(dialog, kind)]


async def ask_delete(view, row=0):
    await click(view, row_button(view, row, 1))
    return dialogs(view, ft.AlertDialog)[-1]


async def confirm_delete(view, row=0):
    dialog = await ask_delete(view, row)
    await click(view, dialog.actions[1])


def delete_messages(view):
    return [bar.content.value for bar in dialogs(view, ft.SnackBar)]


async def test_sessions_do_not_share_form_or_list():
    api = FakeApi()
    first, second = await started(api), await started(api)
    await edit_ada(first)
    assert second.name_field.value == ""
    assert second.save_button.content == "Add contact"
    assert first.list_area.controls[0] is not second.list_area.controls[0]


async def test_starting_an_edit_scrolls_to_the_form():
    view = await started(FakeApi(items=(ADA, BO)))
    await click(view, row_button(view, 1, 0))
    assert view.name_field.value == "Bo"
    assert client_of(view).scrolls == [0]


async def test_cancel_empties_the_form():
    view = await started(FakeApi())
    await edit_ada(view)
    await click(view, view.cancel_button)
    assert view.name_field.value == ""
    assert view.save_button.content == "Add contact"


async def test_enter_in_a_field_saves():
    api = FakeApi()
    view = await started(api)
    view.name_field.value = "Cy"
    await click(view, view.name_field, "submit")
    assert api.writes == [("create", "Cy")]


async def test_double_save_sends_once():
    api = FakeApi()
    view = await started(api)
    view.name_field.value = "Bo"
    # Both are sent before the first has disabled the page.
    await asyncio.gather(send(view, view.save_button), send(view, view.save_button))
    assert api.writes == [("create", "Bo")]
    assert view.name_field.value == ""
    assert view.root.disabled is False


async def test_double_delete_sends_once():
    api = FakeApi()
    view = await started(api)
    icon = row_button(view, 0, 1)
    await click(view, icon)
    await click(view, icon)
    [dialog] = dialogs(view, ft.AlertDialog)
    confirm = dialog.actions[1]
    await asyncio.gather(send(view, confirm), send(view, confirm))
    await click(view, confirm)
    assert api.writes == [("delete", 1)]


async def test_cancelled_delete_sends_nothing():
    api = FakeApi()
    view = await started(api)
    dialog = await ask_delete(view)
    await click(view, dialog.actions[0])
    assert not dialog.open
    assert api.writes == []


async def test_page_shows_loading_and_takes_no_clicks_until_loaded():
    answered = asyncio.Event()
    api = FakeApi()
    working = api.list_contacts

    async def slow():
        await answered.wait()
        return await working()

    api.list_contacts = slow
    client = FakeClient()
    client.session.get_page_patch()
    view = ContactsPage(client.session.page, api)
    starting = asyncio.create_task(view.start())
    await asyncio.sleep(0)
    ring, text = view.list_area.controls
    assert isinstance(ring, ft.ProgressRing)
    assert text.value == "Loading contacts…"
    view.name_field.value = "Cy"
    await click(view, view.save_button)
    assert api.writes == []
    answered.set()
    await starting
    assert view.root.disabled is False
    assert view.list_area.controls[0].title.value == "Ada"


@pytest.mark.parametrize("failure", [Invalid(("name",)), RuntimeError("bug")])
async def test_page_is_usable_again_after_a_failed_save(failure):
    api = FakeApi(failure=failure)
    view = await started(api)
    view.name_field.value = "Cy"
    await send(view, view.save_button)
    assert view.root.disabled is False
    api.failure = None
    await send(view, view.save_button)
    assert api.writes == [("create", "Cy")] * 2


async def test_unsent_save_neither_warns_nor_reloads():
    api = FakeApi(failure=Unreachable())
    view = await started(api)
    view.name_field.value = "Bo"
    api.items, api.total = (ADA, BO), 2
    await click(view, view.save_button)
    assert view.notice.value == "Could not reach the server."
    assert view.name_field.value == "Bo"
    assert len(view.list_area.controls) == 1


async def test_refused_save_keeps_typed_values():
    view = await started(FakeApi(failure=Invalid(("name",))))
    await edit_ada(view)
    await click(view, view.save_button)
    assert view.name_field.value == "Ada L"
    assert view.notice.value == "Enter a name of 1 to 200 characters."
    assert view.notice.visible
    assert view.save_button.content == "Save"


async def test_conflict_offers_and_loads_current_values():
    api = FakeApi(failure=Conflict())
    view = await started(api)
    await edit_ada(view)
    await click(view, view.save_button)
    assert view.notice.value == CHANGED
    assert view.load_current_button.visible
    assert view.name_field.value == "Ada L"

    api.items = (Contact(id=1, name="Ada Byron", email="", phone="", version=2),)
    api.failure = None
    await click(view, view.load_current_button)
    assert view.name_field.value == "Ada Byron"
    assert not view.load_current_button.visible
    await click(view, view.save_button)
    assert api.writes[-1] == ("update", 1, 2, "Ada Byron")


@pytest.mark.parametrize(
    ("total", "notice", "button"),
    [(0, DELETED_ON_SAVE, "Add contact"), (201, NOT_SHOWN, "Save")],
)
async def test_load_current_of_a_contact_not_listed(total, notice, button):
    api = FakeApi(failure=Conflict())
    view = await started(api)
    await edit_ada(view)
    await click(view, view.save_button)
    api.items, api.total = (), total
    await click(view, view.load_current_button)
    assert view.notice.value == notice
    assert view.save_button.content == button
    assert view.name_field.value == "Ada L"


async def test_failed_load_current_keeps_the_offer():
    api = FakeApi(failure=Conflict())
    view = await started(api)
    await edit_ada(view)
    await click(view, view.save_button)
    api.list_failure = Unreachable()
    await click(view, view.load_current_button)
    assert view.notice.value == CHANGED
    assert view.load_current_button.visible
    assert view.name_field.value == "Ada L"
    assert view.list_area.controls[1].content == "Retry"


async def test_save_of_deleted_contact_becomes_a_new_contact():
    api = FakeApi(failure=NotFound())
    view = await started(api)
    await edit_ada(view)
    api.items, api.total = (), 0
    await click(view, view.save_button)
    assert view.notice.value == DELETED_ON_SAVE
    assert view.name_field.value == "Ada L"
    api.failure = None
    await click(view, view.save_button)
    assert api.writes[-1] == ("create", "Ada L")


@pytest.mark.parametrize("failure", [TimedOut(), ConnectionLost(), UnexpectedResponse(500)])
async def test_unanswered_create_warns_reloads_and_keeps_typed_values(failure):
    api = FakeApi(failure=failure)
    view = await started(api)
    view.name_field.value = "Bo"
    api.items, api.total = (ADA, BO), 2
    await click(view, view.save_button)
    assert view.notice.value.endswith("may or may not have been made; check the list.")
    assert view.name_field.value == "Bo"
    assert len(view.list_area.controls) == 2


async def test_next_save_after_a_made_but_unanswered_update_uses_the_new_version():
    api = FakeApi(failure=TimedOut())
    view = await started(api)
    await edit_ada(view)
    view.name_field.value = " Ada L "
    api.items = (MADE,)
    await click(view, view.save_button)
    assert view.notice.value == TIMED_OUT_WRITE
    api.failure = None
    await click(view, view.save_button)
    assert api.writes[-1] == ("update", 1, 2, " Ada L ")


async def test_conflict_with_an_update_made_after_the_reload_is_not_blamed_on_others():
    api = FakeApi(failure=TimedOut())
    view = await started(api)
    await edit_ada(view)
    await click(view, view.save_button)
    api.items, api.failure = (MADE,), Conflict()
    await click(view, view.save_button)
    assert view.notice.value == OWN_CHANGE_MADE
    assert not view.load_current_button.visible
    api.failure = None
    await click(view, view.save_button)
    assert api.writes[-1] == ("update", 1, 2, "Ada L")


@pytest.mark.parametrize(
    "current",
    [
        Contact(id=1, name="Ada Byron", email="", phone="", version=2),
        Contact(id=1, name="Ada L", email="", phone="", version=3),
    ],
)
async def test_another_users_change_after_an_unanswered_update_is_still_a_conflict(current):
    api = FakeApi(failure=TimedOut())
    view = await started(api)
    await edit_ada(view)
    await click(view, view.save_button)
    api.items, api.failure = (current,), Conflict()
    await click(view, view.save_button)
    assert view.notice.value == CHANGED
    assert view.load_current_button.visible


async def test_delete_of_deleted_contact_says_so_and_clears_its_form():
    api = FakeApi(failure=NotFound())
    view = await started(api)
    await edit_ada(view)
    dialog = await ask_delete(view)
    api.items, api.total = (), 0
    await click(view, dialog.actions[1])
    assert delete_messages(view) == ["Someone else had already deleted Ada."]
    assert view.name_field.value == ""
    assert view.list_area.controls[0].value == "No contacts yet."


@pytest.mark.parametrize(
    ("failure", "message", "reloaded"),
    [
        (TimedOut(), TIMED_OUT_WRITE, True),
        (
            ConnectionLost(),
            (
                "The connection was lost before the server answered. "
                "Your change may or may not have been made; check the list."
            ),
            True,
        ),
        (Unreachable(), "Could not reach the server.", False),
        (
            UnexpectedResponse(500),
            (
                "Something went wrong on the server. "
                "Your change may or may not have been made; check the list."
            ),
            True,
        ),
    ],
)
async def test_failed_delete_is_reported_over_the_page(failure, message, reloaded):
    api = FakeApi(failure=failure)
    view = await started(api)
    await edit_ada(view)
    dialog = await ask_delete(view)
    api.items = (ADA, BO)
    api.total = 2
    await click(view, dialog.actions[1])
    assert delete_messages(view) == [message]
    assert len(view.list_area.controls) == (2 if reloaded else 1)
    assert view.name_field.value == "Ada L"
    assert not view.notice.visible


async def test_deleting_another_contact_keeps_a_pending_conflict():
    api = FakeApi(items=(ADA, BO), failure=Conflict())
    view = await started(api)
    await edit_ada(view)
    await click(view, view.save_button)
    api.failure = None
    await confirm_delete(view, row=1)
    assert view.notice.value == CHANGED
    assert view.load_current_button.visible
    assert view.name_field.value == "Ada L"


async def test_deleting_the_edited_contact_clears_its_conflict():
    api = FakeApi(failure=Conflict())
    view = await started(api)
    await edit_ada(view)
    await click(view, view.save_button)
    api.failure = None
    await confirm_delete(view)
    assert not view.notice.visible
    assert not view.load_current_button.visible
    assert view.name_field.value == ""


async def test_failed_load_retries():
    api = FakeApi()
    api.list_failure = UnexpectedResponse("secret server text")
    view = await started(api)
    message, retry = view.list_area.controls
    assert message.value == f"Could not load contacts. {UNEXPECTED}"
    api.list_failure = None
    await click(view, retry)
    assert view.list_area.controls[0].title.value == "Ada"


async def test_truncated_list_says_so():
    view = await started(FakeApi(total=201))
    assert view.list_area.controls[0].value == "Showing 1 of 201 contacts."


@pytest.mark.parametrize(
    ("fields", "text"),
    [
        (("name",), "Enter a name of 1 to 200 characters."),
        (("email",), "Enter a valid email address of at most 254 characters, or leave it empty."),
        (("phone",), "Enter a phone number of at most 40 characters, or leave it empty."),
        (
            ("phone", "name"),
            (
                "Enter a name of 1 to 200 characters. "
                "Enter a phone number of at most 40 characters, or leave it empty."
            ),
        ),
        (("secret",), "The server refused these details."),
    ],
)
def test_refused_fields_show_fixed_text(fields, text):
    assert describe(Invalid(fields)) == text
