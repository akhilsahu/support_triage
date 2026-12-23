"""Locate captioned PDF figures and render their visible page region."""
import re

_CAPTION = re.compile(r'^(?:fig(?:ure)?\.?|diagram|chart|plate|photo(?:graph)?)\s+\d+[a-z]?\b', re.I)


def captioned_figures(blocks, page_number, config):
    images = [block for block in blocks if block['type'] == 1]
    if not images or len(images) > config.pdf_max_images_per_page:
        return []
    candidates = []
    for block in blocks:
        for line in block.get('lines', []):
            title = ' '.join(span['text'].strip() for span in line['spans']).strip()
            if _CAPTION.match(title):
                candidates.append((line['bbox'], title[:300]))
    matches = []
    for index, image in enumerate(images):
        if image['width'] * image['height'] < config.pdf_embedded_image_min_area:
            continue
        x0, y0, x1, y1 = image['bbox']
        for label_index, ((left, top, right, bottom), caption) in enumerate(candidates):
            overlap = min(right, x1) - max(left, x0)
            gap = max(top - y1, y0 - bottom, 0)
            if overlap > 0.5 * min(right - left, x1 - x0) and gap <= 32:
                matches.append((gap, index, label_index, caption))
    figures, used_images, used_labels = [], set(), set()
    for _, index, label_index, caption in sorted(matches):
        if index in used_images or label_index in used_labels:
            continue
        used_images.add(index)
        used_labels.add(label_index)
        figures.append({'page': page_number, 'index': index, 'bbox': list(images[index]['bbox']), 'caption': caption})
    return figures


def render_figure(path, figure, max_edge):
    import fitz
    with fitz.open(path) as doc:
        page = doc.load_page(figure['page'] - 1)
        clip = (fitz.Rect(figure['bbox']) * page.rotation_matrix) & page.rect
        if clip.is_empty or clip.is_infinite:
            raise ValueError('Invalid figure bounds')
        scale = min(2, max_edge / max(clip.width, clip.height))
        return page.get_pixmap(matrix=fitz.Matrix(scale, scale), clip=clip, alpha=False).tobytes('png')
