"""Decode untrusted image bytes and create a metadata-free readable rendition."""
import io
import warnings

from PIL import Image, ImageOps

from app.config import settings


def prepare_image(raw: bytes) -> tuple[bytes, dict]:
    if not raw or len(raw) > 20 * 1024 * 1024:
        raise ValueError('Choose an image up to 20 MB')
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw)) as original:
                if original.format not in ('PNG', 'JPEG', 'WEBP'):
                    raise ValueError('Choose a PNG, JPG or WebP image')
                if original.width * original.height > settings.YULLO_IMAGE_MAX_PIXELS:
                    raise ValueError('Image dimensions are too large')
                if getattr(original, 'n_frames', 1) != 1:
                    raise ValueError('Choose a still image')
                original.load()
                oriented = ImageOps.exif_transpose(original)
                if 'A' in oriented.getbands() or 'transparency' in oriented.info:
                    rgba = oriented.convert('RGBA')
                    image = Image.new('RGB', rgba.size, 'white')
                    image.paste(rgba, mask=rgba.getchannel('A'))
                else:
                    image = oriented.convert('RGB')
                image.thumbnail((settings.YULLO_IMAGE_MAX_EDGE, settings.YULLO_IMAGE_MAX_EDGE))
                output = io.BytesIO()
                image.save(output, format='WEBP', quality=90, method=4)
                return output.getvalue(), {'width': image.width, 'height': image.height, 'mime_type': 'image/webp'}
    except (OSError, Image.DecompressionBombError, Image.DecompressionBombWarning) as error:
        raise ValueError('This image could not be read safely') from error
