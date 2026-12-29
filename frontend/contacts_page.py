"""The contacts page. One ContactsPage is built per browser session and owns all of its state."""

import asyncio
from collections.abc import Awaitable, Callable
from functools import partial

import flet as ft

from frontend import theme
from frontend.api import (
    ApiError,
    Conflict,
    ConnectionLost,
    Contact,
    ContactDraft,
    ContactList,
    ContactsApi,
    Invalid,
    NotFound,
    OutcomeUnknown,
    TimedOut,
    Unreachable,
)
from frontend.contacts_view import contact_tile, empty_pages, framed, letter_plate, statement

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
NO_UNDO = "This cannot be undone."
NOT_SHOWN = "This contact is not among those shown, so its current values cannot be loaded."
REFUSED = "The server refused these details."
FIELD_REFUSALS = {
    "name": "Enter a name of 1 to 200 characters.",
    "email": "Enter a valid email address of at most 254 characters, or leave it empty.",
    "phone": "Enter a phone number of at most 40 characters, or leave it empty.",
}
SAVED = "{name} is saved."
DELETED = "{name} is deleted."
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
        self._editing: Contact | None = None
        # The last list loaded, or None when there is nothing to leave on screen during a reload.
        self._listing: ContactList | None = None
        # Set by a reconnect, and cleared by the next request for the list.
        self._list_stale = False
        self._dialog: ft.AlertDialog | None = None
        self._confirm_button: ft.FilledButton | None = None
        self._form_open = False
        self._saved_id: int | None = None
        # The contact on each tile of the pages, or None for a letter.
        self._places: list[Contact | None] = []
        self._layout = theme.layout_for(*DEFAULT_SIZE)

        save = self._save
        self.heading = ft.Text(max_lines=3, overflow=ft.TextOverflow.ELLIPSIS)
        self.name_field = ft.TextField(
            label="Name", capitalization=ft.TextCapitalization.WORDS, on_submit=save
        )
        self.email_field = ft.TextField(
            label="Email", keyboard_type=ft.KeyboardType.EMAIL, on_submit=save
        )
        self.phone_field = ft.TextField(
            label="Phone", keyboard_type=ft.KeyboardType.PHONE, on_submit=save
        )
        self.notice = ft.Text(
            style=theme.style(theme.STRONG_FONT, theme.BODY_SIZE, theme.INKED.text)
        )
        self.load_current_button = ft.TextButton(
            "Load current values",
            style=theme.solid_button(theme.GILDED),
            height=theme.TARGET,
            on_click=partial(self._exclusively, self._load_current),
        )
        self.notice_area = ft.Container(
            ft.Column([self.notice, self.load_current_button], spacing=theme.GAP, tight=True),
            padding=theme.COMPACT_PADDING,
            bgcolor=theme.INKED.field,
            border_radius=theme.RADIUS,
            visible=False,
        )
        self.save_button = ft.FilledButton(height=theme.BUTTON_HEIGHT, expand=True, on_click=save)
        self.cancel_button = ft.TextButton(
            "Cancel", height=theme.BUTTON_HEIGHT, on_click=self._cancel
        )
        self.monogram = ft.Text(no_wrap=True)
        self._fields = ft.Container(
            ft.Column(
                [
                    ft.Container(
                        ft.Semantics(content=self.heading, header=True, heading_level=2),
                        padding=ft.Padding.only(bottom=theme.FIELD_GAP),
                    ),
                    self.name_field,
                    self.email_field,
                    self.phone_field,
                    ft.Semantics(
                        content=ft.Column(
                            [self.notice_area],
                            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                        ),
                        live_region=True,
                    ),
                    ft.Row([self.save_button, self.cancel_button]),
                ],
                spacing=theme.FIELD_GAP,
                scroll=ft.ScrollMode.AUTO,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            ),
            left=0,
            top=0,
            right=0,
            bottom=0,
        )
        self._sheet_frame = ft.Container(
            ft.Stack(
                [
                    ft.Container(
                        ft.Semantics(content=self.monogram, exclude_semantics=True),
                        left=0,
                        right=0,
                        bottom=0,
                        alignment=ft.Alignment.CENTER,
                    ),
                    self._fields,
                ]
            )
        )
        self.form = ft.Container(self._sheet_frame)

        for field in (self.name_field, self.email_field, self.phone_field):
            theme.paint_field(field)

        self.count = ft.Text(no_wrap=True)
        self.truncated = ft.Text(
            style=theme.style(theme.TEXT_FONT, theme.BODY_SIZE, theme.COVER.text), visible=False
        )
        self.new_button = ft.FilledButton(
            "New contact",
            icon=ft.Icons.ADD,
            style=theme.solid_button(theme.GILDED),
            height=theme.BUTTON_HEIGHT,
            on_click=partial(self._open_form, None),
        )

        self.pages = ft.GridView(spacing=0, run_spacing=0)
        self.list_area = ft.Container()

        self._masthead = ft.Semantics()
        self._directory = ft.Semantics(content=self.list_area)
        self._sheet = ft.Semantics(content=self.form)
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
            [self._directory_place, self._masthead_place, self._sheet_place], expand=True
        )
        self._set_editing(None)
        self._show_notice(None)
        self._arrange()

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
        self._fit()
        await self._exclusively(self._reload)

    def _resized(self) -> None:
        self._fit()
        self._page.update()

    def _fit(self) -> None:
        width, height = DEFAULT_SIZE
        layout = theme.layout_for(self._page.width or width, self._page.height or height)
        if layout != self._layout:
            self._layout = layout
            self._arrange()
            if self._listing is not None:
                self._show_listing(self._listing)

    def _arrange(self) -> None:
        """Place the masthead, the pages and the form for the size of the window."""
        layout = self._layout
        compact = layout.compact
        title = ft.Semantics(
            content=ft.Text(
                "Contacts",
                style=theme.display(
                    theme.COMPACT_TITLE_SIZE if compact else layout.panel_width * theme.TITLE_SHARE,
                    theme.GILT,
                ),
                no_wrap=True,
            ),
            header=True,
            heading_level=1,
        )
        if compact:
            self._masthead.content = ft.Row(
                [
                    ft.Column(
                        [title, self.count, self.truncated],
                        spacing=0,
                        alignment=ft.MainAxisAlignment.CENTER,
                        expand=True,
                    ),
                    self.new_button,
                ],
            )
        else:
            self._masthead.content = framed(
                ft.Column(
                    [
                        title,
                        ft.Container(height=theme.CLOTH_RULE_WIDTH, bgcolor=theme.GILT),
                        ft.Container(expand=True),
                        self.count,
                        self.truncated,
                        self.new_button,
                    ],
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    spacing=theme.SECTION_GAP,
                ),
                theme.GILT,
                theme.FRAME_INSET,
                theme.PANEL_PADDING,
            )
        self._masthead_place.padding = ft.Padding.symmetric(
            horizontal=theme.COMPACT_PADDING if compact else 0
        )
        self._fields.padding = theme.COMPACT_PADDING if compact else theme.PANEL_PADDING
        self._sheet_frame.margin = 0 if compact else theme.FRAME_INSET
        self._masthead_place.width = self._sheet_place.width = layout.panel_width
        self._masthead_place.height = theme.COMPACT_MASTHEAD_HEIGHT if compact else None
        self._masthead_place.bottom = None if compact else 0
        self._directory_place.left = 0 if compact else layout.panel_width
        self._directory_place.top = theme.COMPACT_MASTHEAD_HEIGHT if compact else 0
        self.pages.runs_count = layout.columns
        self.pages.child_aspect_ratio = layout.tile_width / layout.tile_height
        self._paint_monogram()
        self._frame_form()
        self._place_form()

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
            await action()
            # A reconnect that found this request in progress is served after it.
            while self._list_stale:
                await self._reload()
        finally:
            self._busy = False
            self._set_available(True)

    def _set_available(self, available: bool) -> None:
        self.root.disabled = not available
        self.pages.opacity = 1 if available else theme.BUSY_OPACITY
        self.pages.animate_opacity = theme.BRIGHTEN if available else theme.DIM
        # A dialog lies outside the root. Its Cancel makes no request, so it stays available.
        if self._confirm_button is not None:
            self._confirm_button.disabled = not available
        self._page.update()

    def _set_editing(self, contact: Contact | None) -> None:
        self._editing = contact
        self.heading.value = "New contact" if contact is None else "Edit contact"
        self.save_button.content = "Add contact" if contact is None else "Save"
        if contact is None:
            self._cloth, self.monogram.value = theme.COVER, theme.NEW_MONOGRAM
        else:
            self._cloth = theme.cloth_of(contact.name)
            self.monogram.value = theme.initial_of(contact.name)
        self._paint_form()

    def _paint_monogram(self) -> None:
        self.monogram.style = theme.capital(
            self._layout.panel_width * theme.MONOGRAM_SHARE,
            theme.tint(self._cloth.text, theme.MONOGRAM_TINT),
        )

    def _paint_form(self) -> None:
        ink = self._cloth.text
        self.form.bgcolor = self._cloth.field
        self._paint_monogram()
        self._frame_form()
        self.heading.style = theme.display(theme.HEADING_SIZE, ink)
        self.save_button.style = theme.solid_button(self._cloth.inverted)
        self.cancel_button.style = theme.quiet_button(ink)

    def _frame_form(self) -> None:
        """The sheet is a cover beside the pages, and a whole screen without a frame on a phone."""
        self._sheet_frame.border = None if self._layout.compact else theme.frame(self._cloth.text)

    def _fill_form(self, contact: Contact | None) -> None:
        self._set_editing(contact)
        values = contact or ContactDraft()
        self.name_field.value = values.name
        self.email_field.value = values.email
        self.phone_field.value = values.phone

    def _show_notice(self, message: str | None, *, offer_current: bool = False) -> None:
        self.notice.value = message or ""
        self.notice_area.visible = message is not None
        self.load_current_button.visible = offer_current

    def _open_form(self, contact: Contact | None) -> None:
        if self._busy:
            return
        self._saved_id = None
        # A form already in view changes colour; one sliding in arrives in its own.
        self.form.animate = theme.FLOOD if self._form_open else theme.NO_MOTION
        self._form_open = True
        self._fill_form(contact)
        self._show_notice(None)
        self._place_form()
        self._mark_current()
        self._page.update()
        self._page.run_task(self._focus_form)

    async def _focus_form(self) -> None:
        # The browser refuses focus to a field that is still closed to it.
        await asyncio.sleep(theme.SLIDE_SECONDS)
        if not self._form_open:
            return
        await self.name_field.focus()
        if self._editing is not None:
            # Focus selects the whole name, and the next key would replace it.
            end = len(self.name_field.value or "")
            self.name_field.selection = ft.TextSelection(base_offset=end, extent_offset=end)
            self._page.update()

    def _close_form(self) -> None:
        self._form_open = False
        self._fill_form(None)
        self._show_notice(None)
        self._place_form()
        self._mark_current()

    def _cancel(self) -> None:
        if self._busy:
            return
        self._close_form()
        self._page.update()

    async def _save(self) -> None:
        await self._exclusively(self._send_save)

    async def _send_save(self) -> None:
        draft = ContactDraft(
            name=self.name_field.value or "",
            email=self.email_field.value or "",
            phone=self.phone_field.value or "",
        )
        editing = self._editing
        self._show_notice(None)
        try:
            if editing is None:
                saved = await self._api.create_contact(draft)
            else:
                saved = await self._api.update_contact(editing.id, editing.version, draft)
        except Conflict:
            self._show_notice(CHANGED, offer_current=True)
        except NotFound:
            self._deleted_while_editing()
        except OutcomeUnknown as error:
            self._show_notice(describe_unknown_write(error))
        except ApiError as error:
            self._show_notice(describe(error))
            return
        else:
            await self._show_saved(saved)
            return
        await self._reload()

    async def _show_saved(self, saved: Contact) -> None:
        """Close the form on the contact it saved: marked, and in view wherever it is now filed."""
        before = self._place_of(saved.id)
        self._saved_id = saved.id
        self._close_form()
        self._report(SAVED.format(name=saved.name), SUCCESS_SECONDS)
        await self._reload()
        after = self._place_of(saved.id)
        if after is not None and after != before:
            self._page.update()
            self._page.run_task(self._scroll_to, after)

    async def _scroll_to(self, place: int) -> None:
        layout = self._layout
        rows = -(-len(self._places) // layout.columns)
        furthest = max(0, rows * layout.tile_height - layout.page_height)
        # One row of context is left above.
        wanted = (place // layout.columns - 1) * layout.tile_height
        await self.pages.scroll_to(
            offset=min(max(0, wanted), furthest),
            duration=theme.SCROLL,
            curve=theme.SCROLL_CURVE,
        )

    def _deleted_while_editing(self) -> None:
        """Keep what was typed, as a new contact."""
        self._set_editing(None)
        self._show_notice(DELETED_ON_SAVE)

    async def _load_current(self) -> None:
        editing = self._editing
        if editing is None:
            return
        listing = await self._reload()
        if listing is None:
            return
        current = next((item for item in listing.items if item.id == editing.id), None)
        if current is not None:
            self._fill_form(current)
            self._show_notice(None)
        elif listing.is_truncated:
            self._show_notice(NOT_SHOWN)
        else:
            self._deleted_while_editing()

    async def _reload(self) -> ContactList | None:
        self._list_stale = False
        # Tiles already shown stay while new ones load, so the page does not jump to the top.
        if self._listing is None:
            ring = ft.ProgressRing(color=theme.GILT)
            self.list_area.content = statement(LOADING, "", theme.COVER, self._layout, ring)
            self._page.update()
        try:
            listing = await self._api.list_contacts()
        except ApiError as error:
            self._listing = None
            self._show_total(None)
            self.list_area.content = self._failure(describe(error))
            return None
        entering = self._listing is None
        self._listing = listing
        self._show_listing(listing)
        if entering:
            await self._play_entrance()
        return listing

    def _failure(self, reason: str) -> ft.Container:
        retry = ft.FilledButton(
            "Retry",
            icon=ft.Icons.REFRESH,
            style=theme.solid_button(theme.PAPER),
            height=theme.BUTTON_HEIGHT,
            on_click=partial(self._exclusively, self._reload),
        )
        return statement(LOAD_FAILED, reason, theme.ALARM, self._layout, retry)

    def _show_listing(self, listing: ContactList) -> None:
        self._show_total(listing)
        self._places = []
        initial = None
        for contact in listing.items:
            if theme.initial_of(contact.name) != initial and not self._layout.compact:
                self._places.append(None)
            initial = theme.initial_of(contact.name)
            self._places.append(contact)
        self.pages.controls = [self._tile(place) for place in range(len(self._places))]
        if listing.items:
            self.list_area.content = self.pages
        else:
            message = statement(
                NO_CONTACTS, NO_CONTACTS_DETAIL, theme.PAPER, self._layout, expand=False
            )
            self.list_area.content = empty_pages(message, self._layout)

    def _show_total(self, listing: ContactList | None) -> None:
        total = "" if listing is None else str(listing.total)
        size = (
            theme.COMPACT_TITLE_SIZE
            if self._layout.compact
            else self._layout.panel_width / max(2, len(total) + 0.4)
        )
        self.count.value = total
        self.count.style = theme.capital(size, theme.COVER.text)
        self.count.semantics_label = f"{total} contacts"
        self.truncated.visible = listing is not None and listing.is_truncated
        # On a phone there is room for the total or for the sentence that holds it.
        self.count.visible = not (self._layout.compact and self.truncated.visible)
        if listing is not None:
            self.truncated.value = TRUNCATED.format(shown=len(listing.items), total=total)

    def _tile(self, place: int) -> ft.Container:
        contact = self._places[place]
        if contact is None:
            return letter_plate(
                theme.initial_of(self._places[place + 1].name),
                self._layout.tile_width,
                self._layout.tile_height,
            )
        previous = self._places[place - 1] if place else None
        return contact_tile(
            contact,
            layout=self._layout,
            leads_letter=previous is None
            or theme.initial_of(previous.name) != theme.initial_of(contact.name),
            is_current=contact.id == self._current_id,
            # Tab goes across the window, so it would leave the form for the contacts beside it.
            takes_focus=not self._form_open,
            on_edit=partial(self._open_form, contact),
            on_delete=partial(self._ask_delete, contact),
        )

    @property
    def _current_id(self) -> int | None:
        """The contact being edited, or else the one just saved."""
        return self._saved_id if self._editing is None else self._editing.id

    def _place_of(self, contact_id: int) -> int | None:
        return next(
            (
                place
                for place, contact in enumerate(self._places)
                if contact is not None and contact.id == contact_id
            ),
            None,
        )

    def _mark_current(self) -> None:
        for place in range(len(self._places)):
            self.pages.controls[place] = self._tile(place)

    async def _play_entrance(self) -> None:
        for place, tile in enumerate(self.pages.controls):
            row, column = divmod(place, self._layout.columns)
            tile.opacity, tile.offset = 0, ft.Offset(0, theme.ENTRANCE_RISE)
            tile.animate_opacity = tile.animate_offset = theme.entrance(row + column)
        self._page.update()
        await asyncio.sleep(theme.ENTRANCE_DELAY_SECONDS)
        for tile in self.pages.controls:
            tile.opacity, tile.offset = 1, ft.Offset(0, 0)

    def _ask_delete(self, contact: Contact) -> None:
        if self._busy or (self._dialog is not None and self._dialog.open):
            return
        cloth = theme.cloth_of(contact.name)
        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text(
                f"Delete {contact.name}?",
                style=theme.style(
                    theme.NAME_FONT, theme.COMPACT_STATEMENT_SIZE, cloth.text, theme.TIGHT_LINES
                ),
            ),
            content=ft.Text(
                NO_UNDO, style=theme.style(theme.TEXT_FONT, theme.FIELD_SIZE, cloth.text)
            ),
            bgcolor=cloth.field,
            barrier_color=theme.BARRIER,
            shape=ft.RoundedRectangleBorder(radius=theme.RADIUS),
            scrollable=True,
        )
        self._confirm_button = ft.FilledButton(
            "Delete",
            style=theme.solid_button(theme.PAPER),
            height=theme.BUTTON_HEIGHT,
            on_click=partial(self._delete_confirmed, dialog, contact),
        )
        dialog.actions = [
            ft.TextButton(
                "Cancel",
                style=theme.quiet_button(cloth.text),
                height=theme.BUTTON_HEIGHT,
                on_click=self._dismiss_dialog,
            ),
            self._confirm_button,
        ]
        self._dialog = dialog
        self._page.show_dialog(dialog)

    def _dismiss_dialog(self) -> None:
        self._page.pop_dialog()

    async def _delete_confirmed(self, dialog: ft.AlertDialog, contact: Contact) -> None:
        # A closed dialog has already been answered.
        if dialog.open:
            await self._exclusively(partial(self._delete, contact))

    async def _delete(self, contact: Contact) -> None:
        self._page.pop_dialog()
        try:
            await self._api.delete_contact(contact.id)
        except NotFound:
            self._report(ALREADY_DELETED.format(name=contact.name), PROBLEM_SECONDS)
            self._close_form_of(contact)
        except OutcomeUnknown as error:
            self._report(describe_unknown_write(error), PROBLEM_SECONDS)
        except ApiError as error:
            self._report(describe(error), PROBLEM_SECONDS)
            return
        else:
            self._report(DELETED.format(name=contact.name), SUCCESS_SECONDS)
            self._close_form_of(contact)
        await self._reload()

    def _close_form_of(self, contact: Contact) -> None:
        if self._editing is not None and self._editing.id == contact.id:
            self._close_form()

    def _report(self, message: str, seconds: int) -> None:
        """Show over the contacts, so it is seen however far they are scrolled."""
        beside = 0 if self._layout.compact else self._layout.panel_width
        self._page.show_dialog(
            ft.SnackBar(
                ft.Text(
                    message,
                    style=theme.style(theme.STRONG_FONT, theme.BODY_SIZE, theme.INKED.text),
                    max_lines=4,
                    overflow=ft.TextOverflow.ELLIPSIS,
                ),
                bgcolor=theme.INKED.field,
                close_icon_color=theme.INKED.text,
                shape=ft.RoundedRectangleBorder(radius=theme.RADIUS),
                elevation=0,
                behavior=ft.SnackBarBehavior.FLOATING,
                margin=ft.Margin(left=beside + theme.GAP, top=0, right=theme.GAP, bottom=theme.GAP),
                show_close_icon=True,
                duration=ft.Duration(seconds=seconds),
            )
        )
