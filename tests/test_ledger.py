from io import BytesIO
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from urllib.parse import parse_qs, urlparse

from PIL import Image
from kiln_ledger.app import create_app


class LedgerTest(unittest.TestCase):
    def setUp(self):
        self.data = TemporaryDirectory()
        self.addCleanup(self.data.cleanup)
        self.client = create_app(self.data.name, ingress_only=False).test_client()

    @staticmethod
    def photo(fmt="JPEG"):
        image = BytesIO()
        Image.new("RGB", (1920, 800), (210, 190, 160)).save(image, fmt)
        image.seek(0)
        return image

    @staticmethod
    def csrf(client, **options):
        return re.search(rb'name="csrf" value="([^"]+)', client.get("/log", **options).data)[1].decode()

    def add_choice(self, client, kind, value, **options):
        response = client.post(f"/choices/{kind}", data={
            "csrf": self.csrf(client, **options), "value": value,
        }, **options)
        self.assertEqual(response.status_code, 303)
        return parse_qs(urlparse(response.headers["Location"]).query)[f"{kind}_id"][0]

    def submit(self, client, kiln_id, schedule_id="", fired_on="2026-12-09", photo=None, csrf=None, energy_kwh="", **options):
        if csrf is None:
            csrf = self.csrf(client, **options)
        return client.post("/firings", data={
            "csrf": csrf, "kiln_id": kiln_id, "schedule_id": schedule_id, "fired_on": fired_on,
            "energy_kwh": energy_kwh, "notes": "<test> middle shelf", "photo": (photo if photo is not None else self.photo(), "cone"),
        }, **options)

    def test_persistence_history_and_filter(self):
        big = self.add_choice(self.client, "kiln", "Big kiln")
        small = self.add_choice(self.client, "kiln", "Small kiln")
        schedule = self.add_choice(self.client, "schedule", "Cone 6\n15 min hold")
        self.assertEqual(self.submit(self.client, big).status_code, 303)
        self.assertEqual(self.submit(self.client, small, schedule, "2026-12-08").status_code, 303)
        reopened = create_app(self.data.name, ingress_only=False).test_client()
        html = reopened.get("/").data
        self.assertLess(html.index(b'<h3>Big kiln'), html.index(b'<h3>Small kiln'))
        filtered = reopened.get("/?kiln=small+KILN")
        self.assertNotIn(b"<h3>Big kiln", filtered.data)
        self.assertIn(b"Cone 6\n15 min hold", filtered.data)
        self.assertIn(b"&lt;test&gt; middle shelf", filtered.data)
        self.assertNotIn(b"<h4>Schedule</h4>", reopened.get("/?kiln=Big+kiln").data)
        img = reopened.get("/photos/1")
        self.assertEqual(img.content_type, "image/jpeg")
        self.assertEqual(Image.open(BytesIO(img.data)).size, (1600, 667))
        self.assertEqual(reopened.get("/photos/999").status_code, 404)

    def test_history_first_view_toggle_and_return_from_log(self):
        kiln = self.add_choice(self.client, "kiln", "Big kiln")
        home = self.client.get("/")
        self.assertIn(b'class="records list"', home.data)
        self.assertNotIn(b'id="firing"', home.data)
        self.assertIn(b'href="/log"', home.data)
        self.assertIn(b'id="firing"', self.client.get("/log").data)
        cards = self.client.get("/?kiln=Big+kiln&view=cards")
        self.assertIn(b'class="records cards"', cards.data)
        self.assertIn(b'href="/log?kiln_id=', cards.data)
        result = self.submit(self.client, kiln, follow_redirects=True)
        self.assertIn(b'class="records cards"', result.data)
        self.assertIn(b'class="records grid"', self.client.get("/?view=grid").data)
        self.assertIn(b'class="records grid"', self.client.get("/?view=photos").data)
        self.assertIn(b'Big kiln', result.data)
        self.assertNotIn(b'id="firing"', result.data)
        self.assertIn(b'class="records list"', self.client.get("/?view=list").data)

    def test_inline_choice_returns_saved_value_and_rejects_bad_input(self):
        headers = {"Accept": "application/json"}
        csrf = self.csrf(self.client)
        def post(value, token=csrf):
            return self.client.post("/choices/kiln", data={"value": value, "csrf": token}, headers=headers)
        first = post("Test kiln")
        self.assertEqual(first.status_code, 200)
        saved = first.get_json()
        self.assertEqual(saved["value"], "Test kiln")
        self.assertEqual(saved, post("test kiln").get_json())
        self.assertEqual(post(" ").status_code, 400)
        self.assertEqual(post("Other kiln", token="bad").status_code, 403)

    def test_energy_accepts_optional_decimal_and_zero(self):
        kiln = self.add_choice(self.client, "kiln", "Big kiln")
        for value in ("12,345", "0", ""):
            self.assertEqual(self.submit(self.client, kiln, energy_kwh=value).status_code, 303)
        for value in ("-1", "1e2", "1.0001", "NaN"):
            self.assertEqual(self.submit(self.client, kiln, energy_kwh=value).status_code, 400)
        for view in ("list", "cards", "grid"):
            html = self.client.get("/?view=" + view).data
            self.assertIn(b"12.345 kWh", html)
            self.assertIn(b">0 kWh<", html)
            self.assertEqual(html.count(b" kWh"), 2)
        with sqlite3.connect(Path(self.data.name) / "kiln-ledger.sqlite3") as db:
            self.assertEqual(db.execute("SELECT energy_wh FROM firings ORDER BY id").fetchall(),
                             [(12345,), (0,), (None,)])

    def test_save_without_photo_and_edit_same_firing(self):
        kiln = self.add_choice(self.client, "kiln", "First kiln")
        other = self.add_choice(self.client, "kiln", "Second kiln")
        schedule = self.add_choice(self.client, "schedule", "Cone 6")
        form = {
            "csrf": self.csrf(self.client), "kiln_id": kiln, "schedule_id": schedule,
            "fired_on": "2026-12-09", "notes": "Firing now", "energy_kwh": "0",
        }
        self.assertEqual(self.client.post("/firings", data=form).status_code, 303)
        for view in ("list", "cards", "grid"):
            history = self.client.get("/?view=" + view).data
            self.assertIn(b"No photo", history)
            self.assertNotIn(b"/photos/1", history)
            self.assertIn(b'/firings/1/edit', history)
        self.assertEqual(self.client.get("/photos/1").status_code, 404)
        edit = self.client.get("/firings/1/edit").data
        self.assertIn(b"Edit firing", edit)
        self.assertIn(b"Firing now", edit)
        self.assertIn(b'value="2026-12-09"', edit)
        self.assertIn(b'value="0"', edit)
        self.assertIn(f'value="{schedule}" selected'.encode(), edit)

        form.update(kiln_id=other, schedule_id="", fired_on="2026-12-10", notes="Done", energy_kwh="12.5")
        edit_url = "/firings/1/edit"
        bad_photo = self.client.post(edit_url, data={**form, "photo": (BytesIO(b"bad"), "cone.jpg")})
        self.assertEqual(bad_photo.status_code, 400)
        self.assertIn(b"Edit firing", bad_photo.data)
        self.assertIn(b"Firing now", self.client.get(edit_url).data)
        self.assertEqual(self.client.post(edit_url, data={**form, "csrf": "bad"}).status_code, 403)
        self.assertEqual(self.client.post(edit_url, data={**form, "photo": (self.photo(), "cone.jpg")}).status_code, 303)
        original = self.client.get("/photos/1").data
        self.assertTrue(original.startswith(b"\xff\xd8"))
        self.assertIn(b"Replace cone photo", self.client.get(edit_url).data)

        form.update(notes="Middle shelf")
        self.assertEqual(self.client.post(edit_url, data=form).status_code, 303)
        self.assertEqual(self.client.get("/photos/1").data, original)
        with sqlite3.connect(Path(self.data.name) / "kiln-ledger.sqlite3") as db:
            self.assertEqual(db.execute("SELECT id, fired_on, kiln, schedule, notes, energy_wh FROM firings").fetchall(),
                             [(1, "2026-12-10", "Second kiln", "", "Middle shelf", 12500)])
        self.assertEqual(self.client.get("/firings/999/edit").status_code, 404)
        self.assertEqual(self.client.post("/firings/999/edit", data=form).status_code, 404)

    def test_choice_validation(self):
        kiln = self.add_choice(self.client, "kiln", "Big kiln")
        self.assertEqual(kiln, self.add_choice(self.client, "kiln", "big kiln"))
        schedule = self.add_choice(self.client, "schedule", "Glaze")
        self.assertEqual(self.submit(self.client, schedule, kiln).status_code, 400)
        self.assertEqual(self.submit(self.client, kiln, "9999").status_code, 400)
        self.assertEqual(self.submit(self.client, "9" * 25).status_code, 400)
        self.assertEqual(self.client.post("/choices/kiln", data={"value":"Unauthorized"}).status_code, 403)

    def test_rejects_bad_upload_date_and_token(self):
        kiln = self.add_choice(self.client, "kiln", "Big kiln")
        self.assertEqual(self.submit(self.client, kiln, photo=BytesIO(b"nope")).status_code, 400)
        self.assertEqual(self.submit(self.client, kiln, fired_on="2026-02-31").status_code, 400)
        self.assertEqual(self.submit(self.client, kiln, csrf="bad").status_code, 403)
        self.assertIn(b"No firings yet.", self.client.get("/").data)

    def test_heic_upload(self):
        kiln = self.add_choice(self.client, "kiln", "Big kiln")
        self.assertEqual(self.submit(self.client, kiln, photo=self.photo("HEIF")).status_code, 303)
        self.assertEqual(self.client.get("/photos/1").content_type, "image/jpeg")

    def test_large_photo_fallback(self):
        kiln = self.add_choice(self.client, "kiln", "Big kiln")
        image = BytesIO()
        Image.new("RGB", (2500, 2500), "#dfcaa8").save(image, "PNG", compress_level=0)
        self.assertGreater(image.tell(), 16 * 1024 * 1024)
        image.seek(0)
        self.assertEqual(self.submit(self.client, kiln, photo=image).status_code, 303)
        self.assertLess(len(self.client.get("/photos/1").data), 150_000)

    def test_migrates_choices_and_preserves_old_records(self):
        path = Path(self.data.name) / "kiln-ledger.sqlite3"
        with sqlite3.connect(path) as db:
            db.execute("DROP TABLE choices")
            db.execute("ALTER TABLE firings DROP COLUMN energy_wh")
            db.execute("ALTER TABLE firings DROP COLUMN cone")
            db.execute("INSERT INTO firings VALUES (?, ?, ?, ?, ?, ?)",
                       (1, "2026-12-08", "Old kiln", "Old program", "Old notes", self.photo().getvalue()))
        upgraded = create_app(self.data.name, ingress_only=False).test_client()
        log_html = upgraded.get("/log").data
        self.assertRegex(log_html, rb'<option value="\d+"[^>]*>Old kiln</option>')
        self.assertRegex(log_html, rb'<option value="\d+"[^>]*>Old program</option>')
        self.assertIn(b"Old notes", upgraded.get("/").data)
        self.assertNotIn(b" kWh", upgraded.get("/").data)
        self.assertEqual(upgraded.get("/photos/1").data, self.photo().getvalue())

    def test_cone_filter_preserves_leading_zero_and_combines_with_kiln(self):
        big = self.add_choice(self.client, "kiln", "Big kiln")
        small = self.add_choice(self.client, "kiln", "Small kiln")
        form = {"csrf": self.csrf(self.client), "fired_on": "2026-12-09"}
        for kiln, cone, notes in ((big, "06", "Matched"), (big, "6", "Wrong cone"),
                                  (small, "06", "Wrong kiln"), (big, "", "Unknown cone")):
            response = self.client.post("/firings", data={**form, "kiln_id": kiln, "cone": cone, "notes": notes})
            self.assertEqual(response.status_code, 303)
        for view in ("list", "cards", "grid"):
            html = self.client.get(f"/?kiln=Big+kiln&cone=06&view={view}").data
            self.assertIn(b"Matched", html)
            self.assertIn(b"Cone 06", html)
            self.assertIn(b'cone=06', html)
            self.assertIn(b'value="06" selected', html)
            self.assertNotIn(b"Wrong cone", html)
            self.assertNotIn(b"Wrong kiln", html)
            self.assertNotIn(b"Unknown cone", html)
        self.assertIn(b'value="06"', self.client.get("/firings/1/edit").data)
        self.assertEqual(self.client.post("/firings/1/edit", data={**form, "kiln_id": big, "cone": "04"}).status_code, 303)
        self.assertIn(b"No firings match these filters.", self.client.get("/?kiln=Big+kiln&cone=06").data)
        self.assertEqual(self.client.post("/firings", data={**form, "kiln_id": big, "cone": "X" * 25}).status_code, 400)

    def test_manage_renames_kiln_without_rewriting_past_schedules(self):
        kiln = self.add_choice(self.client, "kiln", "Main kiln")
        self.add_choice(self.client, "kiln", "Other kiln")
        schedule = self.add_choice(self.client, "schedule", "Old program\nHold 10")
        self.assertEqual(self.submit(self.client, kiln, schedule).status_code, 303)
        self.assertIn(b"Old program", self.client.get("/manage").data)

        csrf = self.csrf(self.client)
        kiln_url = f"/manage/kiln/{kiln}"
        schedule_url = f"/manage/schedule/{schedule}"
        self.assertEqual(self.client.post(kiln_url, data={"csrf": "bad", "value": "No"}).status_code, 403)
        self.assertEqual(self.client.post(kiln_url, data={"csrf": csrf, "value": "other kiln"}).status_code, 409)
        self.assertEqual(self.client.post(kiln_url, data={"csrf": csrf, "value": "Studio kiln"}).status_code, 303)
        self.assertEqual(self.client.post(schedule_url, data={"csrf": csrf, "value": "New program\nHold 20"}).status_code, 303)
        self.assertEqual(self.client.get(f"/manage/kiln/{schedule}").status_code, 404)

        self.client = create_app(self.data.name, ingress_only=False).test_client()
        self.assertNotIn(b"Old program", self.client.get("/manage").data)
        old = self.client.get("/?kiln=Studio+kiln").data
        self.assertIn(b"Studio kiln", old)
        self.assertIn(b"Old program", old)
        self.assertNotIn(b"New program", old)
        edit = self.client.get("/firings/1/edit").data
        self.assertIn(b'value="recorded" selected', edit)
        form = {"csrf": self.csrf(self.client), "kiln_id": kiln, "schedule_id": "recorded",
                "notes": "Only notes changed", "fired_on": "2026-12-09", "cone": "06"}
        self.assertEqual(self.client.post("/firings/1/edit", data=form).status_code, 303)
        self.assertEqual(self.client.post("/firings", data=form).status_code, 400)
        self.assertEqual(self.submit(self.client, kiln, schedule).status_code, 303)
        with sqlite3.connect(Path(self.data.name) / "kiln-ledger.sqlite3") as db:
            self.assertEqual(db.execute("SELECT kiln, schedule FROM firings ORDER BY id").fetchall(),
                             [("Studio kiln", "Old program\nHold 10"), ("Studio kiln", "New program\nHold 20")])

    def test_cone_dropdown_preserves_a_legacy_label(self):
        log = self.client.get("/log").data
        self.assertIn(b'<select name="cone">', log)
        self.assertIn(b'<option value="06">06</option>', log)
        self.assertIn(b'<option value="6">6</option>', log)
        kiln = self.add_choice(self.client, "kiln", "Studio kiln")
        self.assertEqual(self.submit(self.client, kiln).status_code, 303)
        with sqlite3.connect(Path(self.data.name) / "kiln-ledger.sqlite3") as db:
            db.execute("UPDATE firings SET cone = 'Legacy label' WHERE id = 1")
        self.assertIn(b'value="Legacy label" selected', self.client.get("/firings/1/edit").data)
        form = {"csrf": self.csrf(self.client), "kiln_id": kiln, "fired_on": "2026-12-09", "cone": "Legacy label"}
        self.assertEqual(self.client.post("/firings/1/edit", data=form).status_code, 303)
        self.assertEqual(self.client.post("/firings", data=form).status_code, 400)

    def test_orton_half_cones_stay_distinct_and_sort_in_cone_order(self):
        kiln = self.add_choice(self.client, "kiln", "Studio kiln")
        form = {"csrf": self.csrf(self.client), "kiln_id": kiln, "fired_on": "2026-12-09"}
        cones = ("06", "05½", "05", "2", "5½", "10")
        for cone in reversed(cones):
            self.assertEqual(self.client.post("/firings", data={**form, "cone": cone}).status_code, 303)
        html = self.client.get("/").get_data(as_text=True)
        options = [html.index(f'<option value="{cone}"') for cone in cones]
        self.assertEqual(options, sorted(options))
        low = self.client.get("/", query_string={"cone": "05½"}).get_data(as_text=True)
        high = self.client.get("/", query_string={"cone": "5½"}).get_data(as_text=True)
        self.assertIn(">Cone 05½<", low)
        self.assertNotIn(">Cone 5½<", low)
        self.assertIn(">Cone 5½<", high)
        self.assertNotIn(">Cone 05½<", high)

    def test_delete_firing_requires_post_and_token_and_does_not_reuse_id(self):
        kiln = self.add_choice(self.client, "kiln", "Studio kiln")
        self.assertEqual(self.submit(self.client, kiln).status_code, 303)
        path = "/firings/1/delete"
        self.assertIn(path.encode(), self.client.get("/firings/1/edit").data)
        self.assertIn(b"Delete firing?", self.client.get(path).data)
        self.assertEqual(self.client.get("/photos/1").status_code, 200)
        self.assertEqual(self.client.post(path, data={"csrf": "bad"}).status_code, 403)
        self.assertEqual(self.client.get("/photos/1").status_code, 200)

        token = self.csrf(self.client)
        self.assertEqual(self.client.post(path, data={"csrf": token}).status_code, 303)
        self.assertEqual(self.client.get("/photos/1").status_code, 404)
        self.assertEqual(self.client.get("/firings/1/edit").status_code, 404)
        self.assertEqual(self.submit(self.client, kiln).status_code, 303)
        self.assertEqual(self.client.post(path, data={"csrf": token}).status_code, 404)
        self.assertEqual(self.client.get("/photos/2").status_code, 200)

    def test_remove_saved_choices_keeps_history_and_allows_edit_without_choices(self):
        kiln = self.add_choice(self.client, "kiln", "Studio kiln")
        schedule = self.add_choice(self.client, "schedule", "Cone 6 program")
        self.assertEqual(self.submit(self.client, kiln, schedule).status_code, 303)
        token = self.csrf(self.client)
        for kind, choice in (("schedule", schedule), ("kiln", kiln)):
            path = f"/manage/{kind}/{choice}/delete"
            self.assertIn(path.encode(), self.client.get(f"/manage/{kind}/{choice}").data)
            self.assertIn(b"Past firings stay unchanged.", self.client.get(path).data)
            self.assertEqual(self.client.post(path, data={"csrf": "bad"}).status_code, 403)
            self.assertEqual(self.client.post(path, data={"csrf": token}).status_code, 303)

        self.client = create_app(self.data.name, ingress_only=False).test_client()
        self.assertNotIn(b"Studio kiln", self.client.get("/manage").data)
        new = self.client.get("/log").data
        self.assertNotIn(b"Studio kiln", new)
        self.assertNotIn(b"Cone 6 program", new)
        history = self.client.get("/?kiln=Studio+kiln").data
        self.assertIn(b'<option value="Studio kiln" selected>', history)
        self.assertIn(b"Cone 6 program", history)
        self.assertNotIn(b'/log?kiln_id=', history)
        edit = self.client.get("/firings/1/edit").data
        self.assertEqual(edit.count(b'value="recorded" selected'), 2)
        self.assertNotIn(b'id="save-firing" disabled', edit)
        data = {"csrf": self.csrf(self.client), "kiln_id": "recorded", "schedule_id": "recorded",
                "notes": "Still editable", "fired_on": "2026-12-09"}
        self.assertEqual(self.client.post("/firings/1/edit", data=data).status_code, 303)
        self.assertEqual(self.client.post("/firings", data=data).status_code, 400)
        self.assertEqual(self.client.get("/photos/1").status_code, 200)
        self.assertIn(b"Still editable", self.client.get("/?kiln=Studio+kiln").data)
        self.assertGreater(int(self.add_choice(self.client, "schedule", "New program")), int(schedule))
        self.assertEqual(self.client.post(f"/manage/schedule/{schedule}/delete", data=data).status_code, 404)

    def test_ingress_prefix_and_peer(self):
        c = create_app(self.data.name, ingress_only=True).test_client()
        prefix = "/api/hassio_ingress/demo_ab-123"
        headers = {"X-Ingress-Path": prefix}
        self.assertEqual(c.get("/", headers=headers).status_code, 403)
        ingress = {"headers": headers, "environ_overrides": {"REMOTE_ADDR": "172.30.32.2"}}
        self.assertIn((prefix+"/static/ledger.js").encode(), c.get("/", **ingress).data)
        kiln = self.add_choice(c, "kiln", "Big kiln", **ingress)
        response = self.submit(c, kiln, **ingress)
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["Location"], prefix+"/")
        html = c.get("/", **ingress).data
        self.assertIn((prefix+"/photos/1").encode(), html)
        self.assertIn((prefix+"/firings/1/edit").encode(), html)
        edit = c.get("/firings/1/edit", **ingress)
        self.assertIn(f'action="{prefix}/firings/1/edit"'.encode(), edit.data)



if __name__ == "__main__":
    unittest.main()
