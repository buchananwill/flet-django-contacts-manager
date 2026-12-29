"""The contacts page. One ContactsPage is built per browser session and owns all of its state."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import replace
from functools import partial

import flet as ft

from frontend import theme
from frontend.api import (
    ApiError,
    Conflict,
    ConnectionLost,
    Contact,
    ContactList,
    ContactsApi,
    Invalid,
    NotFound,
    OutcomeUnknown,
    TimedOut,
    Unreachable,
)
from frontend.contact_form import ContactForm
from frontend.contacts_view import (
    contact_tile,
    delete_dialog,
    empty_pages,
    letter_plate,
    masthead,
    message_bar,
    message_margin,
    statement,
)
from frontend.filing import Place, places_of
from frontend.layout import count_size, layout_for

TIMED_OUT = "The server took too long to answer."
CONNECTION_LOST = "The connection was lost before the server answered."
MAY_HAVE_BEEN_MADE = "Your change may or may not have been made; check the list."
UNREACHABLE = "Could not reach the server."
UNEXPECTED = "Something went wrong on the server."
LOADING = "Loading contacts…"
LOAD_FAILED = "Could not load contacts."
NO_CONTACTS = "No contacts yet."
NO_CONTACTS_DETAIL = "Each one you add is filed under its letter."
TRUNCATED = "Showing {shown} of {total} contacts."
CHANGED = "This contact has changed since it was opened."
DELETED_ON_SAVE = (
    "This contact has been deleted since it was opened. What you typed is still here; "
    "save to add it as a new contact."
)
ALREADY_DELETED = "{name} has already been deleted."
NOT_SHOWN = "This contact is not among those shown, so its current values cannot be loaded."
REFUSED = "The server refused these details."
FIELD_REFUSALS = {
    "name": "Enter a name of 1 to 200 characters.",
    "email": "Enter a valid email address of at most 254 characters, or leave it empty.",
    "phone": "Enter a phone number of at most 40 characters, or leave it empty.",
}
SAVED = "{name} is saved."
DELETED = "{name} is deleted."
COPIED = "Copied {value}"
TO_FIRST = "Contacts. Go to the first."
PROBLEM_SECONDS = 10
SUCCESS_SECONDS = 4
# Used until the browser reports its size.
DEFAULT_SIZE = (1280, 800)


def describe(error: ApiError) -> str:
    match error:
        case Invalid():
            known = [text for field, text in FIELD_REFUSALS.items() if field in error.fields]
            return " ".join(known) or REFUSED
        case TimedOut():
            return TIMED_OUT
        case ConnectionLost():
            return CONNECTION_LOST
        case Unreachable():
            return UNREACHABLE
        case _:
            return UNEXPECTED


def describe_unknown_write(error: OutcomeUnknown) -> str:
    return f"{describe(error)} {MAY_HAVE_BEEN_MADE}"


class ContactsPage:
    def __init__(self, page: ft.Page, api: ContactsApi) -> None:
        self._page = page
        self._api = api
        self._busy = False
        # The last list loaded, or None when there is nothing to leave on screen during a reload.
        self._listing: ContactList | None = None
        # Why the last load failed. With no list and no failure, the list is loading.
        self._failure: str | None = None
        # Set by a reconnect, and cleared by the next request for the list.
        self._list_stale = False
        self._dialog: ft.AlertDialog | None = None
        self._message: ft.SnackBar | None = None
        self._form_open = False
        self._saved_id: int | None = None
        # What each tile of the pages holds, and the contact drawn as the current one.
        self._places: list[Place] = []
        self._marked_id: int | None = None
        # How far the pages are scrolled, or None when the browser has not said.
        self._scrolled: float | None = 0
        # The control that takes focus next, unless the user goes to another first.
        self._focus_next: ft.TextField | ft.FilledButton | None = None
        self._layout = layout_for(*DEFAULT_SIZE)

        self.form = ContactForm(
            on_save=self._save,
            on_cancel=self._cancel,
            on_load_current=partial(self._exclusively, self._load_current),
            on_field_focus=self._field_focused,
        )
        self.count = ft.Text(no_wrap=True)
        self.truncated = ft.Text(style=theme.body(theme.COVER.text), visible=False)
        self.new_button = ft.FilledButton(
            "New contact",
            icon=ft.Icons.ADD,
            style=theme.solid_button(theme.GILDED),
            height=theme.BUTTON_HEIGHT,
            on_click=partial(self._open_form, None),
        )
        self.pages = self._new_pages()
        self.list_area = ft.Container(left=0, top=0, right=0, bottom=0)
        # Flutter's Tab order takes the topmost control, then the leftmost of all those level with
        # it. This strip is as tall as the window, so everything in the panel comes before it, and
        # the contacts come after it. Without it, Tab goes back and forth across the window.
        self.edge = ft.TextButton(
            ft.Text(" ", semantics_label=TO_FIRST),
            style=theme.edge_button(),
            on_click=self._go_to_first,
        )
        self._edge_place = ft.Container(
            self.edge,
            left=0,
            top=0,
            bottom=0,
            width=theme.EDGE_WIDTH,
        )

        # Each part is one group to a screen reader, which reads them in the order they lie.
        self._masthead = ft.Semantics(container=True)
        self._directory = ft.Semantics(
            content=ft.Stack([self.list_area, self._edge_place]), container=True
        )
        self._sheet = ft.Semantics(content=self.form.control, container=True)
        self._masthead_place = ft.Container(
            self._masthead, left=0, top=0, bgcolor=theme.COVER.field
        )
        self._directory_place = ft.Container(
            self._directory, right=0, bottom=0, bgcolor=theme.PAPER.field
        )
        self._sheet_place = ft.Container(
            self._sheet, left=0, top=0, bottom=0, animate_offset=theme.SLIDE
        )
        self.root = ft.Stack(
            [self._masthead_place, self._directory_place, self._sheet_place], expand=True
        )
        self._arrange()
        self._show_list()

    async def start(self) -> None:
        self._page.title = "Contacts"
        self._page.fonts = theme.FONTS
        self._page.theme = theme.page_theme()
        self._page.theme_mode = ft.ThemeMode.LIGHT
        self._page.padding = 0
        self._page.on_resize = self._resized
        # Flet calls this when a browser comes back to the session, not when it first opens it.
        self._page.on_connect = self._reconnected
        self._fit()
        self._page.add(ft.SafeArea(content=self.root, expand=True))
        await self._exclusively(self._reload)

    async def _reconnected(self) -> None:
        self._list_stale = True
        self._scrolled = None
        self._fit()
        await self._exclusively(self._reload)

    def _resized(self) -> None:
        self._fit()
        self._page.update()

    def _fit(self) -> None:
        width, height = DEFAULT_SIZE
        layout = layout_for(self._page.width or width, self._page.height or height)
        before, self._layout = self._layout, layout
        if layout == before:
            return
        if layout.compact and layout == replace(before, page_height=layout.page_height):
            # A phone's address bar comes and goes as the user scrolls, and moves nothing.
            return
        self._arrange()
        self._move_message()
        # Contacts may have moved without the user scrolling.
        self._scrolled = None
        if layout.compact != before.compact or not self._places:
            self._show_list()
            return
        self._show_total()
        if (layout.tile_width, layout.tile_height) != (before.tile_width, before.tile_height):
            # The grid sizes its tiles, and only a letter is drawn to the size of its own.
            for index, place in enumerate(self._places):
                if place.contact is None:
                    self.pages.controls[index] = self._tile(place)

    def _arrange(self) -> None:
        """Place the masthead, the pages and the form for the size of the window."""
        layout = self._layout
        compact = layout.compact
        self._masthead.content = masthead(layout, self.count, self.truncated, self.new_button)
        self._masthead_place.width = self._sheet_place.width = layout.panel_width
        self._masthead_place.height = theme.COMPACT_MASTHEAD_HEIGHT if compact else None
        self._masthead_place.bottom = None if compact else 0
        self._directory_place.left = 0 if compact else layout.panel_width
        self._directory_place.top = theme.COMPACT_MASTHEAD_HEIGHT if compact else 0
        self._fit_pages()
        self.form.fit(layout)
        self._place_form()

    def _new_pages(self) -> ft.GridView:
        return ft.GridView(
            spacing=0, run_spacing=0, on_scroll=self._pages_scrolled, scroll_interval=100
        )

    def _fit_pages(self) -> None:
        self.pages.runs_count = self._layout.columns
        self.pages.child_aspect_ratio = self._layout.tile_width / self._layout.tile_height

    def _place_form(self) -> None:
        """Slide the form in or out, and close whatever it covers to the keyboard and readers."""
        compact, is_open = self._layout.compact, self._form_open
        closed = ft.Offset(0, 1) if compact else ft.Offset(-1, 0)
        self._sheet_place.offset = ft.Offset(0, 0) if is_open else closed
        for layer, reachable in (
            (self._sheet, is_open),
            (self._masthead, not is_open),
            (self._directory, not (compact and is_open)),
        ):
            layer.disabled = not reachable
            layer.exclude_semantics = not reachable

    async def _exclusively(self, action: Callable[[], Awaitable[object]]) -> None:
        """Run one request at a time for this session; a repeat click while busy is dropped."""
        # Test and set with no await between them, so a second event cannot pass.
        if self._busy:
            return
        self._busy = True
        self._set_available(False)
        try:
            try:
                await action()
            finally:
                # A reconnect that found this request in progress is served after it, however the
                # request ended.
                while self._list_stale:
                    await self._reload()
        finally:
            self._busy = False
            self._set_available(True)
            self._move_focus()

    def _set_available(self, available: bool) -> None:
        self.root.disabled = not available
        self.pages.opacity = 1 if available else theme.BUSY_OPACITY
        self.pages.animate_opacity = theme.BRIGHTEN if available else theme.DIM
        # A dialog lies outside the root. Its Cancel makes no request, so it stays available.
        if self._dialog is not None:
            _, confirm = self._dialog.actions
            confirm.disabled = not available
        self._page.update()

    def _move_focus(self) -> None:
        if self._focus_next is not None:
            self._page.run_task(self._focus_when_reachable, self._focus_next)

    async def _focus_when_reachable(self, control: ft.TextField | ft.FilledButton) -> None:
        # The browser refuses focus to a control that is still closed to it.
        await asyncio.sleep(theme.SLIDE_SECONDS)
        if self._focus_next is not control:
            return
        self._focus_next = None
        await control.focus()
        if control is self.form.name_field and self.form.editing is not None:
            # Focus selects the whole name, and the next key would replace it.
            end = len(control.value or "")
            control.selection = ft.TextSelection(base_offset=end, extent_offset=end)
            self._page.update()
            # Taken back once drawn: the browser applies a selection it holds again whenever it
            # redraws the field, and is not sent one that equals the last.
            await asyncio.sleep(theme.DRAWN_SECONDS)
            control.selection = None
            self._page.update()

    def _field_focused(self) -> None:
        self._focus_next = None

    def _open_form(self, contact: Contact | None) -> None:
        if self._busy:
            return
        self._saved_id = None
        # A form already in view changes colour; one sliding in arrives in its own.
        self.form.control.animate = theme.FLOOD if self._form_open else theme.NO_MOTION
        self._form_open = True
        self.form.fill(contact)
        self.form.show_notice(None)
        self._place_form()
        self._mark_current()
        self._page.update()
        self._focus_next = self.form.name_field
        self._move_focus()

    def _close_form(self) -> None:
        self._form_open = False
        self.form.fill(None)
        self.form.show_notice(None)
        self._place_form()
        self._mark_current()
        self._focus_next = self.new_button

    def _cancel(self) -> None:
        if self._busy:
            return
        self._close_form()
        self._page.update()
        self._move_focus()

    async def _save(self) -> None:
        await self._exclusively(self._send_save)

    async def _send_save(self) -> None:
        draft, editing = self.form.draft, self.form.editing
        self.form.show_notice(None)
        try:
            if editing is None:
                saved = await self._api.create_contact(draft)
            else:
                saved = await self._api.update_contact(editing.id, editing.version, draft)
        except Conflict:
            self.form.show_notice(CHANGED, offer_current=True)
        except NotFound:
            self._deleted_while_editing()
        except OutcomeUnknown as error:
            self.form.show_notice(describe_unknown_write(error))
        except ApiError as error:
            self.form.show_notice(describe(error))
            return
        else:
            await self._show_saved(saved)
            return
        await self._reload()

    async def _show_saved(self, saved: Contact) -> None:
        """Close the form on the contact it saved: marked, and in view wherever it is now filed."""
        self._saved_id = saved.id
        self._close_form()
        self._report(SAVED.format(name=saved.name), SUCCESS_SECONDS)
        await self._reload()
        index = self._index_of(saved.id)
        if index is not None and not self._in_view(index):
            self._page.update()
            self._page.run_task(self._scroll_to, index)

    def _pages_scrolled(self, event: ft.OnScrollEvent) -> None:
        self._scrolled = event.pixels

    def _in_view(self, index: int) -> bool:
        if self._scrolled is None:
            return False
        layout = self._layout
        top = index // layout.columns * layout.tile_height
        bottom = self._scrolled + layout.page_height
        return self._scrolled <= top and top + layout.tile_height <= bottom

    async def _scroll_to(self, index: int) -> None:
        layout = self._layout
        rows = -(-len(self._places) // layout.columns)
        furthest = max(0, rows * layout.tile_height - layout.page_height)
        # One row of context is left above.
        wanted = (index // layout.columns - 1) * layout.tile_height
        await self.pages.scroll_to(
            offset=min(max(0, wanted), furthest),
            duration=theme.SCROLL,
            curve=theme.SCROLL_CURVE,
        )

    async def _go_to_first(self) -> None:
        if self._places:
            await self._scroll_to(0)

    def _deleted_while_editing(self) -> None:
        """Keep what was typed, as a new contact."""
        self.form.set_editing(None)
        self.form.show_notice(DELETED_ON_SAVE)

    async def _load_current(self) -> None:
        editing = self.form.editing
        if editing is None:
            return
        listing = await self._reload()
        if listing is None:
            return
        current = next((item for item in listing.items if item.id == editing.id), None)
        if current is not None:
            self.form.fill(current)
            self.form.show_notice(None)
        elif listing.is_truncated:
            self.form.show_notice(NOT_SHOWN)
        else:
            self._deleted_while_editing()

    async def _reload(self) -> ContactList | None:
        self._list_stale = False
        # Tiles already shown stay while new ones load, so the page does not jump to the top.
        entering = self._listing is None
        if entering:
            self._failure = None
            self._show_list()
            self._page.update()
        try:
            self._listing = await self._api.list_contacts()
        except ApiError as error:
            self._listing, self._failure = None, describe(error)
        self._show_list()
        if entering:
            self._scrolled = 0
            await self._play_entrance()
        return self._listing

    def _show_list(self) -> None:
        """Draw the state the list is in: loading, failed, empty or its contacts."""
        self._show_total()
        layout, listing = self._layout, self._listing
        contacts = () if listing is None else listing.items
        self._places = list(places_of(contacts, plates=not layout.compact))
        self._marked_id = self._current_id
        if self.list_area.content is not self.pages:
            # Flet compares a grid that comes back with the tiles it left with, and freezes each
            # new tile that has the key of an old one, so that its entrance would raise.
            self.pages = self._new_pages()
            self._fit_pages()
        self.pages.controls = [self._tile(place) for place in self._places]
        self._edge_place.visible = bool(contacts) and not layout.compact
        if contacts:
            self.list_area.content = self.pages
        elif listing is not None:
            message = statement(
                NO_CONTACTS, NO_CONTACTS_DETAIL, theme.PAPER, compact=layout.compact, expand=False
            )
            self.list_area.content = empty_pages(message, layout)
        elif self._failure is not None:
            retry = ft.FilledButton(
                "Retry",
                icon=ft.Icons.REFRESH,
                style=theme.solid_button(theme.PAPER),
                height=theme.BUTTON_HEIGHT,
                on_click=partial(self._exclusively, self._reload),
            )
            self.list_area.content = statement(
                LOAD_FAILED, self._failure, theme.ALARM, compact=layout.compact, action=retry
            )
        else:
            self.list_area.content = statement(
                LOADING, "", theme.COVER, compact=layout.compact, action=ft.ProgressRing()
            )

    def _show_total(self) -> None:
        listing = self._listing
        if listing is None:
            self.count.visible = self.truncated.visible = False
            return
        total = str(listing.total)
        self.truncated.visible = listing.is_truncated
        self.truncated.value = TRUNCATED.format(shown=len(listing.items), total=total)
        size = count_size(self._layout, len(total), truncated=listing.is_truncated)
        self.count.visible = size is not None
        if size is not None:
            self.count.value = total
            self.count.semantics_label = f"{total} contact{'' if listing.total == 1 else 's'}"
            self.count.style = theme.capital(size, theme.COVER.text)

    def _tile(self, place: Place) -> ft.Container:
        contact = place.contact
        if contact is None:
            return letter_plate(place.letter, self._layout.tile_width, self._layout.tile_height)
        return contact_tile(
            contact,
            place.letter,
            compact=self._layout.compact,
            leads_letter=place.leads_letter,
            is_current=contact.id == self._marked_id,
            on_edit=partial(self._open_form, contact),
            on_delete=partial(self._ask_delete, contact),
            on_copied=self._copied,
        )

    @property
    def _current_id(self) -> int | None:
        """The contact being edited, or else the one just saved."""
        editing = self.form.editing
        return self._saved_id if editing is None else editing.id

    def _index_of(self, contact_id: int | None) -> int | None:
        return next(
            (
                index
                for index, place in enumerate(self._places)
                if place.contact is not None and place.contact.id == contact_id
            ),
            None,
        )

    def _mark_current(self) -> None:
        before, self._marked_id = self._marked_id, self._current_id
        if before == self._marked_id:
            return
        for contact_id in (before, self._marked_id):
            index = self._index_of(contact_id)
            if index is not None:
                self.pages.controls[index] = self._tile(self._places[index])

    async def _play_entrance(self) -> None:
        for index, tile in enumerate(self.pages.controls):
            row, column = divmod(index, self._layout.columns)
            tile.opacity, tile.offset = 0, ft.Offset(0, theme.ENTRANCE_RISE)
            tile.animate_opacity = tile.animate_offset = theme.entrance(row + column)
        self._page.update()
        await asyncio.sleep(theme.ENTRANCE_DELAY_SECONDS)
        for tile in self.pages.controls:
            tile.opacity, tile.offset = 1, ft.Offset(0, 0)

    def _copied(self, value: str) -> None:
        self._report(COPIED.format(value=value), SUCCESS_SECONDS)

    def _ask_delete(self, contact: Contact) -> None:
        if self._busy or (self._dialog is not None and self._dialog.open):
            return
        self._dialog = delete_dialog(
            contact, cancel=self._page.pop_dialog, confirm=partial(self._delete_confirmed, contact)
        )
        self._page.show_dialog(self._dialog)

    async def _delete_confirmed(self, contact: Contact) -> None:
        # A closed dialog has already been answered.
        if self._dialog is not None and self._dialog.open:
            await self._exclusively(partial(self._delete, contact))

    async def _delete(self, contact: Contact) -> None:
        self._page.pop_dialog()
        try:
            await self._api.delete_contact(contact.id)
        except NotFound:
            self._report(ALREADY_DELETED.format(name=contact.name), PROBLEM_SECONDS)
            self._contact_gone(contact)
        except OutcomeUnknown as error:
            self._report(describe_unknown_write(error), PROBLEM_SECONDS)
        except ApiError as error:
            self._report(describe(error), PROBLEM_SECONDS)
            return
        else:
            self._report(DELETED.format(name=contact.name), SUCCESS_SECONDS)
            self._contact_gone(contact)
        await self._reload()

    def _contact_gone(self, contact: Contact) -> None:
        if self.form.editing is not None and self.form.editing.id == contact.id:
            self._close_form()
        elif not self._form_open:
            # The button that opened the dialog goes with its contact.
            self._focus_next = self.new_button

    def _move_message(self) -> None:
        """Keep a message beside the panel. The browser does not move one that is showing."""
        shown = self._message
        if shown is None or not shown.open:
            return
        # The panel's width also varies by a few pixels, which needs no move.
        if abs(message_margin(self._layout).left - shown.margin.left) > theme.GAP:
            self._report(shown.content.value, shown.duration.seconds)

    def _report(self, message: str, seconds: int) -> None:
        # A message waits for the one before it to end, unless that one is closed.
        if self._message is not None:
            self._message.open = False
        self._message = message_bar(message, seconds, self._layout)
        self._page.show_dialog(self._message)
