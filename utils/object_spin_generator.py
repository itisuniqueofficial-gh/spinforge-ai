import math
import shutil
import subprocess
import uuid
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageFilter, ImageOps

try:
    from rembg import remove, new_session
except Exception:
    remove = None
    new_session = None


MAX_SOURCE_SIDE = 1800
ALPHA_THRESHOLD = 15
QUALITY_SIZE = {"720p": 720, "1080p": 1080}
_rembg_session = None


def debug(message):
    print(f"[spin-generator] {message}", flush=True)


def hex_to_rgba(value):
    value = value.lstrip("#")
    return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4)) + (255,)


def _session():
    global _rembg_session
    if new_session is None:
        return None
    if _rembg_session is None:
        _rembg_session = new_session("u2netp")
    return _rembg_session


def _load_image(path):
    image = ImageOps.exif_transpose(Image.open(path)).convert("RGBA")
    image.thumbnail((MAX_SOURCE_SIDE, MAX_SOURCE_SIDE), Image.Resampling.LANCZOS)
    debug(f"loaded image: {image.width}x{image.height}")
    return image


def _alpha_bbox(image):
    alpha = np.array(image.getchannel("A"))
    ys, xs = np.where(alpha > ALPHA_THRESHOLD)
    if len(xs) == 0 or len(ys) == 0:
        raise RuntimeError("No object detected after background removal. Try disabling background removal or upload a clearer image.")
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def _clean_alpha_edges(image):
    alpha = image.getchannel("A").filter(ImageFilter.MedianFilter(size=3)).filter(ImageFilter.GaussianBlur(radius=0.35))
    image.putalpha(alpha)
    return image


def _prepare_source(path, canvas_size, remove_background):
    image = _load_image(path)
    if remove_background:
        if remove is None:
            raise RuntimeError("Background removal is unavailable. Install rembg/onnxruntime or disable background removal.")
        try:
            debug("removing background")
            image = remove(image, session=_session()).convert("RGBA")
            image = _clean_alpha_edges(image)
            left, top, right, bottom = _alpha_bbox(image)
            pad = max(18, int(max(right - left, bottom - top) * 0.10))
            image = image.crop((max(0, left - pad), max(0, top - pad), min(image.width, right + pad), min(image.height, bottom + pad)))
            debug(f"cropped object: {image.width}x{image.height}")
        except Exception as exc:
            raise RuntimeError(f"Background removal failed. Try disabling background removal or upload a clearer image. ({exc})") from exc
    else:
        debug("background removal disabled; using full uploaded image")

    max_side = int(canvas_size * 0.70)
    scale = min(max_side / max(1, image.width), max_side / max(1, image.height), 1.0)
    resized = image.resize((max(2, round(image.width * scale)), max(2, round(image.height * scale))), Image.Resampling.LANCZOS)
    object_canvas = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    object_canvas.alpha_composite(resized, ((canvas_size - resized.width) // 2, (canvas_size - resized.height) // 2))
    debug(f"normalized object canvas: {canvas_size}x{canvas_size}")
    return object_canvas


def _center_paste(base, obj):
    paste_x = round((base.width - obj.width) / 2)
    paste_y = round((base.height - obj.height) / 2)
    base.alpha_composite(obj, (paste_x, paste_y))


def _skew_rgba(image, axis, skew):
    width, height = image.size
    src = np.float32([[0, 0], [width, 0], [width, height], [0, height]])
    if axis == "horizontal":
        dx = abs(skew) * width
        dst = np.float32([[dx if skew > 0 else 0, 0], [width if skew > 0 else width - dx, 0], [width - dx if skew > 0 else width, height], [0 if skew > 0 else dx, height]])
    else:
        dy = abs(skew) * height
        dst = np.float32([[0, dy if skew > 0 else 0], [width, 0 if skew > 0 else dy], [width, height - dy if skew > 0 else height], [0, height if skew > 0 else height - dy]])
    matrix = cv2.getPerspectiveTransform(src, dst)
    warped = cv2.warpPerspective(np.array(image), matrix, (width, height), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
    return Image.fromarray(warped, "RGBA")


def _transformed_object(object_canvas, style, index, total_frames, direction):
    progress = index / total_frames
    if direction == "anticlockwise" and style in {"horizontal_360", "vertical_360"}:
        progress = (1 - progress) % 1
    theta = progress * 2 * math.pi
    angle = progress * 360.0
    if direction == "anticlockwise" and style in {"center_circular_360", "smooth_logo_360"}:
        angle = -angle

    if style == "center_circular_360":
        return object_canvas.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)
    if style == "smooth_logo_360":
        scale = 0.98 + 0.02 * math.sin(theta)
        scaled = object_canvas.resize((max(2, round(object_canvas.width * scale)), max(2, round(object_canvas.height * scale))), Image.Resampling.BICUBIC)
        return scaled.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)
    if style == "horizontal_360":
        source = object_canvas if math.cos(theta) >= 0 else ImageOps.mirror(object_canvas)
        visible_width = max(0.06, abs(math.cos(theta)))
        compressed = source.resize((max(2, round(source.width * visible_width)), source.height), Image.Resampling.BICUBIC)
        return _skew_rgba(compressed, "horizontal", math.sin(theta) * 0.12)
    if style == "vertical_360":
        source = object_canvas if math.cos(theta) >= 0 else ImageOps.flip(object_canvas)
        visible_height = max(0.06, abs(math.cos(theta)))
        compressed = source.resize((source.width, max(2, round(source.height * visible_height))), Image.Resampling.BICUBIC)
        return _skew_rgba(compressed, "vertical", math.sin(theta) * 0.12)
    return object_canvas.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)


def _render_frame(object_canvas, canvas_size, background_rgba, style, index, total_frames, direction):
    canvas = Image.new("RGBA", (canvas_size, canvas_size), background_rgba)
    transformed = _transformed_object(object_canvas, style, index, total_frames, direction)
    _center_paste(canvas, transformed)
    return canvas.convert("RGB")


def _encode_ffmpeg(frame_dir, output_path, fps):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return False
    command = [ffmpeg, "-y", "-loglevel", "error", "-framerate", str(fps), "-i", str(frame_dir / "frame_%04d.png"), "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(output_path)]
    result = subprocess.run(command, capture_output=True, text=True, check=False, timeout=90)
    if result.returncode == 0 and output_path.exists() and output_path.stat().st_size > 0:
        return True
    debug(f"ffmpeg failed: {result.stderr.strip()}")
    return False


def _encode_opencv(frame_dir, output_path, fps, size, total_frames):
    writer = cv2.VideoWriter(str(output_path), cv2.VideoWriter_fourcc(*"mp4v"), fps, size)
    if not writer.isOpened():
        raise RuntimeError("OpenCV could not open MP4 writer")
    for index in range(1, total_frames + 1):
        frame = cv2.imread(str(frame_dir / f"frame_{index:04d}.png"))
        if frame is None:
            writer.release()
            raise RuntimeError(f"Missing generated frame {index}")
        writer.write(frame)
    writer.release()


def generate_object_spin_video(input_path, output_path, options=None):
    options = options or {}
    input_path = Path(input_path)
    output_path = Path(output_path)
    if not input_path.exists():
        raise FileNotFoundError("Uploaded image file does not exist")

    canvas_size = QUALITY_SIZE.get(options.get("quality", "1080p"), 1080)
    fps = int(options.get("fps", 30))
    duration = int(options.get("duration", 5))
    total_frames = duration * fps
    style = options.get("style", "center_circular_360")
    direction = options.get("direction", "clockwise")
    background_rgba = hex_to_rgba(options.get("background_color", "#ffffff"))
    job_id = output_path.stem.replace("generated_", "") or uuid.uuid4().hex
    frame_dir = output_path.parent / "frames" / job_id
    if frame_dir.exists():
        shutil.rmtree(frame_dir, ignore_errors=True)
    frame_dir.mkdir(parents=True, exist_ok=True)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        debug(f"job: {job_id}; style: {style}; remove_background: {options.get('remove_background')}; frames: {total_frames}")
        object_canvas = _prepare_source(input_path, canvas_size, bool(options.get("remove_background", False)))
        for index in range(total_frames):
            frame = _render_frame(object_canvas, canvas_size, background_rgba, style, index, total_frames, direction)
            frame.save(frame_dir / f"frame_{index + 1:04d}.png", quality=95)
        debug("combining frames into video")
        if not _encode_ffmpeg(frame_dir, output_path, fps):
            _encode_opencv(frame_dir, output_path, fps, (canvas_size, canvas_size), total_frames)
        if not output_path.exists() or output_path.stat().st_size <= 0:
            raise RuntimeError("Encoded video file is missing or empty")
        return {"frame_count": total_frames}
    finally:
        shutil.rmtree(frame_dir, ignore_errors=True)
