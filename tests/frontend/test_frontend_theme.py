"""The rules that a change of brand in the theme must still keep."""

import pytest

from frontend import theme

SURFACES = {
    "paper": theme.PAPER,
    "cover": theme.COVER,
    "title": theme.Swatch(theme.COVER.field, theme.GILT),
    "gilded": theme.GILDED,
    "inked": theme.INKED,
    "alarm": theme.ALARM,
} | {f"cloth {number}": cloth for number, cloth in enumerate(theme.LETTER_CLOTHS)}


def channels(color):
    return [int(color[start : start + 2], 16) / 255 for start in (1, 3, 5)]


def luminance(rgb):
    red, green, blue = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(first, second):
    dark, light = sorted((luminance(first), luminance(second)))
    return (light + 0.05) / (dark + 0.05)


@pytest.mark.parametrize("surface", SURFACES.values(), ids=SURFACES)
def test_text_is_readable_on_every_surface_and_over_its_monogram(surface):
    field, text = channels(surface.field), channels(surface.text)
    assert contrast(field, text) >= 4.5
    over_monogram = [f + (t - f) * theme.MONOGRAM_TINT for f, t in zip(field, text, strict=True)]
    assert contrast(over_monogram, text) >= 4.5


@pytest.mark.parametrize(
    ("name", "letter"),
    [("ada", "A"), ("Édith", "E"), (" bo", "B"), ("7 Oaks", "#"), ("ßen", "S"), ("Жанна", "Ж")],
)
def test_contacts_are_filed_by_the_letter_they_start_with(name, letter):
    assert theme.initial_of(name) == letter


@pytest.mark.parametrize(
    ("width", "height"), [(320, 568), (390, 844), (719, 900), (720, 500), (1280, 800), (1920, 1080)]
)
def test_the_window_is_filled_without_scrolling_sideways(width, height):
    layout = theme.layout_for(width, height)
    beside = 0 if layout.compact else layout.panel_width
    assert beside + layout.columns * layout.tile_width == width
    assert layout.compact or layout.tile_height >= theme.LEAST_TILE_HEIGHT
