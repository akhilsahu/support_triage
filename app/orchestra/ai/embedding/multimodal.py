"""One configured visual embedding adapter for both document and query vectors."""
import base64
import math
import time

import httpx

from app.config import settings
from app.services.ai_usage import track_usage


def visual_config():
    return {'model': settings.YULLO_VISUAL_MODEL, 'dimensions': 1024}


def visual_collection(cfg):
    import hashlib
    identity = f"{cfg['model']}:{cfg['dimensions']}"
    return 'visual_images_v1_' + hashlib.sha256(identity.encode()).hexdigest()[:12]


def visual_available():
    return settings.YULLO_VISUAL_SEARCH_ENABLED and bool(settings.VOYAGE_API_KEY.strip())


async def embed_visual(text: str, image: bytes | None = None) -> list[float]:
    if not visual_available():
        raise ValueError('Visual search is not configured')
    content = []
    if text:
        content.append({'type': 'text', 'text': text})
    if image is not None:
        content.append({'type': 'image_base64', 'image_base64':
                        'data:image/webp;base64,' + base64.b64encode(image).decode('ascii')})
    if not content:
        raise ValueError('Visual embedding input is empty')
    cfg = visual_config()
    started = time.monotonic()
    try:
        async with httpx.AsyncClient(timeout=60, follow_redirects=False) as client:
            response = await client.post('https://api.voyageai.com/v1/multimodalembeddings',
                headers={'Authorization': f'Bearer {settings.VOYAGE_API_KEY}'},
                json={'model': cfg['model'], 'inputs': [{'content': content}],
                      'input_type': 'document' if image is not None else 'query', 'truncation': False})
            # Do not include provider response bodies or request images in errors/logs.
            if response.status_code != 200:
                raise RuntimeError(f'visual_provider_http_{response.status_code}')
            data = response.json()
        vector = data['data'][0]['embedding']
        if (not isinstance(vector, list) or len(vector) != cfg['dimensions']
                or any(type(value) not in (int, float) or not math.isfinite(value) for value in vector)
                or not any(vector)):
            raise ValueError('Invalid visual embedding response')
    except Exception as error:
        track_usage(kind='embedding', provider='voyage', model=cfg['model'],
                    latency_ms=int((time.monotonic() - started) * 1000),
                    ok=False, error_type=type(error).__name__)
        raise
    # Pixel billing cannot be represented by the text-token price estimator.
    track_usage(kind='embedding', provider='voyage', model=cfg['model'],
                latency_ms=int((time.monotonic() - started) * 1000),
                meta={'modality': 'image' if image is not None else 'text', 'pricing_unavailable': True})
    return vector
