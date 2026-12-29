"""The page on a real Flet session, with a fake API and a stand-in for the browser.

Flet validates and encodes every update as for a real client, and clicks and typing go through
its event dispatch and property updates. The stand-in applies each update to its own copy of the
page, so what the browser was told can be told apart from what Python holds. Nothing is rendered.
"""

import asyncio

import flet as ft
import msgpack
import pytest
from flet.controls.context import _context_page
from flet.controls.object_patch import Operation
from flet.messaging.connection import Connection
from flet.messaging.protocol import MessageAction, configure_encode_object_for_msgpack
from flet.messaging.session import Session
from flet.pubsub.pubsub_hub import PubSubHub

from frontend import theme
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

DESKTOP, PHONE = 1280, 390
WAIT_SECONDS = 2

NEW_ID = 99
TIMED_OUT_WRITE = (
    "The server took too long to answer. Your change may or may not have been made; check the list."
)
ADA = Contact(id=1, name="Ada", email="ada@example.org", phone="111", version=1)
BO = Contact(id=2, name="Bo", email="bo@example.org", phone="222", version=1)
BYRON = Contact(id=1, name="Ada Byron", email="byron@example.org", phone="333", version=2)


@pytest.fixture(autouse=True)
def no_waiting_for_motion(monkeypatch):
    monkeypatch.setattr(theme, "ENTRANCE_DELAY_SECONDS", 0)
    monkeypatch.setattr(theme, "SLIDE_SECONDS", 0)
    monkeypatch.setattr(theme, "DRAWN_SECONDS", 0)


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
            if key == "controls" and "_c" in found:
                # An empty list of children is left out of what is sent, and is added to later.
                found.setdefault(key, [])
            found = found[key]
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
        # Flet sets this around a session's start and each of its events.
        _context_page.set(self.session.page)
        self.tree = {}
        self.scrolls = []
        self.focused = []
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
            match call.name:
                case "scroll_to":
                    self.scrolls.append((call.control_id, call.args["offset"]))
                case "focus":
                    self.focused.append(call.control_id)
                case name:
                    raise AssertionError(name)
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
        # Every wait in these tests ends, so that a missing request or answer is a failure.
        async with asyncio.timeout(WAIT_SECONDS):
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
        return Contact(NEW_ID, draft.name, draft.email, draft.phone, version=1)

    async def update_contact(self, contact_id, version, draft):
        await self._write("update", contact_id, version, draft)
        return Contact(contact_id, draft.name, draft.email, draft.phone, version + 1)

    async def delete_contact(self, contact_id):
        await self._write("delete", contact_id)


async def started(api, width=DESKTOP, height=800):
    client = FakeClient()
    client.session.page.width, client.session.page.height = width, height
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


def way_to(tree, control):
    """The nodes from the top of the browser's page down to its copy of a control."""
    if isinstance(tree, dict) and tree.get("_i") == control._i:
        return [tree]
    children = tree.values() if isinstance(tree, dict) else tree if isinstance(tree, list) else ()
    for child in children:
        if way := way_to(child, control):
            return [tree, *way]
    return []


def takes_input(view, control):
    """Whether the browser holds the control, shows it, and lets the user reach it."""
    way = [node for node in way_to(client_of(view).tree, control) if isinstance(node, dict)]
    return bool(way) and all(
        node.get("visible", True) and not node.get("disabled", False) for node in way
    )


async def click(view, control, event="click"):
    assert takes_input(view, control)
    await send(view, control, event)
    assert_usable(view)


def type_into(view, field, text):
    """What the browser does as the user types: show the text, then report it."""
    browser(view, field)["value"] = text
    view._page.session.apply_patch(field._i, {"value": text})
    assert field.value == text


def type_contact(view, name, email="", phone=""):
    type_into(view, view.form.name_field, name)
    type_into(view, view.form.email_field, email)
    type_into(view, view.form.phone_field, phone)


def form(view):
    """The three values the browser shows."""
    fields = (view.form.name_field, view.form.email_field, view.form.phone_field)
    return tuple(browser(view, field).get("value", "") for field in fields)


async def new_contact(view):
    await click(view, view.new_button)


def shown(view):
    """What the browser shows in place of the list, or the list itself."""
    return [node for node in nodes(browser(view, view.list_area)["content"]) if "_c" in node]


def texts_in(tree):
    return [node["value"] for node in nodes(tree) if node.get("_c") == "Text" and node.get("value")]


def texts_shown(view):
    return texts_in(browser(view, view.list_area)["content"])


def shown_of(view, kind):
    return [node for node in shown(view) if node["_c"] == kind]


def tiles_shown(view):
    return [node for node in shown(view) if node.get("key")]


def names_shown(view):
    """The contacts' names in the pages beside the panel, where a tile starts with its name."""
    return [texts_in(tile)[0] for tile in tiles_shown(view)]


def is_open(view):
    """Whether the browser shows the form, and lets the user reach it."""
    place, sheet = browser(view, view._sheet_place), browser(view, view._sheet)
    in_view = all(place["offset"].get(axis, 0) == 0 for axis in "xy")
    assert in_view is not sheet.get("disabled", False)
    assert in_view is not sheet.get("exclude_semantics", False)
    return in_view


def controls_in(control):
    yield control
    content = getattr(control, "content", None)
    children = [content] if isinstance(content, ft.Control) else getattr(control, "controls", [])
    for child in children:
        yield from controls_in(child)


async def reconnect(view):
    session, client = view._page.session, client_of(view)
    await session.disconnect(60)
    client.register(view._page)
    await session.connect(client)


def row_button(view, row, index):
    tile = [tile for tile in view.pages.controls if tile.key][row]
    return [control for control in controls_in(tile) if isinstance(control, ft.IconButton)][index]


def resize(view, width, height=800):
    view._page.width, view._page.height = width, height
    view._resized()


async def edit_ada(view):
    await click(view, row_button(view, 0, 0))
    type_into(view, view.form.name_field, "Ada L")


def dialogs(view, kind):
    """The dialogs or messages that the browser is showing."""
    return [
        dialog
        for dialog in view._page._dialogs.controls
        if isinstance(dialog, kind) and browser(view, dialog).get("open", False)
    ]


async def ask_delete(view, row=0):
    await click(view, row_button(view, row, 1))
    [dialog] = dialogs(view, ft.AlertDialog)
    return dialog


async def confirm_delete(view, row=0):
    dialog = await ask_delete(view, row)
    await click(view, dialog.actions[1])


def retry_button(view):
    [button] = [c for c in controls_in(view.list_area) if isinstance(c, ft.FilledButton)]
    return button


def messages(view):
    return [text for bar in dialogs(view, ft.SnackBar) for text in texts_in(browser(view, bar))]


async def test_sessions_do_not_share_form_or_list():
    api = FakeApi()
    first, second = await started(api), await started(api)
    await edit_ada(first)
    assert form(second) == ("", "", "")
    assert second.form.save_button.content == "Add contact"
    assert is_open(first)
    assert not is_open(second)
    assert first.pages.controls[1] is not second.pages.controls[1]


async def until(condition):
    async with asyncio.timeout(WAIT_SECONDS):
        while not condition():
            await asyncio.sleep(0)


@pytest.mark.parametrize("width", [DESKTOP, PHONE])
async def test_starting_an_edit_fills_the_form_and_brings_it_into_view(width):
    view = await started(FakeApi(items=(ADA, BO)), width)
    assert not is_open(view)
    await click(view, row_button(view, 1, 0))
    assert form(view) == ("Bo", "bo@example.org", "222")
    assert is_open(view)
    await until(lambda: client_of(view).focused == [view.form.name_field._i])
    # The list is covered on a phone, and beside the form on a desktop.
    covered = browser(view, view._directory)
    assert covered.get("disabled", False) is (width == PHONE)
    assert covered.get("exclude_semantics", False) is (width == PHONE)


async def test_the_contacts_stay_open_to_the_keyboard_beside_the_form():
    view = await started(FakeApi(items=(ADA, BO)))
    assert len(shown_of(view, "IconButton")) == 4
    await new_contact(view)
    assert len(shown_of(view, "IconButton")) == 4
    for button in (view.edge, row_button(view, 1, 0), view.form.name_field):
        assert takes_input(view, button)
    assert not takes_input(view, view.new_button)


@pytest.mark.parametrize("width", [DESKTOP, PHONE])
async def test_saved_contact_is_named_marked_and_scrolled_to(width):
    items = tuple(Contact(i, f"Ada {i:02}", "", "", 1) for i in range(1, 41))
    api = FakeApi(items=items)
    view = await started(api, width)
    await new_contact(view)
    type_contact(view, "Zed")
    api.items = (*items, Contact(NEW_ID, "Zed", "", "", 1))
    await click(view, view.form.save_button)
    assert not is_open(view)
    assert messages(view) == ["Zed is saved."]
    texts = [text for text in shown_of(view, "Text") if text.get("value")]
    inks = {text["value"]: text["style"]["color"] for text in texts}
    assert (inks["Zed"], inks["Ada 01"]) == (theme.cloth_of("Z").text, theme.PAPER.text)
    await until(lambda: client_of(view).scrolls)
    [(scrolled, offset)] = client_of(view).scrolls
    assert scrolled == view.pages._i
    layout = view._layout
    rows = -(-len(view.pages.controls) // layout.columns)
    assert offset == rows * layout.tile_height - layout.page_height


async def test_contacts_are_filed_under_their_letters():
    names = ("7 Oaks", "Ada", "Édith", "Eve")
    view = await started(
        FakeApi(items=tuple(Contact(i, name, "", "", 1) for i, name in enumerate(names, 1)))
    )
    assert texts_shown(view) == ["#", "7 Oaks", "A", "Ada", "E", "Édith", "Eve"]


async def test_changing_the_window_keeps_the_form_and_what_was_typed():
    view = await started(FakeApi())
    await edit_ada(view)
    resize(view, PHONE)
    assert is_open(view)
    assert form(view) == ("Ada L", "ada@example.org", "111")
    # On a phone the letter is on the first tile of its group, not on a plate of its own.
    assert [texts_in(tile) for tile in tiles_shown(view)] == [
        ["A", "Ada", "ada@example.org", "111"]
    ]
    assert len(view.pages.controls) == 1


async def test_each_rows_buttons_are_named_for_its_contact():
    nameless = Contact(id=3, name="Cy", email="", phone="", version=1)
    view = await started(FakeApi(items=(ADA, nameless)))
    buttons = shown_of(view, "IconButton")
    assert [button["icon"]["semantics_label"] for button in buttons] == [
        "Edit Ada, ada@example.org, 111",
        "Delete Ada, ada@example.org, 111",
        "Edit Cy",
        "Delete Cy",
    ]
    assert all(button["tooltip"]["exclude_from_semantics"] for button in buttons)
    assert all(button["width"] >= 44 and button["height"] >= 44 for button in buttons)


async def test_cancel_empties_the_form():
    view = await started(FakeApi())
    await edit_ada(view)
    await click(view, view.form.cancel_button)
    assert form(view) == ("", "", "")
    assert view.form.save_button.content == "Add contact"


async def test_enter_in_a_field_saves():
    api = FakeApi()
    view = await started(api)
    await new_contact(view)
    type_contact(view, "Cy", "cy@example.org", "333")
    await click(view, view.form.name_field, "submit")
    assert api.writes == [("create", ContactDraft("Cy", "cy@example.org", "333"))]
    assert form(view) == ("", "", "")


async def test_saving_an_edit_sends_every_field():
    api = FakeApi()
    view = await started(api)
    await click(view, row_button(view, 0, 0))
    type_into(view, view.form.phone_field, "444")
    await click(view, view.form.save_button)
    assert api.writes == [("update", 1, 1, ContactDraft("Ada", "ada@example.org", "444"))]


async def test_double_save_sends_once():
    api = FakeApi()
    view = await started(api)
    await new_contact(view)
    type_into(view, view.form.name_field, "Bo")
    # Both are sent before the first has disabled the page.
    await asyncio.gather(send(view, view.form.save_button), send(view, view.form.save_button))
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
    assert "ProgressRing" in [node["_c"] for node in shown(view)]
    assert texts_shown(view) == ["Loading contacts…"]
    assert browser(view, view.root)["disabled"] is True
    await click_ignored(view, view.new_button)
    assert not is_open(view)
    api.answering.set()
    await starting
    assert_usable(view)
    assert names_shown(view) == ["Ada"]


@pytest.mark.parametrize("failure", [Invalid(("name",)), RuntimeError("bug")])
async def test_page_is_usable_again_after_a_failed_save(failure):
    api = FakeApi(failure=failure)
    view = await started(api)
    await new_contact(view)
    type_into(view, view.form.name_field, "Cy")
    await send(view, view.form.save_button)
    assert browser(view, view.root).get("disabled", False) is False
    api.failure = None
    await send(view, view.form.save_button)
    assert api.writes == [("create", ContactDraft("Cy"))] * 2


async def test_unsent_save_neither_warns_nor_reloads():
    api = FakeApi(failure=Unreachable())
    view = await started(api)
    await new_contact(view)
    type_into(view, view.form.name_field, "Bo")
    api.items, api.total = (ADA, BO), 2
    await click(view, view.form.save_button)
    assert browser(view, view.form.notice)["value"] == "Could not reach the server."
    assert form(view) == ("Bo", "", "")
    assert names_shown(view) == ["Ada"]


async def test_refused_save_keeps_typed_values():
    view = await started(FakeApi(failure=Invalid(("name",))))
    await click(view, row_button(view, 0, 0))
    type_contact(view, "Ada L", "l@example.org", "555")
    await click(view, view.form.save_button)
    assert form(view) == ("Ada L", "l@example.org", "555")
    assert browser(view, view.form.notice)["value"] == "Enter a name of 1 to 200 characters."
    assert browser(view, view.form.notice_area).get("visible", True)
    assert is_open(view)
    assert view.form.save_button.content == "Save"


async def test_conflict_reloads_the_list_and_offers_current_values():
    api = FakeApi(failure=Conflict())
    view = await started(api)
    await edit_ada(view)
    api.items = (BYRON,)
    await click(view, view.form.save_button)
    assert browser(view, view.form.notice)["value"] == CHANGED
    assert browser(view, view.form.load_current_button).get("visible", True)
    assert form(view) == ("Ada L", "ada@example.org", "111")
    assert names_shown(view) == ["Ada Byron"]

    api.failure = None
    await click(view, view.form.load_current_button)
    assert form(view) == ("Ada Byron", "byron@example.org", "333")
    assert not view.form.load_current_button.visible
    await click(view, view.form.save_button)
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
    await click(view, view.form.save_button)
    api.failure = None
    await click(view, row_button(view, 0, 0))
    await click(view, view.form.save_button)
    assert api.writes[-1][:3] == ("update", 1, 2)


@pytest.mark.parametrize(
    ("total", "notice", "button"),
    [(0, DELETED_ON_SAVE, "Add contact"), (201, NOT_SHOWN, "Save")],
)
async def test_load_current_of_a_contact_not_listed(total, notice, button):
    api = FakeApi(failure=Conflict())
    view = await started(api)
    await edit_ada(view)
    await click(view, view.form.save_button)
    api.items, api.total = (), total
    await click(view, view.form.load_current_button)
    assert browser(view, view.form.notice)["value"] == notice
    assert view.form.save_button.content == button
    assert form(view) == ("Ada L", "ada@example.org", "111")


async def test_failed_load_current_keeps_the_offer():
    api = FakeApi(failure=Conflict())
    view = await started(api)
    await edit_ada(view)
    await click(view, view.form.save_button)
    api.list_failure = Unreachable()
    await click(view, view.form.load_current_button)
    assert view.form.notice.value == CHANGED
    assert view.form.load_current_button.visible
    assert view.form.name_field.value == "Ada L"
    assert retry_button(view).content == "Retry"


async def test_save_of_deleted_contact_becomes_a_new_contact():
    api = FakeApi(failure=NotFound())
    view = await started(api)
    await edit_ada(view)
    api.items, api.total = (), 0
    await click(view, view.form.save_button)
    assert browser(view, view.form.notice)["value"] == DELETED_ON_SAVE
    assert form(view) == ("Ada L", "ada@example.org", "111")
    api.failure = None
    await click(view, view.form.save_button)
    assert api.writes[-1] == ("create", ContactDraft("Ada L", "ada@example.org", "111"))


@pytest.mark.parametrize("failure", [TimedOut(), ConnectionLost(), UnexpectedResponse(500)])
async def test_unanswered_create_warns_reloads_and_keeps_typed_values(failure):
    api = FakeApi(failure=failure)
    view = await started(api)
    await new_contact(view)
    type_into(view, view.form.name_field, "Bo")
    api.items, api.total = (ADA, BO), 2
    await click(view, view.form.save_button)
    assert view.form.notice.value.endswith("may or may not have been made; check the list.")
    assert form(view) == ("Bo", "", "")
    assert names_shown(view) == ["Ada", "Bo"]


async def test_conflict_after_an_unanswered_update_does_not_say_who_changed_it():
    api = FakeApi(failure=TimedOut())
    view = await started(api)
    await edit_ada(view)
    await click(view, view.form.save_button)
    api.items = (Contact(id=1, name="Ada L", email="ada@example.org", phone="111", version=2),)
    api.failure = Conflict()
    await click(view, view.form.save_button)
    assert view.form.notice.value == "This contact has changed since it was opened."
    assert view.form.load_current_button.visible
    assert api.writes[-1][:3] == ("update", 1, 1)


async def test_delete_of_deleted_contact_says_so_and_clears_its_form():
    api = FakeApi(failure=NotFound())
    view = await started(api)
    await edit_ada(view)
    dialog = await ask_delete(view)
    api.items, api.total = (), 0
    await click(view, dialog.actions[1])
    assert messages(view) == ["Ada has already been deleted."]
    assert form(view) == ("", "", "")
    assert texts_shown(view)[0] == "No contacts yet."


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
    assert messages(view) == [message]
    assert names_shown(view) == (["Ada", "Bo"] if reloaded else ["Ada"])
    assert form(view) == ("Ada L", "ada@example.org", "111")
    assert not view.form.notice_area.visible


async def test_deleting_another_contact_keeps_a_pending_conflict():
    api = FakeApi(items=(ADA, BO), failure=Conflict())
    view = await started(api)
    await edit_ada(view)
    await click(view, view.form.save_button)
    api.failure = None
    await confirm_delete(view, row=1)
    assert view.form.notice.value == CHANGED
    assert view.form.load_current_button.visible
    assert view.form.name_field.value == "Ada L"


async def test_deleting_the_edited_contact_clears_its_conflict():
    api = FakeApi(failure=Conflict())
    view = await started(api)
    await edit_ada(view)
    await click(view, view.form.save_button)
    api.failure = None
    await confirm_delete(view)
    assert not view.form.notice_area.visible
    assert not view.form.load_current_button.visible
    assert view.form.name_field.value == ""


async def test_failed_load_retries_and_shows_loading_again():
    api = FakeApi()
    api.list_failure = UnexpectedResponse("secret server text")
    view = await started(api)
    assert texts_shown(view) == ["Could not load contacts.", UNEXPECTED]
    retry = retry_button(view)
    api.list_failure = None
    api.answering.clear()
    retrying = asyncio.create_task(send(view, retry))
    await asyncio.sleep(0)
    assert "ProgressRing" in [node["_c"] for node in shown(view)]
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
    assert is_open(view)
    assert view.form.save_button.content == "Save"
    assert api.lists == 2


async def test_reconnect_with_a_dialog_open_locks_its_delete_until_the_reload_ends():
    api = FakeApi()
    view = await started(api)
    dialog = await ask_delete(view)
    cancel, confirm = dialog.actions
    api.answering.clear()
    reconnecting = asyncio.create_task(reconnect(view))
    await until(lambda: api.lists == 2)
    assert browser(view, confirm)["disabled"] is True
    assert browser(view, cancel).get("disabled", False) is False
    await click_ignored(view, confirm)
    assert api.writes == []
    api.answering.set()
    await reconnecting
    assert_usable(view)
    assert dialog.open
    assert browser(view, confirm).get("disabled", False) is False
    await click(view, confirm)
    assert api.writes == [("delete", 1)]


async def test_rows_stay_on_screen_while_new_ones_load():
    api = FakeApi()
    view = await started(api)
    api.answering.clear()
    reconnecting = asyncio.create_task(reconnect(view))
    await until(lambda: api.lists == 2)
    assert names_shown(view) == ["Ada"]
    assert "ProgressRing" not in [node["_c"] for node in shown(view)]
    api.items = (BYRON,)
    api.answering.set()
    await reconnecting
    assert_usable(view)
    assert names_shown(view) == ["Ada Byron"]


async def test_reconnect_during_a_save_reloads_after_it():
    # A refused save does not reload by itself.
    api = FakeApi(failure=Invalid(("name",)))
    view = await started(api)
    await new_contact(view)
    type_into(view, view.form.name_field, "Cy")
    api.answering.clear()
    saving = asyncio.create_task(send(view, view.form.save_button))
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
    await until(lambda: api.lists == 2)
    await reconnect(view)
    assert api.lists == 2
    api.answering.set()
    await first
    assert_usable(view)
    assert api.lists == 3
    assert api.most_in_progress == 1


@pytest.mark.parametrize("width", [DESKTOP, PHONE])
async def test_truncated_list_says_so(width):
    view = await started(FakeApi(total=201), width)
    assert browser(view, view.truncated)["value"] == "Showing 1 of 201 contacts."
    assert browser(view, view.truncated).get("visible", True)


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


async def test_each_row_shows_its_email_and_phone():
    view = await started(FakeApi(items=(ADA, Contact(3, "Cy", "", "", 1))))
    ada, cy = tiles_shown(view)
    assert texts_in(ada) == ["Ada", "ada@example.org", "111"]
    assert texts_in(cy) == ["Cy"]


def copy_targets(view):
    return [
        control
        for tile in view.pages.controls
        for control in controls_in(tile)
        if isinstance(control, ft.Container) and control.action
    ]


@pytest.mark.parametrize("width", [DESKTOP, PHONE])
async def test_an_email_or_phone_is_copied_by_the_browser_and_said_to_be(width):
    view = await started(FakeApi(items=(ADA, Contact(3, "Cy", "", "", 1))), width)
    # A contact with neither has nothing to press.
    email, phone = copy_targets(view)
    for target, value in ((email, "ada@example.org"), (phone, "111")):
        action = browser(view, target)["action"]
        assert (action["method"], action["args"]) == ("set", {"data": value})
        [text] = [node for node in nodes(browser(view, target)) if node.get("_c") == "Text"]
        assert text["semantics_label"] == f"Copy {value}"
        await click(view, target)
        # The second replaces the first, which would otherwise hold it back.
        assert messages(view) == [f"Copied {value}"]


async def test_the_prompt_and_message_of_a_delete_reach_the_browser():
    view = await started(FakeApi())
    dialog = await ask_delete(view)
    assert set(texts_in(browser(view, dialog))) == {"Delete Ada?", "This cannot be undone."}
    await click(view, dialog.actions[1])
    assert dialogs(view, ft.AlertDialog) == []
    assert messages(view) == ["Ada is deleted."]


async def test_retry_after_a_listed_page_fails_shows_loading_then_the_list():
    api = FakeApi()
    view = await started(api)
    api.list_failure = Unreachable()
    await reconnect(view)
    assert texts_shown(view) == ["Could not load contacts.", "Could not reach the server."]
    api.list_failure = None
    api.answering.clear()
    retrying = asyncio.create_task(send(view, retry_button(view)))
    await until(lambda: api.lists == 3)
    assert texts_shown(view) == ["Loading contacts…"]
    api.answering.set()
    await retrying
    assert_usable(view)
    assert names_shown(view) == ["Ada"]


async def test_contacts_can_leave_the_page_and_come_back():
    api = FakeApi()
    view = await started(api)
    await confirm_delete(view)
    api.items, api.total = (), 0
    await reconnect(view)
    assert texts_shown(view)[0] == "No contacts yet."
    api.items, api.total = (ADA, BO), 2
    await reconnect(view)
    assert_usable(view)
    assert names_shown(view) == ["Ada", "Bo"]
    await click(view, row_button(view, 0, 0))
    assert form(view) == ("Ada", "ada@example.org", "111")


async def test_a_reconnect_is_served_even_when_the_request_before_it_crashes():
    api = FakeApi(failure=RuntimeError("bug"))
    view = await started(api)
    await new_contact(view)
    type_into(view, view.form.name_field, "Cy")
    api.answering.clear()
    saving = asyncio.create_task(send(view, view.form.save_button))
    await until(lambda: api.writes)
    await reconnect(view)
    api.items, api.total = (ADA, BO), 2
    api.answering.set()
    await saving
    assert api.lists == 2
    assert names_shown(view) == ["Ada", "Bo"]
    assert takes_input(view, view.form.save_button)


async def test_the_caret_goes_to_the_end_of_the_name_on_every_edit(monkeypatch):
    carets = []
    apply = FakeClient.send_message

    def watch(self, message):
        apply(self, message)
        for node in nodes(self.tree):
            if node.get("label") == "Name" and node.get("selection"):
                carets.append(node["selection"]["base_offset"])

    monkeypatch.setattr(FakeClient, "send_message", watch)
    view = await started(FakeApi())
    for edit in (1, 2):
        await click(view, row_button(view, 0, 0))
        await until(lambda edit=edit: len(carets) == edit)
        # Kept, it would move the caret back whenever the browser redraws the field.
        await until(lambda: not browser(view, view.form.name_field).get("selection"))
        await click(view, view.form.cancel_button)
    assert carets == [3, 3]


async def test_opening_the_form_does_not_take_focus_from_a_field_the_user_chose(monkeypatch):
    monkeypatch.setattr(theme, "SLIDE_SECONDS", 0.05)
    view = await started(FakeApi())
    await new_contact(view)
    await send(view, view.form.email_field, "focus")
    await asyncio.sleep(0.1)
    assert client_of(view).focused == []


async def close_by_cancel(view):
    await edit_ada(view)
    await click(view, view.form.cancel_button)


async def close_by_save(view):
    await edit_ada(view)
    await click(view, view.form.save_button)


async def close_by_delete(view):
    await edit_ada(view)
    await confirm_delete(view)


@pytest.mark.parametrize("close", [close_by_cancel, close_by_save, close_by_delete, confirm_delete])
async def test_focus_goes_to_new_contact_when_its_control_goes_away(close):
    view = await started(FakeApi())
    await close(view)
    assert not is_open(view)
    await until(lambda: client_of(view).focused[-1:] == [view.new_button._i])
    assert takes_input(view, view.new_button)


MANY = tuple(Contact(i, f"Ada {i:02}", "", "", 1) for i in range(1, 41))


@pytest.mark.parametrize(("pixels", "scrolls"), [(0, 0), (2000, 1)])
async def test_a_saved_contact_that_kept_its_place_is_scrolled_to_only_when_out_of_view(
    pixels, scrolls
):
    view = await started(FakeApi(items=MANY))
    await click(view, row_button(view, 0, 0))
    view._pages_scrolled(
        ft.OnScrollEvent(
            "scroll",
            view.pages,
            event_type=ft.ScrollType.END,
            pixels=pixels,
            min_scroll_extent=0,
            max_scroll_extent=2200,
            viewport_dimension=800,
        )
    )
    await click(view, view.form.save_button)
    await asyncio.sleep(0.01)
    assert len(client_of(view).scrolls) == scrolls


async def test_only_the_tiles_whose_mark_changes_are_drawn_again():
    view = await started(FakeApi(items=MANY))
    before = list(view.pages.controls)
    await click(view, row_button(view, 0, 0))
    changed = [new is not old for new, old in zip(view.pages.controls, before, strict=True)]
    assert changed == [False, True, *[False] * 39]


async def test_a_change_of_height_alone_redraws_no_contact():
    view = await started(FakeApi(items=MANY), PHONE)
    before = list(view.pages.controls)
    resize(view, PHONE, 700)
    assert all(new is old for new, old in zip(view.pages.controls, before, strict=True))
    assert view._layout.page_height == 700 - theme.COMPACT_MASTHEAD_HEIGHT


async def test_resizing_beside_the_pages_redraws_only_the_letters():
    view = await started(FakeApi(items=(ADA, BO)))
    plate, ada, *_ = view.pages.controls
    resize(view, 1100, 700)
    assert view.pages.controls[0] is not plate
    assert view.pages.controls[1] is ada


def statement_size(view):
    return shown_of(view, "Text")[0]["style"]["size"]


async def test_a_failed_page_is_drawn_again_for_a_phone_and_can_still_retry():
    api = FakeApi()
    api.list_failure = Unreachable()
    view = await started(api)
    assert statement_size(view) == theme.STATEMENT_SIZE
    resize(view, PHONE)
    assert statement_size(view) == theme.COMPACT_STATEMENT_SIZE
    api.list_failure = None
    await click(view, retry_button(view))
    assert [texts_in(tile)[:2] for tile in tiles_shown(view)] == [["A", "Ada"]]


async def test_a_loading_page_is_drawn_again_for_a_phone():
    api = FakeApi()
    api.answering.clear()
    client = FakeClient()
    client.session.page.width, client.session.page.height = DESKTOP, 800
    client.register(client.session.get_page_patch())
    view = ContactsPage(client.session.page, api)
    starting = asyncio.create_task(view.start())
    await until(lambda: api.lists == 1)
    resize(view, PHONE)
    assert texts_shown(view) == ["Loading contacts…"]
    assert statement_size(view) == theme.COMPACT_STATEMENT_SIZE
    api.answering.set()
    await starting
    assert_usable(view)


async def test_resizing_with_a_dialog_open_keeps_it_answerable():
    api = FakeApi()
    view = await started(api)
    dialog = await ask_delete(view)
    resize(view, PHONE)
    assert dialogs(view, ft.AlertDialog) == [dialog]
    await click(view, dialog.actions[1])
    assert api.writes == [("delete", 1)]


async def test_a_message_is_moved_when_the_window_narrows_to_a_phone():
    view = await started(FakeApi())
    await confirm_delete(view)
    [bar] = dialogs(view, ft.SnackBar)
    assert browser(view, bar)["margin"]["left"] > PHONE / 2
    resize(view, PHONE)
    # The browser does not move a message that is showing, so another takes its place.
    [moved] = dialogs(view, ft.SnackBar)
    assert moved is not bar
    assert browser(view, moved)["margin"]["left"] == theme.GAP
    assert messages(view) == ["Ada is deleted."]


@pytest.mark.parametrize(
    ("items", "label"), [((), "0 contacts"), ((ADA,), "1 contact"), ((ADA, BO), "2 contacts")]
)
async def test_the_total_is_named_for_a_screen_reader(items, label):
    view = await started(FakeApi(items=items))
    assert browser(view, view.count)["semantics_label"] == label


async def test_no_total_is_shown_while_there_is_no_list():
    api = FakeApi()
    api.list_failure = Unreachable()
    view = await started(api)
    assert browser(view, view.count)["visible"] is False


async def test_the_page_reads_from_its_heading_to_its_contacts():
    view = await started(FakeApi())
    parts = [part["_i"] for part in browser(view, view.root)["controls"]]
    assert parts[:2] == [view._masthead_place._i, view._directory_place._i]
    assert browser(view, view._masthead)["container"] is True
    assert browser(view, view._directory)["container"] is True


async def test_the_way_to_the_contacts_returns_to_the_first():
    view = await started(FakeApi(items=MANY))
    await click(view, view.edge)
    assert client_of(view).scrolls == [(view.pages._i, 0)]
