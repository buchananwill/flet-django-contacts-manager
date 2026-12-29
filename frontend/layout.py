"""How the page divides a window of a given size."""

from dataclasses import dataclass
from math import ceil, floor

from frontend import theme


@dataclass(frozen=True)
class Layout:
    compact: bool
    panel_width: float
    columns: int
    tile_width: float
    tile_height: float
    page_height: float


def layout_for(width: float, height: float) -> Layout:
    if width < theme.COMPACT_BELOW:
        return Layout(
            compact=True,
            panel_width=width,
            columns=1,
            tile_width=width,
            tile_height=theme.COMPACT_TILE_HEIGHT,
            page_height=height - theme.COMPACT_MASTHEAD_HEIGHT,
        )
    panel_width = theme.WIDE_PANEL_WIDTH if width >= theme.WIDE_FROM else theme.PANEL_WIDTH
    pages_width = width - panel_width
    columns = max(1, round(pages_width / theme.IDEAL_TILE_WIDTH))
    # Tiles start on whole pixels, or a hairline shows between them; the panel takes the rest.
    tile_width = pages_width // columns
    # A whole number of rows fills the window, so no contact is cut off at rest.
    rows = max(1, floor(height / theme.LEAST_TILE_HEIGHT))
    return Layout(
        compact=False,
        panel_width=width - tile_width * columns,
        columns=columns,
        tile_width=tile_width,
        tile_height=max(theme.LEAST_TILE_HEIGHT, ceil(height / rows)),
        page_height=height,
    )


def count_size(layout: Layout, digits: int, *, truncated: bool) -> float | None:
    """The size of the total, or None where the rest of the masthead leaves no room for it."""
    if layout.compact:
        # On a phone there is room for the total or for the sentence that holds it.
        return None if truncated else theme.COMPACT_TITLE_SIZE
    widest = layout.panel_width / (max(theme.COUNT_LEAST_DIGITS, digits) + theme.COUNT_MARGIN)
    reserve = theme.COVER_RESERVE + (theme.TRUNCATED_RESERVE if truncated else 0)
    size = min(widest, layout.page_height - reserve)
    return size if size >= theme.COUNT_LEAST_SIZE else None
