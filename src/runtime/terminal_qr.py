"""Draw a QR code image as text so it can be scanned from a terminal.

The UIS login sends its QR code only as an image, so this reads the module grid
back out of the image (no QR encoder needed) and prints two rows of modules per
text line with half-block characters.  Light modules are drawn as filled blocks,
so the code reads correctly on a dark terminal background.
"""

import io

from PIL import Image

DARK_BELOW = 128  # grey level under which a pixel counts as dark
FINDER_MODULES = 7  # the corner finder squares are 7 modules wide
MIN_MODULES = 21  # the smallest QR code is 21 modules wide
MODULES_STEP = 4  # each larger QR code is 4 modules wider
QUIET_ZONE = 4  # blank modules around the code, as the QR spec asks

# (upper module dark, lower module dark) -> character
_BLOCKS = {
    (False, False): "█",  # full block: both light
    (False, True): "▀",  # upper half block: upper light
    (True, False): "▄",  # lower half block: lower light
    (True, True): " ",  # both dark
}


def qr_text(image: bytes) -> str:
    """Return the QR code in ``image`` as lines of half-block characters."""
    return _render(_read_modules(image))


def _read_modules(image: bytes) -> list[list[bool]]:
    """Read the QR code's modules (True = dark) from the image's pixels."""
    img = Image.open(io.BytesIO(image)).convert("L")
    width, height = img.size
    pixels = img.tobytes()  # one byte per pixel in greyscale ("L") mode
    dark = [
        [pixels[y * width + x] < DARK_BELOW for x in range(width)]
        for y in range(height)
    ]
    rows = [y for y in range(height) if any(dark[y])]
    if not rows:
        raise ValueError("no QR code in the image")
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
    """Count the modules across the code, sized from the top-left finder square."""
    finder = next((i for i, is_dark in enumerate(top_row) if not is_dark), 0)
    if not finder:
        raise ValueError("no finder square in the top-left corner")
    n = round(len(top_row) * FINDER_MODULES / finder)
    # Snap to a real QR size, so one blurred pixel cannot shift the grid.
    n = MIN_MODULES + MODULES_STEP * round((n - MIN_MODULES) / MODULES_STEP)
    if n < MIN_MODULES:
        raise ValueError("the image is too small or blurred to read")
    return n


def _render(modules: list[list[bool]]) -> str:
    """Draw the modules two rows per line, inside a quiet zone."""
    size = len(modules) + 2 * QUIET_ZONE
    margin = [False] * QUIET_ZONE
    blank = [False] * size
    # One extra blank row at the bottom, so an odd row count still pairs up.
    grid = (
        [blank] * QUIET_ZONE
        + [margin + row + margin for row in modules]
        + [blank] * (QUIET_ZONE + 1)
    )
    return "\n".join(
        "".join(_BLOCKS[grid[r][c], grid[r + 1][c]] for c in range(size))
        for r in range(0, size, 2)
    )
