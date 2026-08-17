"""
Screenshot Utilities — Capture, annotate, encode, and compare screenshots.
"""
import base64
import io
import time
from pathlib import Path
from datetime import datetime
from typing import Optional

try:
    from PIL import Image, ImageDraw, ImageFont
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

from src.utils.config import Config


def generate_screenshot_path(offer_id: str = "general", suffix: str = "") -> Path:
    """Generate a timestamped screenshot path."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    name = f"{offer_id}_{timestamp}"
    if suffix:
        name += f"_{suffix}"
    name += ".png"
    return Config.SCREENSHOT_DIR / name


def encode_image_for_gemini(image_path: str | Path) -> Optional[dict]:
    """Encode an image for sending to Gemini Vision API.
    
    Returns dict with mime_type and base64 data, or None on failure.
    """
    path = Path(image_path)
    if not path.exists():
        return None

    with open(path, "rb") as f:
        image_data = f.read()

    # Determine MIME type
    suffix = path.suffix.lower()
    mime_map = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
    mime_type = mime_map.get(suffix, "image/png")

    return {
        "mime_type": mime_type,
        "data": base64.b64encode(image_data).decode("utf-8"),
    }


def resize_for_gemini(image_path: str | Path, max_size: int = 1024) -> Path:
    """Resize image if too large for efficient Gemini processing.
    
    Saves resized version alongside original with _resized suffix.
    Returns path to the resized image.
    """
    if not HAS_PIL:
        return Path(image_path)

    path = Path(image_path)
    img = Image.open(path)

    # Only resize if larger than max_size in either dimension
    if max(img.size) <= max_size:
        return path

    ratio = max_size / max(img.size)
    new_size = (int(img.width * ratio), int(img.height * ratio))
    img_resized = img.resize(new_size, Image.LANCZOS)

    resized_path = path.parent / f"{path.stem}_resized{path.suffix}"
    img_resized.save(resized_path)
    return resized_path


def compare_screenshots(path1: str | Path, path2: str | Path, threshold: float = 0.95) -> bool:
    """Compare two screenshots to detect if the screen changed.
    
    Returns True if images are similar (above threshold), False if different.
    Uses simple pixel comparison — not ML-based.
    """
    if not HAS_PIL:
        return False

    try:
        img1 = Image.open(path1).convert("RGB").resize((256, 256))
        img2 = Image.open(path2).convert("RGB").resize((256, 256))

        pixels1 = list(img1.getdata())
        pixels2 = list(img2.getdata())

        if len(pixels1) != len(pixels2):
            return False

        matching = sum(
            1 for p1, p2 in zip(pixels1, pixels2)
            if all(abs(c1 - c2) < 30 for c1, c2 in zip(p1, p2))
        )

        similarity = matching / len(pixels1)
        return similarity >= threshold

    except Exception:
        return False


def annotate_screenshot(
    image_path: str | Path,
    elements: list = None,
    highlight_text: str = None,
    output_path: str | Path = None,
) -> Optional[Path]:
    """Annotate a screenshot with bounding boxes around elements.
    
    Useful for debugging — shows where elements are detected.
    """
    if not HAS_PIL:
        return None

    path = Path(image_path)
    if not path.exists():
        return None

    img = Image.open(path)
    draw = ImageDraw.Draw(img)

    if elements:
        for el in elements:
            color = "lime" if el.clickable else "cyan"
            if highlight_text and highlight_text.lower() in el.display_text.lower():
                color = "red"
                # Thicker box for highlighted elements
                for offset in range(3):
                    draw.rectangle(
                        [el.x1 - offset, el.y1 - offset, el.x2 + offset, el.y2 + offset],
                        outline=color,
                    )
            else:
                draw.rectangle([el.x1, el.y1, el.x2, el.y2], outline=color)

            # Add text label
            if el.display_text:
                label = el.display_text[:30]
                draw.text((el.x1 + 2, el.y1 - 12), label, fill=color)

    if output_path is None:
        output_path = path.parent / f"{path.stem}_annotated{path.suffix}"

    img.save(output_path)
    return Path(output_path)
