"""Render a QR code image as text so it can be scanned from a terminal.

The UIS login only sends the QR code as an image, so this module reads the module
grid directly from the image (no QR encoder needed) and prints two rows per line
with half-block characters. Light modules are drawn as filled blocks, so it works
only on a dark terminal background.
"""

import io

from PIL import Image

DARK_BELOW = 128  # grey level below which a pixel counts as dark
FINDER_MODULES = 7  # corner finder squares are 7 modules wide
MIN_MODULES = 21  # smallest QR code is 21 modules wide
MODULES_STEP = 4  # each larger QR code is 4 modules wider
QUIET_ZONE = 4  # blank modules around the code per the QR spec

# (upper module dark, lower module dark) -> character
_BLOCKS = {
    (False, False): "\u2588",  # full block: both light
    (False, True): "\u2580",  # upper half block: upper light
    (True, False): "\u2584",  # lower half block: lower light
    (True, True): " ",  # both dark
}


def qr_text(image: bytes) -> str:
    """Return the QR code in ``image`` as lines of half-block characters."""
    return _render(_read_modules(image))


def _read_modules(image: bytes) -> list[list[bool]]:
    """Read the QR code modules (True = dark) from the image pixels."""
    img = Image.open(io.BytesIO(image)).convert("L")
    width, height = img.size
    pixels = img.tobytes()  # one byte per pixel in greyscale ("L") mode
    dark = [
        [pixels[y * width + x] < DARK_BELOW for x in range(width)]
        for y in range(height)
    ]
    rows = [y for y in range(height) if any(dark[y])]
    if not rows:
        raise ValueError("No QR code in the image")
    cols = [x for x in range(width) if any(row[x] for row in dark)]
    top, left = rows[0], cols[0]
    span = cols[-1] - left + 1
    n = _module_count(dark[top][left : left + span])
    module = span / n
    return [
        [
            dark[int(top + (r + 0.5) * module)][int(left + (c + 0.5) * module)]
            for c in range(n)
        ]
        for r in range(n)
    ]


def _module_count(top_row: list[bool]) -> int:
    """Count the modules across the QR code using the top-left finder square."""
    finder = next((i for i, is_dark in enumerate(top_row) if not is_dark), 0)
    if not finder:
        raise ValueError("No finder square in the top-left corner")
    n = round(len(top_row) * FINDER_MODULES / finder)
    # Snap to a valid QR size so one blurred pixel cannot shift the grid.
    n = MIN_MODULES + MODULES_STEP * round((n - MIN_MODULES) / MODULES_STEP)
    if n < MIN_MODULES:
        raise ValueError("Image is too small or blurred to read")
    return n


def _render(modules: list[list[bool]]) -> str:
    """Draw the modules two rows per line inside a quiet zone."""
    size = len(modules) + 2 * QUIET_ZONE
    margin = [False] * QUIET_ZONE
    blank = [False] * size
    # Add one extra blank row at the bottom so an odd row count still pairs up.
    grid = (
        [blank] * QUIET_ZONE
        + [margin + row + margin for row in modules]
        + [blank] * (QUIET_ZONE + 1)
    )
    return "\n".join(
        "".join(_BLOCKS[grid[r][c], grid[r + 1][c]] for c in range(size))
        for r in range(0, size, 2)
    )
