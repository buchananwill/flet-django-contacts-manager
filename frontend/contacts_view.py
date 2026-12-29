"""How contacts and the states of the list are drawn. Nothing here holds state or makes requests."""

from collections.abc import Callable
from functools import partial
from string import ascii_uppercase

import flet as ft

from frontend import theme
from frontend.api import Contact
from frontend.filing import initial_of
from frontend.layout import Layout
from frontend.theme import Swatch

type Handler = Callable[[], object]
type CopyHandler = Callable[[str], object]

NO_UNDO = "This cannot be undone."


def _tile_action(
    icon: ft.IconData, action: str, contact: Contact, ink: str, on_click: Handler
) -> ft.IconButton:
    # Names may repeat, so the label carries everything that tells contacts apart.
    identity = ", ".join(value for value in (contact.name, contact.email, contact.phone) if value)
    return ft.IconButton(
        ft.Icon(icon, semantics_label=f"{action} {identity}"),
        tooltip=ft.Tooltip(message=action, exclude_from_semantics=True),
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


def _line(text: str, style: ft.TextStyle, max_lines: int) -> ft.Text:
    return ft.Text(text, style=style, max_lines=max_lines, overflow=ft.TextOverflow.ELLIPSIS)


def _copyable(value: str, ink: str, max_lines: int, on_copied: CopyHandler) -> ft.Semantics:
    """A line that copies itself. The browser does it, as Safari allows only during the click."""
    line = _line(value, theme.body(ink), max_lines)
    line.semantics_label = f"Copy {value}"
    target = ft.Container(
        line,
        ink=True,
        border_radius=theme.RADIUS,
        tooltip=ft.Tooltip(message="Copy", exclude_from_semantics=True),
        action=ft.CopyToClipboard(value),
        on_click=partial(on_copied, value),
    )
    return ft.Semantics(content=target, button=True)


def framed(
    content: ft.Control,
    color: str,
    inset: float,
    padding: float = 0,
    *,
    bgcolor: str | None = None,
    alignment: ft.Alignment | None = None,
) -> ft.Container:
    return ft.Container(
        ft.Container(content, border=theme.frame(color), padding=padding, alignment=alignment),
        padding=inset,
        bgcolor=bgcolor,
    )


def letter_plate(letter: str, width: float, height: float) -> ft.Container:
    size = min(height * theme.LETTER_OF_HEIGHT, width * theme.LETTER_OF_WIDTH)
    cloth = theme.cloth_of(letter)
    return framed(
        _letter(letter, size, cloth.text),
        cloth.text,
        theme.PLATE_INSET,
        bgcolor=cloth.field,
        alignment=ft.Alignment.CENTER,
    )


def contact_tile(
    contact: Contact,
    letter: str,
    *,
    compact: bool,
    leads_letter: bool,
    is_current: bool,
    on_edit: Handler,
    on_delete: Handler,
    on_copied: CopyHandler,
) -> ft.Container:
    """A contact on the ruled page, or on the cloth of its letter while it is the current one."""
    cloth = theme.cloth_of(letter)
    surface = cloth if is_current else theme.PAPER
    actions = [
        _tile_action(ft.Icons.EDIT_OUTLINED, "Edit", contact, surface.text, on_edit),
        _tile_action(ft.Icons.DELETE_OUTLINE, "Delete", contact, surface.text, on_delete),
    ]
    if compact:
        tile = _compact_tile(
            contact, letter if leads_letter else None, cloth, surface, actions, on_copied
        )
    else:
        rule = surface.text if is_current else cloth.field
        tile = _page_tile(contact, rule, surface, actions, on_copied)
    tile.key = str(contact.id)
    return tile


def _compact_tile(
    contact: Contact,
    letter: str | None,
    cloth: Swatch,
    surface: Swatch,
    actions: list[ft.IconButton],
    on_copied: CopyHandler,
) -> ft.Container:
    ink = surface.text
    details: list[ft.Control] = [_line(contact.name, theme.name(theme.COMPACT_NAME_SIZE, ink), 2)]
    if contact.email:
        details.append(_copyable(contact.email, ink, 2, on_copied))
    if contact.phone:
        details.append(_copyable(contact.phone, ink, 1, on_copied))
    tab = ft.Container(
        _letter(letter, theme.LETTER_SIZE, cloth.text) if letter else None,
        width=theme.LETTER_GUTTER,
        bgcolor=cloth.field,
        alignment=ft.Alignment.CENTER,
    )
    entry = ft.Container(
        ft.Row(
            [
                ft.Column(
                    details,
                    expand=True,
                    spacing=theme.LINE_GAP,
                    alignment=ft.MainAxisAlignment.CENTER,
                ),
                ft.Column(actions, spacing=0, alignment=ft.MainAxisAlignment.CENTER),
            ],
            spacing=0,
            vertical_alignment=ft.CrossAxisAlignment.STRETCH,
        ),
        expand=True,
        bgcolor=surface.field,
        padding=theme.COMPACT_TILE_PADDING,
        border=_page_rules(right=False),
    )
    return ft.Container(
        ft.Row([tab, entry], spacing=0, vertical_alignment=ft.CrossAxisAlignment.STRETCH)
    )


def _page_tile(
    contact: Contact,
    rule: str,
    surface: Swatch,
    actions: list[ft.IconButton],
    on_copied: CopyHandler,
) -> ft.Container:
    ink = surface.text
    name = _line(contact.name, theme.name(theme.NAME_SIZE, ink), 2)
    name.margin = theme.TEXT_MARGIN
    email = ft.Container(
        _copyable(contact.email, ink, 2, on_copied) if contact.email else None,
        margin=theme.TEXT_MARGIN,
    )
    phone = ft.Container(
        _copyable(contact.phone, ink, 1, on_copied) if contact.phone else None, expand=True
    )
    cloth_rule = ft.Container(
        height=theme.CLOTH_RULE_WIDTH, bgcolor=rule, margin=theme.CLOTH_RULE_MARGIN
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
        bgcolor=surface.field,
        padding=theme.TILE_PADDING,
        border=_page_rules(right=True),
    )


def masthead(
    layout: Layout, count: ft.Text, truncated: ft.Text, new_button: ft.FilledButton
) -> ft.Control:
    """The title, the total and the way in: a cover beside the pages, or a band above them."""

    def title(size: float) -> ft.Semantics:
        text = ft.Text("Contacts", style=theme.display(size, theme.COVER_ACCENT), no_wrap=True)
        return ft.Semantics(content=text, header=True, heading_level=1)

    if layout.compact:
        return ft.Container(
            ft.Row(
                [
                    ft.Column(
                        [title(theme.COMPACT_TITLE_SIZE), count, truncated],
                        spacing=0,
                        alignment=ft.MainAxisAlignment.CENTER,
                        expand=True,
                    ),
                    new_button,
                ],
                spacing=theme.ROW_GAP,
            ),
            padding=ft.Padding.symmetric(horizontal=theme.COMPACT_PADDING),
        )
    return framed(
        ft.Column(
            [
                title(layout.panel_width * theme.TITLE_SHARE),
                ft.Container(height=theme.CLOTH_RULE_WIDTH, bgcolor=theme.COVER_ACCENT),
                ft.Container(expand=True),
                count,
                truncated,
                new_button,
            ],
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            spacing=theme.SECTION_GAP,
        ),
        theme.COVER_ACCENT,
        theme.FRAME_INSET,
        theme.PANEL_PADDING,
    )


def statement(
    text: str,
    detail: str,
    surface: Swatch,
    *,
    compact: bool,
    action: ft.Control | None = None,
    expand: bool = True,
) -> ft.Container:
    """A state of the whole list, said at the size of a title page."""
    size = theme.COMPACT_STATEMENT_SIZE if compact else theme.STATEMENT_SIZE
    lines: list[ft.Control] = [ft.Text(text, style=theme.display(size, surface.text))]
    if detail:
        lines.append(ft.Text(detail, style=theme.lead(surface.text)))
    if action is not None:
        lines.append(action)
    return ft.Container(
        ft.Column(lines, spacing=theme.SECTION_GAP, alignment=ft.MainAxisAlignment.END),
        bgcolor=surface.field,
        padding=theme.COMPACT_PADDING if compact else theme.STATEMENT_PADDING,
        expand=expand,
    )


def empty_pages(message: ft.Container, layout: Layout) -> ft.Column:
    """The message above the letters that are waiting for a contact."""
    columns = theme.COMPACT_LETTER_COLUMNS if layout.compact else layout.columns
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


def delete_dialog(contact: Contact, *, cancel: Handler, confirm: Handler) -> ft.AlertDialog:
    """Its actions are Cancel, then Delete."""
    cloth = theme.cloth_of(initial_of(contact.name))
    return ft.AlertDialog(
        modal=True,
        title=ft.Text(f"Delete {contact.name}?", style=theme.name(theme.HEADING_SIZE, cloth.text)),
        content=ft.Text(NO_UNDO, style=theme.lead(cloth.text)),
        bgcolor=cloth.field,
        scrollable=True,
        actions=[
            ft.TextButton(
                "Cancel",
                style=theme.quiet_button(cloth.text),
                height=theme.BUTTON_HEIGHT,
                on_click=cancel,
            ),
            ft.FilledButton(
                "Delete",
                style=theme.solid_button(theme.PAPER),
                height=theme.BUTTON_HEIGHT,
                on_click=confirm,
            ),
        ],
    )


def message_bar(message: str, seconds: int, layout: Layout) -> ft.SnackBar:
    """Lies over the contacts, so it is seen however far they are scrolled."""
    return ft.SnackBar(
        _line(message, theme.strong(theme.INKED.text), 4),
        # Flet drops the margin unless this is set here; the theme's is not enough.
        behavior=ft.SnackBarBehavior.FLOATING,
        margin=message_margin(layout),
        duration=ft.Duration(seconds=seconds),
    )


def message_margin(layout: Layout) -> ft.Margin:
    beside = 0 if layout.compact else layout.panel_width
    return ft.Margin(left=beside + theme.GAP, top=0, right=theme.GAP, bottom=theme.GAP)
