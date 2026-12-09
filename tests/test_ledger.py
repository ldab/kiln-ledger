from io import BytesIO
import re
from tempfile import TemporaryDirectory
import unittest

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

    def submit(self, client, kiln="Big kiln", fired_on="2026-12-09", photo=None, csrf=None, **options):
        if csrf is None:
            csrf = re.search(rb'name="csrf" value="([^"]+)', client.get("/", **options).data)[1].decode()
        if photo is None:
            photo = self.photo()
        return client.post("/firings", data={
            "csrf": csrf, "kiln": kiln, "fired_on": fired_on,
            "schedule": "Cone 6\n15 min hold", "notes": "<test> middle shelf",
            "photo": (photo, "cone.JPG"),
        }, **options)

    def test_persistence_history_and_filter(self):
        self.assertEqual(self.submit(self.client).status_code, 303)
        self.assertEqual(self.submit(self.client, "Small kiln", "2026-12-08").status_code, 303)
        reopened = create_app(self.data.name, ingress_only=False).test_client()
        html = reopened.get("/").data
        self.assertLess(html.index(b'<h3>Big kiln'), html.index(b'<h3>Small kiln'))
        filtered = reopened.get("/?kiln=small+KILN")
        self.assertNotIn(b"<h3>Big kiln", filtered.data)
        self.assertIn(b"Cone 6\n15 min hold", filtered.data)
        self.assertIn(b"&lt;test&gt; middle shelf", filtered.data)
        img = reopened.get("/photos/1")
        self.assertEqual(img.content_type, "image/jpeg")
        self.assertEqual(Image.open(BytesIO(img.data)).size, (1800, 750))
        self.assertEqual(reopened.get("/photos/999").status_code, 404)

    def test_rejects_bad_upload_date_and_token(self):
        self.assertEqual(self.submit(self.client, photo=BytesIO(b"nope")).status_code, 400)
        self.assertEqual(self.submit(self.client, fired_on="2026-02-31").status_code, 400)
        self.assertEqual(self.submit(self.client, csrf="bad").status_code, 403)
        self.assertIn(b"Your first firing will appear here", self.client.get("/").data)

    def test_heic_upload(self):
        self.assertEqual(self.submit(self.client, photo=self.photo("HEIF")).status_code, 303)
        self.assertEqual(self.client.get("/photos/1").content_type, "image/jpeg")

    def test_ingress_prefix_and_peer(self):
        c = create_app(self.data.name, ingress_only=True).test_client()
        prefix = "/api/hassio_ingress/demo_ab-123"
        headers = {"X-Ingress-Path": prefix}
        self.assertEqual(c.get("/", headers=headers).status_code, 403)
        ingress = {"headers": headers, "environ_overrides": {"REMOTE_ADDR": "172.30.32.2"}}
        self.assertIn((prefix+"/static/ledger.css").encode(), c.get("/", **ingress).data)
        response = self.submit(c, **ingress)
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["Location"], prefix+"/")
        self.assertIn((prefix+"/photos/1").encode(), c.get("/", **ingress).data)


if __name__ == "__main__":
    unittest.main()
