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

    def test_07_crm_contacts_separation_csv_360_and_deals(self):
        csrf_sec = self._login("secretaire", "sec123")
        hdrs = {"X-CSRF-Token": csrf_sec}

        r_all = self.client.get("/api/crm/contacts")
        self.assertEqual(r_all.status_code, 200)
        counts = r_all.get_json()["counts"]
        self.assertGreaterEqual(counts["total"], 8)
        self.assertGreaterEqual(counts["whatsapp"], 6)
        self.assertGreaterEqual(counts["email"], 5)

        r_wa = self.client.get("/api/crm/contacts?channel=whatsapp").get_json()["items"]
        self.assertTrue(all(c["has_whatsapp"] and c["phone"] for c in r_wa))
        r_em = self.client.get("/api/crm/contacts?channel=email").get_json()["items"]
        self.assertTrue(all(c["has_email"] and "@" in c["email"] for c in r_em))

        # CSV import + dedup
        r_csv = self.client.post(
            "/api/crm/contacts/import-csv",
            headers=hdrs,
            json={"csv_text": "nom,telephone,email,entreprise,quartier,tags\nTest CSV,+22894112233,csv@demo.tg,Alpha,Tokoin,vip\nOnly Mail,,onlymail@demo.tg,Beta,Agoè,email"},
        )
        self.assertEqual(r_csv.status_code, 200)
        self.assertEqual(r_csv.get_json()["imported"], 2)

        # Sync + Contact 360 + Note
        self.assertEqual(self.client.post("/api/crm/contacts/sync", headers=hdrs).status_code, 200)
        cid = r_wa[0]["id"]
        self.assertEqual(self.client.post(f"/api/crm/contacts/{cid}/notes", headers=hdrs, json={"body": "Appel effectué"}).status_code, 201)
        c360 = self.client.get(f"/api/crm/contacts/{cid}").get_json()
        self.assertTrue(c360["ok"])
        self.assertGreaterEqual(len(c360["notes"]), 1)

        # Deals Kanban
        r_d = self.client.post("/api/deals", headers=hdrs, json={"title": "Pack Déco Test", "contact_name": "Mme X", "service_pole": "Décoration", "amount": 150000})
        self.assertEqual(r_d.status_code, 201)
        did = r_d.get_json()["id"]
        r_mv = self.client.post(f"/api/deals/{did}/stage", headers=hdrs, json={"stage": "negociation"})
        self.assertEqual(r_mv.status_code, 200)
        self.assertEqual(r_mv.get_json()["deal"]["probability"], 75)

        # Excel export contacts
        r_xl = self.client.get("/api/export/contacts.xlsx?channel=email")
        self.assertEqual(r_xl.status_code, 200)
        wb = openpyxl.load_workbook(io.BytesIO(r_xl.data))
        self.assertIn("Contacts", wb.sheetnames)
        r_xl.close()

    def test_08_catalog_public_quotes_and_commission_credit(self):
        # Public catalog contains all 8 service poles
        anon = self.app.test_client()
        r_cat = anon.get("/catalogue")
        self.assertEqual(r_cat.status_code, 200)
        html = r_cat.get_data(as_text=True)
        for tok in ("Livraison", "Location", "Infographie", "Décoration", "Restauration", "Entretien"):
            self.assertIn(tok, html)

        # Public service request creates a CRM deal
        r_req = anon.post(
            "/api/public/service-request",
            json={"service_pole": "Infographie", "client_name": "Lead Flyer", "client_phone": "+22896112233", "details": "3 flyers promo", "ref_slug": "amb-nadia"},
        )
        self.assertEqual(r_req.status_code, 201)
        self.assertTrue(r_req.get_json()["ok"])

        # Staff creates quote attributed to amb-nadia -> client accepts online -> commission credited
        csrf_sec = self._login("secretaire", "sec123")
        r_q = self.client.post(
            "/api/quotes",
            headers={"X-CSRF-Token": csrf_sec},
            json={
                "client_name": "Lead Flyer",
                "client_phone": "+22896112233",
                "service_pole": "Infographie",
                "ref_slug": "amb-nadia",
                "items": [{"label": "Pack 3 Flyers HD", "qty": 1, "unit_price": 30000}],
            },
        )
        self.assertEqual(r_q.status_code, 201)
        qcode = r_q.get_json()["quote"]["quote_code"]
        self.assertEqual(anon.get(f"/devis/{qcode}").status_code, 200)
        r_acc = anon.post(f"/api/public/quotes/{qcode}/accept", json={"client_note": "OK pour lundi"})
        self.assertEqual(r_acc.status_code, 200)
        self.assertEqual(r_acc.get_json()["quote"]["status"], "accepte")

        # Verify commission credited for amb-nadia (12% of 30000 = 3600 F)
        comms = self.client.get("/api/commissions").get_json()["items"]
        nadia_c = [c for c in comms if c["source_ref"] == qcode]
        self.assertEqual(len(nadia_c), 1)
        self.assertEqual(nadia_c[0]["commission_amount"], 3600.0)

    def test_09_bookings_and_nps_reviews(self):
        anon = self.app.test_client()
        self.assertEqual(anon.get("/rdv").status_code, 200)
        r_b = anon.post(
            "/api/public/bookings",
            json={"client_name": "Client RDV", "client_phone": "+22895112233", "service_pole": "Entretien", "booking_date": "2026-12-30", "time_slot": "10:00", "location": "Tokoin"},
        )
        self.assertEqual(r_b.status_code, 201)
        bid = r_b.get_json()["id"]

        csrf_sec = self._login("secretaire", "sec123")
        r_up = self.client.post(f"/api/bookings/{bid}/status", headers={"X-CSRF-Token": csrf_sec}, json={"status": "confirme"})
        self.assertEqual(r_up.status_code, 200)

        self.assertEqual(anon.get("/avis").status_code, 200)
        r_rv = anon.post("/api/public/reviews", json={"client_name": "Client NPS", "service_pole": "Entretien", "rating": 5, "comment": "Impeccable !"})
        self.assertEqual(r_rv.status_code, 201)
        nps_data = self.client.get("/api/reviews").get_json()
        self.assertGreaterEqual(nps_data["count"], 4)
        self.assertIn("nps", nps_data)

    def test_10_campaigns_channel_isolation_and_followups(self):
        csrf_sec = self._login("secretaire", "sec123")
        hdrs = {"X-CSRF-Token": csrf_sec}
        self.assertGreaterEqual(len(self.client.get("/api/campaigns/templates").get_json()["items"]), 5)

        prev_wa = self.client.get("/api/campaigns/preview?channel=whatsapp").get_json()
        prev_em = self.client.get("/api/campaigns/preview?channel=email").get_json()
        self.assertTrue(all("@" not in r["target"] for r in prev_wa["recipients"]))
        self.assertTrue(all("@" in r["target"] for r in prev_em["recipients"]))

        r_c = self.client.post(
            "/api/campaigns",
            headers=hdrs,
            json={"title": "Promo Test WA", "channel": "whatsapp", "segment": "marchand", "body": "Bonjour {{nom}}, promo !"},
        )
        self.assertEqual(r_c.status_code, 201)
        logs = r_c.get_json()["logs"]
        self.assertGreaterEqual(len(logs), 3)
        self.assertEqual(self.client.post(f"/api/campaigns/logs/{logs[0]['id']}/sent", headers=hdrs).status_code, 200)
        self.assertGreaterEqual(len(self.client.get("/api/followups").get_json()["items"]), 1)

    def test_11_team_ops_sops_ambassadors_and_reports(self):
        csrf_sec = self._login("secretaire", "sec123")
        hdrs = {"X-CSRF-Token": csrf_sec}
        r_t = self.client.post("/api/team/tasks", headers=hdrs, json={"assignee_username": "koffi", "title": "Livrer colis VIP", "priority": "haute"})
        self.assertEqual(r_t.status_code, 201)
        tid = r_t.get_json()["task"]["id"]
        self.assertEqual(self.client.post(f"/api/team/tasks/{tid}/toggle", headers=hdrs).get_json()["task"]["status"], "terminee")

        r_br = self.client.get("/api/team/brief/koffi?kind=morning").get_json()
        self.assertTrue(r_br["ok"])
        self.assertIn("TOP SERVICES", r_br["message"])

        anon = self.app.test_client()
        self.assertEqual(anon.get("/rapport-equipe").status_code, 200)
        self.assertEqual(anon.post("/api/public/team-report", json={"username": "koffi", "done_summary": "Journée complète OK", "deliveries_or_sales": 6}).status_code, 201)
        self.assertGreaterEqual(len(self.client.get("/api/sops").get_json()["items"]), 5)

        r_amb = anon.get("/p/koffi")
        self.assertEqual(r_amb.status_code, 200)
        self.assertIn("Koffi Mensah", r_amb.get_data(as_text=True))

    def test_12_war_room_ai_assistant_and_patron_settings_rbac(self):
        # Secretaire can access War Room & AI, but blocked from patron-only settings/goals/smtp
        csrf_sec = self._login("secretaire", "sec123")
        hdr_sec = {"X-CSRF-Token": csrf_sec}
        self.assertEqual(self.client.get("/war-room").status_code, 200)
        wr = self.client.get("/api/pilotage/war-room").get_json()
        self.assertIn("autonomy", wr)
        self.assertGreaterEqual(wr["autonomy"]["score"], 0)
        self.assertLessEqual(wr["autonomy"]["score"], 100)

        r_ai = self.client.post("/api/ai/ask", headers=hdr_sec, json={"question": "Analyse des livreurs"})
        self.assertEqual(r_ai.status_code, 200)
        self.assertEqual(r_ai.get_json()["intent"], "livreurs")

        self.assertEqual(self.client.post("/api/settings", headers=hdr_sec, json={"smtp_email": "x@y.com"}).status_code, 403)
        self.assertEqual(self.client.post("/api/pilotage/goals", headers=hdr_sec, json={"revenue_target": 5000000}).status_code, 403)

        # Patron succeeds & SMTP password is masked
        csrf_pat = self._login("patron", "patron123")
        hdr_pat = {"X-CSRF-Token": csrf_pat}
        r_set = self.client.post("/api/settings", headers=hdr_pat, json={"smtp_email": "topservices228@gmail.com", "smtp_password": "secret-app-password"})
        self.assertEqual(r_set.status_code, 200)
        self.assertEqual(r_set.get_json()["settings"]["smtp_password"], "********")
        r_g = self.client.post("/api/pilotage/goals", headers=hdr_pat, json={"revenue_target": 5000000, "orders_target": 500, "new_merchants_target": 25})
        self.assertEqual(r_g.status_code, 200)
        self.assertEqual(r_g.get_json()["goal"]["revenue_target"], 5000000.0)

    def test_13_gps_live_telemetry_and_street_view_links(self):
        csrf_drv = self._login("koffi", "livreur123")
        r_loc = self.client.post(
            "/api/driver/location",
            headers={"X-CSRF-Token": csrf_drv},
            json={"lat": 6.1310, "lng": 1.2150, "speed_kmh": 30, "battery_pct": 85},
        )
        self.assertEqual(r_loc.status_code, 200)
        loc = r_loc.get_json()["location"]
        self.assertIn("google.com/maps/search", loc["google_maps_url"])
        self.assertIn("map_action=pano", loc["street_view_url"])

        self._login("secretaire", "sec123")
        live = self.client.get("/api/gps/live").get_json()
        self.assertTrue(live["ok"])
        self.assertGreaterEqual(len(live["drivers"]), 3)
        self.assertGreaterEqual(len(live["orders"]), 1)
        self.assertIn("street_view_url", live["orders"][0])

        r_sim = self.client.post("/api/gps/simulate", headers={"X-CSRF-Token": self._login("secretaire", "sec123")})
        self.assertEqual(r_sim.status_code, 200)
        self.assertGreaterEqual(r_sim.get_json()["moved"], 3)

    def test_14_ai_proximity_dispatch_and_auto_assign(self):
        csrf_sec = self._login("secretaire", "sec123")
        hdrs = {"X-CSRF-Token": csrf_sec}
        # Move yao very close to Baguida (6.1620, 1.3185)
        yao = next(u for u in self.db.list_users("livreur") if u["username"] == "yao")
        csrf_pat = self._login("patron", "patron123")
        self.client.post(
            "/api/driver/location",
            headers={"X-CSRF-Token": csrf_pat},
            json={"driver_id": yao["id"], "lat": 6.1625, "lng": 1.3175},
        )
        # Create unassigned order picking up in Baguida
        csrf_sec = self._login("secretaire", "sec123")
        hdrs = {"X-CSRF-Token": csrf_sec}
        r_ord = self.client.post(
            "/api/orders",
            headers=hdrs,
            json={
                "sender_name": "Boutique Baguida",
                "recipient_name": "Client Proche",
                "pickup_district": "Baguida",
                "dropoff_district": "Baguida",
                "dropoff_lat": 6.1630,
                "dropoff_lng": 1.3190,
            },
        )
        self.assertEqual(r_ord.status_code, 201)
        oid = r_ord.get_json()["id"]

        rec = self.client.get(f"/api/ai/dispatch/recommend/{oid}").get_json()
        self.assertTrue(rec["ok"])
        self.assertEqual(rec["recommendations"][0]["username"], "yao")
        self.assertLess(rec["recommendations"][0]["dist_km"], 0.5)

        r_auto = self.client.post("/api/ai/dispatch/auto-assign", headers=hdrs, json={"order_id": oid})
        self.assertEqual(r_auto.status_code, 200)
        self.assertEqual(r_auto.get_json()["assigned_count"], 1)
        self.assertEqual(r_auto.get_json()["assignments"][0]["driver_id"], yao["id"])

    def test_15_client_orders_inbox_and_bidirectional_chat(self):
        anon = self.app.test_client()
        r_ord = anon.post(
            "/api/public/orders",
            json={
                "sender_name": "Client Web",
                "sender_phone": "+22897112233",
                "recipient_name": "Destinataire Chat",
                "recipient_phone": "+22897112244",
                "dropoff_district": "Tokoin",
                "dropoff_lat": 6.1550,
                "dropoff_lng": 1.2200,
            },
        )
        self.assertEqual(r_ord.status_code, 201)
        tc = r_ord.get_json()["order"]["tracking_code"]

        # Client sends message + GPS pin update via tracking page API
        r_m1 = anon.post(
            f"/api/public/track/{tc}/messages",
            json={"sender_name": "Destinataire Chat", "body": "Portail bleu en face pharmacie", "lat": 6.1562, "lng": 1.2211},
        )
        self.assertEqual(r_m1.status_code, 201)

        # Staff checks unified inbox & replies
        csrf_sec = self._login("secretaire", "sec123")
        hdrs = {"X-CSRF-Token": csrf_sec}
        inb = self.client.get("/api/inbox/orders?source=web").get_json()
        self.assertTrue(any(o["tracking_code"] == tc and o["unread_count"] >= 1 for o in inb["orders"]))

        r_rep = self.client.post(f"/api/orders/{tc}/messages", headers=hdrs, json={"body": "Bien reçu, le livreur arrive dans 10 min !"})
        self.assertEqual(r_rep.status_code, 201)

        # Client sees reply + updated GPS coordinates on /live
        live = anon.get(f"/api/public/track/{tc}/live").get_json()
        self.assertTrue(live["ok"])
        self.assertAlmostEqual(live["dropoff"]["lat"], 6.1562, places=4)
        self.assertEqual(len(live["messages"]), 2)
        self.assertIn("street_view_url", live["dropoff"])


if __name__ == "__main__":
    unittest.main()
