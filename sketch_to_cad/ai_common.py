"""Provider-neutral pieces shared by the AI adapters: settings, limits, image checks, rejections."""

import hashlib
import json
import os
from pathlib import Path
import re

from .interpretation import DrawingSource

ROOT = Path(__file__).resolve().parents[1]
# Thinking models with drawing + CAD-view images can need well over 90 s under load.
REQUEST_TIMEOUT_SECONDS = 240
# Thinking tokens share this cap with the answer; 12000 cut off a real repair reply.
MAX_OUTPUT_TOKENS = 32768


class ProposalRejected(ValueError):
    """Our own reason for rejecting a reply. Safe to show: contains no raw model text."""


def rejection_reason(error: Exception) -> str | None:
    """Explain why a received reply was rejected, without echoing model output."""
    from pydantic import ValidationError
    if isinstance(error, ProposalRejected):
        return str(error)
    if isinstance(error, json.JSONDecodeError):
        return "the reply was not valid JSON (it may have been cut off)."
    if isinstance(error, ValidationError):
        whole = [item for item in error.errors() if not item["loc"] and item["type"] == "value_error"]
        if whole:  # our own model-level consistency rules; their text names no model output beyond IDs
            return "it was inconsistent: " + str(whole[0]["msg"]).removeprefix("Value error, ")[:200]
        fields = sorted({re.sub(r"[^A-Za-z0-9_/]", "", "/".join(str(p) for p in item["loc"]))[:60] or "root"
                         for item in error.errors()})
        return "its fields did not match the proposal format (" + ", ".join(fields[:6]) + ")."
    return None


SETTING_KEYS = ("ANTHROPIC_API_KEY", "CLAUDE_MODEL")


def settings() -> dict[str, str]:
    values = {}
    env_file = ROOT / ".env"
    if env_file.is_file():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip() in SETTING_KEYS:
                values[key.strip()] = value.strip().strip('"').strip("'")
    for key in SETTING_KEYS:
        if os.environ.get(key):
            values[key] = os.environ[key]
    return values


def read_verified_image(drawing: DrawingSource) -> tuple[bytes, str]:
    """Return the exact reviewed drawing bytes and MIME type, or refuse before any upload."""
    from PIL import Image
    import io
    content = drawing.path.read_bytes()
    if hashlib.sha256(content).hexdigest() != drawing.sha256:
        raise ValueError("Drawing changed before upload; please select it again.")
    try:
        with Image.open(io.BytesIO(content)) as image:
            if image.format not in {"PNG", "JPEG"} or image.width*image.height > 25_000_000:
                raise ValueError("Use a PNG/JPG image of at most 25 million pixels.")
            mime = "image/png" if image.format == "PNG" else "image/jpeg"
            image.verify()
    except (OSError, ValueError, Image.DecompressionBombError):
        raise ValueError("Use a valid PNG/JPG image of at most 25 million pixels. No image was uploaded.") from None
    return content, mime
