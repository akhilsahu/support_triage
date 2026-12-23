"""Read ruled raster tables by intersecting OCR word boxes with printed cells."""
import csv
import io
import math
import shutil
import subprocess
from collections import Counter, defaultdict
from statistics import median

import structlog

logger = structlog.get_logger()


def _runs(indices, gap=1):
    groups = []
    for value in indices:
        if not groups or value - groups[-1][-1] > gap:
            groups.append([])
        groups[-1].append(int(value))
    return [round(median(group)) for group in groups]


def _grids(ink):
    import numpy as np

    height, width = ink.shape
    groups = defaultdict(list)
    for y, line in enumerate(ink):
        edges = np.flatnonzero(np.diff(np.r_[False, line, False])).reshape(-1, 2)
        for x, end in edges[edges[:, 1] - edges[:, 0] > max(50, width * .18)]:
            groups[(round(int(x) / 4), round(int(end) / 4))].append(y)
    for (left, right), samples in groups.items():
        edges = _runs(samples, gap=4)
        if len(edges) < 4:
            continue
        x0, x1 = max(0, left * 4 - 3), min(width, right * 4 + 4)
        rows = []
        for top, bottom in zip(edges, edges[1:]):
            if 7 < bottom - top < min(height / 4, (x1 - x0) * .65):
                body = ink[top + 2:bottom - 1, x0:x1]
                columns = _runs(np.flatnonzero(body.mean(axis=0) >= .85))
                if 2 <= len(columns) <= 36 and columns[0] < 8 and columns[-1] >= x1 - x0 - 9:
                    rows.append((top, bottom, [x0 + x for x in columns]))
                    continue
            if len(rows) >= 3:
                yield rows
            rows = []
        if len(rows) >= 3:
            yield rows


def _ocr_words(page, grid_scale, language):
    import fitz

    scale = min(260 / 72, math.sqrt(12_000_000 / page.rect.get_area()))
    pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), colorspace=fitz.csGRAY)
    result = subprocess.run(['tesseract', 'stdin', 'stdout', '-l', language, 'tsv'],
                            input=pix.tobytes('png'), capture_output=True, timeout=45, check=True)
    factor = grid_scale / scale
    words = []
    for word in csv.DictReader(io.StringIO(result.stdout.decode()), delimiter='\t', quoting=csv.QUOTE_NONE):
        text = (word.get('text') or '').strip()
        if word['level'] == '5' and text:
            x, y, w, h = (int(word[k]) for k in ('left', 'top', 'width', 'height'))
            words.append(((x + w / 2) * factor, (y + h / 2) * factor, h * factor,
                          float(word['conf']), text))
    return words


def _cell(words):
    if not words:
        return ''
    # OCR sometimes interprets a pictogram beside its printed caption as a
    # word. Exclude oversized uncertain glyphs, never ordinary-size numbers.
    size = median(w[2] for w in words)
    lines = []
    for word in sorted(words, key=lambda w: w[1]):
        if word[2] > 1.65 * size and word[3] < 40:
            continue
        if not lines or word[1] - lines[-1][0][1] > .55 * size:
            lines.append([])
        lines[-1].append(word)
    return ' '.join(w[4].replace('|', '¦') for line in lines for w in sorted(line))


def _records(grid, ink, words):
    # Use recurring vertical rules. Interior strokes in a sign or picture
    # can span one row without being a column boundary.
    votes = Counter(x for _, _, xs in grid for x in xs)
    need = max(2, math.ceil(len(grid) * .4))
    stable = _runs(sorted(x for x in votes if sum(votes[i] for i in range(x-2, x+3)) >= need), gap=3)
    if len(stable) < 3:
        return
    headers = []
    for top, bottom, borders in grid:
        boundaries = [x for x in stable if any(abs(x-b) <= 3 for b in borders)]
        if len(boundaries) < 3 or boundaries[0] != stable[0] or boundaries[-1] != stable[-1]:
            headers = []
            continue
        if headers and (ink[top+4:bottom-3, stable[0]+3:stable[-1]-2].mean(axis=1) > .7).any():
            # Several partial row dividers inside a band indicate vertically
            # merged cells. Leave this band to vision rather than zip columns.
            continue
        cells = []
        for left, right in zip(boundaries, boundaries[1:]):
            inside = [w for w in words if left < w[0] < right and top < w[1] < bottom]
            parent = ''
            if not headers and inside:
                # A spanning parent heading above the leaf headers belongs to
                # all covered columns. Use only text below their dividing rule.
                import numpy as np
                divider = np.flatnonzero(ink[top+4:bottom-4, left+3:right-2].mean(axis=1) > .96)
                if len(divider) and any(w[1] > top+5+divider[-1] for w in inside):
                    dividing_y = top + 4 + divider[-1]
                    gaps = np.flatnonzero(~ink[dividing_y])
                    center = (left + right) // 2
                    lo = max(stable[0], max(gaps[gaps < center], default=0))
                    hi = min(stable[-1], min(gaps[gaps > center], default=ink.shape[1]))
                    parent = _cell([w for w in words if lo < w[0] < hi and top < w[1] < dividing_y])
                    inside = [w for w in inside if w[1] > dividing_y + 1]
            leaf = _cell(inside)
            cells.append(f"{parent} / {leaf}" if parent and leaf else leaf)
        repeated = headers and sum(a == b and bool(a) for a, b in zip(headers, cells)) >= max(2, len(headers)/2)
        if not headers or repeated:
            if boundaries == stable and all(c and len(c) <= 120 for c in cells):
                headers = cells
            continue
        labeled = []
        for left, right, value in zip(boundaries, boundaries[1:], cells):
            if not value:
                continue
            names = headers[stable.index(left):stable.index(right)]
            labeled.append(f"{' / '.join(names)}: {value}")
        if len(labeled) >= 2:
            yield '| ' + ' | '.join(labeled) + ' |'


def scanned_table_rows(page, language):
    """Return physical row transcriptions. Unresolved layouts stay on the vision path."""
    import fitz
    import numpy as np

    if not shutil.which('tesseract'):
        return []
    scale = min(2., math.sqrt(4_000_000 / page.rect.get_area()))
    pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), colorspace=fitz.csGRAY)
    ink = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width) < 120
    grids = list(_grids(ink))
    if not grids:
        return []
    try:
        words = _ocr_words(page, scale, language)
        return list(dict.fromkeys(row for grid in grids for row in _records(grid, ink, words)))
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        logger.warning('ingestion.pdf.scan_grid_ocr_unavailable', error=type(exc).__name__)
        return []


def _bands(mask):
    import numpy as np

    edges = np.flatnonzero(np.diff(np.r_[False, mask, False]))
    return [(int(start), int(end)) for start, end in edges.reshape(-1, 2)]


def _column_tables(ink):
    """Find regularly spaced data lines below a ruled header and persistent blank gutters."""
    bands = _bands(ink.mean(axis=1) > 0.012)
    groups = []
    for top, bottom in bands:
        height = bottom - top
        if (
            not groups
            or height < 6
            or not 0.75 <= height / (groups[-1][-1][1] - groups[-1][-1][0]) <= 1.35
            or not 0 < top - groups[-1][-1][1] < height * 0.8
        ):
            groups.append([])
        groups[-1].append((top, bottom))
    rules = [b for _, b in _bands(ink.mean(axis=1) > 0.28)]
    for rows in groups:
        if not 5 <= len(rows) <= 64:
            continue
        top, bottom = rows[0][0], rows[-1][1]
        height = median(b - a for a, b in rows)
        header = [y for y in rules if top - 11 * height < y < top]
        if len(header) < 2 or top - header[-1] > height * 4:
            continue
        gaps = [(a, b) for a, b in _bands(ink[top:bottom].sum(axis=0) < 2) if b - a > height * 0.45]
        cols = [
            (left, right)
            for (_, left), (right, _) in zip(gaps, gaps[1:])
            if right - left > height * 0.60
        ]
        if 3 <= len(cols) <= 20:
            yield max(0, int(header[0] - 3 * height)), rows, cols


def _column_ocr(gray, rows, column, language, *, binary):
    """OCR each physical cell in isolation; recover its row from coordinates, never text order."""
    from PIL import Image

    left, right = column
    pad = 0 if binary else 2
    stride = 2 * (max(b - a for a, b in rows) + 2 * pad) + 18
    sheet = Image.new("L", (2 * (right - left + 2 * pad) + 20, stride * len(rows)), 255)
    for index, (top, bottom) in enumerate(rows):
        cell = Image.fromarray(
            gray[max(0, top - pad) : bottom + pad, max(0, left - pad) : right + pad]
        )
        if binary:
            cell = cell.point(lambda value: 255 if value >= 145 else 0)
        sheet.paste(cell.resize((cell.width * 2, cell.height * 2)), (10, index * stride + 5))
    buf = io.BytesIO()
    sheet.save(buf, "PNG")
    proc = subprocess.run(
        ["tesseract", "stdin", "stdout", "-l", language, "--psm", "6", "tsv"],
        input=buf.getvalue(),
        capture_output=True,
        timeout=30,
        check=True,
    )
    values = [""] * len(rows)
    for word in csv.DictReader(
        io.StringIO(proc.stdout.decode()), delimiter="\t", quoting=csv.QUOTE_NONE
    ):
        if word["level"] == "5":
            index = (int(word["top"]) + int(word["height"]) // 2) // stride
            if 0 <= index < len(rows):
                values[index] += word["text"]
    return values


def _cell_key(value):
    import re

    value = "".join(value.casefold().split())
    if re.fullmatch(r"[+-]?\d{1,3}(,\d{3})+(\.\d+)?", value):
        value = value.replace(",", "")
    if value.startswith("0."):
        value = value[1:]
    return value


def _read_band(image, language, layout=False):
    from PIL import Image, ImageOps

    crop = Image.fromarray(image)
    crop = crop.resize((crop.width * 2, crop.height * 2))
    if not layout:
        crop = ImageOps.expand(crop, border=12, fill=255)
    buf = io.BytesIO()
    crop.save(buf, "PNG")
    command = ["tesseract", "stdin", "stdout", "-l", language, "--psm", "6"]
    result = subprocess.run(
        command + (["tsv"] if layout else []),
        input=buf.getvalue(),
        capture_output=True,
        timeout=30,
        check=True,
    )
    if layout:
        return list(
            csv.DictReader(
                io.StringIO(result.stdout.decode()), delimiter="\t", quoting=csv.QUOTE_NONE
            )
        )
    return " ".join(
        t for t in result.stdout.decode().split() if any(ch.isalnum() or ch in "%/()" for ch in t)
    ).strip("|: ")


def _unit_spans(gray, language):
    """Keep a numeric scale attached to its printed unit before resolving spanning cells."""
    boxes = []
    for word in _read_band(gray, language, layout=True):
        text = (word.get("text") or "").strip(":| ")
        if word["level"] != "5" or not text or not any(c.isalnum() for c in text):
            continue
        x = int(word["left"]) / 2
        end = x + int(word["width"]) / 2
        if boxes and boxes[-1][2][-1].isdigit() and any(c.isalpha() for c in text):
            first, _, scale = boxes.pop()
            boxes.append((first, end, scale + " " + text))
        else:
            boxes.append((x, end, text))
    return boxes


def _assign_units(centers, units):
    """Assign adjacent leaf ranges only when a printed unit is centered under the range."""
    from functools import lru_cache

    @lru_cache(None)
    def split(start, i):
        if i == len(units):
            return (0, []) if start == len(centers) else (float("inf"), [])
        best = float("inf"), []
        x, end, text = units[i]
        for stop in range(start + 1, len(centers) + 1):
            mid = (centers[start] + centers[stop - 1]) / 2
            error = abs((x + end) / 2 - mid)
            score, rest = split(stop, i + 1)
            if score + error**2 < best[0]:
                best = score + error**2, [text] * (stop - start) + rest
        return best

    if not units or len(units) > len(centers):
        return [""] * len(centers)
    score, labels = split(0, 0)
    spacing = min((b - a for a, b in zip(centers, centers[1:])), default=100)
    return labels if score <= len(units) * (0.45 * spacing) ** 2 else [""] * len(centers)


def _printed_headers(gray, header, top, cols, language):
    """Read parent, leaf and unit at physical boundaries shared with the data cells."""
    import numpy as np

    ink = gray[header:top] < 145
    rails = _bands(
        np.array([any(b - a > gray.shape[1] * 0.12 for a, b in _bands(line)) for line in ink])
    )
    if len(rails) != 3:
        return None

    def dividers(tier):
        start, end = rails[tier][1] + 1, rails[tier + 1][0] - 1
        band = ink[start:end]
        if end - start < 8:
            return []
        divs = []
        for a, b in _bands(band.any(axis=0)):
            if b - a > max(9, (end - start) * 0.2):
                continue
            marks = _bands(band[:, a:b].any(axis=1))
            if (
                len(marks) >= 2
                and all(e - s < 9 for s, e in marks)
                or len(marks) == 1
                and marks[0][1] - marks[0][0] >= 0.85 * (end - start)
            ):
                divs.append((a + b) // 2)
        return divs

    centers = [(a + b) // 2 for a, b in cols]
    leaf = dividers(1)
    inside = [[x for x in leaf if a < x < b] for a, b in zip(centers, centers[1:])]
    if any(len(group) != 1 for group in inside):
        return None
    edges = [max(0, cols[0][0] - 42), *(g[0] for g in inside), min(gray.shape[1], cols[-1][1] + 48)]
    parent = [x for x in edges[1:-1] if any(abs(x - y) <= 5 for y in dividers(0))]
    if not parent:
        return None
    group_edges = [edges[0], *parent, edges[-1]]
    unit_boxes = _unit_spans(gray[header + rails[2][1] + 2 : top - 2], language)
    labels = []
    for lo, hi in zip(group_edges, group_edges[1:]):
        members = [j for j, x in enumerate(centers) if lo < x < hi]
        parent_band = gray[header + rails[0][1] + 1 : header + rails[1][0] - 1, lo + 5 : hi - 4]
        parent_label = _read_band(parent_band, language) if (parent_band < 145).sum() > 15 else ""
        units = _assign_units(
            [centers[j] for j in members],
            [box for box in unit_boxes if lo < (box[0] + box[1]) / 2 < hi],
        )
        for j, unit in zip(members, units):
            leaf = gray[
                header + rails[1][1] + 1 : header + rails[2][0] - 1, edges[j] + 4 : edges[j + 1] - 3
            ]
            label = _read_band(leaf, language)
            if not label or not any(ch.isalnum() for ch in label):
                return None
            labels.append(" / ".join(filter(None, (parent_label, label, unit))))
    return labels if len(labels) == len(set(labels)) == len(cols) else None


def _table_views(gray, header, rows, cols):
    """Keep the printed header at its native x positions; mark each data cell in the gutters."""
    from PIL import Image, ImageDraw, ImageFont
    import base64

    font = ImageFont.load_default(size=18)
    left = max(0, cols[0][0] - 46)
    right = min(gray.shape[1], cols[-1][1] + 55)
    centers = [(a + b) // 2 - left for a, b in cols]
    header_image = Image.fromarray(gray[header : rows[0][0] - 1, left:right]).convert("RGB")
    headings = Image.new("RGB", (header_image.width, header_image.height + 36), "white")
    headings.paste(header_image)
    draw = ImageDraw.Draw(headings)
    for j, x in enumerate(centers, 1):
        draw.text((x, header_image.height + 3), str(j), anchor="mt", font=font, fill="navy")
    stride = max(b - a for a, b in rows) + 14
    data = Image.new("RGB", (right - left + 48, (len(rows) + 1) * stride), "white")
    draw = ImageDraw.Draw(data)
    for j, x in enumerate(centers, 1):
        draw.text((48 + x, 3), str(j), anchor="mt", font=font, fill="navy")
    for i, (top, bottom) in enumerate(rows, 1):
        y = i * stride
        data.paste(Image.fromarray(gray[top - 2 : bottom + 2, left:right]), (48, y + 3))
        draw.text((2, y + 3), str(i), font=font, fill="navy")
        draw.line((0, y, data.width, y), fill="lightblue")
    for (_, end), (start, _) in zip(cols, cols[1:]):
        x = 48 + (end + start) // 2 - left
        draw.line((x, 0, x, data.height), fill="lightblue")
    for image in (headings, data):
        buf = io.BytesIO()
        image.save(buf, "PNG")
        yield {
            "type": "image_url",
            "image_url": {
                "url": "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
            },
        }


def _table_transcription(text, width):
    import re

    data = {}
    for line in text.splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        match = re.fullmatch(r"R(\d+)", cells[0], re.I)
        if not match:
            continue
        index = int(match[1]) - 1
        if len(cells) == width + 1 and index not in data:
            data[index] = cells[1:]
    return data


def _row_read(image, row, cols, language):
    """Assign independently recognized words by x coordinate, including blank cells."""
    top, bottom = row
    cells = [""] * len(cols)
    for word in _read_band(image[max(0, top-3):bottom+3], language, layout=True):
        if word["level"] != "5":
            continue
        center = (int(word["left"]) + int(word["width"])/2) / 2
        for j, (left, right) in enumerate(cols):
            if left-2 < center < right+2:
                cells[j] += word["text"]
                break
    return cells


def _corroborated_row(images, row, cols, reads, i, language):
    horizontal = [_row_read(image, row, cols, language) for image in images]
    result = []
    for j, column in enumerate(reads):
        across = Counter(_cell_key(line[j]).rstrip(":") for line in horizontal)
        down = Counter(_cell_key(version[i]).rstrip(":") for version in column)
        agreed = [key for key in across if key and across[key] >= 2 and down[key] >= 2]
        original = next((line[j].rstrip(":") for line in horizontal
                         if len(agreed) == 1 and _cell_key(line[j]).rstrip(":") == agreed[0]), "")
        result.append(original)
    return result


def aligned_scan_rows(page, cfg):
    """Cross-check a cropped table transcription against independent positional cell OCR."""
    import fitz
    import numpy as np
    from app.orchestra.ai.ingestion.parsers.vision import vision_completion

    if not shutil.which("tesseract") or not cfg.pdf_scan_table_limit:
        return []
    scale = min(3.0, math.sqrt(6_000_000 / page.rect.get_area()))
    pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), colorspace=fitz.csGRAY)
    gray = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width)
    result = []
    for header, rows, cols in list(_column_tables(gray < 145))[: cfg.pdf_scan_table_limit]:
        try:
            # Supply the native header (including spanning headers and units) and every
            # physical value. Validate column count and row identity before accepting any column.
            labels = _printed_headers(gray, header, rows[0][0], cols, cfg.pdf_ocr_language)
            if not labels:
                continue
            prompt = (
                f"Transcribe only the last image, the numbered data grid with {len(cols)} columns. "
                "The first image is header context. Output one line per numbered row like "
                "R1|value|value. Copy every cell independently. Preserve repeated adjacent cells, "
                "empty fields, thousands separators and decimal points. No header or explanation."
            )
            text = vision_completion(
                cfg.vision_model,
                cfg.vision_max_tokens,
                [
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt},
                            *_table_views(gray, header, rows, cols),
                        ],
                    }
                ],
            )
            data = _table_transcription(text, len(cols))
            dark = np.where(gray < 180, 0, 255).astype(np.uint8)
            reads = [
                [
                    _column_ocr(image, rows, col, cfg.pdf_ocr_language, binary=b)
                    for image, b in ((gray, False), (gray, True), (dark, False))
                ]
                for col in cols
            ]
            binary = np.where(gray < 145, 0, 255).astype(np.uint8)
            for i, row in enumerate(rows):
                values = data.get(i)
                if values is None:
                    # Refusals, truncated grids or missing columns are never position-zipped.
                    # Keep only cells corroborated in both orthogonal OCR layouts.
                    values = _corroborated_row((gray, binary, dark), row, cols, reads, i, cfg.pdf_ocr_language)
                checked = []
                for j, (label, value) in enumerate(zip(labels, values)):
                    if value and any(_cell_key(value) == _cell_key(read[i]) for read in reads[j]):
                        checked.append(f"{label}: {value}")
                    elif j == 0:
                        break
                if len(checked) >= 3:
                    result.append("| " + " | ".join(checked) + " |")
        except Exception as exc:
            logger.warning("ingestion.pdf.aligned_table_unavailable", error_type=type(exc).__name__)
    return result
