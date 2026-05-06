import os
import sqlite3
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from datetime import datetime, timezone
from pathlib import Path

from flask import Flask, Response, jsonify, render_template, request, send_from_directory, url_for
from werkzeug.exceptions import HTTPException
from werkzeug.utils import secure_filename

from utils.cleanup import cleanup_old_files
from utils.object_spin_generator import generate_object_spin_video
from utils.validators import ALLOWED_EXTENSIONS, normalize_generation_options, validate_image_file


BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "uploads"
OUTPUT_DIR = BASE_DIR / "outputs"
FRAMES_DIR = OUTPUT_DIR / "frames"
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "history.db"
MAX_UPLOAD_MB = int(os.environ.get("MAX_UPLOAD_MB", "12"))
RETENTION_HOURS = int(os.environ.get("OUTPUT_RETENTION_HOURS", "6"))
RATE_LIMIT_WINDOW = 60
RATE_LIMIT_MAX = 8
GENERATION_TIMEOUT_SECONDS = 180

rate_limit_store = {}
executor = ThreadPoolExecutor(max_workers=max(1, int(os.environ.get("GENERATION_WORKERS", "1"))))
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_MB * 1024 * 1024
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "change-this-secret")


def debug(message):
    print(f"[spinforge] {message}", flush=True)


def init_storage():
    for directory in (UPLOAD_DIR, OUTPUT_DIR, FRAMES_DIR, DATA_DIR):
        directory.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS generations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                upload_filename TEXT NOT NULL,
                output_filename TEXT,
                status TEXT NOT NULL,
                message TEXT,
                duration TEXT,
                fps TEXT,
                direction TEXT,
                background TEXT,
                output_size TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.commit()
    cleanup_old_files([UPLOAD_DIR, OUTPUT_DIR, FRAMES_DIR], RETENTION_HOURS * 3600)


def log_generation(upload_filename, output_filename, status, message, options):
    try:
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute(
                """
                INSERT INTO generations (upload_filename, output_filename, status, message, duration, fps, direction, background, output_size, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (upload_filename or "unknown", output_filename, status, message, str(options.get("duration", "")), str(options.get("fps", "")), options.get("direction", ""), options.get("background_color", ""), options.get("quality", ""), datetime.now(timezone.utc).isoformat()),
            )
            conn.commit()
    except Exception as exc:
        debug(f"history log failed: {exc}")


def recent_history(limit=25):
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        return conn.execute("SELECT output_filename, status, message, duration, fps, direction, background, output_size, created_at FROM generations ORDER BY id DESC LIMIT ?", (limit,)).fetchall()


def client_ip():
    forwarded = request.headers.get("X-Forwarded-For", "")
    return forwarded.split(",")[0].strip() if forwarded else (request.remote_addr or "unknown")


def rate_limited():
    now = time.time()
    ip = client_ip()
    recent = [stamp for stamp in rate_limit_store.get(ip, []) if now - stamp < RATE_LIMIT_WINDOW]
    if len(recent) >= RATE_LIMIT_MAX:
        rate_limit_store[ip] = recent
        return True
    recent.append(now)
    rate_limit_store[ip] = recent
    return False


def site_url(path=""):
    return f"{request.url_root.rstrip('/')}{path}"


def render_page(template, **context):
    defaults = {"canonical_url": site_url(request.path), "og_image": site_url(url_for("static", filename="images/og-preview.svg"))}
    defaults.update(context)
    return render_template(template, **defaults)


def json_error(message, status=400):
    debug(f"error {status}: {message}")
    return jsonify({"success": False, "message": message}), status


@app.after_request
def security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    return response


@app.before_request
def cleanup_request():
    cleanup_old_files([UPLOAD_DIR, OUTPUT_DIR, FRAMES_DIR], RETENTION_HOURS * 3600)


@app.errorhandler(413)
def too_large(_error):
    return json_error(f"File is too large. Maximum size is {MAX_UPLOAD_MB}MB.", 413)


@app.errorhandler(Exception)
def error_handler(error):
    if isinstance(error, HTTPException):
        if request.path.startswith("/api/"):
            return jsonify({"success": False, "message": error.description}), error.code
        return error
    debug(f"unhandled error: {error}")
    if request.path.startswith("/api/"):
        return jsonify({"success": False, "message": "Unexpected server error. Please try again."}), 500
    raise error


@app.get("/")
def index():
    return render_page("index.html", title="SpinForge AI | 360 Spin Video Generator", description="Create stable centered 360-style MP4 loops from one uploaded image.", page="home")


@app.get("/health")
def health():
    return jsonify({"status": "ok", "service": "spinforge-ai"})


@app.get("/generate")
@app.get("/tools/image-to-360-spin-video")
def generate_page():
    return render_page("generate.html", title="Generate a Stable 360 Spin Video | SpinForge AI", description="Upload one image and generate a centered, stable 360-style MP4 loop with optional background removal and custom background color.", page="generate", max_upload_mb=MAX_UPLOAD_MB)


@app.post("/api/upload")
def upload_image():
    try:
        if "image" not in request.files:
            return json_error("No image file was uploaded.", 400)
        file = request.files["image"]
        if not file or not file.filename:
            return json_error("Please choose an image file.", 400)
        original = secure_filename(file.filename)
        ext = Path(original).suffix.lower().lstrip(".")
        if ext not in ALLOWED_EXTENSIONS:
            return json_error("Invalid image format. Use JPG, JPEG, PNG, or WEBP.", 400)
        upload_name = f"{uuid.uuid4().hex}.{ext}"
        upload_path = UPLOAD_DIR / upload_name
        file.save(upload_path)
        valid, message = validate_image_file(upload_path, ext)
        if not valid:
            upload_path.unlink(missing_ok=True)
            return json_error(message, 400)
        debug(f"uploaded image path: {upload_path}")
        return jsonify({"success": True, "upload_id": upload_name, "file_size_kb": round(upload_path.stat().st_size / 1024, 1), "message": "Image uploaded successfully."})
    except Exception as exc:
        debug(f"upload failed: {exc}")
        return jsonify({"success": False, "message": "Upload failed. Please try another image."}), 500


@app.post("/api/generate")
def api_generate():
    upload_id = ""
    output_name = None
    options = {}
    try:
        if rate_limited():
            return json_error("Too many generation requests. Please wait a minute.", 429)
        data = request.get_json(silent=True) or {}
        valid, message, options = normalize_generation_options(data)
        if not valid:
            return json_error(message, 400)
        upload_id = secure_filename(str(data.get("image_id") or data.get("upload_id") or ""))
        if not upload_id:
            return json_error("Upload an image before generating.", 400)
        input_path = (UPLOAD_DIR / upload_id).resolve()
        if not str(input_path).startswith(str(UPLOAD_DIR.resolve())) or not input_path.exists() or not input_path.is_file():
            return json_error("Uploaded image was not found. Please upload again.", 404)
        output_name = f"generated_{uuid.uuid4().hex}.mp4"
        output_path = (OUTPUT_DIR / output_name).resolve()
        debug(f"generation options: {options}")
        future = executor.submit(generate_object_spin_video, input_path, output_path, options)
        result = future.result(timeout=GENERATION_TIMEOUT_SECONDS)
        if not output_path.exists() or output_path.stat().st_size <= 0:
            raise RuntimeError("Output video was not created.")
        log_generation(upload_id, output_name, "completed", "Video generated successfully", options)
        return jsonify({"success": True, "video_url": url_for("output_file", filename=output_name), "frame_count": result.get("frame_count", 0), "message": "Video generated successfully"})
    except TimeoutError:
        if output_name:
            (OUTPUT_DIR / output_name).unlink(missing_ok=True)
        log_generation(upload_id, None, "failed", "Generation timed out", options)
        return jsonify({"success": False, "message": "Video generation timed out. Try 720p or a shorter duration."}), 504
    except Exception as exc:
        if output_name:
            (OUTPUT_DIR / output_name).unlink(missing_ok=True)
        log_generation(upload_id, None, "failed", str(exc), options)
        return jsonify({"success": False, "message": f"Video generation failed: {exc}"}), 500


@app.get("/outputs/<path:filename>")
def output_file(filename):
    safe = secure_filename(filename)
    if safe != filename or not safe.endswith(".mp4"):
        return json_error("Invalid output path.", 400)
    if not (OUTPUT_DIR / safe).exists():
        return json_error("Output video was not found.", 404)
    return send_from_directory(OUTPUT_DIR, safe, as_attachment=False, mimetype="video/mp4")


@app.get("/privacy-policy")
def privacy():
    return render_page("privacy.html", title="Privacy Policy | SpinForge AI", description="How SpinForge AI handles temporary uploads and generated videos.", page="privacy")


@app.get("/terms")
def terms():
    return render_page("terms.html", title="Terms of Use | SpinForge AI", description="Terms for using the 360 spin video generator.", page="terms")


@app.get("/contact")
def contact():
    return render_page("contact.html", title="Contact | SpinForge AI", description="Contact SpinForge AI for support and feedback.", page="contact")


@app.get("/history")
def history():
    return render_page("history.html", title="Generation History | SpinForge AI", description="Recent local generation jobs.", page="history", generations=recent_history())


@app.get("/robots.txt")
def robots_txt():
    return Response(f"User-agent: *\nAllow: /\nSitemap: {site_url('/sitemap.xml')}\n", mimetype="text/plain")


@app.get("/sitemap.xml")
def sitemap_xml():
    pages = ["/", "/generate", "/tools/image-to-360-spin-video", "/privacy-policy", "/terms", "/contact", "/health"]
    urls = "".join(f"<url><loc>{site_url(path)}</loc><changefreq>weekly</changefreq><priority>{'1.0' if path == '/' else '0.7'}</priority></url>" for path in pages)
    return Response(f"<?xml version='1.0' encoding='UTF-8'?><urlset xmlns='http://www.sitemaps.org/schemas/sitemap/0.9'>{urls}</urlset>", mimetype="application/xml")


if __name__ == "__main__":
    init_storage()
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")), debug=os.environ.get("FLASK_ENV") == "development", threaded=True)
else:
    init_storage()
