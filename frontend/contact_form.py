"""The form that creates and edits contacts. It makes no requests; the page gives it handlers."""

from collections.abc import Callable

import flet as ft

from frontend import theme
from frontend.api import Contact, ContactDraft
from frontend.filing import initial_of
from frontend.layout import Layout

type Handler = Callable[[], object]


class ContactForm:
    def __init__(
        self,
        *,
        on_save: Handler,
        on_cancel: Handler,
        on_load_current: Handler,
        on_field_focus: Handler,
    ) -> None:
        self.editing: Contact | None = None
        self._cloth = theme.COVER

        def field(label: str, **options: object) -> ft.TextField:
            made = ft.TextField(label=label, on_submit=on_save, on_focus=on_field_focus, **options)
            theme.paint_field(made)
            return made

        self.heading = ft.Text(max_lines=3, overflow=ft.TextOverflow.ELLIPSIS)
        self.name_field = field("Name", capitalization=ft.TextCapitalization.WORDS)
        self.email_field = field("Email", keyboard_type=ft.KeyboardType.EMAIL)
        self.phone_field = field("Phone", keyboard_type=ft.KeyboardType.PHONE)
        self.notice = ft.Text(style=theme.strong(theme.INKED.text))
        self.load_current_button = ft.TextButton(
            "Load current values",
            style=theme.solid_button(theme.GILDED),
            height=theme.TARGET,
            on_click=on_load_current,
        )
        self.notice_area = ft.Container(
            ft.Column([self.notice, self.load_current_button], spacing=theme.GAP, tight=True),
            padding=theme.NOTICE_PADDING,
            bgcolor=theme.INKED.field,
            border_radius=theme.RADIUS,
        )
        self.save_button = ft.FilledButton(
            height=theme.BUTTON_HEIGHT, expand=True, on_click=on_save
        )
        self.cancel_button = ft.TextButton("Cancel", height=theme.BUTTON_HEIGHT, on_click=on_cancel)
        self._actions = ft.Container(
            ft.Row([self.save_button, self.cancel_button], spacing=theme.ROW_GAP)
        )
        self._monogram = ft.Text(no_wrap=True)
        self._monogram_size = 0.0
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
                    self._actions,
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
        self._frame = ft.Container(
            ft.Stack(
                [
                    ft.Container(
                        ft.Semantics(content=self._monogram, exclude_semantics=True),
                        left=0,
                        right=0,
                        bottom=0,
                        alignment=ft.Alignment.CENTER,
                    ),
                    self._fields,
                ]
            )
        )
        self.control = ft.Container(self._frame)
        self.fill(None)
        self.show_notice(None)

    @property
    def draft(self) -> ContactDraft:
        return ContactDraft(
            name=self.name_field.value or "",
            email=self.email_field.value or "",
            phone=self.phone_field.value or "",
        )

    def fill(self, contact: Contact | None) -> None:
        self.set_editing(contact)
        values = contact or ContactDraft()
        self.name_field.value = values.name
        self.email_field.value = values.email
        self.phone_field.value = values.phone

    def set_editing(self, contact: Contact | None) -> None:
        """Change what a save will do, and keep what is typed."""
        self.editing = contact
        if contact is None:
            self.heading.value, self.save_button.content = "New contact", "Add contact"
            self._cloth, self._monogram.value = theme.COVER, theme.NEW_MONOGRAM
        else:
            letter = initial_of(contact.name)
            self.heading.value, self.save_button.content = "Edit contact", "Save"
            self._cloth, self._monogram.value = theme.cloth_of(letter), letter
        ink = self._cloth.text
        self.control.bgcolor = self._cloth.field
        self.heading.style = theme.display(theme.HEADING_SIZE, ink)
        self.save_button.style = theme.solid_button(self._cloth.inverted)
        self.cancel_button.style = theme.quiet_button(ink)
        if self._frame.border is not None:
            self._frame.border = theme.frame(ink)
        self._paint_monogram()

    def show_notice(self, message: str | None, *, offer_current: bool = False) -> None:
        self.notice.value = message or ""
        self.notice_area.visible = message is not None
        self.load_current_button.visible = offer_current

    def fit(self, layout: Layout) -> None:
        """A cover beside the pages, and a whole screen without a frame on a phone."""
        self._fields.padding = theme.COMPACT_PADDING if layout.compact else theme.PANEL_PADDING
        self._actions.padding = ft.Padding.only(left=0 if layout.compact else theme.ACTIONS_INSET)
        self._frame.margin = 0 if layout.compact else theme.FRAME_INSET
        self._frame.border = None if layout.compact else theme.frame(self._cloth.text)
        self._monogram_size = layout.panel_width * theme.MONOGRAM_SHARE
        self._paint_monogram()

    def _paint_monogram(self) -> None:
        color = theme.tint(self._cloth.text, theme.MONOGRAM_TINT)
        self._monogram.style = theme.capital(self._monogram_size, color)
