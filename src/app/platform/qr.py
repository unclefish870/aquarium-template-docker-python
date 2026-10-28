"""QR codes as SVG, rendered on the server with segno (SEC-09, block `two-factor`).

Dark modules on a light ground, whatever the theme: authenticator apps read inverted codes badly.
"""

import segno


def svg(text: str) -> str:
    """Returns the QR code of the text as an SVG element for a page, without a script or a style."""
    return str(segno.make(text, error="m").svg_inline(scale=4, border=4, dark="#000", light="#fff"))
