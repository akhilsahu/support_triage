"""Measure a bounded sample of the creator's publishable artwork."""
import asyncio
import base64
import colorsys
import io
from statistics import median
from urllib.parse import urlsplit

from PIL import Image, ImageOps, ImageStat

from app.orchestra.ai.config import get_scraper_config
from app.orchestra.ai.ingestion.scraper.base import ScrapeError
from app.orchestra.ai.ingestion.scraper.providers import _stream_fetch
from app.orchestra.ai.ingestion.storage import materialize


def _sample(body, max_pixels):
    with Image.open(io.BytesIO(body)) as image:
        if image.width * image.height > max_pixels or min(image.size) < 32:
            return None
        ratio = image.width / image.height
        image.thumbnail((128, 128))
        rgb = ImageOps.exif_transpose(image).convert('RGBA')
        tile = Image.new('RGB', rgb.size, 'white')
        tile.paste(rgb, mask=rgb.getchannel('A'))
        return tile, ratio


async def creator_visual_style(works, uploads, runtime, *, contact_sheet=False):
    candidates = [(w['image'], None, 'Instagram') for w in works if w['instagram'] and w['image']]
    candidates += [(str(a.id), a, 'portfolio') for a in uploads]
    candidates += [(w['image'], None, 'portfolio') for w in works if not w['instagram'] and w['image']]
    unique = {}
    for row in candidates:
        unique.setdefault(row[0], row)
    candidates = list(unique.values())
    cfg = {**get_scraper_config('quick'), 'allow_private_hosts': False, 'timeout_s': 5}
    async def read(row):
        url, asset, origin = row
        try:
            if asset:
                async with materialize(asset.storage_key) as path:
                    if path.stat().st_size > runtime.max_asset_bytes:
                        return None
                    body = await asyncio.to_thread(path.read_bytes)
            else:
                parsed = urlsplit(url)
                if parsed.scheme != 'https' or parsed.username or parsed.password:
                    return None
                async with asyncio.timeout(7):
                    body, _, mime, _ = await _stream_fetch(url, cfg, max_bytes=min(runtime.max_asset_bytes, 4_000_000))
                if not mime.lower().startswith('image/'):
                    return None
            result = await asyncio.to_thread(_sample, body, runtime.max_asset_pixels)
            return (*result, origin) if result else None
        except (TimeoutError, ValueError, OSError, ScrapeError, Image.DecompressionBombError):
            return None

    samples = []
    for start in (0, 6):
        if len(samples) >= 3:
            break
        rows = await asyncio.gather(*(read(r) for r in candidates[start:start+6]))
        samples.extend(row for row in rows if row)
    if not samples:
        return None
    feed = [sample for sample in samples if sample[2] == 'Instagram']
    if len(feed) >= 3:
        samples = feed
    # Each image gets equal area: a panorama cannot drown out the rest of the grid.
    strip = Image.new('RGB', (48 * len(samples), 48))
    for i, (tile, _, _) in enumerate(samples):
        strip.paste(tile.resize((48, 48), Image.Resampling.BOX), (48*i, 0))
    bins = strip.quantize(colors=16, method=Image.Quantize.MEDIANCUT).convert('RGB').getcolors()
    def weight(entry):
        count, rgb = entry
        _, saturation, value = colorsys.rgb_to_hsv(*(n / 255 for n in rgb))
        return count ** .5 * saturation * min(value, 1-value+.3)
    _, tone = max(bins, key=weight)
    def fmt(values):
        return '#' + ''.join(f'{round(v):02X}' for v in values)
    hist = strip.convert('L').histogram()
    dark = sum(hist[:98]) > sum(hist) / 2
    saturation = ImageStat.Stat(strip.convert('HSV')).mean[1] / 255
    style = {'sampleCount': len(samples), 'instagramImages': sum(s[2] == 'Instagram' for s in samples),
            'medianAspectRatio': round(median(s[1] for s in samples),2),
            'contrast': round(ImageStat.Stat(strip.convert('L')).stddev[0]),
            'saturation': round(saturation,2), 'dark': dark, 'accent': fmt(tone),
            'canvas': fmt((18 if dark else 250)*.92 + n*.08 for n in tone),
            'palette': [fmt(rgb) for _,rgb in sorted(bins, reverse=True)[:4]]}

    if contact_sheet:
        tiles = samples[:min(6, runtime.design_image_limit)]
        sheet = Image.new("RGB", (128 * min(3, len(tiles)), 128 * ((len(tiles)+2)//3)), "#eeeeee")
        for i, (tile, _, _) in enumerate(tiles):
            sheet.paste(tile, (128*(i%3)+(128-tile.width)//2, 128*(i//3)+(128-tile.height)//2))
        buffer = io.BytesIO()
        sheet.save(buffer, "JPEG", quality=82)
        style["contactSheet"] = "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode()
    return style
