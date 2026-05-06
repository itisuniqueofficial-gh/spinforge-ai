import re
from pathlib import Path

from PIL import Image, UnidentifiedImageError


ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
ALLOWED_STYLES = {"center_circular_360", "horizontal_360", "vertical_360", "smooth_logo_360"}
ALLOWED_DIRECTIONS = {"clockwise", "anticlockwise"}
ALLOWED_QUALITIES = {"720p", "1080p"}
HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")


def validate_image_file(path, extension):
    if extension.lower() not in ALLOWED_EXTENSIONS:
        return False, "Invalid image format. Use JPG, JPEG, PNG, or WEBP."
    try:
        with Image.open(path) as image:
            image.verify()
            if image.format not in ALLOWED_FORMATS:
                return False, "Invalid image content."
    except (UnidentifiedImageError, OSError):
        return False, "Invalid or corrupted image file."
    if Path(path).stat().st_size <= 0:
        return False, "Uploaded file is empty."
    return True, "Image is valid."


def _bool_value(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.lower().strip()
        if lowered in {"true", "1", "yes", "on"}:
            return True
        if lowered in {"false", "0", "no", "off", ""}:
            return False
    return None


def _int_value(value, default):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def normalize_generation_options(data):
    style = str(data.get("style") or data.get("movement_style") or "center_circular_360")
    remove_background = _bool_value(data.get("remove_background", False))
    duration = _int_value(data.get("duration", 5), 5)
    fps = _int_value(data.get("fps", 30), 30)
    direction = str(data.get("direction", "clockwise"))
    quality = str(data.get("quality", "1080p"))
    background_color = str(data.get("background_color", "#ffffff")).strip()

    checks = [
        (style in ALLOWED_STYLES, "Invalid rotation style selected."),
        (remove_background is not None, "Remove background must be Yes or No."),
        (1 <= duration <= 10, "Duration must be between 1 and 10 seconds."),
        (15 <= fps <= 30, "FPS must be between 15 and 30."),
        (direction in ALLOWED_DIRECTIONS, "Invalid direction selected."),
        (quality in ALLOWED_QUALITIES, "Invalid output quality selected."),
        (bool(HEX_RE.match(background_color)), "Background color must be a valid HEX color like #ffffff."),
    ]
    for ok, message in checks:
        if not ok:
            return False, message, {}
    return True, "Settings are valid.", {
        "style": style,
        "remove_background": remove_background,
        "duration": duration,
        "fps": fps,
        "direction": direction,
        "quality": quality,
        "background_color": background_color,
    }
