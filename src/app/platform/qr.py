"""QR codes as SVG, rendered on the server with segno (SEC-09, block `two-factor`).

Dark modules on a light ground, whatever the theme: authenticator apps read inverted codes badly.
"""

import segno

# The quiet zone around the code, in modules, as the standard asks.
BORDER = 4


def svg(text: str) -> str:
    """Returns the QR code of the text as an SVG element for a page, without a script or a style."""
    return str(
        segno.make(text, error="m").svg_inline(scale=4, border=BORDER, dark="#000", light="#fff")
    )


def path(text: str) -> tuple[int, str]:
    """Returns the QR code of the text for a template to draw (UI-03): no markup, only numbers.

    Returns:
        The side of the square in modules, with the quiet zone, and an SVG path of the dark ones.
    """
    code = segno.make(text, error="m")
    side = int(code.symbol_size(border=BORDER)[0])
    dark = (
        f"M{x} {y}h1v1h-1z"
        for y, row in enumerate(code.matrix_iter(border=BORDER))
        for x, module in enumerate(row)
        if module
    )
    return side, "".join(dark)
