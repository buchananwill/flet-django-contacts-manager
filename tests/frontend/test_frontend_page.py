"""The page on a real Flet session, with a fake API and a stand-in for the browser.

Flet validates and encodes every update as for a real client, and clicks and typing go through
its event dispatch and property updates. The stand-in applies each update to its own copy of the
page, so what the browser was told can be told apart from what Python holds. Nothing is rendered.
"""

import asyncio

import flet as ft
import msgpack
import pytest
from flet.controls.object_patch import Operation
from flet.messaging.connection import Connection
from flet.messaging.protocol import MessageAction, configure_encode_object_for_msgpack
from flet.messaging.session import Session
from flet.pubsub.pubsub_hub import PubSubHub

from frontend.api import (
    Conflict,
    ConnectionLost,
    Contact,
    ContactDraft,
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
    UNEXPECTED,
    ContactsPage,
    describe,
)

pytestmark = pytest.mark.anyio

TIMED_OUT_WRITE = (
    "The server took too long to answer. Your change may or may not have been made; check the list."
)
ADA = Contact(id=1, name="Ada", email="ada@example.org", phone="111", version=1)
BO = Contact(id=2, name="Bo", email="bo@example.org", phone="222", version=1)
BYRON = Contact(id=1, name="Ada Byron", email="byron@example.org", phone="333", version=2)


def over_the_wire(value):
    packed = msgpack.packb(value, default=configure_encode_object_for_msgpack(ft.BaseControl))
    return msgpack.unpackb(packed, strict_map_key=False)


def nodes(tree):
    if isinstance(tree, dict):
        yield tree
        tree = list(tree.values())
    if isinstance(tree, list):
        for child in tree:
            yield from nodes(child)


def apply_patch(root, patch):
    """Apply one of Flet's patches: a tree of the paths it touches, then the operations."""
    table, *operations = patch
    paths = {}

    def index(node, path):
        paths[node[0]] = path
        for key, child in (node[1] if len(node) > 1 else {}).items():
            index(child, (*path, key))

    def at(number):
        found = root
        for key in paths[number]:
            # An empty list is left out of what is sent, and is added to later.
            found = found[key] if isinstance(found, list) else found.setdefault(key, [])
        return found

    def add(target, key, value):
        if isinstance(target, list):
            target.insert(key, value)
        else:
            target[key] = value

    index(table, ())
    for operation, node, key, *rest in operations:
        match Operation(operation):
            case Operation.Replace:
                at(node)[key] = rest[0]
            case Operation.Add:
                add(at(node), key, rest[0])
            case Operation.Remove:
                del at(node)[key]
            case Operation.Move:
                to_node, to_key = rest
                add(at(to_node), to_key, at(node).pop(key))


class FakeClient(Connection):
    def __init__(self):
        super().__init__()
        self.loop = asyncio.get_running_loop()
        self.pubsubhub = PubSubHub()
        self.session = Session(self)
        self.tree = {}
        self.scrolls = []
        self.crashes = []

    def register(self, page):
        """A browser that opens or comes back is sent the whole page."""
        self.tree = over_the_wire(page)

    def browser(self, control):
        """The browser's copy of a control. A property left at its default may be absent."""
        return next(node for node in nodes(self.tree) if node.get("_i") == control._i)

    def send_message(self, message):
        action, body = over_the_wire([message.action, message.body])
        if action == MessageAction.PATCH_CONTROL.value:
            target = next(node for node in nodes(self.tree) if node.get("_i") == body["id"])
            apply_patch(target, body["patch"])
        elif message.action == MessageAction.SESSION_CRASHED:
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
        self.lists = 0
        # Cleared to hold requests unanswered.
        self.answering = asyncio.Event()
        self.answering.set()
        self.in_progress = 0
        self.most_in_progress = 0

    async def _answer(self):
        self.in_progress += 1
        self.most_in_progress = max(self.most_in_progress, self.in_progress)
        await asyncio.sleep(0)
        await self.answering.wait()
        self.in_progress -= 1

    async def list_contacts(self):
        self.lists += 1
        await self._answer()
        if self.list_failure is not None:
            raise self.list_failure
        return ContactList(tuple(self.items), self.total)

    async def _write(self, *call):
        self.writes.append(call)
        await self._answer()
        if self.failure is not None:
            raise self.failure

    async def create_contact(self, draft):
        await self._write("create", draft)

    async def update_contact(self, contact_id, version, draft):
        await self._write("update", contact_id, version, draft)

    async def delete_contact(self, contact_id):
        await self._write("delete", contact_id)


async def started(api):
    client = FakeClient()
    client.register(client.session.get_page_patch())
    view = ContactsPage(client.session.page, api)
    await view.start()
    assert_usable(view)
    return view


def client_of(view):
    return view._page.session.connection


def send(view, control, event="click"):
    """What the browser sends. Flet drops it if the control could not have raised it."""
    return view._page.session.dispatch_event(control._i, event, None)


def browser(view, control):
    return client_of(view).browser(control)


def assert_usable(view):
    """The browser has been told that the page takes input again, and nothing crashed."""
    assert client_of(view).crashes == []
    assert browser(view, view.root).get("disabled", False) is False


async def click(view, control, event="click"):
    await send(view, control, event)
    assert_usable(view)


def type_into(view, field, text):
    """What the browser does as the user types: show the text, then report it."""
    browser(view, field)["value"] = text
    view._page.session.apply_patch(field._i, {"value": text})
    assert field.value == text


def type_contact(view, name, email="", phone=""):
    type_into(view, view.name_field, name)
    type_into(view, view.email_field, email)
    type_into(view, view.phone_field, phone)


def form(view):
    """The three values the browser shows."""
    fields = (view.name_field, view.email_field, view.phone_field)
    return tuple(browser(view, field).get("value", "") for field in fields)


def names_shown(view):
    listed = browser(view, view.list_area)["controls"]
    return [row["title"]["value"] for row in listed if row["_c"] == "ListTile"]


async def reconnect(view):
    session, client = view._page.session, client_of(view)
    await session.disconnect(60)
    client.register(view._page)
    await session.connect(client)


def row_button(view, row, index):
    return view.list_area.controls[row].trailing.controls[index]


async def edit_ada(view):
    await click(view, row_button(view, 0, 0))
    type_into(view, view.name_field, "Ada L")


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
    assert form(second) == ("", "", "")
    assert second.save_button.content == "Add contact"
    assert first.list_area.controls[0] is not second.list_area.controls[0]


async def test_starting_an_edit_fills_the_form_and_scrolls_to_it():
    view = await started(FakeApi(items=(ADA, BO)))
    await click(view, row_button(view, 1, 0))
    assert form(view) == ("Bo", "bo@example.org", "222")
    assert client_of(view).scrolls == [0]


async def test_each_rows_buttons_are_named_for_its_contact():
    nameless = Contact(id=3, name="Cy", email="", phone="", version=1)
    view = await started(FakeApi(items=(ADA, nameless)))
    rows = browser(view, view.list_area)["controls"]
    buttons = [button for row in rows for button in row["trailing"]["controls"]]
    assert [button["icon"]["semantics_label"] for button in buttons] == [
        "Edit Ada, ada@example.org, 111",
        "Delete Ada, ada@example.org, 111",
        "Edit Cy",
        "Delete Cy",
    ]
    assert all(button["tooltip"]["exclude_from_semantics"] for button in buttons)


async def test_cancel_empties_the_form():
    view = await started(FakeApi())
    await edit_ada(view)
    await click(view, view.cancel_button)
    assert form(view) == ("", "", "")
    assert view.save_button.content == "Add contact"


async def test_enter_in_a_field_saves():
    api = FakeApi()
    view = await started(api)
    type_contact(view, "Cy", "cy@example.org", "333")
    await click(view, view.name_field, "submit")
    assert api.writes == [("create", ContactDraft("Cy", "cy@example.org", "333"))]
    assert form(view) == ("", "", "")


async def test_saving_an_edit_sends_every_field():
    api = FakeApi()
    view = await started(api)
    await click(view, row_button(view, 0, 0))
    type_into(view, view.phone_field, "444")
    await click(view, view.save_button)
    assert api.writes == [("update", 1, 1, ContactDraft("Ada", "ada@example.org", "444"))]


async def test_double_save_sends_once():
    api = FakeApi()
    view = await started(api)
    type_into(view, view.name_field, "Bo")
    # Both are sent before the first has disabled the page.
    await asyncio.gather(send(view, view.save_button), send(view, view.save_button))
    assert api.writes == [("create", ContactDraft("Bo"))]
    assert form(view) == ("", "", "")
    assert_usable(view)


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


async def click_ignored(view, control):
    await send(view, control)
    assert client_of(view).crashes == []


async def test_page_shows_loading_and_takes_no_clicks_until_loaded():
    api = FakeApi()
    api.answering.clear()
    client = FakeClient()
    client.register(client.session.get_page_patch())
    view = ContactsPage(client.session.page, api)
    starting = asyncio.create_task(view.start())
    await asyncio.sleep(0)
    ring, text = browser(view, view.list_area)["controls"]
    assert ring["_c"] == "ProgressRing"
    assert text["value"] == "Loading contacts…"
    assert browser(view, view.root)["disabled"] is True
    await click_ignored(view, view.save_button)
    assert api.writes == []
    api.answering.set()
    await starting
    assert_usable(view)
    assert names_shown(view) == ["Ada"]


@pytest.mark.parametrize("failure", [Invalid(("name",)), RuntimeError("bug")])
async def test_page_is_usable_again_after_a_failed_save(failure):
    api = FakeApi(failure=failure)
    view = await started(api)
    type_into(view, view.name_field, "Cy")
    await send(view, view.save_button)
    assert browser(view, view.root).get("disabled", False) is False
    api.failure = None
    await send(view, view.save_button)
    assert api.writes == [("create", ContactDraft("Cy"))] * 2


async def test_unsent_save_neither_warns_nor_reloads():
    api = FakeApi(failure=Unreachable())
    view = await started(api)
    type_into(view, view.name_field, "Bo")
    api.items, api.total = (ADA, BO), 2
    await click(view, view.save_button)
    assert browser(view, view.notice)["value"] == "Could not reach the server."
    assert form(view) == ("Bo", "", "")
    assert names_shown(view) == ["Ada"]


async def test_refused_save_keeps_typed_values():
    view = await started(FakeApi(failure=Invalid(("name",))))
    await click(view, row_button(view, 0, 0))
    type_contact(view, "Ada L", "l@example.org", "555")
    await click(view, view.save_button)
    assert form(view) == ("Ada L", "l@example.org", "555")
    assert browser(view, view.notice)["value"] == "Enter a name of 1 to 200 characters."
    assert browser(view, view.notice).get("visible", True)
    assert view.save_button.content == "Save"


async def test_conflict_reloads_the_list_and_offers_current_values():
    api = FakeApi(failure=Conflict())
    view = await started(api)
    await edit_ada(view)
    api.items = (BYRON,)
    await click(view, view.save_button)
    assert browser(view, view.notice)["value"] == CHANGED
    assert browser(view, view.load_current_button).get("visible", True)
    assert browser(view, view.load_current_button)["align"]["x"] == -1
    assert form(view) == ("Ada L", "ada@example.org", "111")
    assert names_shown(view) == ["Ada Byron"]

    api.failure = None
    await click(view, view.load_current_button)
    assert form(view) == ("Ada Byron", "byron@example.org", "333")
    assert not view.load_current_button.visible
    await click(view, view.save_button)
    assert api.writes[-1] == (
        "update",
        1,
        2,
        ContactDraft("Ada Byron", "byron@example.org", "333"),
    )


async def test_edit_after_a_conflict_opens_the_new_version():
    api = FakeApi(failure=Conflict())
    view = await started(api)
    await edit_ada(view)
    api.items = (BYRON,)
    await click(view, view.save_button)
    api.failure = None
    await click(view, row_button(view, 0, 0))
    await click(view, view.save_button)
    assert api.writes[-1][:3] == ("update", 1, 2)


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
    assert browser(view, view.notice)["value"] == notice
    assert view.save_button.content == button
    assert form(view) == ("Ada L", "ada@example.org", "111")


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
    assert browser(view, view.notice)["value"] == DELETED_ON_SAVE
    assert form(view) == ("Ada L", "ada@example.org", "111")
    api.failure = None
    await click(view, view.save_button)
    assert api.writes[-1] == ("create", ContactDraft("Ada L", "ada@example.org", "111"))


@pytest.mark.parametrize("failure", [TimedOut(), ConnectionLost(), UnexpectedResponse(500)])
async def test_unanswered_create_warns_reloads_and_keeps_typed_values(failure):
    api = FakeApi(failure=failure)
    view = await started(api)
    type_into(view, view.name_field, "Bo")
    api.items, api.total = (ADA, BO), 2
    await click(view, view.save_button)
    assert view.notice.value.endswith("may or may not have been made; check the list.")
    assert form(view) == ("Bo", "", "")
    assert names_shown(view) == ["Ada", "Bo"]


async def test_conflict_after_an_unanswered_update_does_not_say_who_changed_it():
    api = FakeApi(failure=TimedOut())
    view = await started(api)
    await edit_ada(view)
    await click(view, view.save_button)
    api.items = (Contact(id=1, name="Ada L", email="ada@example.org", phone="111", version=2),)
    api.failure = Conflict()
    await click(view, view.save_button)
    assert view.notice.value == "This contact has changed since it was opened."
    assert view.load_current_button.visible
    assert api.writes[-1][:3] == ("update", 1, 1)


async def test_delete_of_deleted_contact_says_so_and_clears_its_form():
    api = FakeApi(failure=NotFound())
    view = await started(api)
    await edit_ada(view)
    dialog = await ask_delete(view)
    api.items, api.total = (), 0
    await click(view, dialog.actions[1])
    assert delete_messages(view) == ["Ada has already been deleted."]
    assert form(view) == ("", "", "")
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
    assert names_shown(view) == (["Ada", "Bo"] if reloaded else ["Ada"])
    assert form(view) == ("Ada L", "ada@example.org", "111")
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


async def test_failed_load_retries_and_shows_loading_again():
    api = FakeApi()
    api.list_failure = UnexpectedResponse("secret server text")
    view = await started(api)
    message, retry = view.list_area.controls
    assert message.value == f"Could not load contacts. {UNEXPECTED}"
    api.list_failure = None
    api.answering.clear()
    retrying = asyncio.create_task(send(view, retry))
    await asyncio.sleep(0)
    assert browser(view, view.list_area)["controls"][0]["_c"] == "ProgressRing"
    api.answering.set()
    await retrying
    assert_usable(view)
    assert names_shown(view) == ["Ada"]


async def test_reconnect_reloads_the_list_and_keeps_what_was_typed():
    api = FakeApi()
    view = await started(api)
    await click(view, row_button(view, 0, 0))
    type_contact(view, "Ada L", "l@example.org", "555")
    api.items, api.total = (ADA, BO), 2
    await reconnect(view)
    assert_usable(view)
    assert names_shown(view) == ["Ada", "Bo"]
    assert form(view) == ("Ada L", "l@example.org", "555")
    assert view.save_button.content == "Save"
    assert api.lists == 2


async def test_rows_stay_on_screen_while_new_ones_load():
    api = FakeApi()
    view = await started(api)
    api.answering.clear()
    reconnecting = asyncio.create_task(reconnect(view))
    while api.lists < 2:
        await asyncio.sleep(0)
    assert names_shown(view) == ["Ada"]
    assert [row["_c"] for row in browser(view, view.list_area)["controls"]] == ["ListTile"]
    api.items = (BYRON,)
    api.answering.set()
    await reconnecting
    assert_usable(view)
    assert names_shown(view) == ["Ada Byron"]


async def test_reconnect_during_a_save_reloads_after_it():
    # A refused save does not reload by itself.
    api = FakeApi(failure=Invalid(("name",)))
    view = await started(api)
    type_into(view, view.name_field, "Cy")
    api.answering.clear()
    saving = asyncio.create_task(send(view, view.save_button))
    await asyncio.sleep(0)
    await reconnect(view)
    assert api.lists == 1
    api.items, api.total = (ADA, BO), 2
    api.answering.set()
    await saving
    assert_usable(view)
    assert api.lists == 2
    assert api.most_in_progress == 1
    assert names_shown(view) == ["Ada", "Bo"]
    assert form(view) == ("Cy", "", "")


async def test_reconnect_during_a_load_loads_again_after_it():
    api = FakeApi()
    view = await started(api)
    api.answering.clear()
    first = asyncio.create_task(reconnect(view))
    while api.lists < 2:
        await asyncio.sleep(0)
    await reconnect(view)
    assert api.lists == 2
    api.answering.set()
    await first
    assert_usable(view)
    assert api.lists == 3
    assert api.most_in_progress == 1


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
