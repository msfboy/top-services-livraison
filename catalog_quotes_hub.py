"""TOP SERVICES — Catalogue 8 Pôles de Services, Devis Officiels & Prise de RDV."""

from __future__ import annotations

import json
import secrets
import sqlite3
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

import db

SERVICE_CATALOG_SEED: List[tuple] = [
    ("livraison-express", "Livraison", "Livraison Express (Colis, Documents, Repas)", "Retrait & livraison rapide à Lomé avec code PIN, photo preuve de livraison (POD) et suivi client en temps réel.", 1000.0, "À partir de 1 000 F / course", 15.0, "🛵", 1, 1),
    ("location-meubles-immeubles", "Location", "Location (Meubles & Immeubles)", "Mise en relation et gestion de location de mobilier événementiel, appartements meublés, bureaux et immeubles à Lomé.", 25000.0, "À partir de 25 000 F", 10.0, "🏢", 1, 2),
    ("vente-approvisionnement", "Vente", "Vente & Approvisionnement Express", "Achat, sourcing et livraison de produits, équipements de bureau, cadeaux et fournitures sur commande.", 15000.0, "Sur devis · Dès 15 000 F", 10.0, "🛍️", 0, 3),
    ("intermediaire-services", "Intermédiaire", "Intermédiaire de Services & Conciergerie", "Démarches administratives, courses spéciales, mise en relation fiable avec prestataires certifiés et suivi clé en main.", 5000.0, "À partir de 5 000 F / mission", 12.0, "🤝", 0, 4),
    ("infographie-design", "Infographie", "Infographie & Design Professionnel", "Conception de logos, flyers corporate, affiches réseaux sociaux, cartes de visite et supports de présentation HD.", 10000.0, "À partir de 10 000 F / visuel", 15.0, "🎨", 1, 5),
    ("decoration-evenement", "Décoration", "Décoration Événementielle & Intérieure", "Aménagement élégant pour mariages, séminaires, inaugurations, anniversaires et espaces professionnels.", 75000.0, "À partir de 75 000 F", 10.0, "✨", 1, 6),
    ("restauration-traiteur", "Restauration", "Restauration & Service Traiteur", "Plateaux-repas entreprises, buffets de réunions, pauses café et réceptions livrés chauds à l'heure convenue.", 3500.0, "À partir de 3 500 F / menu", 10.0, "🍽️", 1, 7),
    ("entretien-nettoyage", "Entretien", "Entretien & Nettoyage Professionnel", "Nettoyage ponctuel ou contrat mensuel pour bureaux, boutiques, résidences, fin de chantier et vitrines.", 15000.0, "À partir de 15 000 F / intervention", 12.0, "🧹", 1, 8),
]


def init_schema() -> None:
    with db.get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS service_catalog (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT UNIQUE NOT NULL,
                category TEXT NOT NULL,
                title TEXT NOT NULL,
                short_desc TEXT DEFAULT '',
                price REAL NOT NULL DEFAULT 0,
                price_label TEXT DEFAULT '',
                commission_pct REAL DEFAULT 10.0,
                icon TEXT DEFAULT '✨',
                is_featured INTEGER DEFAULT 0,
                active INTEGER DEFAULT 1,
                sort_order INTEGER DEFAULT 10,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS quotes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                quote_code TEXT UNIQUE NOT NULL,
                client_name TEXT NOT NULL,
                client_phone TEXT DEFAULT '',
                client_email TEXT DEFAULT '',
                service_pole TEXT DEFAULT 'Livraison',
                items_json TEXT DEFAULT '[]',
                subtotal REAL DEFAULT 0,
                discount REAL DEFAULT 0,
                total REAL DEFAULT 0,
                valid_until TEXT DEFAULT '',
                status TEXT DEFAULT 'envoye',
                notes TEXT DEFAULT '',
                ref_slug TEXT DEFAULT '',
                created_by TEXT DEFAULT 'secretaire',
                accepted_at TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS bookings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                booking_code TEXT UNIQUE NOT NULL,
                client_name TEXT NOT NULL,
                client_phone TEXT DEFAULT '',
                client_email TEXT DEFAULT '',
                service_pole TEXT DEFAULT 'Livraison',
                booking_date TEXT NOT NULL,
                time_slot TEXT NOT NULL,
                location TEXT DEFAULT '',
                notes TEXT DEFAULT '',
                status TEXT DEFAULT 'en_attente',
                ref_slug TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );
            """
        )


def seed_demo() -> None:
    try:
        with db.get_conn() as conn:
            now = db.now_iso()
            for slug, cat, title, desc, price, plbl, comm, icon, feat, sorder in SERVICE_CATALOG_SEED:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO service_catalog (
                        slug, category, title, short_desc, price, price_label,
                        commission_pct, icon, is_featured, active, sort_order, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                    """,
                    (slug, cat, title, desc, price, plbl, comm, icon, feat, sorder, now),
                )

            if conn.execute("SELECT COUNT(*) FROM quotes").fetchone()[0] == 0:
                valid = (datetime.now() + timedelta(days=15)).strftime("%Y-%m-%d")
                q1_items = [
                    {"label": "Forfait Livraisons Express (50 courses Zone A/B)", "qty": 1, "unit_price": 60000},
                    {"label": "Pack 5 Flyers Promo Infographie HD", "qty": 1, "unit_price": 25000},
                ]
                conn.execute(
                    """
                    INSERT INTO quotes (
                        quote_code, client_name, client_phone, client_email, service_pole,
                        items_json, subtotal, discount, total, valid_until, status, notes,
                        ref_slug, created_by, accepted_at, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'accepte', ?, 'koffi', 'patron', ?, ?)
                    """,
                    ("DEV-DEMO-101", "Boutique Éclat Mode", "+22892110011", "eclat@demo.tg", "Livraison", json.dumps(q1_items, ensure_ascii=False), 85000, 0, 85000, valid, "Paiement 50% commande / 50% fin de mois.", now, now),
                )
                q2_items = [
                    {"label": "Nettoyage complet bureaux (200 m²)", "qty": 1, "unit_price": 35000},
                    {"label": "Conception affiche inauguration", "qty": 1, "unit_price": 10000},
                ]
                conn.execute(
                    """
                    INSERT INTO quotes (
                        quote_code, client_name, client_phone, client_email, service_pole,
                        items_json, subtotal, discount, total, valid_until, status, notes,
                        ref_slug, created_by, accepted_at, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'envoye', ?, 'amb-nadia', 'secretaire', '', ?)
                    """,
                    ("DEV-DEMO-102", "Cabinet Horizon Conseils", "+22890114455", "direction@horizon-lome.tg", "Entretien", json.dumps(q2_items, ensure_ascii=False), 45000, 0, 45000, valid, "Validité 15 jours.", now),
                )

            if conn.execute("SELECT COUNT(*) FROM bookings").fetchone()[0] == 0:
                tmr = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
                conn.execute(
                    """
                    INSERT INTO bookings (booking_code, client_name, client_phone, client_email, service_pole, booking_date, time_slot, location, notes, status, ref_slug, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'confirme', '', ?)
                    """,
                    ("RDV-DEMO-01", "M. Edem — TechZone", "+22892110033", "techzone@demo.tg", "Infographie", tmr, "10:00", "Hédzranawoé", "Briefing visuels promo Noël", now),
                )
                conn.execute(
                    """
                    INSERT INTO bookings (booking_code, client_name, client_phone, client_email, service_pole, booking_date, time_slot, location, notes, status, ref_slug, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'en_attente', 'amb-nadia', ?)
                    """,
                    ("RDV-DEMO-02", "Kossi Lawson", "+22891887766", "kossi.lawson@immotogo.tg", "Location", tmr, "15:00", "Kégué", "Visite salle + mobilier événementiel", now),
                )
    except (sqlite3.IntegrityError, sqlite3.OperationalError):
        return


def list_catalog(active_only: bool = True) -> List[Dict[str, Any]]:
    sql = "SELECT * FROM service_catalog"
    if active_only:
        sql += " WHERE active = 1"
    sql += " ORDER BY sort_order ASC, id ASC"
    with db.get_conn() as conn:
        rows = [dict(r) for r in conn.execute(sql).fetchall()]
    for r in rows:
        r["price_fmt"] = db.fmt_fcfa(r["price"])
        r["commission_fcfa"] = round(float(r["price"] or 0) * float(r["commission_pct"] or 0) / 100.0)
    return rows


def save_catalog_item(data: Dict[str, Any], actor: Dict[str, Any]) -> Dict[str, Any]:
    title = (data.get("title") or "").strip()
    cat = (data.get("category") or "Service").strip()
    if not title:
        return {"ok": False, "error": "Le titre du service est requis."}
    try:
        price = max(0.0, float(data.get("price") or 0))
    except Exception:
        price = 0.0
    try:
        comm = max(0.0, min(80.0, float(data.get("commission_pct") or 10)))
    except Exception:
        comm = 10.0
    iid = data.get("id")
    slug = (data.get("slug") or "").strip().lower()
    if not slug:
        base = "".join(ch if ch.isalnum() else "-" for ch in title.lower()).strip("-")[:32]
        slug = f"{base or 'service'}-{secrets.token_hex(2)}"
    plbl = (data.get("price_label") or f"À partir de {db.fmt_fcfa(price)}").strip()
    icon = (data.get("icon") or "✨").strip()[:8]
    short_desc = (data.get("short_desc") or "").strip()[:400]
    feat = 1 if data.get("is_featured") else 0
    with db.get_conn() as conn:
        if iid and str(iid).isdigit():
            conn.execute(
                """
                UPDATE service_catalog
                SET category=?, title=?, short_desc=?, price=?, price_label=?, commission_pct=?, icon=?, is_featured=?
                WHERE id=?
                """,
                (cat, title, short_desc, price, plbl, comm, icon, feat, int(iid)),
            )
            out_id = int(iid)
        else:
            cur = conn.execute(
                """
                INSERT INTO service_catalog (slug, category, title, short_desc, price, price_label, commission_pct, icon, is_featured, active, sort_order, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 20, ?)
                """,
                (slug, cat, title, short_desc, price, plbl, comm, icon, feat, db.now_iso()),
            )
            out_id = int(cur.lastrowid)
        row = dict(conn.execute("SELECT * FROM service_catalog WHERE id = ?", (out_id,)).fetchone())
    db.log_audit(actor["username"], actor["role"], "catalog_save", f"{title} ({db.fmt_fcfa(price)})")
    return {"ok": True, "item": row}


def toggle_catalog_item(item_id: int, actor: Dict[str, Any]) -> Dict[str, Any]:
    with db.get_conn() as conn:
        row = conn.execute("SELECT id, title, active FROM service_catalog WHERE id = ?", (int(item_id),)).fetchone()
        if not row:
            return {"ok": False, "error": "Service introuvable."}
        new_active = 0 if row["active"] else 1
        conn.execute("UPDATE service_catalog SET active=? WHERE id=?", (new_active, int(item_id)))
    db.log_audit(actor["username"], actor["role"], "catalog_toggle", f"{row['title']} -> active={new_active}")
    return {"ok": True, "active": new_active}


def _hydrate_quote(row: Dict[str, Any]) -> Dict[str, Any]:
    try:
        items = json.loads(row.get("items_json") or "[]")
        if not isinstance(items, list):
            items = []
    except Exception:
        items = []
    row["items"] = items
    row["subtotal_fmt"] = db.fmt_fcfa(row.get("subtotal") or 0)
    row["total_fmt"] = db.fmt_fcfa(row.get("total") or 0)
    return row


def create_quote(data: Dict[str, Any], actor: Dict[str, Any]) -> Dict[str, Any]:
    cname = (data.get("client_name") or "").strip()
    if not cname:
        return {"ok": False, "error": "Nom du client requis."}
    raw_items = data.get("items") or []
    clean_items: List[Dict[str, Any]] = []
    subtotal = 0.0
    for it in raw_items:
        lbl = str(it.get("label") or "").strip()
        if not lbl:
            continue
        try:
            qty = max(1, int(it.get("qty") or 1))
        except Exception:
            qty = 1
        try:
            up = max(0.0, float(it.get("unit_price") or 0))
        except Exception:
            up = 0.0
        line_tot = qty * up
        subtotal += line_tot
        clean_items.append({"label": lbl, "qty": qty, "unit_price": up, "line_total": line_tot})

    if not clean_items:
        return {"ok": False, "error": "Ajoutez au moins une ligne au devis."}

    try:
        discount = max(0.0, float(data.get("discount") or 0))
    except Exception:
        discount = 0.0
    total = max(0.0, subtotal - discount)
    qcode = f"DEV-{datetime.now().strftime('%y%m')}-{secrets.token_hex(2).upper()}"
    valid_until = (data.get("valid_until") or (datetime.now() + timedelta(days=15)).strftime("%Y-%m-%d")).strip()
    now = db.now_iso()

    with db.get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO quotes (
                quote_code, client_name, client_phone, client_email, service_pole,
                items_json, subtotal, discount, total, valid_until, status, notes,
                ref_slug, created_by, accepted_at, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'envoye', ?, ?, ?, '', ?)
            """,
            (
                qcode, cname[:120], db.normalize_phone(data.get("client_phone") or ""),
                (data.get("client_email") or "").strip().lower(),
                (data.get("service_pole") or "Livraison").strip()[:60],
                json.dumps(clean_items, ensure_ascii=False),
                subtotal, discount, total, valid_until,
                (data.get("notes") or "").strip()[:600],
                (data.get("ref_slug") or "").strip()[:60],
                actor["username"], now,
            ),
        )
        qid = int(cur.lastrowid)
        row = _hydrate_quote(dict(conn.execute("SELECT * FROM quotes WHERE id = ?", (qid,)).fetchone()))

    db.log_audit(actor["username"], actor["role"], "quote_create", f"{qcode} — {cname} ({db.fmt_fcfa(total)})")
    return {"ok": True, "id": qid, "quote": row}


def list_quotes(status: str = "") -> List[Dict[str, Any]]:
    sql = "SELECT * FROM quotes"
    params: List[Any] = []
    if status:
        sql += " WHERE status = ?"
        params.append(status)
    sql += " ORDER BY id DESC LIMIT 120"
    with db.get_conn() as conn:
        rows = [_hydrate_quote(dict(r)) for r in conn.execute(sql, params).fetchall()]
    return rows


def get_quote_by_code(code: str) -> Optional[Dict[str, Any]]:
    with db.get_conn() as conn:
        r = conn.execute("SELECT * FROM quotes WHERE UPPER(quote_code) = ?", ((code or "").strip().upper(),)).fetchone()
    if not r:
        return None
    return _hydrate_quote(dict(r))


def accept_quote_public(code: str, client_note: str = "") -> Dict[str, Any]:
    now = db.now_iso()
    ref_slug = ""
    total = 0.0
    qcode = ""
    with db.get_conn() as conn:
        r = conn.execute("SELECT * FROM quotes WHERE UPPER(quote_code) = ?", ((code or "").strip().upper(),)).fetchone()
        if not r:
            return {"ok": False, "error": "Devis introuvable."}
        if r["status"] == "accepte":
            return {"ok": True, "already_accepted": True, "quote": _hydrate_quote(dict(r))}
        merged_note = (r["notes"] or "")
        if client_note.strip():
            merged_note = f"{merged_note}\n[Client] {client_note.strip()}".strip()
        conn.execute(
            "UPDATE quotes SET status='accepte', accepted_at=?, notes=? WHERE id=?",
            (now, merged_note[:600], int(r["id"])),
        )
        updated = _hydrate_quote(dict(conn.execute("SELECT * FROM quotes WHERE id = ?", (int(r["id"]),)).fetchone()))
        ref_slug = (r["ref_slug"] or "").strip()
        total = float(r["total"] or 0)
        qcode = r["quote_code"]

    db.log_audit("public_client", "public", "quote_accept", f"Devis {qcode} accepté en ligne ({db.fmt_fcfa(total)})")
    if ref_slug and total > 0:
        import team_autonomy_hub
        team_autonomy_hub.record_commission(ref_slug, "devis", qcode, total)
    return {"ok": True, "quote": updated}


def update_quote_status(qid: int, status: str, actor: Dict[str, Any]) -> Dict[str, Any]:
    st = (status or "").strip().lower()
    if st not in ("brouillon", "envoye", "accepte", "refuse"):
        return {"ok": False, "error": "Statut devis invalide."}
    ref_slug = ""
    total = 0.0
    qcode = ""
    was_accepted = False
    with db.get_conn() as conn:
        r = conn.execute("SELECT * FROM quotes WHERE id = ?", (int(qid),)).fetchone()
        if not r:
            return {"ok": False, "error": "Devis introuvable."}
        was_accepted = (r["status"] == "accepte")
        acc_at = db.now_iso() if st == "accepte" and not r["accepted_at"] else (r["accepted_at"] or "")
        conn.execute("UPDATE quotes SET status=?, accepted_at=? WHERE id=?", (st, acc_at, int(qid)))
        updated = _hydrate_quote(dict(conn.execute("SELECT * FROM quotes WHERE id = ?", (int(qid),)).fetchone()))
        ref_slug = (r["ref_slug"] or "").strip()
        total = float(r["total"] or 0)
        qcode = r["quote_code"]

    db.log_audit(actor["username"], actor["role"], "quote_status", f"{qcode} → {st}")
    if st == "accepte" and not was_accepted and ref_slug and total > 0:
        import team_autonomy_hub
        team_autonomy_hub.record_commission(ref_slug, "devis", qcode, total)
    return {"ok": True, "quote": updated}


def create_public_service_request(data: Dict[str, Any]) -> Dict[str, Any]:
    cname = (data.get("client_name") or "").strip()
    phone = db.normalize_phone(data.get("client_phone") or "")
    email = (data.get("client_email") or "").strip().lower()
    pole = (data.get("service_pole") or "Livraison").strip()
    details = (data.get("details") or "").strip()
    ref_slug = (data.get("ref_slug") or "").strip()
    if not cname or (not phone and not email):
        return {"ok": False, "error": "Nom et téléphone ou email requis."}

    import crm_hub
    now = db.now_iso()
    est_amount = 0.0
    with db.get_conn() as conn:
        cat = conn.execute("SELECT price, category FROM service_catalog WHERE category = ? OR title = ? LIMIT 1", (pole, pole)).fetchone()
        if cat:
            est_amount = float(cat["price"] or 0)
            pole = cat["category"]
        cid, _ = crm_hub.upsert_contact_internal(
            conn, cname, phone, email, segment="prospect",
            tags=f"catalogue,{pole.lower()}", source=f"ref:{ref_slug}" if ref_slug else "catalogue",
            notes=details,
        )
        cur = conn.execute(
            """
            INSERT INTO deals (
                title, contact_id, contact_name, contact_phone, service_pole,
                amount, stage, probability, owner_username, next_action, due_date, notes,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, 'nouveau', 20, 'secretaire', 'Rappeler sous 2h', ?, ?, ?, ?)
            """,
            (
                f"Demande {pole} — {cname}"[:140], cid, cname[:120], phone, pole[:60],
                est_amount, db.today_str(),
                (f"{details}\nApporteur : {ref_slug}" if ref_slug else details)[:600],
                now, now,
            ),
        )
        did = int(cur.lastrowid)

    db.log_audit("public_web", "public", "service_request", f"{pole} — {cname} (ref={ref_slug or 'direct'})")
    return {"ok": True, "deal_id": did, "contact_id": cid, "service_pole": pole}


def list_bookings(status: str = "") -> List[Dict[str, Any]]:
    sql = "SELECT * FROM bookings"
    params: List[Any] = []
    if status:
        sql += " WHERE status = ?"
        params.append(status)
    sql += " ORDER BY booking_date ASC, time_slot ASC, id DESC LIMIT 120"
    with db.get_conn() as conn:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]


def create_booking(data: Dict[str, Any], actor_label: str = "public") -> Dict[str, Any]:
    cname = (data.get("client_name") or "").strip()
    phone = db.normalize_phone(data.get("client_phone") or "")
    bdate = (data.get("booking_date") or "").strip()
    tslot = (data.get("time_slot") or "").strip()
    if not cname or not phone or not bdate or not tslot:
        return {"ok": False, "error": "Nom, téléphone, date et créneau sont obligatoires."}
    bcode = f"RDV-{datetime.now().strftime('%m%d')}-{secrets.token_hex(2).upper()}"
    pole = (data.get("service_pole") or "Livraison").strip()
    email = (data.get("client_email") or "").strip().lower()
    loc = (data.get("location") or "").strip()
    notes = (data.get("notes") or "").strip()
    ref_slug = (data.get("ref_slug") or "").strip()
    now = db.now_iso()

    import crm_hub
    with db.get_conn() as conn:
        crm_hub.upsert_contact_internal(
            conn, cname, phone, email, segment="prospect",
            tags=f"rdv,{pole.lower()}", source="rdv", notes=notes,
        )
        cur = conn.execute(
            """
            INSERT INTO bookings (
                booking_code, client_name, client_phone, client_email, service_pole,
                booking_date, time_slot, location, notes, status, ref_slug, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'en_attente', ?, ?)
            """,
            (bcode, cname[:120], phone, email, pole[:60], bdate[:20], tslot[:20], loc[:140], notes[:500], ref_slug[:60], now),
        )
        bid = int(cur.lastrowid)
        row = dict(conn.execute("SELECT * FROM bookings WHERE id = ?", (bid,)).fetchone())
    db.log_audit(actor_label, "public" if actor_label == "public" else "team", "booking_create", f"{bcode} — {cname} ({pole}, {bdate} {tslot})")
    return {"ok": True, "id": bid, "booking": row}


def update_booking_status(bid: int, status: str, actor: Dict[str, Any]) -> Dict[str, Any]:
    st = (status or "").strip().lower()
    if st not in ("en_attente", "confirme", "effectue", "annule"):
        return {"ok": False, "error": "Statut RDV invalide."}
    with db.get_conn() as conn:
        r = conn.execute("SELECT booking_code FROM bookings WHERE id = ?", (int(bid),)).fetchone()
        if not r:
            return {"ok": False, "error": "RDV introuvable."}
        conn.execute("UPDATE bookings SET status=? WHERE id=?", (st, int(bid)))
        row = dict(conn.execute("SELECT * FROM bookings WHERE id = ?", (int(bid),)).fetchone())
    db.log_audit(actor["username"], actor["role"], "booking_status", f"{r['booking_code']} → {st}")
    return {"ok": True, "booking": row}
