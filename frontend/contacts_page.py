"""The contacts page. One ContactsPage is built per browser session and owns all of its state."""

from collections.abc import Awaitable, Callable
from functools import partial

import flet as ft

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

TIMED_OUT = "The server took too long to answer."
CONNECTION_LOST = "The connection was lost before the server answered."
MAY_HAVE_BEEN_MADE = "Your change may or may not have been made; check the list."
UNREACHABLE = "Could not reach the server."
UNEXPECTED = "Something went wrong on the server."
LOADING = "Loading contacts…"
LOAD_FAILED = "Could not load contacts."
NO_CONTACTS = "No contacts yet."
TRUNCATED = "Showing {shown} of {total} contacts."
CHANGED = "Someone else changed this contact."
OWN_CHANGE_MADE = "Your earlier change had been made. Save again to apply what you typed."
DELETED_ON_SAVE = (
    "Someone else has deleted this contact. What you typed is still here; "
    "save to add it as a new contact."
)
ALREADY_DELETED = "Someone else had already deleted {name}."
NO_UNDO = "This cannot be undone."
NOT_SHOWN = "This contact is not among those shown, so its current values cannot be loaded."
REFUSED = "The server refused these details."
FIELD_REFUSALS = {
    "name": "Enter a name of 1 to 200 characters.",
    "email": "Enter a valid email address of at most 254 characters, or leave it empty.",
    "phone": "Enter a phone number of at most 40 characters, or leave it empty.",
}
DELETE_NOTICE_SECONDS = 10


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
        # An update of the edited contact that got no answer, so may have been made.
        self._unanswered: ContactDraft | None = None
        self._dialog: ft.AlertDialog | None = None

        self.heading = ft.Text(theme_style=ft.TextThemeStyle.TITLE_LARGE)
        save = partial(self._exclusively, self._save)
        self.name_field = ft.TextField(label="Name", on_submit=save)
        self.email_field = ft.TextField(
            label="Email", keyboard_type=ft.KeyboardType.EMAIL, on_submit=save
        )
        self.phone_field = ft.TextField(
            label="Phone", keyboard_type=ft.KeyboardType.PHONE, on_submit=save
        )
        self.notice = ft.Text(color=ft.Colors.ERROR, visible=False)
        self.load_current_button = ft.TextButton(
            "Load current values",
            on_click=partial(self._exclusively, self._load_current),
            visible=False,
        )
        self.save_button = ft.FilledButton(on_click=save)
        self.cancel_button = ft.TextButton("Cancel", on_click=partial(self._open_form, None))
        self.list_area = ft.Column()
        self._set_editing(None)

        form = ft.Column(
            [
                self.heading,
                self.name_field,
                self.email_field,
                self.phone_field,
                self.notice,
                self.load_current_button,
                ft.Row([self.save_button, self.cancel_button], wrap=True),
            ],
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        )
        content = ft.Column(
            [form, ft.Divider(), self.list_area],
            col={"xs": 12, "md": 8, "lg": 6},
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        )
        self.root = ft.ResponsiveRow([content], alignment=ft.MainAxisAlignment.CENTER)

    async def start(self) -> None:
        self._page.title = "Contacts"
        self._page.scroll = ft.ScrollMode.AUTO
        self._page.add(ft.SafeArea(content=self.root))
        await self._exclusively(self._reload)

    async def _exclusively(self, action: Callable[[], Awaitable[object]]) -> None:
        """Run one request at a time for this session; a repeat click while busy is dropped."""
        # Test and set with no await between them, so a second event cannot pass.
        if self._busy:
            return
        self._busy = True
        self.root.disabled = True
        self._page.update()
        try:
            await action()
        finally:
            self._busy = False
            self.root.disabled = False
            self._page.update()

    def _set_editing(self, contact: Contact | None) -> None:
        self._editing = contact
        self._unanswered = None
        self.heading.value = "New contact" if contact is None else "Edit contact"
        self.save_button.content = "Add contact" if contact is None else "Save"
        self.cancel_button.visible = contact is not None

    def _fill_form(self, contact: Contact | None) -> None:
        self._set_editing(contact)
        values = contact or ContactDraft()
        self.name_field.value = values.name
        self.email_field.value = values.email
        self.phone_field.value = values.phone

    def _show_notice(self, message: str | None, *, offer_current: bool = False) -> None:
        self.notice.value = message or ""
        self.notice.visible = message is not None
        self.load_current_button.visible = offer_current

    def _open_form(self, contact: Contact | None) -> None:
        if self._busy:
            return
        self._fill_form(contact)
        self._show_notice(None)
        self._page.update()

    async def _edit(self, contact: Contact) -> None:
        self._open_form(contact)
        # The form is at the top, which may be far above the row that was clicked.
        await self._page.scroll_to(offset=0, duration=0)

    async def _save(self) -> None:
        draft = ContactDraft(
            name=self.name_field.value or "",
            email=self.email_field.value or "",
            phone=self.phone_field.value or "",
        )
        editing = self._editing
        self._show_notice(None)
        try:
            if editing is None:
                await self._api.create_contact(draft)
            else:
                await self._api.update_contact(editing.id, editing.version, draft)
        except Conflict:
            listing = None if self._unanswered is None else await self._reload()
            if listing is not None and self._adopt_unanswered(listing):
                self._show_notice(OWN_CHANGE_MADE)
            else:
                self._show_notice(CHANGED, offer_current=True)
            return
        except NotFound:
            self._deleted_while_editing()
        except OutcomeUnknown as error:
            if editing is not None:
                self._unanswered = draft
            self._show_notice(describe_unknown_write(error))
        except ApiError as error:
            self._show_notice(describe(error))
            return
        else:
            self._fill_form(None)
        listing = await self._reload()
        if listing is not None:
            self._adopt_unanswered(listing)

    def _adopt_unanswered(self, listing: ContactList) -> bool:
        """Take the new version if the list shows that the unanswered update was made."""
        sent, editing = self._unanswered, self._editing
        if sent is None or editing is None:
            return False
        # The server trims each value and raises the version by one.
        made = Contact(
            id=editing.id,
            name=sent.name.strip(),
            email=sent.email.strip(),
            phone=sent.phone.strip(),
            version=editing.version + 1,
        )
        if made not in listing.items:
            return False
        self._set_editing(made)
        return True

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
        self.list_area.controls = [ft.ProgressRing(), ft.Text(LOADING)]
        self._page.update()
        try:
            listing = await self._api.list_contacts()
        except ApiError as error:
            self.list_area.controls = [
                ft.Text(f"{LOAD_FAILED} {describe(error)}", color=ft.Colors.ERROR),
                ft.FilledButton("Retry", on_click=partial(self._exclusively, self._reload)),
            ]
            return None
        rows: list[ft.Control] = [self._row(contact) for contact in listing.items]
        if not rows:
            rows = [ft.Text(NO_CONTACTS)]
        if listing.is_truncated:
            shown = TRUNCATED.format(shown=len(listing.items), total=listing.total)
            rows.insert(0, ft.Text(shown))
        self.list_area.controls = rows
        return listing

    def _row(self, contact: Contact) -> ft.ListTile:
        details = " · ".join(value for value in (contact.email, contact.phone) if value)
        return ft.ListTile(
            title=ft.Text(contact.name),
            subtitle=ft.Text(details) if details else None,
            trailing=ft.Row(
                [
                    ft.IconButton(
                        ft.Icons.EDIT, tooltip="Edit", on_click=partial(self._edit, contact)
                    ),
                    ft.IconButton(
                        ft.Icons.DELETE,
                        tooltip="Delete",
                        on_click=partial(self._ask_delete, contact),
                    ),
                ],
                tight=True,
            ),
        )

    def _ask_delete(self, contact: Contact) -> None:
        if self._busy or (self._dialog is not None and self._dialog.open):
            return
        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text(f"Delete {contact.name}?"),
            content=ft.Text(NO_UNDO),
        )
        dialog.actions = [
            ft.TextButton("Cancel", on_click=self._dismiss_dialog),
            ft.FilledButton("Delete", on_click=partial(self._delete_confirmed, dialog, contact)),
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
            self._report_delete(ALREADY_DELETED.format(name=contact.name))
            self._close_form_of(contact)
        except OutcomeUnknown as error:
            self._report_delete(describe_unknown_write(error))
        except ApiError as error:
            self._report_delete(describe(error))
            return
        else:
            self._close_form_of(contact)
        await self._reload()

    def _close_form_of(self, contact: Contact) -> None:
        if self._editing is not None and self._editing.id == contact.id:
            self._fill_form(None)
            self._show_notice(None)

    def _report_delete(self, message: str) -> None:
        """Show over the page, so it is seen however far the list is scrolled."""
        self._page.show_dialog(
            ft.SnackBar(
                ft.Text(message),
                show_close_icon=True,
                duration=ft.Duration(seconds=DELETE_NOTICE_SECONDS),
            )
        )
