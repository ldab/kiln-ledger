from contextlib import closing
from datetime import date
from hmac import compare_digest
from io import BytesIO
import os
from pathlib import Path
import re
import secrets
import sqlite3

from flask import Flask, abort, jsonify, redirect, render_template, request, send_file, session, url_for
from PIL import Image, ImageOps, UnidentifiedImageError
from pillow_heif import register_heif_opener

register_heif_opener(thumbnails=False, depth_images=False, aux_images=False)
LIMIT = 48 * 1024 * 1024
MAX_PIXELS = 60_000_000
PHOTO_EDGE = 1600
ENERGY = re.compile(r"[0-9]{1,6}(?:[.,][0-9]{1,3})?")
HISTORY_VIEWS = ("list", "cards", "grid")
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
              photo BLOB NOT NULL,
              energy_wh INTEGER,
              cone TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS choices (
              id INTEGER PRIMARY KEY,
              kind TEXT NOT NULL CHECK (kind IN ('kiln', 'schedule')),
              value TEXT NOT NULL COLLATE NOCASE,
              UNIQUE (kind, value)
            );
            INSERT OR IGNORE INTO choices (kind, value)
              SELECT 'kiln', kiln FROM firings WHERE kiln <> '';
            INSERT OR IGNORE INTO choices (kind, value)
              SELECT 'schedule', schedule FROM firings WHERE schedule <> '';
            CREATE INDEX IF NOT EXISTS firings_date ON firings (fired_on DESC, id DESC);
        """)
        columns = {column["name"] for column in conn.execute("PRAGMA table_info(firings)")}
        if "energy_wh" not in columns:
            conn.execute("ALTER TABLE firings ADD COLUMN energy_wh INTEGER")
        if "cone" not in columns:
            conn.execute("ALTER TABLE firings ADD COLUMN cone TEXT NOT NULL DEFAULT ''")
        conn.execute("INSERT OR IGNORE INTO metadata VALUES ('secret', ?)", (secrets.token_hex(32),))
        app.secret_key = conn.execute("SELECT value FROM metadata WHERE key='secret'").fetchone()[0]

    app.config.update(
        MAX_CONTENT_LENGTH=LIMIT + 64 * 1024,
        MAX_FORM_MEMORY_SIZE=500_000,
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

    def valid_token():
        return bool(session.get("csrf")) and compare_digest(
            session["csrf"].encode(), request.form.get("csrf", "").encode()
        )

    def choice_id(raw):
        try:
            number = int(raw)
            return number if 0 < number <= 2**63 - 1 else None
        except (ValueError, TypeError):
            return None

    def get_firing(entry_id):
        if not 0 < entry_id <= 2**63 - 1:
            abort(404)
        with closing(db()) as conn:
            row = conn.execute("""
                SELECT f.id, f.fired_on, f.notes, f.energy_wh, f.cone, length(f.photo) > 0 AS has_photo,
                       k.id AS kiln_id, s.id AS schedule_id
                FROM firings f
                LEFT JOIN choices k ON k.kind = 'kiln' AND k.value = f.kiln
                LEFT JOIN choices s ON s.kind = 'schedule' AND s.value = f.schedule
                WHERE f.id = ?
            """, (entry_id,)).fetchone()
        if row is None:
            abort(404)
        return row

    def render_log(form=None, error=None, status=200, entry=None):
        with closing(db()) as conn:
            choices = {
                kind: conn.execute("SELECT id, value FROM choices WHERE kind = ? ORDER BY value", (kind,)).fetchall()
                for kind in ("kiln", "schedule")
            }
        if form is None and entry is not None:
            form = dict(entry)
            form["energy_kwh"] = "" if entry["energy_wh"] is None else format_kwh(entry["energy_wh"])
        if form is None:
            form = {
                "kiln_id": choice_id(request.args.get("kiln_id")),
                "schedule_id": choice_id(request.args.get("schedule_id")),
            }
        return render_template("log.html", kilns=choices["kiln"], schedules=choices["schedule"],
                               csrf=token(), error=error, form=form, entry=entry), status

    @app.template_filter("kwh")
    def format_kwh(wh):
        whole, fraction = divmod(wh, 1000)
        return f"{whole}.{fraction:03d}".rstrip("0").rstrip(".")

    @app.after_request
    def headers(response):
        response.headers.update({
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'none'; img-src 'self' blob:; style-src 'self'; script-src 'self'; connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'self'",
        })
        return response

    @app.get("/")
    def index():
        requested_view = request.args.get("view")
        if requested_view == "photos":
            requested_view = "grid"
        if requested_view in HISTORY_VIEWS:
            session["history_view"] = requested_view
        view = session.get("history_view", "list")
        if view == "photos":
            view = "grid"
            session["history_view"] = view
        kiln = request.args.get("kiln", "").strip()[:80]
        cone = request.args.get("cone", "").strip()[:24]
        try:
            page = min(100000, max(1, int(request.args.get("page", "1"))))
        except ValueError:
            page = 1
        query = "SELECT id, fired_on, kiln, cone, schedule, notes, energy_wh, length(photo) > 0 AS has_photo FROM firings"
        filters, args = [], []
        if kiln:
            filters.append("kiln = ? COLLATE NOCASE")
            args.append(kiln)
        if cone:
            filters.append("cone = ? COLLATE NOCASE")
            args.append(cone)
        if filters:
            query += " WHERE " + " AND ".join(filters)
        with closing(db()) as conn:
            rows = conn.execute(query + " ORDER BY fired_on DESC, id DESC LIMIT 25 OFFSET ?",
                                (*args, (page - 1) * 24)).fetchall()
            kilns = conn.execute("SELECT id, value FROM choices WHERE kind = 'kiln' ORDER BY value").fetchall()
            cones = [row[0] for row in conn.execute("""
                SELECT min(cone) FROM firings WHERE cone <> ''
                GROUP BY cone COLLATE NOCASE ORDER BY min(cone) COLLATE NOCASE
            """)]
        if cone and not any(value.casefold() == cone.casefold() for value in cones):
            cones.append(cone)
        selected = next((item["id"] for item in kilns if item["value"].casefold() == kiln.casefold()), None)
        return render_template("index.html", rows=rows[:24], kilns=kilns, kiln=kiln, cones=cones, cone=cone,
                               page=page, view=view, views=HISTORY_VIEWS, has_next=len(rows) > 24,
                               selected_kiln=selected)

    @app.get("/log")
    def log():
        return render_log()

    @app.get("/firings/<int:entry_id>/edit")
    def edit_firing(entry_id):
        return render_log(entry=get_firing(entry_id))

    @app.post("/choices/<kind>")
    def add_choice(kind):
        if kind not in ("kiln", "schedule"):
            abort(404)
        wants_json = request.accept_mimetypes.best_match(("text/html", "application/json")) == "application/json"

        def error(message, status):
            return (jsonify(error=message), status) if wants_json else render_log(error=message, status=status)

        if not valid_token():
            return error("This form expired. Reload the page and try again.", 403)
        value = request.form.get("value", "").strip()
        limit = 80 if kind == "kiln" else 4000
        if not value or len(value) > limit:
            return error(f"Enter a {kind} of at most {limit} characters.", 400)
        with closing(db()) as conn, conn:
            conn.execute("INSERT OR IGNORE INTO choices (kind, value) VALUES (?, ?)", (kind, value))
            saved = conn.execute("SELECT id, value FROM choices WHERE kind = ? AND value = ?", (kind, value)).fetchone()
        if wants_json:
            return jsonify(id=str(saved["id"]), value=saved["value"])
        return redirect(url_for("log", **{f"{kind}_id": saved["id"]}), code=303)

    @app.post("/firings")
    @app.post("/firings/<int:entry_id>/edit")
    def save_firing(entry_id=None):
        entry = get_firing(entry_id) if entry_id is not None else None
        if not valid_token():
            return render_log(error="This form expired. Reload the page and try again.", status=403, entry=entry)
        values = {k: request.form.get(k, "").strip() for k in ("fired_on", "notes", "energy_kwh", "cone")}

        def invalid(message, status=400):
            return render_log(values, message, status, entry)

        values["kiln_id"] = choice_id(request.form.get("kiln_id"))
        schedule_field = request.form.get("schedule_id", "")
        values["schedule_id"] = choice_id(schedule_field)
        try:
            actual = date.fromisoformat(values["fired_on"])
            if actual.isoformat() != values["fired_on"]:
                raise ValueError
        except ValueError:
            return invalid("Enter a valid firing date.")
        with closing(db()) as conn:
            kiln = conn.execute("SELECT value FROM choices WHERE kind = 'kiln' AND id = ?", (values["kiln_id"],)).fetchone()
            schedule = conn.execute("SELECT value FROM choices WHERE kind = 'schedule' AND id = ?", (values["schedule_id"],)).fetchone()
        if kiln is None:
            return invalid("Choose a saved kiln or add one first.")
        if schedule_field and schedule is None:
            return invalid("Choose a saved schedule or leave it blank.")
        if len(values["cone"]) > 24:
            return invalid("Enter a cone of up to 24 characters.")
        if len(values["notes"]) > 4000:
            return invalid("Notes can be up to 4,000 characters.")
        energy_wh = None
        if energy := values["energy_kwh"]:
            if not ENERGY.fullmatch(energy):
                return invalid("Enter energy in kWh using up to three decimal places, or leave it blank.")
            whole, _, fraction = energy.replace(",", ".").partition(".")
            energy_wh = int(whole) * 1000 + int(fraction.ljust(3, "0"))
        photo = request.files.get("photo")
        photo_bytes = None
        if photo and photo.filename:
            photo.stream.seek(0, os.SEEK_END)
            size = photo.stream.tell()
            photo.stream.seek(0)
            if size > LIMIT:
                return invalid("Choose an image under 48 MB.", 413)
            try:
                with Image.open(photo.stream, formats=("JPEG", "PNG", "WEBP", "HEIF")) as original:
                    if original.width * original.height > MAX_PIXELS:
                        return invalid("This photo has too many pixels. Try a smaller copy.")
                    picture = ImageOps.exif_transpose(original)
                    picture.thumbnail((PHOTO_EDGE, PHOTO_EDGE), Image.Resampling.LANCZOS)
                    rgb = picture.convert("RGB")
                    rgb.info.clear()
                    encoded = BytesIO()
                    rgb.save(encoded, "JPEG", quality=84, optimize=True)
            except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError):
                return invalid("That photo couldn’t be read. Try a JPEG, PNG, WebP or HEIC.")
            photo_bytes = encoded.getvalue()
        fields = (values["fired_on"], kiln["value"], schedule["value"] if schedule else "", values["notes"], energy_wh, values["cone"])
        with closing(db()) as conn, conn:
            if entry is None:
                # An empty blob represents no photo, including on existing NOT NULL databases.
                conn.execute("INSERT INTO firings (fired_on, kiln, schedule, notes, energy_wh, cone, photo) VALUES (?,?,?,?,?,?,?)",
                             (*fields, photo_bytes or b""))
            else:
                conn.execute("""
                    UPDATE firings SET fired_on = ?, kiln = ?, schedule = ?, notes = ?,
                                       energy_wh = ?, cone = ?, photo = COALESCE(?, photo)
                    WHERE id = ?
                """, (*fields, photo_bytes, entry_id))
        return redirect(url_for("index"), code=303)

    @app.errorhandler(413)
    def too_large(_):
        entry_id = (request.view_args or {}).get("entry_id")
        entry = get_firing(entry_id) if entry_id is not None else None
        return render_log(error="The upload is too large. Choose a photo under 48 MB.", status=413, entry=entry)

    @app.get("/photos/<int:entry_id>")
    def image(entry_id):
        if not 0 < entry_id <= 2**63 - 1:
            abort(404)
        with closing(db()) as conn:
            row = conn.execute("SELECT photo FROM firings WHERE id = ?", (entry_id,)).fetchone()
        if row is None or not row["photo"]:
            abort(404)
        return send_file(BytesIO(row["photo"]), mimetype="image/jpeg", conditional=False)

    return app


if __name__ == "__main__":
    from waitress import serve

    # Drop forwarded headers other than the dedicated Home Assistant prefix;
    # enforce the Supervisor's direct peer address in the app.
    app = create_app()
    print(f"Kiln Ledger {os.environ.get('KILN_LEDGER_VERSION', 'dev')}: SQLite ready; starting web server on port 8099.", flush=True)
    serve(app, listen="0.0.0.0:8099", clear_untrusted_proxy_headers=True,
          max_request_body_size=LIMIT + 256 * 1024, threads=2)
