import re

import pymupdf


PAGE_NUMBER = re.compile(r"(?:page\s*)?\d+(?:\s*(?:of|/)\s*\d+)?", re.I)


def page_number_only(block, height):
    """Ignore standalone page numbers in the margins when checking text coverage."""
    return (block[3] <= height * .12 or block[1] >= height * .88) and bool(
        PAGE_NUMBER.fullmatch(block[4].strip())
    )


def parallel_text(blocks, width):
    """Flag substantial side-by-side blocks, excluding short dates and labels."""
    left, right = [], []
    for x0, y0, x1, y1, text, _, kind in blocks:
        if kind or len(text.split()) < 8:
            continue
        if x1 < width * .55:
            left.append((x1, y0, y1))
        elif x0 > width * .3:
            right.append((x0, y0, y1))
    return any(x1 < x0 and min(bottom, end) - max(top, start) >= 25
               for x1, top, bottom in left for x0, start, end in right)


def load_pdf(uploaded_file, *, diagnostics=None):
    """Extract text blocks only. Image descriptors must never count as text."""
    text = []
    image_pages = []
    parallel_pages = []
    with pymupdf.open(stream=uploaded_file.read(), filetype="pdf") as doc:
        pages = len(doc)
        for page in doc:
            blocks = page.get_text("blocks", sort=True)
            text_blocks = [b for b in blocks if b[6] == 0 and b[4].strip()]
            if all(page_number_only(b, page.cropbox.height) for b in text_blocks) and page.get_image_info():
                image_pages.append(page.number + 1)
            if parallel_text(blocks, page.cropbox.width):
                parallel_pages.append(page.number + 1)
            text.extend(b[4] for b in text_blocks)
    if diagnostics is not None:
        diagnostics["parallel_pages"] = parallel_pages
        diagnostics["image_pages_without_text"] = image_pages
    return "\n\n".join(text), pages
