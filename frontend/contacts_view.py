"""How contacts and the states of the list are drawn. Nothing here holds state or makes requests."""

from collections.abc import Callable
from string import ascii_uppercase

import flet as ft

from frontend import theme
from frontend.api import Contact
from frontend.theme import Layout, Swatch

type Handler = Callable[[], object]


def _tile_action(
    icon: ft.IconData,
    action: str,
    contact: Contact,
    ink: str,
    on_click: Handler,
    *,
    takes_focus: bool,
) -> ft.Control:
    # Names may repeat, so the label carries everything that tells contacts apart.
    identity = ", ".join(value for value in (contact.name, contact.email, contact.phone) if value)
    label = f"{action} {identity}"
    tooltip = ft.Tooltip(message=action, exclude_from_semantics=True)
    if not takes_focus:
        # Without ink, a clickable container is left out of the tab order but not of the page.
        target = ft.Container(
            ft.Icon(icon, color=ink, size=theme.ICON_SIZE),
            tooltip=tooltip,
            width=theme.TARGET,
            height=theme.TARGET,
            alignment=ft.Alignment.CENTER,
            on_click=on_click,
        )
        return ft.Semantics(content=target, label=label, button=True)
    return ft.IconButton(
        ft.Icon(icon, semantics_label=label),
        tooltip=tooltip,
        style=theme.icon_button(ink),
        width=theme.TARGET,
        height=theme.TARGET,
        on_click=on_click,
    )


def _letter(letter: str, size: float, color: str) -> ft.Semantics:
    text = ft.Text(letter, style=theme.capital(size, color), no_wrap=True)
    return ft.Semantics(content=text, header=True, heading_level=2)


def _page_rules(*, right: bool) -> ft.Border:
    rule = ft.BorderSide(theme.RULE_WIDTH, theme.RULE)
    return ft.Border(right=rule if right else None, bottom=rule)


def framed(content: ft.Control, color: str, inset: float, padding: float) -> ft.Container:
    return ft.Container(
        ft.Container(content, border=theme.frame(color), padding=padding), padding=inset
    )


def letter_plate(letter: str, width: float, height: float) -> ft.Container:
    size = min(height * theme.LETTER_OF_HEIGHT, width * theme.LETTER_OF_WIDTH)
    cloth = theme.cloth_of(letter)
    plate = framed(_letter(letter, size, cloth.text), cloth.text, theme.PLATE_INSET, 0)
    plate.content.alignment = ft.Alignment.CENTER
    plate.bgcolor = cloth.field
    return plate


def contact_tile(
    contact: Contact,
    *,
    layout: Layout,
    leads_letter: bool,
    is_current: bool,
    takes_focus: bool,
    on_edit: Handler,
    on_delete: Handler,
) -> ft.Container:
    """A contact on the ruled page, or on the cloth of its letter while it is the current one."""
    cloth = theme.cloth_of(contact.name)
    surface = cloth if is_current else theme.PAPER
    ink = surface.text
    name = ft.Text(
        contact.name,
        style=theme.style(
            theme.NAME_FONT,
            theme.COMPACT_NAME_SIZE if layout.compact else theme.NAME_SIZE,
            ink,
            theme.TIGHT_LINES,
        ),
        max_lines=2,
        overflow=ft.TextOverflow.ELLIPSIS,
    )
    email, phone = (
        ft.Text(
            value,
            style=theme.style(theme.TEXT_FONT, theme.BODY_SIZE, ink),
            max_lines=max_lines,
            overflow=ft.TextOverflow.ELLIPSIS,
        )
        for value, max_lines in ((contact.email, 2), (contact.phone, 1))
    )
    email.visible = bool(contact.email)
    actions = [
        _tile_action(
            ft.Icons.EDIT_OUTLINED, "Edit", contact, ink, on_edit, takes_focus=takes_focus
        ),
        _tile_action(
            ft.Icons.DELETE_OUTLINE, "Delete", contact, ink, on_delete, takes_focus=takes_focus
        ),
    ]
    key = str(contact.id)
    if layout.compact:
        phone.visible = bool(contact.phone)
        letter = theme.initial_of(contact.name)
        tab = ft.Container(
            _letter(letter, theme.LETTER_SIZE, cloth.text) if leads_letter else None,
            width=theme.LETTER_GUTTER,
            bgcolor=cloth.field,
            alignment=ft.Alignment.CENTER,
        )
        details = ft.Column(
            [name, email, phone],
            expand=True,
            spacing=theme.LINE_GAP,
            alignment=ft.MainAxisAlignment.CENTER,
        )
        entry = ft.Container(
            ft.Row(
                [details, ft.Column(actions, spacing=0, alignment=ft.MainAxisAlignment.CENTER)],
                spacing=0,
                vertical_alignment=ft.CrossAxisAlignment.STRETCH,
            ),
            expand=True,
            bgcolor=surface.field,
            padding=theme.COMPACT_TILE_PADDING,
            border=_page_rules(right=False),
        )
        return ft.Container(
            ft.Row([tab, entry], spacing=0, vertical_alignment=ft.CrossAxisAlignment.STRETCH),
            key=key,
        )
    phone.expand = True
    name.margin = email.margin = theme.TEXT_MARGIN
    cloth_rule = ft.Container(
        height=theme.CLOTH_RULE_WIDTH,
        bgcolor=ink if is_current else cloth.field,
        margin=theme.CLOTH_RULE_MARGIN,
    )
    return ft.Container(
        ft.Column(
            [
                name,
                cloth_rule,
                email,
                ft.Container(expand=True),
                ft.Row([phone, *actions], spacing=0),
            ],
            spacing=0,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        ),
        key=key,
        bgcolor=surface.field,
        padding=theme.TILE_PADDING,
        border=_page_rules(right=True),
    )


def statement(
    text: str,
    detail: str,
    surface: Swatch,
    layout: Layout,
    action: ft.Control | None = None,
    *,
    expand: bool = True,
) -> ft.Container:
    """A state of the whole list, said at the size of a title page."""
    size = theme.COMPACT_STATEMENT_SIZE if layout.compact else theme.STATEMENT_SIZE
    lines: list[ft.Control] = [ft.Text(text, style=theme.display(size, surface.text))]
    if detail:
        lines.append(
            ft.Text(detail, style=theme.style(theme.TEXT_FONT, theme.FIELD_SIZE, surface.text))
        )
    if action is not None:
        lines.append(action)
    return ft.Container(
        ft.Column(lines, spacing=theme.SECTION_GAP, alignment=ft.MainAxisAlignment.END),
        bgcolor=surface.field,
        padding=theme.COMPACT_PADDING if layout.compact else theme.STATEMENT_PADDING,
        expand=expand,
    )


def empty_pages(message: ft.Container, layout: Layout) -> ft.Column:
    """The message above the letters that are waiting for a contact."""
    columns = 3 if layout.compact else layout.columns
    width = layout.columns * layout.tile_width / columns
    height = width if layout.compact else layout.tile_height
    letters = ft.GridView(
        [letter_plate(letter, width, height) for letter in ascii_uppercase],
        runs_count=columns,
        child_aspect_ratio=width / height,
        spacing=0,
        run_spacing=0,
        expand=True,
    )
    return ft.Column(
        [message, ft.Semantics(content=letters, exclude_semantics=True, expand=True)],
        spacing=0,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
    )
