"""PDF pages as web images (pypdfium2, Apache-2.0/BSD) and the content box of a drawing.

Unit plans from a sales album keep the whole page with its photos: a raster image is shown
as is, while an SVG with embedded photos stays refused by the SVG sanitizer (see
``assets.inspect_file``). Floor plans are cropped to the drawing itself, without the title
block and the empty paper around it.
"""

import io

import numpy as np
import pypdfium2 as pdfium
from PIL import Image

MAX_PIXELS = 20_000_000  # below the 24 MP that inspect_file accepts
UNIT_LONG_SIDE = 2600  # an A4 album page at about 3x
FLOOR_LONG_SIDE = 7000


class PdfRenderError(ValueError):
    """The PDF cannot be rendered (encrypted, empty or broken)."""


def render(data: bytes, long_side: int, page: int = 0) -> Image.Image:
    """Page ``page`` of a PDF as an RGB image whose longer side is about ``long_side`` px."""
    try:
        doc = pdfium.PdfDocument(data)
        try:
            if len(doc) <= page:
                raise PdfRenderError("no page")
            pg = doc[page]
            w, h = pg.get_size()
            scale = max(0.1, min(long_side / max(w, h), (MAX_PIXELS / (w * h)) ** 0.5))
            image = pg.render(scale=scale).to_pil().convert("RGB")
            pg.close()
            return image
        finally:
            doc.close()
    except pdfium.PdfiumError as exc:
        raise PdfRenderError(str(exc)) from exc


def _bands(counts: list[int], gap: int) -> list[tuple[int, int, int]]:
    """Runs of non-empty rows/columns merged across short gaps: (start, end, ink)."""
    out: list[tuple[int, int, int]] = []
    start, end, ink, empty = -1, -1, 0, 0
    for i, c in enumerate(counts):
        if c:
            if start < 0:
                start = i
            end, ink, empty = i, ink + c, 0
        elif start >= 0:
            empty += 1
            if empty > gap:
                out.append((start, end, ink))
                start, ink, empty = -1, 0, 0
    if start >= 0:
        out.append((start, end, ink))
    return out


def content_box(image: Image.Image, threshold: int = 200) -> tuple[int, int, int, int]:
    """Box (x0, y0, x1, y1) of the main drawing: the band with the most ink, rows then columns.

    A title line or a legend separated by blank paper is left out. The whole image when it is
    blank.
    """
    ink = np.asarray(image.convert("L")) < threshold
    h, w = ink.shape
    # Gaps under 10% (a corridor between two rows of flats) stay inside the drawing.
    row_bands = _bands(ink.sum(axis=1).tolist(), max(2, h // 10))
    if not row_bands:
        return 0, 0, w, h
    y0, y1, _ = max(row_bands, key=lambda b: b[2])
    col_bands = _bands(ink[y0 : y1 + 1].sum(axis=0).tolist(), max(2, w // 10))
    x0, x1, _ = max(col_bands, key=lambda b: b[2]) if col_bands else (0, w - 1, 0)
    return x0, y0, x1 + 1, y1 + 1


def drawing_image(data: bytes, *, crop: bool) -> bytes:
    """WebP of the first page: the whole page (unit plans) or the drawing only (floor plans)."""
    if crop:
        image = render(data, FLOOR_LONG_SIDE)
        x0, y0, x1, y1 = content_box(image)
        pad = round(0.01 * max(image.size))
        image = image.crop(
            (
                max(0, x0 - pad),
                max(0, y0 - pad),
                min(image.width, x1 + pad),
                min(image.height, y1 + pad),
            )
        )
    else:
        image = render(data, UNIT_LONG_SIDE)
    out = io.BytesIO()
    image.save(out, "WEBP", quality=90, method=6)
    return out.getvalue()
