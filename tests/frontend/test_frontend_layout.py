import pytest

from frontend import theme
from frontend.layout import count_size, layout_for


@pytest.mark.parametrize(
    ("width", "height", "columns", "rows"),
    [(720, 500, 1, 2), (1280, 800, 3, 4), (1920, 1080, 5, 6), (3840, 2160, 11, 12)],
)
def test_whole_tiles_fill_the_window_beside_the_panel(width, height, columns, rows):
    layout = layout_for(width, height)
    assert layout.columns == columns
    assert layout.tile_width == int(layout.tile_width)
    assert theme.PANEL_WIDTH <= layout.panel_width < theme.WIDE_PANEL_WIDTH + columns
    # At most a pixel of each row is lost to rounding.
    assert height <= rows * layout.tile_height < height + rows


@pytest.mark.parametrize("width", [320, 390, 719])
def test_a_phone_shows_one_contact_across(width):
    layout = layout_for(width, 844)
    assert layout.compact
    assert (layout.columns, layout.tile_width) == (1, width)


@pytest.mark.parametrize("truncated", [False, True])
@pytest.mark.parametrize("height", [280, 320, 340, 390, 424, 600, 800])
def test_the_total_leaves_room_for_the_rest_of_the_panel(height, truncated):
    size = count_size(layout_for(844, height), 3, truncated=truncated)
    used = theme.COVER_RESERVE + (theme.TRUNCATED_RESERVE if truncated else 0)
    assert size is None or size + used <= height
    # It is dropped only when it would be too small to read.
    assert (size is None) is (height - used < theme.COUNT_LEAST_SIZE)
