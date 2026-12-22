"""Tests d'intégration complets — Livraison 360° Autonome (Phase 1)."""

import io
import os
import re
import sys
import tempfile
import unittest

import openpyxl

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


class Livraison360TestSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        os.environ["LIVRAISON_DATA_DIR"] = cls.tmp.name
        import db
        import app as app_mod

        db.DATA_DIR = cls.tmp.name
        db.DB_PATH = os.path.join(cls.tmp.name, "livraison360.db")
        db.UPLOAD_DIR = os.path.join(cls.tmp.name, "uploads", "pod")
        db.init_db()
        app_mod.app.config["TESTING"] = True
        cls.db = db
        cls.app = app_mod.app

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.client = self.app.test_client()

    def _login(self, username: str, password: str) -> str:
        r = self.client.post("/login", data={"username": username, "password": password}, follow_redirects=False)
        self.assertIn(r.status_code, (302, 200))
        with self.client.session_transaction() as sess:
            return sess.get("csrf_token") or ""

    def test_01_healthz_and_seed_demo(self):
        r = self.client.get("/healthz")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.get_json()["ok"])
        self.assertEqual(len(self.db.list_users()), 5)
        self.assertEqual(len(self.db.list_zones()), 14)
        self.assertGreaterEqual(len(self.db.list_merchants_summary()), 3)
        self.assertGreaterEqual(len(self.db.list_orders()), 6)
        r_lg = self.client.get("/login")
        self.assertEqual(r_lg.status_code, 200)
        lg_html = r_lg.get_data(as_text=True)
        for tok in ("TOP SERVICES", "top-services-logo.png", "99 450 995"):
            self.assertIn(tok, lg_html)
        r_logo = self.client.get("/static/img/top-services-logo.png")
        self.assertEqual(r_logo.status_code, 200)
        r_logo.close()

    def test_02_public_order_fee_and_tracking(self):
        r_fee = self.client.get("/api/public/quote-fee?district=Baguida&service_type=express")
        self.assertEqual(r_fee.status_code, 200)
        self.assertEqual(r_fee.get_json()["delivery_fee"], 2700.0)

        self.assertEqual(self.client.get("/commander").status_code, 200)
        r_ord = self.client.post(
            "/api/public/orders",
            json={
                "sender_name": "Boutique Test",
                "sender_phone": "+22890112200",
                "recipient_name": "Client Final",
                "recipient_phone": "+22891112200",
                "pickup_district": "Avédji",
                "dropoff_district": "Baguida",
                "service_type": "express",
                "cod_amount": 15000,
                "fee_payer": "recipient",
                "package_desc": "Paire de baskets",
            },
        )
        self.assertEqual(r_ord.status_code, 201)
        order = r_ord.get_json()["order"]
        self.assertEqual(order["delivery_fee"], 2700.0)
        self.assertEqual(order["total_to_collect"], 17700.0)
        self.assertEqual(len(order["delivery_pin"]), 4)

        self.assertEqual(self.client.get(f"/suivi/{order['tracking_code']}").status_code, 200)
        self.assertEqual(self.client.get(f"/recu/{order['tracking_code']}").status_code, 200)

    def test_03_rbac_security_and_csrf(self):
        # Unauthenticated blocked
        self.assertEqual(self.client.get("/api/dashboard").status_code, 401)
        self.assertEqual(self.client.post("/api/orders", json={}).status_code, 401)

        # Secretaire logged in, missing CSRF blocked (403)
        csrf_sec = self._login("secretaire", "sec123")
        self.assertEqual(self.client.post("/api/orders", json={"sender_name": "X"}).status_code, 403)

        # Secretaire blocked from patron-only endpoints
        hdrs = {"X-CSRF-Token": csrf_sec}
        self.assertEqual(self.client.post("/api/zones", headers=hdrs, json={"district": "TestZ", "base_fee": 1000}).status_code, 403)
        self.assertEqual(self.client.post("/api/expenses/1/decide", headers=hdrs, json={"decision": "approved"}).status_code, 403)
        self.assertEqual(self.client.post("/api/users", headers=hdrs, json={"username": "hacker"}).status_code, 403)

    def test_04_dispatch_driver_pod_pin_and_cod_settlement(self):
        csrf_sec = self._login("secretaire", "sec123")
        hdr_sec = {"X-CSRF-Token": csrf_sec}

        # Create order & assign to yao
        yao = next(u for u in self.db.list_users("livreur") if u["username"] == "yao")
        r_ord = self.client.post(
            "/api/orders",
            headers=hdr_sec,
            json={
                "sender_name": "Boutique Éclat Mode",
                "recipient_name": "Mme Akouvi",
                "recipient_phone": "+22892556677",
                "dropoff_district": "Tokoin",
                "service_type": "standard",
                "cod_amount": 10000,
                "fee_payer": "recipient",
                "payment_method": "cash",
            },
        )
        self.assertEqual(r_ord.status_code, 201)
        ord_data = r_ord.get_json()["order"]
        oid = ord_data["id"]
        pin = ord_data["delivery_pin"]

        r_as = self.client.post(f"/api/orders/{oid}/assign", headers=hdr_sec, json={"driver_id": yao["id"]})
        self.assertEqual(r_as.status_code, 200)
        self.assertEqual(r_as.get_json()["order"]["status"], "assignee")

        # Driver logs in -> mobile portal -> check-in -> pickup -> en_route -> wrong PIN rejected -> right PIN accepted
        csrf_drv = self._login("yao", "livreur123")
        hdr_drv = {"X-CSRF-Token": csrf_drv}
        self.assertEqual(self.client.get("/livreur").status_code, 200)
        self.assertEqual(self.client.post("/api/driver/checkin", headers=hdr_drv, json={"action": "in", "km": 5000}).status_code, 200)
        self.assertEqual(self.client.post(f"/api/driver/orders/{oid}/pod", headers=hdr_drv, json={"status": "ramassee"}).status_code, 200)
        self.assertEqual(self.client.post(f"/api/driver/orders/{oid}/pod", headers=hdr_drv, json={"status": "en_route"}).status_code, 200)

        r_bad_pin = self.client.post(f"/api/driver/orders/{oid}/pod", headers=hdr_drv, json={"status": "livree", "delivery_pin": "0000"})
        self.assertEqual(r_bad_pin.status_code, 400)

        r_ok_pod = self.client.post(
            f"/api/driver/orders/{oid}/pod",
            headers=hdr_drv,
            json={"status": "livree", "delivery_pin": pin, "pod_receiver_name": "Mme Akouvi", "payment_method": "cash"},
        )
        self.assertEqual(r_ok_pod.status_code, 200)
        self.assertEqual(r_ok_pod.get_json()["order"]["pod_pin_verified"], 1)

        # Secretary checks driver cash & closes with intentional -500 F variance
        csrf_sec = self._login("secretaire", "sec123")
        hdr_sec = {"X-CSRF-Token": csrf_sec}
        cash_yao = next(c for c in self.client.get("/api/cod/drivers").get_json()["items"] if c["username"] == "yao")
        self.assertEqual(cash_yao["expected_cash"], 11000.0)
        r_set = self.client.post(
            "/api/cod/settle",
            headers=hdr_sec,
            json={"driver_id": yao["id"], "amount_received": 10500, "payment_method": "cash", "notes": "500 F manquants"},
        )
        self.assertEqual(r_set.status_code, 201)
        self.assertEqual(r_set.get_json()["variance"], -500.0)
        self.assertTrue(r_set.get_json()["variance_alert"])

    def test_05_merchant_portal_and_cod_payout(self):
        csrf_sec = self._login("secretaire", "sec123")
        hdrs = {"X-CSRF-Token": csrf_sec}
        r_m = self.client.post("/api/merchants", headers=hdrs, json={"name": "Maison Test Shop", "phone": "+22892998877"})
        self.assertEqual(r_m.status_code, 201)
        mid = r_m.get_json()["id"]
        tok = r_m.get_json()["token"]

        # Public portal accessible without auth
        anon = self.app.test_client()
        r_port = anon.get(f"/marchand/{tok}")
        self.assertEqual(r_port.status_code, 200)
        self.assertIn("Maison Test Shop", r_port.get_data(as_text=True))

        # Add delivered order with fee_payer=sender so payout deducts delivery fee
        r_o = self.client.post(
            "/api/orders",
            headers=hdrs,
            json={
                "merchant_id": mid,
                "sender_name": "Maison Test Shop",
                "recipient_name": "Client M",
                "dropoff_district": "Tokoin",
                "cod_amount": 20000,
                "fee_payer": "sender",
                "payment_method": "cash",
            },
        )
        oid = r_o.get_json()["id"]
        self.client.post(f"/api/orders/{oid}/status", headers=hdrs, json={"status": "livree", "pod_receiver_name": "Client M"})

        r_pay = self.client.post(f"/api/merchants/{mid}/payout", headers=hdrs, json={"payment_method": "tmoney", "payment_ref": "TM-PAY-1"})
        self.assertEqual(r_pay.status_code, 201)
        pj = r_pay.get_json()
        self.assertEqual(pj["gross_cod"], 20000.0)
        self.assertEqual(pj["fees_deducted"], 1000.0)
        self.assertEqual(pj["net_payout"], 19000.0)

    def test_06_ratings_alerts_sop_expenses_report_and_xlsx(self):
        # 1. Low rating creates alert
        r_rate = self.client.post("/api/public/track/COL-DEMO-1001/rate", json={"rating_stars": 2, "rating_comment": "Retard"})
        self.assertEqual(r_rate.status_code, 200)
        self.assertTrue(r_rate.get_json()["is_alert"])

        # 2. Expenses SOP: secretaire 3000 F auto_approved, 15000 F pending -> patron approves
        csrf_sec = self._login("secretaire", "sec123")
        r_e1 = self.client.post("/api/expenses", headers={"X-CSRF-Token": csrf_sec}, json={"category": "carburant", "title": "Essence", "amount": 3000})
        self.assertEqual(r_e1.get_json()["status"], "auto_approved")
        r_e2 = self.client.post("/api/expenses", headers={"X-CSRF-Token": csrf_sec}, json={"category": "maintenance", "title": "Moteur", "amount": 15000})
        self.assertEqual(r_e2.get_json()["status"], "pending")
        e2_id = r_e2.get_json()["id"]

        csrf_pat = self._login("patron", "patron123")
        hdr_pat = {"X-CSRF-Token": csrf_pat}
        r_dec = self.client.post(f"/api/expenses/{e2_id}/decide", headers=hdr_pat, json={"decision": "approved"})
        self.assertEqual(r_dec.status_code, 200)
        self.assertEqual(r_dec.get_json()["status"], "approved")

        # 3. Executive report & alert resolve
        r_rep = self.client.get("/api/report/executive")
        self.assertEqual(r_rep.status_code, 200)
        rj = r_rep.get_json()
        self.assertIn("RAPPORT EXÉCUTIF 19H30", rj["whatsapp_summary"])
        self.assertGreaterEqual(rj["kpis"]["open_rating_alerts_count"], 1)

        alert_oid = rj["open_rating_alerts"][0]["id"]
        self.assertEqual(self.client.post(f"/api/orders/{alert_oid}/resolve-alert", headers=hdr_pat).status_code, 200)

        # 4. Excel export returns valid .xlsx
        r_xl = self.client.get("/api/export/orders.xlsx")
        self.assertEqual(r_xl.status_code, 200)
        wb = openpyxl.load_workbook(io.BytesIO(r_xl.data))
        self.assertIn("Livraisons", wb.sheetnames)
        self.assertGreaterEqual(wb["Livraisons"].max_row, 7)
        r_xl.close()


if __name__ == "__main__":
    unittest.main()
