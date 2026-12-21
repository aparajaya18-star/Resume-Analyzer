import re
from collections import Counter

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


SECTION = re.compile(
    r"(?:(?:top|technical|professional|work|relevant|selected|core) )?"
    r"(?:skills|experience|education|projects|certifications|languages|publications|awards)", re.I
)


def column_flow(blocks, width, height):
    """Find repeated short sidebar blocks sharing a vertical band with body text."""
    body = [b for b in blocks if not b[6] and b[4].strip() and not page_number_only(b, height)]
    for percent in range(20, 81, 2):
        split = width * percent / 100
        left = [b for b in body if b[2] < split]
        right = [b for b in body if b[0] > split]
        if min(len(left), len(right)) < 2:
            continue
        top = max(min(b[1] for b in side) for side in (left, right))
        bottom = min(max(b[3] for b in side) for side in (left, right))
        if bottom - top < 72 or any(b[0] < split < b[2] and b[1] < bottom and b[3] > top for b in body):
            continue
        # Sparse columns require direct evidence of interleaved headings.
        for i, block in enumerate(body):
            label = block[4].strip().rstrip(":")
            if not SECTION.fullmatch(label) or not top <= block[1] < bottom:
                continue
            opposite = right if block in left else left
            for other in body[i+1:]:
                if other not in opposite:
                    break
                other_label = other[4].strip().rstrip(":")
                if (SECTION.fullmatch(other_label) and label.lower() != other_label.lower()
                        and any(b in (left if block in left else right) for b in body[i+1:])):
                    return True, (label, other_label)
        if all(sum(b[1] < bottom and b[3] > top for b in side) >= 3 for side in (left, right)):
            return True, None
    return False, None


def inspect_layout(page, blocks, stats):
    """Measure typography and collisions without exporting images or coordinates."""
    spans = [s for b in blocks if b["type"] == 0 for line in b["lines"]
             for s in line["spans"] if any(c.isalnum() for c in s["text"])]
    for span in spans:
        stats["sizes"][round(span["size"], 1)] += len(span["text"].strip())
        stats["fonts"].add(span["font"].split("+")[-1].split("-")[0])
    boxes = sorted((s["bbox"] for s in spans if len(s["text"].strip()) >= 5),
                   key=lambda box: box[1])
    for i, box in enumerate(boxes):
        a = pymupdf.Rect(box)
        for j in range(i + 1, len(boxes)):
            if boxes[j][1] >= a.y1:
                break
            b = pymupdf.Rect(boxes[j])
            if (a & b).get_area() > .5 * min(a.get_area(), b.get_area()):
                stats["overlap_pages"].append(page.number + 1)
                return


def load_pdf(uploaded_file, *, diagnostics=None):
    """Extract text blocks only. Image descriptors must never count as text."""
    stats = {"sizes": Counter(), "fonts": set(), "overlap_pages": []}
    text = []
    image_pages = []
    parallel_pages = []
    interruptions = []
    peak_words = 0
    linkedin_link = False
    with pymupdf.open(stream=uploaded_file.read(), filetype="pdf") as doc:
        pages = len(doc)
        for page in doc:
            textpage = page.get_textpage(flags=pymupdf.TEXTFLAGS_TEXT)
            blocks = page.get_text("blocks", textpage=textpage, sort=True)
            if diagnostics is not None:
                inspect_layout(page, textpage.extractDICT()["blocks"], stats)
                if any("linkedin" in b[4].lower() for b in blocks):
                    linkedin_link |= any("linkedin.com/" in link.get("uri", "").lower()
                                         for link in page.get_links())
            text_blocks = [b for b in blocks if b[6] == 0 and b[4].strip()]
            if all(page_number_only(b, page.cropbox.height) for b in text_blocks) and page.get_image_info():
                image_pages.append(page.number + 1)
            columns, interruption = column_flow(text_blocks, page.cropbox.width, page.cropbox.height)
            peak_words = max(peak_words, sum(len(b[4].split()) for b in text_blocks))
            if interruption:
                interruptions.append((page.number + 1, *interruption))
            if columns or parallel_text(blocks, page.cropbox.width):
                parallel_pages.append(page.number + 1)
            text.extend(b[4] for b in text_blocks)
    if diagnostics is not None:
        sizes = stats["sizes"]
        diagnostics.update(
            page_count=pages, linkedin_link=linkedin_link, peak_words=peak_words,
            interruptions=interruptions,
            dominant_size=sizes.most_common(1)[0][0] if sizes else None,
            small_text_pct=round(100 * sum(n for size, n in sizes.items() if size < 9)
                                 / max(1, sum(sizes.values()))),
            font_count=len(stats["fonts"]), overlap_pages=stats["overlap_pages"],
        )
        diagnostics["parallel_pages"] = parallel_pages
        diagnostics["image_pages_without_text"] = image_pages
    return "\n\n".join(text), pages
