from contextlib import closing
from datetime import date
from hmac import compare_digest
from io import BytesIO
import os
from pathlib import Path
import re
import secrets
import sqlite3

from flask import Flask, abort, redirect, render_template, request, send_file, session, url_for
from PIL import Image, ImageOps, UnidentifiedImageError
from pillow_heif import register_heif_opener

register_heif_opener(thumbnails=False, depth_images=False, aux_images=False)
LIMIT = 16 * 1024 * 1024
MAX_PIXELS = 30_000_000
Image.MAX_IMAGE_PIXELS = MAX_PIXELS
PREFIX = re.compile(r"/api/hassio_ingress/[a-zA-Z0-9_-]+/?")
SUPERVISOR_IP = "172.30.32.2"


def create_app(data_dir=None, ingress_only=True):
    app = Flask(__name__)
    root = Path(data_dir or os.environ.get("KILN_LEDGER_DATA", "/data"))
    root.mkdir(parents=True, exist_ok=True)
    db_file = root / "kiln-ledger.sqlite3"

    def db():
        conn = sqlite3.connect(db_file, timeout=10)
        conn.row_factory = sqlite3.Row
        return conn

    with closing(db()) as conn, conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS firings (
              id INTEGER PRIMARY KEY,
              fired_on TEXT NOT NULL,
              kiln TEXT NOT NULL,
              schedule TEXT NOT NULL,
              notes TEXT NOT NULL,
              photo BLOB NOT NULL
            );
            CREATE INDEX IF NOT EXISTS firings_date ON firings (fired_on DESC, id DESC);
        """)
        conn.execute("INSERT OR IGNORE INTO metadata VALUES ('secret', ?)", (secrets.token_hex(32),))
        app.secret_key = conn.execute("SELECT value FROM metadata WHERE key='secret'").fetchone()[0]

    app.config.update(
        MAX_CONTENT_LENGTH=LIMIT + 64 * 1024,
        MAX_FORM_MEMORY_SIZE=64 * 1024,
        MAX_FORM_PARTS=10,
        SESSION_COOKIE_NAME="kiln_ledger_session",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
    )

    base_app = app.wsgi_app

    def ingress(environ, start_response):
        if ingress_only and environ.get("REMOTE_ADDR") != SUPERVISOR_IP:
            start_response("403 Forbidden", [("Content-Type", "text/plain")])
            return [b"Open Kiln Ledger from Home Assistant."]
        prefix = environ.get("HTTP_X_INGRESS_PATH", "")
        if ingress_only and PREFIX.fullmatch(prefix):
            environ["SCRIPT_NAME"] = prefix.rstrip("/")
        return base_app(environ, start_response)

    app.wsgi_app = ingress

    def token():
        if "csrf" not in session:
            session["csrf"] = secrets.token_urlsafe(32)
        return session["csrf"]

    def show(form=None, error=None, status=200):
        kiln = request.args.get("kiln", "").strip()[:80]
        try:
            page = min(100000, max(1, int(request.args.get("page", "1"))))
        except ValueError:
            page = 1
        query = "SELECT id, fired_on, kiln, schedule, notes FROM firings"
        args = ()
        if kiln:
            query += " WHERE kiln = ? COLLATE NOCASE"
            args = (kiln,)
        with closing(db()) as conn:
            rows = conn.execute(query + " ORDER BY fired_on DESC, id DESC LIMIT 25 OFFSET ?",
                                (*args, (page - 1) * 24)).fetchall()
            kilns = conn.execute(
                "SELECT MIN(kiln) AS name FROM firings GROUP BY kiln COLLATE NOCASE ORDER BY name"
            ).fetchall()
        return render_template("index.html", rows=rows[:24], kilns=kilns, kiln=kiln, page=page,
                               has_next=len(rows) > 24, csrf=token(), error=error,
                               form=form if form is not None else {"kiln": kiln}), status

    @app.after_request
    def headers(response):
        response.headers.update({
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'none'; img-src 'self'; style-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'self'",
        })
        return response

    @app.get("/")
    def index():
        return show()

    @app.post("/firings")
    def add_firing():
        if not session.get("csrf") or not compare_digest(
                session["csrf"].encode(), request.form.get("csrf", "").encode()):
            return show(error="This form expired. Reload the page and try again.", status=403)
        values = {k: request.form.get(k, "").strip() for k in ("fired_on", "kiln", "schedule", "notes")}
        try:
            actual = date.fromisoformat(values["fired_on"])
            if actual.isoformat() != values["fired_on"]:
                raise ValueError
        except ValueError:
            return show(values, "Enter a valid firing date.", 400)
        for key, size in (("kiln", 80), ("schedule", 4000), ("notes", 4000)):
            if (key != "notes" and not values[key]) or len(values[key]) > size:
                return show(values, f"Check the {key} field (maximum {size} characters).", 400)
        photo = request.files.get("photo")
        if not photo or not photo.filename:
            return show(values, "Choose a cone photo.", 400)
        payload = photo.stream.read(LIMIT + 1)
        if len(payload) > LIMIT:
            return show(values, "Choose an image under 16 MB.", 413)
        try:
            with Image.open(BytesIO(payload), formats=("JPEG", "PNG", "WEBP", "HEIF")) as original:
                if original.width * original.height > MAX_PIXELS:
                    raise ValueError
                picture = ImageOps.exif_transpose(original)
                picture.thumbnail((1800, 1800), Image.Resampling.LANCZOS)
                rgb = picture.convert("RGB")
                rgb.info.clear()
                encoded = BytesIO()
                rgb.save(encoded, "JPEG", quality=88, optimize=True)
        except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError):
            return show(values, "That photo couldn’t be read. Try a JPEG, PNG, WebP or HEIC.", 400)
        with closing(db()) as conn, conn:
            conn.execute("INSERT INTO firings (fired_on, kiln, schedule, notes, photo) VALUES (?,?,?,?,?)",
                         (values["fired_on"], values["kiln"], values["schedule"], values["notes"], encoded.getvalue()))
        return redirect(url_for("index"), code=303)

    @app.errorhandler(413)
    def too_large(_):
        return show(error="The upload is too large. Choose a photo under 16 MB.", status=413)

    @app.get("/photos/<int:entry_id>")
    def image(entry_id):
        with closing(db()) as conn:
            row = conn.execute("SELECT photo FROM firings WHERE id = ?", (entry_id,)).fetchone()
        if row is None:
            abort(404)
        return send_file(BytesIO(row["photo"]), mimetype="image/jpeg", conditional=False)

    return app


if __name__ == "__main__":
    from waitress import serve

    # Drop forwarded headers other than the dedicated Home Assistant prefix;
    # enforce the Supervisor's direct peer address in the app.
    serve(create_app(), listen="0.0.0.0:8099", clear_untrusted_proxy_headers=True,
          max_request_body_size=LIMIT + 256 * 1024, threads=2)
