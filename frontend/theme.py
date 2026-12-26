"""Every colour, font, radius, spacing and motion value of the page. A client's brand changes only
this file.

The look is a cloth-bound address book. The panel is its cover and the contacts are its ruled
pages. Each letter has a bookcloth, which colours its plate, the rule on its contacts, and the
panel while one of them is open.
"""

import unicodedata
from dataclasses import dataclass
from math import ceil, floor

import flet as ft


@dataclass(frozen=True)
class Swatch:
    """A surface and the colour that is written on it."""

    field: str
    text: str

    @property
    def inverted(self) -> Swatch:
        return Swatch(field=self.text, text=self.field)


INK = "#1F1A14"
IVORY = "#FBF5E6"
GILT = "#EBC25C"

PAPER = Swatch(field=IVORY, text=INK)
COVER = Swatch(field="#123D2D", text=IVORY)
GILDED = Swatch(field=GILT, text=INK)
INKED = Swatch(field=INK, text=IVORY)
ALARM = Swatch(field="#7B1C22", text=IVORY)
RULE = "#CDBF9F"

# Neighbours in the alphabet are neighbours on the page, so the order keeps like colours apart.
LETTER_CLOTHS = (
    Swatch(field="#7B1C22", text=IVORY),
    Swatch(field="#1B3158", text=IVORY),
    Swatch(field="#D9A032", text=INK),
    Swatch(field="#17573F", text=IVORY),
    Swatch(field="#9C3C1A", text=IVORY),
    Swatch(field="#1C5C66", text=IVORY),
    Swatch(field="#53264A", text=IVORY),
    Swatch(field="#5C5A1F", text=IVORY),
)
OTHER_INITIAL = "#"
NEW_MONOGRAM = "&"

TEXT_FONT = "Text"
STRONG_FONT = "Strong"
NAME_FONT = "Name"
PLATE_FONT = "Plate"
# Paths inside frontend/assets.
FONTS = {
    TEXT_FONT: "fonts/libre-franklin/LibreFranklin-Medium.ttf",
    STRONG_FONT: "fonts/libre-franklin/LibreFranklin-SemiBold.ttf",
    NAME_FONT: "fonts/besley/Besley-Bold.ttf",
    PLATE_FONT: "fonts/besley/Besley-Black.ttf",
}

BODY_SIZE = 15
FIELD_SIZE = 16
NAME_SIZE = 23
COMPACT_NAME_SIZE = 19
TITLE_SHARE = 0.155
COMPACT_TITLE_SIZE = 26
HEADING_SIZE = 34
STATEMENT_SIZE = 60
COMPACT_STATEMENT_SIZE = 34
TIGHT_LINES = 1.12
BODY_LINES = 1.25
# The letter on its own plate, as a share of the plate, and beside contacts on a phone.
LETTER_OF_HEIGHT = 0.8
LETTER_OF_WIDTH = 0.64
LETTER_SIZE = 42
MONOGRAM_SHARE = 1.05
MONOGRAM_TINT = 0.12

RADIUS = 2
FOCUS_WIDTH = 3
RULE_WIDTH = 1
CLOTH_RULE_WIDTH = 3
FRAME_WIDTH = 1.5
HOVER_TINT = 0.12
PRESSED_TINT = 0.22
DISABLED_TINT = 0.5
# Reached slowly, so a quick request does not make the pages flicker.
BUSY_OPACITY = 0.45
BARRIER = ft.Colors.with_opacity(0.6, INK)

LINE_GAP = 2
GAP = 8
FIELD_GAP = 14
SECTION_GAP = 20
TILE_PADDING = ft.Padding(left=20, top=16, right=8, bottom=6)
# The right margin of a tile, less what its padding leaves for the buttons to overhang.
TEXT_MARGIN = ft.Margin.only(right=12)
CLOTH_RULE_MARGIN = ft.Margin.only(top=GAP, bottom=GAP, right=12)
COMPACT_TILE_PADDING = ft.Padding(left=14, top=0, right=4, bottom=0)
FRAME_INSET = 14
PLATE_INSET = 10
PANEL_PADDING = 22
COMPACT_PADDING = 20
STATEMENT_PADDING = 48
TARGET = 44
BUTTON_HEIGHT = 56
ICON_SIZE = 21

SLIDE_SECONDS = 0.42
SLIDE = ft.Animation(
    ft.Duration(milliseconds=round(SLIDE_SECONDS * 1000)), ft.AnimationCurve.EASE_OUT_CUBIC
)
FLOOD = ft.Animation(ft.Duration(milliseconds=320), ft.AnimationCurve.EASE_OUT)
DIM = ft.Animation(ft.Duration(milliseconds=900), ft.AnimationCurve.EASE_IN)
BRIGHTEN = ft.Animation(ft.Duration(milliseconds=200), ft.AnimationCurve.EASE_OUT)
NO_MOTION = ft.Animation(ft.Duration())
SCROLL = ft.Duration(milliseconds=500)
SCROLL_CURVE = ft.AnimationCurve.EASE_IN_OUT_CUBIC
# Long enough for the browser to draw the hidden contacts before they rise.
ENTRANCE_DELAY_SECONDS = 0.06
ENTRANCE_FIRST_MS = 300
ENTRANCE_STEP_MS = 90
ENTRANCE_STEPS = 10
ENTRANCE_RISE = 0.18

COMPACT_BELOW = 720
WIDE_FROM = 1500
PANEL_WIDTH = 360
WIDE_PANEL_WIDTH = 480
COMPACT_TILE_HEIGHT = 112
COMPACT_MASTHEAD_HEIGHT = 104
LETTER_GUTTER = 60
IDEAL_TILE_WIDTH = 300
LEAST_TILE_HEIGHT = 178


@dataclass(frozen=True)
class Layout:
    compact: bool
    panel_width: float
    columns: int
    tile_width: float
    tile_height: float
    page_height: float


def layout_for(width: float, height: float) -> Layout:
    if width < COMPACT_BELOW:
        return Layout(
            compact=True,
            panel_width=width,
            columns=1,
            tile_width=width,
            tile_height=COMPACT_TILE_HEIGHT,
            page_height=height - COMPACT_MASTHEAD_HEIGHT,
        )
    pages_width = width - (WIDE_PANEL_WIDTH if width >= WIDE_FROM else PANEL_WIDTH)
    columns = max(1, round(pages_width / IDEAL_TILE_WIDTH))
    # Tiles start on whole pixels, or a hairline shows between them; the panel takes the rest.
    tile_width = pages_width // columns
    # A whole number of rows fills the window, so no contact is cut off at rest.
    rows = max(1, floor(height / LEAST_TILE_HEIGHT))
    return Layout(
        compact=False,
        panel_width=width - tile_width * columns,
        columns=columns,
        tile_width=tile_width,
        tile_height=max(LEAST_TILE_HEIGHT, ceil(height / rows)),
        page_height=height,
    )


def initial_of(name: str) -> str:
    """The letter a contact is filed under: accents are ignored, and digits share one."""
    initial = unicodedata.normalize("NFKD", name.strip())[:1].upper()[:1]
    return initial if initial.isalpha() else OTHER_INITIAL


def cloth_of(name: str) -> Swatch:
    return LETTER_CLOTHS[(ord(initial_of(name)) - ord("A")) % len(LETTER_CLOTHS)]


def page_theme() -> ft.Theme:
    return ft.Theme(
        font_family=TEXT_FONT,
        scaffold_bgcolor=PAPER.field,
        color_scheme=ft.ColorScheme(
            primary=COVER.field,
            on_primary=COVER.text,
            surface=PAPER.field,
            on_surface=PAPER.text,
        ),
        scrollbar_theme=ft.ScrollbarTheme(thumb_color=tint(INK, 0.5), radius=RADIUS, thickness=6),
        tooltip_theme=ft.TooltipTheme(
            text_style=style(TEXT_FONT, BODY_SIZE, IVORY),
            decoration=ft.BoxDecoration(bgcolor=INK, border_radius=RADIUS),
        ),
    )


def style(font: str, size: float, color: str, line_height: float = BODY_LINES) -> ft.TextStyle:
    return ft.TextStyle(font_family=font, size=size, color=color, height=line_height)


def display(size: float, color: str) -> ft.TextStyle:
    return style(PLATE_FONT, size, color, TIGHT_LINES)


def capital(size: float, color: str) -> ft.TextStyle:
    """One letter alone, with no line spacing to move it from the middle."""
    return style(PLATE_FONT, size, color, line_height=1)


def tint(color: str, amount: float) -> str:
    return ft.Colors.with_opacity(amount, color)


def frame(color: str) -> ft.Border:
    """The fine line stamped inside the edge of a cover or a plate."""
    return ft.Border.all(FRAME_WIDTH, color)


def _overlay(color: str) -> dict[ft.ControlState, str]:
    return {
        ft.ControlState.PRESSED: tint(color, PRESSED_TINT),
        ft.ControlState.HOVERED: tint(color, HOVER_TINT),
    }


def _focus_ring(color: str) -> dict[ft.ControlState, ft.BorderSide]:
    return {ft.ControlState.FOCUSED: ft.BorderSide(FOCUS_WIDTH, color)}


def _by_state(disabled: str, enabled: str) -> dict[ft.ControlState, str]:
    return {ft.ControlState.DISABLED: disabled, ft.ControlState.DEFAULT: enabled}


def _button(ink: str, fill: str, *, disabled_ink: str, disabled_fill: str) -> ft.ButtonStyle:
    return ft.ButtonStyle(
        color=_by_state(disabled_ink, ink),
        icon_color=_by_state(disabled_ink, ink),
        bgcolor=_by_state(disabled_fill, fill),
        overlay_color=_overlay(ink),
        side=_focus_ring(ink),
        shape=ft.RoundedRectangleBorder(radius=RADIUS),
        text_style=ft.TextStyle(font_family=STRONG_FONT, size=FIELD_SIZE),
        elevation=0,
        padding=ft.Padding.symmetric(horizontal=20),
    )


def solid_button(fill: Swatch) -> ft.ButtonStyle:
    return _button(
        ink=fill.text,
        fill=fill.field,
        disabled_ink=fill.text,
        disabled_fill=tint(fill.field, DISABLED_TINT),
    )


def quiet_button(ink: str) -> ft.ButtonStyle:
    return _button(
        ink=ink,
        fill=ft.Colors.TRANSPARENT,
        disabled_ink=tint(ink, DISABLED_TINT),
        disabled_fill=ft.Colors.TRANSPARENT,
    )


def icon_button(ink: str) -> ft.ButtonStyle:
    return ft.ButtonStyle(
        icon_color=ink,
        icon_size=ICON_SIZE,
        overlay_color=_overlay(ink),
        side=_focus_ring(ink),
        shape=ft.RoundedRectangleBorder(radius=RADIUS),
        padding=0,
    )


def paint_field(field: ft.TextField) -> None:
    """A paper label on the cloth. Its focus line is ink, which stands out whatever the cloth."""
    corners = ft.BorderRadius.all(RADIUS)
    field.text_style = style(STRONG_FONT, FIELD_SIZE, INK)
    field.label_style = style(TEXT_FONT, BODY_SIZE, INK)
    field.cursor_color = INK
    field.selection_color = tint(GILT, 0.6)
    field.filled = True
    field.fill_color = field.hover_color = IVORY
    field.border = {
        ft.ControlState.FOCUSED: ft.UnderlineInputBorder(
            ft.BorderSide(FOCUS_WIDTH + 1, INK), corners
        ),
        ft.ControlState.DEFAULT: ft.UnderlineInputBorder(ft.BorderSide(0, IVORY), corners),
    }


def entrance(step: int) -> ft.Animation:
    """Tiles start together and later ones take longer, so the page fills without a timer."""
    duration = ENTRANCE_FIRST_MS + ENTRANCE_STEP_MS * min(step, ENTRANCE_STEPS)
    return ft.Animation(ft.Duration(milliseconds=duration), ft.AnimationCurve.EASE_OUT_CUBIC)
