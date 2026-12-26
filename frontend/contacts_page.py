"""The contacts page. One ContactsPage is built per browser session and owns all of its state."""

from collections.abc import Awaitable, Callable
from functools import partial

import flet as ft

from frontend.api import (
    ApiError,
    Conflict,
    Contact,
    ContactDraft,
    ContactList,
    ContactsApi,
    Invalid,
    NotFound,
    TimedOut,
    Unreachable,
)

TIMED_OUT = "The server took too long to answer."
TIMED_OUT_WRITE = f"{TIMED_OUT} Your change may or may not have been made; check the list."
UNREACHABLE = "Could not reach the server."
UNEXPECTED = "Something went wrong on the server."
LOAD_FAILED = "Could not load contacts."
CHANGED = "Someone else changed this contact."
DELETED_ON_SAVE = (
    "Someone else has deleted this contact. What you typed is still here; "
    "save to add it as a new contact."
)
NOT_SHOWN = "This contact is not among those shown, so its current values cannot be loaded."
REFUSED = "The server refused these details."
FIELD_REFUSALS = {
    "name": "Enter a name of 1 to 200 characters.",
    "email": "Enter a valid email address of at most 254 characters, or leave it empty.",
    "phone": "Enter a phone number of at most 40 characters, or leave it empty.",
}


def describe(error: ApiError) -> str:
    match error:
        case Invalid():
            known = [text for field, text in FIELD_REFUSALS.items() if field in error.fields]
            return " ".join(known) or REFUSED
        case TimedOut():
            return TIMED_OUT
        case Unreachable():
            return UNREACHABLE
        case _:
            return UNEXPECTED


def describe_write(error: ApiError) -> str:
    return TIMED_OUT_WRITE if isinstance(error, TimedOut) else describe(error)


class ContactsPage:
    def __init__(self, page: ft.Page, api: ContactsApi) -> None:
        self._page = page
        self._api = api
        self._busy = False
        self._editing: Contact | None = None
        self._dialog: ft.AlertDialog | None = None

        self.heading = ft.Text(theme_style=ft.TextThemeStyle.TITLE_LARGE)
        self.name_field = ft.TextField(label="Name", on_submit=self._save_clicked)
        self.email_field = ft.TextField(
            label="Email", keyboard_type=ft.KeyboardType.EMAIL, on_submit=self._save_clicked
        )
        self.phone_field = ft.TextField(
            label="Phone", keyboard_type=ft.KeyboardType.PHONE, on_submit=self._save_clicked
        )
        self.notice = ft.Text(color=ft.Colors.ERROR, visible=False)
        self.load_current_button = ft.TextButton(
            "Load current values", on_click=self._load_current_clicked, visible=False
        )
        self.save_button = ft.FilledButton(on_click=self._save_clicked)
        self.cancel_button = ft.TextButton("Cancel", on_click=self._cancel_clicked)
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

    # Form

    def _set_editing(self, contact: Contact | None) -> None:
        self._editing = contact
        self.heading.value = "New contact" if contact is None else "Edit contact"
        self.save_button.content = "Add contact" if contact is None else "Save"
        self.cancel_button.visible = contact is not None

    def _fill_form(self, contact: Contact | None) -> None:
        self._set_editing(contact)
        self.name_field.value = "" if contact is None else contact.name
        self.email_field.value = "" if contact is None else contact.email
        self.phone_field.value = "" if contact is None else contact.phone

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

    def _cancel_clicked(self) -> None:
        self._open_form(None)

    async def _save_clicked(self) -> None:
        await self._exclusively(self._save)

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
            self._show_notice(CHANGED, offer_current=True)
            return
        except NotFound:
            self._set_editing(None)
            self._show_notice(DELETED_ON_SAVE)
        except TimedOut as error:
            self._show_notice(describe_write(error))
        except ApiError as error:
            self._show_notice(describe_write(error))
            return
        else:
            self._fill_form(None)
        await self._reload()

    async def _load_current_clicked(self) -> None:
        await self._exclusively(self._load_current)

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
        elif listing.total > len(listing.items):
            self._show_notice(NOT_SHOWN)
        else:
            self._set_editing(None)
            self._show_notice(DELETED_ON_SAVE)

    # List

    async def _retry_clicked(self) -> None:
        await self._exclusively(self._reload)

    async def _reload(self) -> ContactList | None:
        self.list_area.controls = [ft.ProgressRing(), ft.Text("Loading contacts…")]
        self._page.update()
        try:
            listing = await self._api.list_contacts()
        except ApiError as error:
            self.list_area.controls = [
                ft.Text(f"{LOAD_FAILED} {describe(error)}", color=ft.Colors.ERROR),
                ft.FilledButton("Retry", on_click=self._retry_clicked),
            ]
            return None
        rows: list[ft.Control] = [self._row(contact) for contact in listing.items]
        if not rows:
            rows = [ft.Text("No contacts yet.")]
        if listing.total > len(listing.items):
            rows.insert(0, ft.Text(f"Showing {len(listing.items)} of {listing.total} contacts."))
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
                        ft.Icons.EDIT, tooltip="Edit", on_click=partial(self._open_form, contact)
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

    # Delete

    def _ask_delete(self, contact: Contact) -> None:
        if self._busy or (self._dialog is not None and self._dialog.open):
            return
        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text(f"Delete {contact.name}?"),
            content=ft.Text("This cannot be undone."),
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
        self._show_notice(None)
        try:
            await self._api.delete_contact(contact.id)
        except NotFound:
            self._show_notice(f"Someone else had already deleted {contact.name}.")
        except TimedOut as error:
            self._show_notice(describe_write(error))
            await self._reload()
            return
        except ApiError as error:
            self._show_notice(describe_write(error))
            return
        if self._editing is not None and self._editing.id == contact.id:
            self._fill_form(None)
        await self._reload()
