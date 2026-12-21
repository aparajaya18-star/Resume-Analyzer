from functools import lru_cache
from pathlib import Path

import pymupdf
from jinja2 import Environment, FileSystemLoader

template = Environment(
    loader=FileSystemLoader(Path(__file__).resolve().parents[1] / "templates"),
    autoescape=True,
).get_template("resume.html")


@lru_cache(maxsize=1)
def weasy_engine():
    try:
        from weasyprint import HTML
        return HTML
    except (ImportError, OSError):
        return None


def pdf_bytes(html):
    engine = weasy_engine()
    if engine:
        return engine(string=html).write_pdf()

    # Native Pango may be absent on desktop installs.
    story = pymupdf.Story(html=html)
    page = pymupdf.paper_rect("letter")
    body = page + (50, 43, -50, -43)

    def next_page(number, filled):
        if number >= 100:
            raise ValueError("Could not paginate resume")
        return page, body, None

    with story.write_with_links(next_page) as document:
        return document.tobytes(garbage=3, deflate=True)
