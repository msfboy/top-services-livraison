"""Livraison 360° Autonome — Base de données SQLite & Moteur Métier Phase 1.
Centralise : commandes multi-canaux, tarifs auto par zone, dispatch livreurs,
preuve de livraison (POD Photo + Code PIN), caisse COD anti-fraude, reversements
marchands e-commerce, dépenses avec seuils SOP, avis 1-5★, journal d'audit et
rapport exécutif quotidien du Patron.
"""

from __future__ import annotations

import os
import re
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta
from typing import Any, Dict, Iterator, List, Optional

from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("LIVRAISON_DATA_DIR") or os.path.join(BASE_DIR, "data")
DB_PATH = os.path.join(DATA_DIR, "livraison360.db")
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads", "pod")

os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(UPLOAD_DIR, exist_ok=True)

DEFAULT_SETTINGS: Dict[str, str] = {
    "company_name": "TOP SERVICES",
    "company_tagline": "Rapidité · Sécurité · Efficacité — L'efficacité au service de vos besoins",
    "company_phone": "+228 99 450 995 / 90 184 940",
    "company_email": "topservices228@gmail.com",
    "boss_whatsapp": "+22899450995",
    "logo_url": "/static/img/top-services-logo.png",
    "currency": "FCFA",
    "auto_approve_expense_limit": "5000",
    "default_driver_commission_pct": "25",
    "smtp_host": "smtp.gmail.com",
    "smtp_port": "587",
    "smtp_email": "",
    "smtp_password": "",
    "smtp_from_name": "TOP SERVICES",
}

DEFAULT_ZONES: List[tuple] = [
    ("Avédji", "ZONE-A", 1000.0, 500.0, 500.0),
    ("Totsi", "ZONE-A", 1000.0, 500.0, 500.0),
    ("Djidjolé", "ZONE-A", 1000.0, 500.0, 500.0),
    ("Tokoin", "ZONE-A", 1000.0, 500.0, 500.0),
    ("Nyékonakpoè", "ZONE-A", 1000.0, 500.0, 500.0),
    ("Centre-Ville / Assivito", "ZONE-A", 1000.0, 500.0, 500.0),
    ("Bè", "ZONE-B", 1500.0, 500.0, 500.0),
    ("Hédzranawoé", "ZONE-B", 1500.0, 500.0, 500.0),
    ("Kégué", "ZONE-B", 1500.0, 500.0, 500.0),
    ("Agoè", "ZONE-B", 1500.0, 500.0, 500.0),
    ("Adidogomé", "ZONE-B", 1500.0, 500.0, 500.0),
    ("Légbassito", "ZONE-C", 2000.0, 700.0, 500.0),
    ("Baguida", "ZONE-C", 2000.0, 700.0, 500.0),
    ("Djagblé", "ZONE-C", 2500.0, 1000.0, 500.0),
]

ORDER_STATUSES: Dict[str, str] = {
    "nouvelle": "Nouvelle",
    "assignee": "Assignée",
    "ramassee": "Ramassée",
    "en_route": "En route",
    "livree": "Livrée ✅",
    "reportee": "Reportée ⏳",
    "echec": "Échec / Retour ↩️",
}


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def today_str() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def fmt_fcfa(amount: float, currency: str = "FCFA") -> str:
    return f"{int(round(float(amount or 0))):,}".replace(",", " ") + f" {currency}"


def normalize_phone(raw: str) -> str:
    s = (raw or "").strip()
    if not s:
        return ""
    digits = re.sub(r"\D+", "", s)
    if not digits:
        return ""
    if s.startswith("+") and len(digits) >= 10:
        return f"+{digits}"
    if digits.startswith("228") and len(digits) >= 11:
        return f"+{digits}"
    if len(digits) == 8:
        return f"+228{digits}"
    return f"+{digits}"


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                display_name TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('patron', 'secretaire', 'livreur')),
                phone TEXT DEFAULT '',
                password_hash TEXT NOT NULL,
                bike_plate TEXT DEFAULT '',
                commission_pct REAL DEFAULT 25.0,
                active INTEGER DEFAULT 1,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS delivery_zones (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                district TEXT UNIQUE NOT NULL,
                zone_code TEXT DEFAULT 'ZONE-A',
                base_fee REAL NOT NULL DEFAULT 1000,
                express_extra REAL NOT NULL DEFAULT 500,
                fragile_extra REAL NOT NULL DEFAULT 500,
                active INTEGER DEFAULT 1
            );

            CREATE TABLE IF NOT EXISTS merchants (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                token TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL,
                contact_name TEXT DEFAULT '',
                phone TEXT DEFAULT '',
                email TEXT DEFAULT '',
                address TEXT DEFAULT '',
                commission_mode TEXT DEFAULT 'deduct_fees',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tracking_code TEXT UNIQUE NOT NULL,
                delivery_pin TEXT NOT NULL,
                merchant_id INTEGER REFERENCES merchants(id),
                sender_name TEXT NOT NULL,
                sender_phone TEXT DEFAULT '',
                pickup_district TEXT DEFAULT '',
                pickup_address TEXT DEFAULT '',
                recipient_name TEXT NOT NULL,
                recipient_phone TEXT DEFAULT '',
                dropoff_district TEXT NOT NULL,
                dropoff_address TEXT DEFAULT '',
                package_desc TEXT DEFAULT '',
                service_type TEXT DEFAULT 'standard',
                delivery_fee REAL NOT NULL DEFAULT 1000,
                cod_amount REAL NOT NULL DEFAULT 0,
                total_to_collect REAL NOT NULL DEFAULT 0,
                fee_payer TEXT DEFAULT 'recipient',
                payment_method TEXT DEFAULT 'cash',
                status TEXT DEFAULT 'nouvelle',
                driver_id INTEGER REFERENCES users(id),
                pod_photo TEXT DEFAULT '',
                pod_receiver_name TEXT DEFAULT '',
                pod_pin_verified INTEGER DEFAULT 0,
                failure_reason TEXT DEFAULT '',
                notes TEXT DEFAULT '',
                rating_stars INTEGER,
                rating_comment TEXT DEFAULT '',
                alert_resolved INTEGER DEFAULT 0,
                merchant_payout_id INTEGER,
                driver_settlement_id INTEGER,
                assigned_at TEXT DEFAULT '',
                picked_up_at TEXT DEFAULT '',
                delivered_at TEXT DEFAULT '',
                created_by TEXT DEFAULT 'public',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS driver_shifts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                driver_id INTEGER NOT NULL REFERENCES users(id),
                shift_date TEXT NOT NULL,
                bike_plate TEXT DEFAULT '',
                km_start INTEGER DEFAULT 0,
                km_end INTEGER,
                check_in_at TEXT NOT NULL,
                check_out_at TEXT DEFAULT '',
                status TEXT DEFAULT 'en_service'
            );

            CREATE TABLE IF NOT EXISTS cod_settlements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                settlement_code TEXT UNIQUE NOT NULL,
                driver_id INTEGER NOT NULL REFERENCES users(id),
                shift_date TEXT NOT NULL,
                orders_count INTEGER DEFAULT 0,
                expected_cash REAL DEFAULT 0,
                expected_mobile REAL DEFAULT 0,
                amount_received REAL DEFAULT 0,
                variance REAL DEFAULT 0,
                payment_method TEXT DEFAULT 'cash',
                payment_ref TEXT DEFAULT '',
                notes TEXT DEFAULT '',
                validated_by TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS merchant_payouts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                payout_code TEXT UNIQUE NOT NULL,
                merchant_id INTEGER NOT NULL REFERENCES merchants(id),
                orders_count INTEGER DEFAULT 0,
                gross_cod REAL DEFAULT 0,
                delivery_fees_deducted REAL DEFAULT 0,
                net_payout REAL DEFAULT 0,
                payment_method TEXT DEFAULT 'tmoney',
                payment_ref TEXT DEFAULT '',
                status TEXT DEFAULT 'paid',
                paid_by TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS expenses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT DEFAULT 'carburant',
                title TEXT NOT NULL,
                amount REAL NOT NULL,
                driver_id INTEGER REFERENCES users(id),
                bike_plate TEXT DEFAULT '',
                status TEXT DEFAULT 'pending',
                requested_by TEXT NOT NULL,
                decided_by TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                actor_username TEXT NOT NULL,
                actor_role TEXT DEFAULT '',
                action TEXT NOT NULL,
                details TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );
            """
        )

        for k, v in DEFAULT_SETTINGS.items():
            conn.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v))

        # Auto-migrate generic default settings to TOP SERVICES branding if untouched
        cur_name = conn.execute("SELECT value FROM settings WHERE key = 'company_name'").fetchone()
        if cur_name and cur_name["value"] == "Lomé Express Delivery":
            for k, v in DEFAULT_SETTINGS.items():
                conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (k, v))
            conn.execute(
                "UPDATE users SET display_name = 'Direction TOP SERVICES', phone = '+22899450995' WHERE username = 'patron' AND display_name LIKE '%Patron%'"
            )

        for dist, zc, bf, ex, fr in DEFAULT_ZONES:
            conn.execute(
                "INSERT OR IGNORE INTO delivery_zones (district, zone_code, base_fee, express_extra, fragile_extra, active) VALUES (?, ?, ?, ?, ?, 1)",
                (dist, zc, bf, ex, fr),
            )

    seed_demo_data()

    # Initialize integrated TOP SERVICES 360° modules
    import crm_hub
    import catalog_quotes_hub
    import campaigns_hub
    import team_autonomy_hub
    import gps_dispatch_hub

    for mod in (crm_hub, catalog_quotes_hub, campaigns_hub, team_autonomy_hub, gps_dispatch_hub):
        mod.init_schema()
        mod.seed_demo()


def log_audit(actor_username: str, actor_role: str, action: str, details: str = "") -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO audit_logs (actor_username, actor_role, action, details, created_at) VALUES (?, ?, ?, ?, ?)",
            ((actor_username or "system")[:60], (actor_role or "")[:30], (action or "")[:60], (details or "")[:600], now_iso()),
        )


def seed_demo_data() -> None:
    try:
        with get_conn() as conn:
            if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] > 0:
                return
            now = now_iso()
            demo_users = [
                ("patron", "Direction TOP SERVICES", "patron", "+22899450995", "patron123", "", 0.0),
                ("secretaire", "Amina (Secrétaire)", "secretaire", "+22890184940", "sec123", "", 0.0),
                ("koffi", "Koffi Mensah", "livreur", "+22891001101", "livreur123", "TG-4412-AX", 25.0),
                ("komi", "Komi Agbé", "livreur", "+22891001102", "livreur123", "TG-8821-BC", 25.0),
                ("yao", "Yao Tété", "livreur", "+22891001103", "livreur123", "TG-1904-DZ", 25.0),
            ]
            user_ids: Dict[str, int] = {}
            for u, dn, role, ph, pwd, plate, pct in demo_users:
                cur = conn.execute(
                    """
                    INSERT INTO users (username, display_name, role, phone, password_hash, bike_plate, commission_pct, active, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
                    """,
                    (u, dn, role, ph, generate_password_hash(pwd), plate, pct, now),
                )
                user_ids[u] = int(cur.lastrowid)

            demo_merchants = [
                ("MRC-ECLAT", "Boutique Éclat Mode", "Mme Adjoa", "+22892110011", "eclat@demo.tg", "Avédji Carrefour"),
                ("MRC-SAVEURS", "Saveurs d'Avédji", "Chef Kokou", "+22892110022", "saveurs@demo.tg", "Tokoin Forever"),
                ("MRC-TECHZONE", "TechZone Lomé", "M. Edem", "+22892110033", "techzone@demo.tg", "Hédzranawoé"),
            ]
            m_ids: Dict[str, int] = {}
            for tok, nm, cn, ph, em, addr in demo_merchants:
                cur = conn.execute(
                    """
                    INSERT INTO merchants (token, name, contact_name, phone, email, address, commission_mode, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, 'deduct_fees', ?)
                    """,
                    (tok, nm, cn, ph, em, addr, now),
                )
                m_ids[tok] = int(cur.lastrowid)

            t_str = today_str()
            for uname, plate, km in (("koffi", "TG-4412-AX", 12450), ("komi", "TG-8821-BC", 8320)):
                conn.execute(
                    "INSERT INTO driver_shifts (driver_id, shift_date, bike_plate, km_start, check_in_at, status) VALUES (?, ?, ?, ?, ?, 'en_service')",
                    (user_ids[uname], t_str, plate, km, now),
                )

            t_minus_90 = (datetime.now() - timedelta(minutes=90)).isoformat(timespec="seconds")
            t_minus_50 = (datetime.now() - timedelta(minutes=50)).isoformat(timespec="seconds")
            t_minus_25 = (datetime.now() - timedelta(minutes=25)).isoformat(timespec="seconds")
            t_minus_10 = (datetime.now() - timedelta(minutes=10)).isoformat(timespec="seconds")

            demo_orders = [
                ("COL-DEMO-1001", "4821", m_ids["MRC-ECLAT"], "Boutique Éclat Mode", "+22892110011", "Avédji", "Avédji Carrefour", "Nadège K.", "+22893112201", "Tokoin", "Près CHU Tokoin", "Robe soirée taille M", "standard", 1000, 18000, "recipient", "cash", "livree", user_ids["koffi"], "Nadège K.", 1, "", 5, "Livreur poli et rapide !", t_minus_90, t_minus_50, t_minus_25),
                ("COL-DEMO-1002", "7392", m_ids["MRC-TECHZONE"], "TechZone Lomé", "+22892110033", "Hédzranawoé", "Marché Hédzranawoé", "Pascal D.", "+22893112202", "Agoè", "Carrefour Deux Lions", "Écouteurs Bluetooth Pro", "express", 2000, 25000, "recipient", "tmoney", "livree", user_ids["komi"], "Pascal D.", 1, "", 4, "Très bien emballé.", t_minus_90, t_minus_50, t_minus_10),
                ("COL-DEMO-1003", "5140", m_ids["MRC-SAVEURS"], "Saveurs d'Avédji", "+22892110022", "Tokoin", "Tokoin Forever", "M. Lawson", "+22893112203", "Centre-Ville / Assivito", "Immeuble BIA", "2 Plateaux déjeuner VIP", "express", 1500, 12000, "recipient", "cash", "en_route", user_ids["koffi"], "", 0, "", None, "", t_minus_50, t_minus_25, ""),
                ("COL-DEMO-1004", "6204", m_ids["MRC-ECLAT"], "Boutique Éclat Mode", "+22892110011", "Avédji", "Avédji Carrefour", "Clarisse T.", "+22893112204", "Baguida", "Zone Plage", "Sac à main cuir noir", "standard", 2000, 32000, "recipient", "cash", "ramassee", user_ids["komi"], "", 0, "", None, "", t_minus_25, t_minus_10, ""),
                ("COL-DEMO-1005", "8815", None, "Client Kofi", "+22890445566", "Bè", "Bè Klikamé", "Bureau Sunu", "+22890778899", "Nyékonakpoè", "Rue des Banques", "Pli urgent contrats", "express", 1500, 0, "sender", "cash", "nouvelle", None, "", 0, "", None, "", t_minus_90, "", ""),
                ("COL-DEMO-1006", "9044", m_ids["MRC-TECHZONE"], "TechZone Lomé", "+22892110033", "Hédzranawoé", "Marché Hédzranawoé", "Jonas A.", "+22893112206", "Adidogomé", "Carrefour Douane", "Chargeur Laptop 65W", "standard", 1500, 15000, "recipient", "cash", "echec", user_ids["yao"], "", 0, "Client injoignable après 3 appels", None, "", t_minus_90, t_minus_50, ""),
            ]
            for row in demo_orders:
                (code, pin, mid, sname, sphone, pd, pa, rname, rphone, dd, da, desc, stype, dfee, cod, payer, pm, st, did, pod_n, pin_ok, fail_r, stars, rcom, ca, pa_at, da_at) = row
                tot = (cod + dfee) if payer == "recipient" else cod
                if pm == "prepaid":
                    tot = 0.0
                conn.execute(
                    """
                    INSERT INTO orders (
                        tracking_code, delivery_pin, merchant_id, sender_name, sender_phone,
                        pickup_district, pickup_address, recipient_name, recipient_phone,
                        dropoff_district, dropoff_address, package_desc, service_type,
                        delivery_fee, cod_amount, total_to_collect, fee_payer, payment_method,
                        status, driver_id, pod_receiver_name, pod_pin_verified, failure_reason,
                        rating_stars, rating_comment, assigned_at, picked_up_at, delivered_at,
                        created_by, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'seed', ?, ?)
                    """,
                    (code, pin, mid, sname, sphone, pd, pa, rname, rphone, dd, da, desc, stype, dfee, cod, tot, payer, pm, st, did, pod_n, pin_ok, fail_r, stars, rcom, ca if did else "", pa_at, da_at, ca, now),
                )

            conn.execute(
                "INSERT INTO expenses (category, title, amount, driver_id, bike_plate, status, requested_by, decided_by, created_at) VALUES (?, ?, ?, ?, ?, 'auto_approved', 'secretaire', 'SOP Auto', ?)",
                ("carburant", "Bon carburant matin — Koffi", 3000.0, user_ids["koffi"], "TG-4412-AX", now),
            )
            conn.execute(
                "INSERT INTO expenses (category, title, amount, driver_id, bike_plate, status, requested_by, decided_by, created_at) VALUES (?, ?, ?, ?, ?, 'pending', 'secretaire', '', ?)",
                ("maintenance", "Remplacement pneu arrière moto Komi", 14000.0, user_ids["komi"], "TG-8821-BC", now),
            )
            conn.execute(
                "INSERT INTO audit_logs (actor_username, actor_role, action, details, created_at) VALUES ('system', 'patron', 'seed_demo', 'Initialisation des données de démonstration TOP SERVICES', ?)",
                (now,),
            )
    except (sqlite3.IntegrityError, sqlite3.OperationalError):
        return


def get_settings() -> Dict[str, str]:
    with get_conn() as conn:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
    out = dict(DEFAULT_SETTINGS)
    for r in rows:
        out[r["key"]] = r["value"]
    return out


def update_settings(patch: Dict[str, Any], actor: Dict[str, Any]) -> Dict[str, Any]:
    allowed = {
        "company_name", "company_tagline", "company_phone", "company_email",
        "boss_whatsapp", "auto_approve_expense_limit", "default_driver_commission_pct",
        "smtp_host", "smtp_port", "smtp_email", "smtp_password", "smtp_from_name",
    }
    clean: Dict[str, str] = {}
    for k, v in (patch or {}).items():
        if k in allowed and v is not None:
            # Don't wipe password if masked placeholder sent
            if k == "smtp_password" and str(v).strip() == "********":
                continue
            clean[k] = str(v).strip()
    if not clean:
        return {"ok": False, "error": "Aucun paramètre valide à mettre à jour."}
    with get_conn() as conn:
        for k, v in clean.items():
            conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (k, v))
    log_audit(actor["username"], actor["role"], "settings_update", f"Clés modifiées : {', '.join(sorted(clean.keys()))}")
    return {"ok": True, "settings": get_settings()}


def authenticate_user(username: str, password: str) -> Optional[Dict[str, Any]]:
    uname = (username or "").strip().lower()
    if not uname or not password:
        return None
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE LOWER(username) = ? AND active = 1", (uname,)).fetchone()
    if not row or not check_password_hash(row["password_hash"], password):
        return None
    d = dict(row)
    d.pop("password_hash", None)
    return d


def list_users(role: str = "") -> List[Dict[str, Any]]:
    with get_conn() as conn:
        if role:
            rows = conn.execute("SELECT id, username, display_name, role, phone, bike_plate, commission_pct, active, created_at FROM users WHERE role = ? ORDER BY id ASC", (role,)).fetchall()
        else:
            rows = conn.execute("SELECT id, username, display_name, role, phone, bike_plate, commission_pct, active, created_at FROM users ORDER BY id ASC").fetchall()
    return [dict(r) for r in rows]


def create_user(payload: Dict[str, Any], actor: Dict[str, Any]) -> Dict[str, Any]:
    username = re.sub(r"[^a-z0-9._-]", "", (payload.get("username") or "").strip().lower())
    display_name = (payload.get("display_name") or "").strip()[:100]
    role = (payload.get("role") or "livreur").strip().lower()
    password = (payload.get("password") or "livreur123").strip()
    if not username or not display_name:
        return {"ok": False, "error": "Identifiant et nom complet requis."}
    if role not in ("patron", "secretaire", "livreur"):
        return {"ok": False, "error": "Rôle invalide."}
    phone = normalize_phone(payload.get("phone") or "")
    bike_plate = (payload.get("bike_plate") or "").strip().upper()[:30]
    try:
        comm_pct = max(0.0, min(80.0, float(payload.get("commission_pct") or 25.0)))
    except Exception:
        comm_pct = 25.0
    try:
        with get_conn() as conn:
            cur = conn.execute(
                """
                INSERT INTO users (username, display_name, role, phone, password_hash, bike_plate, commission_pct, active, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (username, display_name, role, phone, generate_password_hash(password), bike_plate, comm_pct, now_iso()),
            )
            uid = int(cur.lastrowid)
    except sqlite3.IntegrityError:
        return {"ok": False, "error": f"L'identifiant '{username}' existe déjà."}
    log_audit(actor["username"], actor["role"], "user_created", f"{username} ({role}) moto={bike_plate}")
    return {"ok": True, "id": uid, "username": username}


def list_zones() -> List[Dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM delivery_zones WHERE active = 1 ORDER BY base_fee ASC, district ASC").fetchall()
    return [dict(r) for r in rows]


def save_zone(payload: Dict[str, Any], actor: Dict[str, Any]) -> Dict[str, Any]:
    district = (payload.get("district") or "").strip()[:80]
    if not district:
        return {"ok": False, "error": "Nom du quartier requis."}
    zone_code = (payload.get("zone_code") or "ZONE-B").strip().upper()[:20]
    try:
        base_fee = max(0.0, float(payload.get("base_fee") or 1000))
        express_extra = max(0.0, float(payload.get("express_extra") or 500))
        fragile_extra = max(0.0, float(payload.get("fragile_extra") or 500))
    except Exception:
        return {"ok": False, "error": "Tarifs invalides."}
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO delivery_zones (district, zone_code, base_fee, express_extra, fragile_extra, active)
            VALUES (?, ?, ?, ?, ?, 1)
            ON CONFLICT(district) DO UPDATE SET
                zone_code = excluded.zone_code,
                base_fee = excluded.base_fee,
                express_extra = excluded.express_extra,
                fragile_extra = excluded.fragile_extra,
                active = 1
            """,
            (district, zone_code, base_fee, express_extra, fragile_extra),
        )
    log_audit(actor["username"], actor["role"], "zone_saved", f"{district} ({zone_code}) = {int(base_fee)} F")
    return {"ok": True}


def calculate_delivery_fee(dropoff_district: str, service_type: str = "standard") -> Dict[str, Any]:
    dist = (dropoff_district or "").strip()
    stype = (service_type or "standard").strip().lower()
    if stype not in ("standard", "express", "fragile"):
        stype = "standard"
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM delivery_zones WHERE LOWER(district) = LOWER(?) AND active = 1",
            (dist,),
        ).fetchone()
    if row:
        base = float(row["base_fee"])
        extra = float(row["express_extra"]) if stype == "express" else (float(row["fragile_extra"]) if stype == "fragile" else 0.0)
        zcode = row["zone_code"]
    else:
        base = 1500.0
        extra = 500.0 if stype in ("express", "fragile") else 0.0
        zcode = "ZONE-STD"
    total = base + extra
    return {
        "district": dist,
        "zone_code": zcode,
        "service_type": stype,
        "base_fee": base,
        "extra_fee": extra,
        "delivery_fee": total,
        "delivery_fee_fmt": fmt_fcfa(total),
    }


def _hydrate_order(row: sqlite3.Row) -> Dict[str, Any]:
    d = dict(row)
    d["status_label"] = ORDER_STATUSES.get(d.get("status") or "nouvelle", d.get("status") or "")
    d["delivery_fee_fmt"] = fmt_fcfa(d.get("delivery_fee") or 0)
    d["cod_amount_fmt"] = fmt_fcfa(d.get("cod_amount") or 0)
    d["total_to_collect_fmt"] = fmt_fcfa(d.get("total_to_collect") or 0)
    d["is_client_web"] = (d.get("created_by") == "public_web")
    dlat = d.get("dropoff_lat")
    dlng = d.get("dropoff_lng")
    if dlat is not None and dlng is not None:
        d["google_maps_url"] = f"https://www.google.com/maps/search/?api=1&query={float(dlat):.6f},{float(dlng):.6f}"
        d["street_view_url"] = f"https://www.google.com/maps/@?api=1&map_action=pano&viewpoint={float(dlat):.6f},{float(dlng):.6f}"
    # SLA alerts
    d["sla_alert"] = False
    try:
        created = datetime.fromisoformat(d["created_at"])
        age_min = (datetime.now() - created).total_seconds() / 60.0
        d["age_min"] = int(max(0, age_min))
        if d["status"] == "nouvelle" and age_min > 15:
            d["sla_alert"] = True
        elif d["status"] in ("assignee", "ramassee", "en_route") and age_min > 60:
            d["sla_alert"] = True
    except Exception:
        d["age_min"] = 0
    return d


def create_order(payload: Dict[str, Any], actor_username: str = "public", actor_role: str = "public") -> Dict[str, Any]:
    sender_name = (payload.get("sender_name") or "").strip()[:120]
    recipient_name = (payload.get("recipient_name") or "").strip()[:120]
    dropoff_district = (payload.get("dropoff_district") or "").strip()[:80]
    if not sender_name or not recipient_name or not dropoff_district:
        return {"ok": False, "error": "Expéditeur, destinataire et quartier de livraison sont requis."}

    sender_phone = normalize_phone(payload.get("sender_phone") or "")
    recipient_phone = normalize_phone(payload.get("recipient_phone") or "")
    pickup_district = (payload.get("pickup_district") or "Avédji").strip()[:80]
    pickup_address = (payload.get("pickup_address") or "").strip()[:200]
    dropoff_address = (payload.get("dropoff_address") or "").strip()[:200]
    package_desc = (payload.get("package_desc") or "Colis standard").strip()[:200]
    service_type = (payload.get("service_type") or "standard").strip().lower()
    if service_type not in ("standard", "express", "fragile"):
        service_type = "standard"

    fee_calc = calculate_delivery_fee(dropoff_district, service_type)
    delivery_fee = fee_calc["delivery_fee"]
    if payload.get("delivery_fee") not in (None, "") and actor_role in ("patron", "secretaire"):
        try:
            delivery_fee = max(0.0, float(payload["delivery_fee"]))
        except Exception:
            pass

    try:
        cod_amount = max(0.0, float(payload.get("cod_amount") or 0))
    except Exception:
        cod_amount = 0.0

    fee_payer = (payload.get("fee_payer") or "recipient").strip().lower()
    if fee_payer not in ("sender", "recipient"):
        fee_payer = "recipient"
    payment_method = (payload.get("payment_method") or "cash").strip().lower()
    if payment_method not in ("cash", "tmoney", "flooz", "prepaid"):
        payment_method = "cash"

    total_to_collect = 0.0 if payment_method == "prepaid" else (cod_amount + delivery_fee if fee_payer == "recipient" else cod_amount)

    merchant_id = None
    if payload.get("merchant_id"):
        try:
            merchant_id = int(payload["merchant_id"])
        except Exception:
            merchant_id = None

    driver_id = None
    status = "nouvelle"
    assigned_at = ""
    if payload.get("driver_id") and actor_role in ("patron", "secretaire"):
        try:
            driver_id = int(payload["driver_id"])
            status = "assignee"
            assigned_at = now_iso()
        except Exception:
            driver_id = None

    tracking_code = f"COL-{datetime.now().strftime('%y%m%d')}-{secrets.token_hex(2).upper()}"
    delivery_pin = f"{secrets.randbelow(9000) + 1000}"
    now = now_iso()

    import gps_dispatch_hub
    p_def_lat, p_def_lng = gps_dispatch_hub.resolve_district_coords(pickup_district)
    d_def_lat, d_def_lng = gps_dispatch_hub.resolve_district_coords(dropoff_district)
    try:
        pickup_lat = float(payload["pickup_lat"]) if payload.get("pickup_lat") not in (None, "") else p_def_lat
        pickup_lng = float(payload["pickup_lng"]) if payload.get("pickup_lng") not in (None, "") else p_def_lng
    except Exception:
        pickup_lat, pickup_lng = p_def_lat, p_def_lng
    try:
        dropoff_lat = float(payload["dropoff_lat"]) if payload.get("dropoff_lat") not in (None, "") else d_def_lat
        dropoff_lng = float(payload["dropoff_lng"]) if payload.get("dropoff_lng") not in (None, "") else d_def_lng
    except Exception:
        dropoff_lat, dropoff_lng = d_def_lat, d_def_lng

    with get_conn() as conn:
        if merchant_id is None and sender_phone:
            mr = conn.execute("SELECT id FROM merchants WHERE phone = ?", (sender_phone,)).fetchone()
            if mr:
                merchant_id = int(mr["id"])
        cur = conn.execute(
            """
            INSERT INTO orders (
                tracking_code, delivery_pin, merchant_id, sender_name, sender_phone,
                pickup_district, pickup_address, recipient_name, recipient_phone,
                dropoff_district, dropoff_address, package_desc, service_type,
                delivery_fee, cod_amount, total_to_collect, fee_payer, payment_method,
                status, driver_id, notes, assigned_at, pickup_lat, pickup_lng, dropoff_lat, dropoff_lng,
                created_by, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                tracking_code, delivery_pin, merchant_id, sender_name, sender_phone,
                pickup_district, pickup_address, recipient_name, recipient_phone,
                dropoff_district, dropoff_address, package_desc, service_type,
                delivery_fee, cod_amount, total_to_collect, fee_payer, payment_method,
                status, driver_id, (payload.get("notes") or "").strip()[:400],
                assigned_at, pickup_lat, pickup_lng, dropoff_lat, dropoff_lng,
                actor_username, now, now,
            ),
        )
        oid = int(cur.lastrowid)

    log_audit(actor_username, actor_role, "order_created", f"{tracking_code} -> {dropoff_district} (frais {int(delivery_fee)} F, COD {int(cod_amount)} F)")
    return {"ok": True, "id": oid, "order": get_order_by_code(tracking_code)}


def get_order_by_code(code: str) -> Optional[Dict[str, Any]]:
    c = (code or "").strip().upper()
    if not c:
        return None
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT o.*, u.display_name AS driver_name, u.phone AS driver_phone, u.bike_plate AS driver_bike,
                   m.name AS merchant_name
            FROM orders o
            LEFT JOIN users u ON u.id = o.driver_id
            LEFT JOIN merchants m ON m.id = o.merchant_id
            WHERE UPPER(o.tracking_code) = ?
            """,
            (c,),
        ).fetchone()
    return _hydrate_order(row) if row else None


def get_order_by_id(oid: int) -> Optional[Dict[str, Any]]:
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT o.*, u.display_name AS driver_name, u.phone AS driver_phone, u.bike_plate AS driver_bike,
                   m.name AS merchant_name
            FROM orders o
            LEFT JOIN users u ON u.id = o.driver_id
            LEFT JOIN merchants m ON m.id = o.merchant_id
            WHERE o.id = ?
            """,
            (int(oid),),
        ).fetchone()
    return _hydrate_order(row) if row else None


def list_orders(status: str = "", driver_id: Optional[int] = None, search: str = "", limit: int = 200) -> List[Dict[str, Any]]:
    where: List[str] = ["1=1"]
    params: List[Any] = []
    if status:
        where.append("o.status = ?")
        params.append(status.strip().lower())
    if driver_id is not None:
        where.append("o.driver_id = ?")
        params.append(int(driver_id))
    if search:
        lk = f"%{search.strip()}%"
        where.append("(o.tracking_code LIKE ? OR o.sender_name LIKE ? OR o.recipient_name LIKE ? OR o.dropoff_district LIKE ? OR o.recipient_phone LIKE ?)")
        params.extend([lk, lk, lk, lk, lk])
    with get_conn() as conn:
        rows = conn.execute(
            f"""
            SELECT o.*, u.display_name AS driver_name, u.phone AS driver_phone, u.bike_plate AS driver_bike,
                   m.name AS merchant_name
            FROM orders o
            LEFT JOIN users u ON u.id = o.driver_id
            LEFT JOIN merchants m ON m.id = o.merchant_id
            WHERE {' AND '.join(where)}
            ORDER BY o.id DESC
            LIMIT ?
            """,
            [*params, max(1, min(int(limit), 500))],
        ).fetchall()
    return [_hydrate_order(r) for r in rows]


def assign_order(order_id: int, driver_id: int, actor: Dict[str, Any]) -> Dict[str, Any]:
    now = now_iso()
    with get_conn() as conn:
        drv = conn.execute("SELECT id, display_name FROM users WHERE id = ? AND role = 'livreur' AND active = 1", (int(driver_id),)).fetchone()
        if not drv:
            return {"ok": False, "error": "Livreur introuvable."}
        cur = conn.execute(
            """
            UPDATE orders
            SET driver_id = ?,
                status = CASE WHEN status IN ('nouvelle', 'reportee') THEN 'assignee' ELSE status END,
                assigned_at = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (int(driver_id), now, now, int(order_id)),
        )
        if cur.rowcount == 0:
            return {"ok": False, "error": "Commande introuvable."}
    order = get_order_by_id(order_id)
    log_audit(actor["username"], actor["role"], "order_assigned", f"{order['tracking_code']} -> {drv['display_name']}")
    return {"ok": True, "order": order}


def update_order_status(order_id: int, new_status: str, payload: Dict[str, Any], actor: Dict[str, Any], enforce_pod: bool = False) -> Dict[str, Any]:
    st = (new_status or "").strip().lower()
    if st not in ORDER_STATUSES:
        return {"ok": False, "error": "Statut invalide."}

    order = get_order_by_id(order_id)
    if not order:
        return {"ok": False, "error": "Commande introuvable."}

    if actor.get("role") == "livreur" and int(order.get("driver_id") or 0) != int(actor["id"]):
        return {"ok": False, "error": "Cette course ne vous est pas assignée."}

    now = now_iso()
    pod_receiver = (payload.get("pod_receiver_name") or order.get("pod_receiver_name") or "").strip()[:120]
    pod_photo = (payload.get("pod_photo") or order.get("pod_photo") or "").strip()[:200]
    pin_input = (payload.get("delivery_pin") or "").strip()
    pin_verified = int(order.get("pod_pin_verified") or 0)
    failure_reason = (payload.get("failure_reason") or "").strip()[:250]
    pm = (payload.get("payment_method") or order.get("payment_method") or "cash").strip().lower()
    if pm not in ("cash", "tmoney", "flooz", "prepaid"):
        pm = order.get("payment_method") or "cash"

    if st == "livree" and (enforce_pod or actor.get("role") == "livreur"):
        if pin_input:
            if pin_input != str(order["delivery_pin"]):
                return {"ok": False, "error": "Code PIN de livraison incorrect. Demandez le code exact au destinataire."}
            pin_verified = 1
        if not pin_verified and not pod_receiver and not pod_photo:
            return {"ok": False, "error": "Preuve de livraison requise : saisissez le Code PIN du client, le nom du réceptionnaire ou ajoutez une photo."}

    if st in ("echec", "reportee") and not failure_reason:
        return {"ok": False, "error": "Veuillez indiquer un motif (client injoignable, adresse erronée, report…)."}

    with get_conn() as conn:
        conn.execute(
            """
            UPDATE orders
            SET status = ?,
                payment_method = ?,
                pod_receiver_name = ?,
                pod_photo = ?,
                pod_pin_verified = ?,
                failure_reason = CASE WHEN ? IN ('echec', 'reportee') THEN ? ELSE failure_reason END,
                picked_up_at = CASE WHEN ? = 'ramassee' AND picked_up_at = '' THEN ? ELSE picked_up_at END,
                delivered_at = CASE WHEN ? = 'livree' THEN ? ELSE delivered_at END,
                updated_at = ?
            WHERE id = ?
            """,
            (st, pm, pod_receiver, pod_photo, pin_verified, st, failure_reason, st, now, st, now, now, int(order_id)),
        )

    log_audit(actor["username"], actor["role"], f"order_{st}", f"{order['tracking_code']} (pin_ok={pin_verified}, rec={pod_receiver}, motif={failure_reason})")
    return {"ok": True, "order": get_order_by_id(order_id)}


def record_driver_checkin(driver: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
    action = (payload.get("action") or "in").strip().lower()
    bike_plate = (payload.get("bike_plate") or driver.get("bike_plate") or "").strip().upper()[:30]
    try:
        km = max(0, int(payload.get("km") or 0))
    except Exception:
        km = 0
    t_str = today_str()
    now = now_iso()
    if action == "out":
        with get_conn() as conn:
            open_shift = conn.execute(
                "SELECT * FROM driver_shifts WHERE driver_id = ? AND shift_date = ? AND status = 'en_service' ORDER BY id DESC LIMIT 1",
                (int(driver["id"]), t_str),
            ).fetchone()
            if open_shift:
                conn.execute(
                    "UPDATE driver_shifts SET km_end = ?, check_out_at = ?, status = 'termine' WHERE id = ?",
                    (km or open_shift["km_start"], now, int(open_shift["id"])),
                )
        log_audit(driver["username"], "livreur", "shift_out", f"moto={bike_plate} km={km}")
        return {"ok": True, "status": "termine"}
    created = False
    with get_conn() as conn:
        open_shift = conn.execute(
            "SELECT * FROM driver_shifts WHERE driver_id = ? AND shift_date = ? AND status = 'en_service' ORDER BY id DESC LIMIT 1",
            (int(driver["id"]), t_str),
        ).fetchone()
        if not open_shift:
            conn.execute(
                "INSERT INTO driver_shifts (driver_id, shift_date, bike_plate, km_start, check_in_at, status) VALUES (?, ?, ?, ?, ?, 'en_service')",
                (int(driver["id"]), t_str, bike_plate, km, now),
            )
            created = True
    if created:
        log_audit(driver["username"], "livreur", "shift_in", f"moto={bike_plate} km={km}")
    return {"ok": True, "status": "en_service"}


def get_driver_cash_summary(driver_id: Optional[int] = None) -> List[Dict[str, Any]]:
    with get_conn() as conn:
        if driver_id is not None:
            drivers = conn.execute("SELECT id, username, display_name, phone, bike_plate, commission_pct FROM users WHERE id = ? AND role = 'livreur'", (int(driver_id),)).fetchall()
        else:
            drivers = conn.execute("SELECT id, username, display_name, phone, bike_plate, commission_pct FROM users WHERE role = 'livreur' AND active = 1 ORDER BY id ASC").fetchall()

        out: List[Dict[str, Any]] = []
        t_str = today_str()
        for dr in drivers:
            did = int(dr["id"])
            unsettled = conn.execute(
                """
                SELECT * FROM orders
                WHERE driver_id = ? AND status = 'livree' AND driver_settlement_id IS NULL
                ORDER BY id DESC
                """,
                (did,),
            ).fetchall()
            active_cnt = conn.execute(
                "SELECT COUNT(*) FROM orders WHERE driver_id = ? AND status IN ('assignee', 'ramassee', 'en_route')",
                (did,),
            ).fetchone()[0]
            shift = conn.execute(
                "SELECT status, bike_plate, check_in_at FROM driver_shifts WHERE driver_id = ? AND shift_date = ? ORDER BY id DESC LIMIT 1",
                (did, t_str),
            ).fetchone()

            expected_cash = sum(float(o["total_to_collect"] or 0) for o in unsettled if o["payment_method"] == "cash")
            expected_mobile = sum(float(o["total_to_collect"] or 0) for o in unsettled if o["payment_method"] in ("tmoney", "flooz"))
            fees_generated = sum(float(o["delivery_fee"] or 0) for o in unsettled)
            commission_earned = round(fees_generated * (float(dr["commission_pct"] or 25.0) / 100.0), 0)

            out.append({
                "driver_id": did,
                "username": dr["username"],
                "display_name": dr["display_name"],
                "phone": dr["phone"],
                "bike_plate": dr["bike_plate"],
                "commission_pct": float(dr["commission_pct"] or 25.0),
                "shift_status": shift["status"] if shift else "hors_service",
                "active_orders": int(active_cnt or 0),
                "unsettled_count": len(unsettled),
                "expected_cash": expected_cash,
                "expected_mobile": expected_mobile,
                "total_expected": expected_cash + expected_mobile,
                "total_expected_fmt": fmt_fcfa(expected_cash + expected_mobile),
                "fees_generated": fees_generated,
                "commission_earned": commission_earned,
                "commission_fmt": fmt_fcfa(commission_earned),
            })
    return out


def record_driver_settlement(driver_id: int, payload: Dict[str, Any], actor: Dict[str, Any]) -> Dict[str, Any]:
    summary_list = get_driver_cash_summary(driver_id)
    if not summary_list:
        return {"ok": False, "error": "Livreur introuvable."}
    s = summary_list[0]
    if s["unsettled_count"] == 0:
        return {"ok": False, "error": "Aucune course livrée en attente de clôture pour ce livreur."}
    try:
        amount_received = max(0.0, float(payload.get("amount_received") or 0))
    except Exception:
        return {"ok": False, "error": "Montant reçu invalide."}
    expected_total = float(s["total_expected"])
    variance = round(amount_received - expected_total, 2)
    pm = (payload.get("payment_method") or "cash").strip().lower()
    pref = (payload.get("payment_ref") or "").strip()[:80]
    notes = (payload.get("notes") or "").strip()[:300]
    code = f"CLOT-{datetime.now().strftime('%y%m%d')}-{secrets.token_hex(2).upper()}"
    now = now_iso()

    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO cod_settlements (
                settlement_code, driver_id, shift_date, orders_count, expected_cash,
                expected_mobile, amount_received, variance, payment_method, payment_ref,
                notes, validated_by, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (code, int(driver_id), today_str(), s["unsettled_count"], s["expected_cash"], s["expected_mobile"], amount_received, variance, pm, pref, notes, actor["username"], now),
        )
        sid = int(cur.lastrowid)
        conn.execute(
            "UPDATE orders SET driver_settlement_id = ?, updated_at = ? WHERE driver_id = ? AND status = 'livree' AND driver_settlement_id IS NULL",
            (sid, now, int(driver_id)),
        )

    log_audit(actor["username"], actor["role"], "cod_settlement", f"{code} {s['display_name']} attendu={int(expected_total)} F reçu={int(amount_received)} F écart={int(variance)} F")
    return {
        "ok": True,
        "settlement_code": code,
        "expected_total": expected_total,
        "amount_received": amount_received,
        "variance": variance,
        "variance_alert": abs(variance) > 0,
    }


def list_merchants_summary() -> List[Dict[str, Any]]:
    with get_conn() as conn:
        merchants = conn.execute("SELECT * FROM merchants ORDER BY id DESC").fetchall()
        out: List[Dict[str, Any]] = []
        for m in merchants:
            mid = int(m["id"])
            unpaid = conn.execute(
                "SELECT * FROM orders WHERE merchant_id = ? AND status = 'livree' AND merchant_payout_id IS NULL",
                (mid,),
            ).fetchall()
            all_cnt = conn.execute("SELECT COUNT(*) FROM orders WHERE merchant_id = ?", (mid,)).fetchone()[0]
            gross_cod = sum(float(o["cod_amount"] or 0) for o in unpaid)
            fees_ded = sum(float(o["delivery_fee"] or 0) for o in unpaid if o["fee_payer"] == "sender")
            net_due = max(0.0, gross_cod - fees_ded)
            d = dict(m)
            d.update({
                "total_orders": int(all_cnt or 0),
                "pending_orders_count": len(unpaid),
                "gross_cod_due": gross_cod,
                "fees_deducted": fees_ded,
                "net_payout_due": net_due,
                "net_payout_due_fmt": fmt_fcfa(net_due),
            })
            out.append(d)
    return out


def create_merchant(payload: Dict[str, Any], actor: Dict[str, Any]) -> Dict[str, Any]:
    name = (payload.get("name") or "").strip()[:120]
    if not name:
        return {"ok": False, "error": "Nom du marchand / boutique requis."}
    tok = f"MRC-{secrets.token_hex(4).upper()}"
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO merchants (token, name, contact_name, phone, email, address, commission_mode, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 'deduct_fees', ?)
            """,
            (tok, name, (payload.get("contact_name") or "").strip()[:100], normalize_phone(payload.get("phone") or ""), (payload.get("email") or "").strip().lower()[:120], (payload.get("address") or "").strip()[:200], now_iso()),
        )
        mid = int(cur.lastrowid)
    log_audit(actor["username"], actor["role"], "merchant_created", f"{name} ({tok})")
    return {"ok": True, "id": mid, "token": tok}


def get_merchant_portal(token: str) -> Optional[Dict[str, Any]]:
    tok = (token or "").strip().upper()
    with get_conn() as conn:
        m = conn.execute("SELECT * FROM merchants WHERE UPPER(token) = ?", (tok,)).fetchone()
        if not m:
            return None
        mid = int(m["id"])
        orders = [_hydrate_order(r) for r in conn.execute(
            """
            SELECT o.*, u.display_name AS driver_name, u.phone AS driver_phone, u.bike_plate AS driver_bike, m.name AS merchant_name
            FROM orders o
            LEFT JOIN users u ON u.id = o.driver_id
            LEFT JOIN merchants m ON m.id = o.merchant_id
            WHERE o.merchant_id = ?
            ORDER BY o.id DESC LIMIT 100
            """,
            (mid,),
        ).fetchall()]
        payouts = [dict(r) for r in conn.execute("SELECT * FROM merchant_payouts WHERE merchant_id = ? ORDER BY id DESC LIMIT 30", (mid,)).fetchall()]
    delivered = [o for o in orders if o["status"] == "livree"]
    unpaid = [o for o in delivered if not o["merchant_payout_id"]]
    gross_due = sum(float(o["cod_amount"] or 0) for o in unpaid)
    fees_ded = sum(float(o["delivery_fee"] or 0) for o in unpaid if o["fee_payer"] == "sender")
    return {
        "merchant": dict(m),
        "orders": orders,
        "payouts": payouts,
        "kpis": {
            "total_orders": len(orders),
            "delivered_count": len(delivered),
            "in_progress_count": sum(1 for o in orders if o["status"] in ("nouvelle", "assignee", "ramassee", "en_route")),
            "net_due": max(0.0, gross_due - fees_ded),
            "net_due_fmt": fmt_fcfa(max(0.0, gross_due - fees_ded)),
            "total_paid_fmt": fmt_fcfa(sum(float(p["net_payout"] or 0) for p in payouts)),
        },
    }


def record_merchant_payout(merchant_id: int, payload: Dict[str, Any], actor: Dict[str, Any]) -> Dict[str, Any]:
    with get_conn() as conn:
        m = conn.execute("SELECT * FROM merchants WHERE id = ?", (int(merchant_id),)).fetchone()
        if not m:
            return {"ok": False, "error": "Marchand introuvable."}
        unpaid = conn.execute(
            "SELECT * FROM orders WHERE merchant_id = ? AND status = 'livree' AND merchant_payout_id IS NULL",
            (int(merchant_id),),
        ).fetchall()
        if not unpaid:
            return {"ok": False, "error": "Aucun montant COD en attente de reversement pour ce marchand."}
        gross_cod = sum(float(o["cod_amount"] or 0) for o in unpaid)
        fees_ded = sum(float(o["delivery_fee"] or 0) for o in unpaid if o["fee_payer"] == "sender")
        net_payout = max(0.0, gross_cod - fees_ded)
        code = f"REV-{datetime.now().strftime('%y%m%d')}-{secrets.token_hex(2).upper()}"
        pm = (payload.get("payment_method") or "tmoney").strip().lower()
        pref = (payload.get("payment_ref") or "").strip()[:80]
        now = now_iso()
        cur = conn.execute(
            """
            INSERT INTO merchant_payouts (
                payout_code, merchant_id, orders_count, gross_cod, delivery_fees_deducted,
                net_payout, payment_method, payment_ref, status, paid_by, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'paid', ?, ?)
            """,
            (code, int(merchant_id), len(unpaid), gross_cod, fees_ded, net_payout, pm, pref, actor["username"], now),
        )
        pid = int(cur.lastrowid)
        conn.execute(
            "UPDATE orders SET merchant_payout_id = ?, updated_at = ? WHERE merchant_id = ? AND status = 'livree' AND merchant_payout_id IS NULL",
            (pid, now, int(merchant_id)),
        )
    log_audit(actor["username"], actor["role"], "merchant_payout", f"{code} {m['name']} net={int(net_payout)} F ({len(unpaid)} colis)")
    return {"ok": True, "payout_code": code, "orders_count": len(unpaid), "gross_cod": gross_cod, "fees_deducted": fees_ded, "net_payout": net_payout}


def create_expense(payload: Dict[str, Any], actor: Dict[str, Any]) -> Dict[str, Any]:
    title = (payload.get("title") or "").strip()[:160]
    category = (payload.get("category") or "carburant").strip().lower()
    try:
        amount = float(payload.get("amount") or 0)
    except Exception:
        amount = 0.0
    if not title or amount <= 0:
        return {"ok": False, "error": "Libellé et montant > 0 requis."}
    cfg = get_settings()
    limit = float(cfg.get("auto_approve_expense_limit") or 5000)
    if actor["role"] == "patron":
        status, decided_by = "approved", actor["username"]
    elif amount <= limit:
        status, decided_by = "auto_approved", "SOP Auto"
    else:
        status, decided_by = "pending", ""
    did = int(payload["driver_id"]) if payload.get("driver_id") else None
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO expenses (category, title, amount, driver_id, bike_plate, status, requested_by, decided_by, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (category, title, amount, did, (payload.get("bike_plate") or "").strip().upper()[:30], status, actor["username"], decided_by, now_iso()),
        )
        eid = int(cur.lastrowid)
    log_audit(actor["username"], actor["role"], "expense_created", f"{title} = {int(amount)} F ({status})")
    return {"ok": True, "id": eid, "status": status}


def decide_expense(expense_id: int, decision: str, actor: Dict[str, Any]) -> Dict[str, Any]:
    if decision not in ("approved", "rejected"):
        return {"ok": False, "error": "Décision invalide."}
    with get_conn() as conn:
        cur = conn.execute("UPDATE expenses SET status = ?, decided_by = ? WHERE id = ?", (decision, actor["username"], int(expense_id)))
        if cur.rowcount == 0:
            return {"ok": False, "error": "Dépense introuvable."}
    log_audit(actor["username"], actor["role"], "expense_decided", f"id={expense_id} -> {decision}")
    return {"ok": True, "status": decision}


def rate_order(tracking_code: str, stars: int, comment: str = "") -> Dict[str, Any]:
    try:
        s = max(1, min(5, int(stars)))
    except Exception:
        return {"ok": False, "error": "Note entre 1 et 5 requise."}
    with get_conn() as conn:
        cur = conn.execute(
            "UPDATE orders SET rating_stars = ?, rating_comment = ?, alert_resolved = CASE WHEN ? <= 3 THEN 0 ELSE 1 END, updated_at = ? WHERE UPPER(tracking_code) = ?",
            (s, (comment or "").strip()[:500], s, now_iso(), (tracking_code or "").strip().upper()),
        )
        if cur.rowcount == 0:
            return {"ok": False, "error": "Colis introuvable."}
    return {"ok": True, "rating_stars": s, "is_alert": s <= 3}


def resolve_order_alert(order_id: int, actor: Dict[str, Any]) -> Dict[str, Any]:
    with get_conn() as conn:
        conn.execute("UPDATE orders SET alert_resolved = 1, updated_at = ? WHERE id = ?", (now_iso(), int(order_id)))
    log_audit(actor["username"], actor["role"], "alert_resolved", f"order_id={order_id}")
    return {"ok": True}


def build_executive_report() -> Dict[str, Any]:
    cfg = get_settings()
    with get_conn() as conn:
        all_orders = [dict(r) for r in conn.execute("SELECT * FROM orders ORDER BY id DESC").fetchall()]
        exps = [dict(r) for r in conn.execute("SELECT * FROM expenses ORDER BY id DESC").fetchall()]
        settlements = [dict(r) for r in conn.execute(
            "SELECT s.*, u.display_name AS driver_name FROM cod_settlements s JOIN users u ON u.id = s.driver_id ORDER BY s.id DESC LIMIT 20"
        ).fetchall()]
        logs = [dict(r) for r in conn.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT 40").fetchall()]

    delivered = [o for o in all_orders if o["status"] == "livree"]
    failed = [o for o in all_orders if o["status"] == "echec"]
    in_progress = [o for o in all_orders if o["status"] in ("nouvelle", "assignee", "ramassee", "en_route")]
    revenue_fees = sum(float(o["delivery_fee"] or 0) for o in delivered)
    cod_collected = sum(float(o["cod_amount"] or 0) for o in delivered)
    approved_expenses = sum(float(e["amount"] or 0) for e in exps if e["status"] in ("approved", "auto_approved"))
    pending_expenses = [e for e in exps if e["status"] == "pending"]
    net_profit = revenue_fees - approved_expenses
    success_rate = int(round((len(delivered) / max(1, len(delivered) + len(failed))) * 100)) if (delivered or failed) else 100

    driver_cash = get_driver_cash_summary()
    total_driver_cash_due = sum(float(d["total_expected"]) for d in driver_cash)
    total_variance = sum(float(s["variance"] or 0) for s in settlements)

    open_rating_alerts = [o for o in all_orders if o.get("rating_stars") is not None and int(o["rating_stars"]) <= 3 and not o.get("alert_resolved")]
    ratings = [int(o["rating_stars"]) for o in all_orders if o.get("rating_stars") is not None]
    avg_rating = round(sum(ratings) / len(ratings), 1) if ratings else 0.0

    wa_text = (
        f"📊 *RAPPORT EXÉCUTIF 19H30 — {cfg['company_name']}*\n"
        f"📅 Date : {today_str()}\n\n"
        f"🚚 *Activité Livraisons :*\n"
        f"• Livrées : *{len(delivered)}* | En cours : *{len(in_progress)}* | Échecs : *{len(failed)}*\n"
        f"• Taux de succès : *{success_rate} %*\n"
        f"• Note moyenne clients : *{avg_rating}/5 ★*\n\n"
        f"💰 *Situation Financière :*\n"
        f"• CA Frais de livraison : *{fmt_fcfa(revenue_fees)}*\n"
        f"• Fonds COD collectés : *{fmt_fcfa(cod_collected)}*\n"
        f"• Dépenses validées : *{fmt_fcfa(approved_expenses)}*\n"
        f"• *Bénéfice Net estimé : {fmt_fcfa(net_profit)}*\n\n"
        f"🔒 *Contrôle Anti-Fraude :*\n"
        f"• Caisse livreurs à clôturer : *{fmt_fcfa(total_driver_cash_due)}*\n"
        f"• Écarts cumulés clôtures : *{fmt_fcfa(total_variance)}*\n"
        f"• Dépenses en attente d'accord : *{len(pending_expenses)}*\n"
        f"• Alertes avis ≤ 3★ ouvertes : *{len(open_rating_alerts)}*"
    )

    return {
        "kpis": {
            "total_orders": len(all_orders),
            "delivered_count": len(delivered),
            "in_progress_count": len(in_progress),
            "failed_count": len(failed),
            "success_rate": success_rate,
            "avg_rating": avg_rating,
            "revenue_fees": revenue_fees,
            "revenue_fees_fmt": fmt_fcfa(revenue_fees),
            "cod_collected": cod_collected,
            "cod_collected_fmt": fmt_fcfa(cod_collected),
            "approved_expenses": approved_expenses,
            "approved_expenses_fmt": fmt_fcfa(approved_expenses),
            "net_profit": net_profit,
            "net_profit_fmt": fmt_fcfa(net_profit),
            "total_driver_cash_due": total_driver_cash_due,
            "total_driver_cash_due_fmt": fmt_fcfa(total_driver_cash_due),
            "pending_expenses_count": len(pending_expenses),
            "open_rating_alerts_count": len(open_rating_alerts),
        },
        "whatsapp_summary": wa_text,
        "boss_whatsapp": cfg["boss_whatsapp"],
        "settlements": settlements,
        "open_rating_alerts": open_rating_alerts,
        "audit_logs": logs,
    }
