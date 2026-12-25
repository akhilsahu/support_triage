"""Import the readable selection from a Finder text clipping."""
import plistlib
from xml.parsers.expat import ExpatError

from bs4 import BeautifulSoup


def clipping_text(body: bytes) -> str:
    try:
        fields = plistlib.loads(body)["UTI-Data"]
        text = fields.get("public.utf8-plain-text")
        if isinstance(text, bytes):
            text = text.decode("utf-8")
        if not text and isinstance(fields.get("public.html"), (bytes, str)):
            text = BeautifulSoup(fields["public.html"], "html.parser").get_text(" ", strip=True)
        if isinstance(text, str) and text.strip():
            return text.strip()
    except (plistlib.InvalidFileException, ExpatError, ValueError, AttributeError, TypeError, KeyError, OverflowError) as exc:
        raise ValueError("Invalid text clipping") from exc
    raise ValueError("No readable text")
