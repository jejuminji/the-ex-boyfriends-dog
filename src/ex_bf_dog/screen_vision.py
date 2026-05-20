"""Lightweight screenshot helper — only what the chat client needs.

Uses Pillow's ImageGrab (Windows backend wraps GDI BitBlt).
"""
from __future__ import annotations

import base64
import io


def capture_desktop_png_data_url(max_side: int = 960) -> str | None:
    """Return a data URL of the current desktop, or None on failure."""
    try:
        from PIL import ImageGrab
    except ImportError:
        return None
    try:
        img = ImageGrab.grab(all_screens=True)
    except Exception:
        return None
    img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="PNG", optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}"
