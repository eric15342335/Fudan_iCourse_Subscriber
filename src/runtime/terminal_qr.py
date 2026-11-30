"""Print a QR code image in the terminal so it can be scanned from the screen.

The UIS login sends its QR code only as an image, so this reads the module grid
back out of the image (no QR encoder needed) and draws two rows of modules per
text line with Unicode half blocks.  Light modules are drawn as filled blocks,
so the code reads correctly on a dark terminal background.
"""

import io
import os
import time

from PIL import Image

QUIET_ZONE = 4  # blank modules around the code, as the QR spec asks
FINDER_MODULES = 7  # the corner finder squares are 7 modules wide


def qr_text(image: bytes) -> str:
    """Return the QR code in ``image`` as lines of half-block characters."""
    img = Image.open(io.BytesIO(image)).convert("L")
    width, height = img.size
    px = img.load()
    dark = [[px[x, y] < 128 for x in range(width)] for y in range(height)]
    rows = [y for y in range(height) if any(dark[y])]
    cols = [x for x in range(width) if any(row[x] for row in dark)]
    if not rows:
        raise ValueError("no QR code in the image")
    top, left = rows[0], cols[0]
    span = cols[-1] - left + 1

    # The top-left finder square gives a first estimate of the module size;
    # the whole span then gives the exact size.
    run = 0
    while run < span and dark[top][left + run]:
        run += 1
    if not run:
        raise ValueError("no finder square in the top-left corner")
    n = round(span * FINDER_MODULES / run)
    n = 21 + 4 * round((n - 21) / 4)  # QR codes are 21, 25, 29, ... modules wide
    if n < 21:
        raise ValueError("image is too small or blurred to read a QR code")
    module = span / n

    size = n + 2 * QUIET_ZONE
    grid = [[False] * size for _ in range(size + 1)]  # spare row for an odd size
    for r in range(n):
        for c in range(n):
            y = int(top + (r + 0.5) * module)
            x = int(left + (c + 0.5) * module)
            grid[r + QUIET_ZONE][c + QUIET_ZONE] = dark[y][x]

    blocks = {
        (False, False): "█", (False, True): "▀", (True, False): "▄", (True, True): " "
    }
    return "\n".join(
        "".join(blocks[grid[r][c], grid[r + 1][c]] for c in range(size))
        for r in range(0, size, 2)
    )


def show(image: bytes, path: str) -> None:
    """Save the QR ``image`` to ``path`` and print it, with what to do next."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(image)
    try:
        print(qr_text(image))
        where = f"above (also saved to {path})"
    except (OSError, ValueError):  # bad image, or a console that cannot print blocks
        where = f"saved to {path}"
    print(
        f"[Login] Scan the QR code {where} with the Fudan app "
        f"({time.strftime('%H:%M:%S')}, valid about 30 s)...",
        flush=True,
    )
