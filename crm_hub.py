"""TOP SERVICES — CRM Contacts (WhatsApp / Email séparés), Fiche 360° & Pipeline Kanban."""

from __future__ import annotations

import csv
import io
import sqlite3
from typing import Any, Dict, List, Optional

import db

DEAL_STAGES: List[Dict[str, str]] = [
    {"id": "nouveau", "label": "Nouveau", "prob": "15"},
    {"id": "contacte", "label": "Contacté", "prob": "30"},
    {"id": "devis", "label": "Devis envoyé", "prob": "55"},
    {"id": "negociation", "label": "Négociation", "prob": "75"},
    {"id": "gagne", "label": "Gagné ✅", "prob": "100"},
    {"id": "perdu", "label": "Perdu", "prob": "0"},
]

STAGE_MAP: Dict[str, str] = {s["id"]: s["label"] for s in DEAL_STAGES}
STAGE_PROB: Dict[str, int] = {s["id"]: int(s["prob"]) for s in DEAL_STAGES}


def _clean_email(raw: str) -> str:
    s = (raw or "").strip().lower()
    if "@" not in s or "." not in s.split("@")[-1]:
        return ""
    return s


def _compute_score(phone: str, email: str, segment: str, tags: str) -> int:
    score = 20
    if phone:
        score += 20
    if email:
        score += 15
    seg = (segment or "").lower()
    if seg in ("vip", "entreprise", "marchand"):
        score += 25
    elif seg == "client":
        score += 15
    if tags:
        score += min(20, len([t for t in tags.split(",") if t.strip()]) * 5)
    return min(100, score)


def init_schema() -> None:
    with db.get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS contacts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                company TEXT DEFAULT '',
                phone TEXT DEFAULT '',
                email TEXT DEFAULT '',
                segment TEXT DEFAULT 'prospect',
                tags TEXT DEFAULT '',
                district TEXT DEFAULT '',
                source TEXT DEFAULT 'manuel',
                relationship_score INTEGER DEFAULT 35,
                notes TEXT DEFAULT '',
                last_contact_at TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS contact_notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                contact_id INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
                author TEXT NOT NULL,
                channel TEXT DEFAULT 'note',
                body TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS deals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                contact_id INTEGER REFERENCES contacts(id),
                contact_name TEXT DEFAULT '',
                contact_phone TEXT DEFAULT '',
                service_pole TEXT DEFAULT 'Livraison',
                amount REAL DEFAULT 0,
                stage TEXT DEFAULT 'nouveau',
                probability INTEGER DEFAULT 15,
                owner_username TEXT DEFAULT 'secretaire',
                next_action TEXT DEFAULT '',
                due_date TEXT DEFAULT '',
                notes TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )


def seed_demo() -> None:
    try:
        with db.get_conn() as conn:
            if conn.execute("SELECT COUNT(*) FROM contacts").fetchone()[0] > 0:
                return
            now = db.now_iso()
            demo_contacts = [
                ("Mme Adjoa — Éclat Mode", "Boutique Éclat Mode", "+22892110011", "eclat@demo.tg", "marchand", "ecommerce,livraison,vip", "Avédji", "marchand", "Partenaire fidèle livraisons quotidiennes"),
                ("Chef Kokou — Saveurs", "Saveurs d'Avédji", "+22892110022", "saveurs@demo.tg", "marchand", "restauration,livraison", "Tokoin", "marchand", "Livraisons repas midi + commandes traiteur"),
                ("M. Edem — TechZone", "TechZone Lomé", "+22892110033", "techzone@demo.tg", "vip", "ecommerce,electronique,vip", "Hédzranawoé", "marchand", "Expéditions express gadgets & smartphones"),
                ("Nadège K.", "", "+22893112201", "", "client", "livraison,mode", "Tokoin", "commande", "Cliente régulière WhatsApp uniquement"),
                ("Cabinet Horizon Conseils", "Horizon Conseils SA", "+22890114455", "direction@horizon-lome.tg", "entreprise", "entretien,infographie,vip", "Centre-Ville / Assivito", "prospection", "Intéressé par contrat entretien mensuel"),
                ("Mireille Mensah", "Événements Prestige", "", "mireille.prestige@gmail.com", "prospect", "decoration,restauration", "Agoè", "email", "Contact email uniquement pour devis mariage"),
                ("Hôtel Résidence du Lac", "Résidence du Lac", "", "achats@residencedulac.tg", "entreprise", "location,decoration,entretien", "Baguida", "prospection", "Besoins réguliers décoration & nettoyage"),
                ("Kossi Lawson", "Immo Togo Plus", "+22891887766", "kossi.lawson@immotogo.tg", "prospect", "location,intermediaire", "Kégué", "catalogue", "Cherche gestion locative + visuels pub"),
            ]
            c_ids: List[int] = []
            for nm, co, ph, em, seg, tags, dist, src, nt in demo_contacts:
                ph_n = db.normalize_phone(ph)
                em_n = _clean_email(em)
                sc = _compute_score(ph_n, em_n, seg, tags)
                cur = conn.execute(
                    """
                    INSERT INTO contacts (
                        full_name, company, phone, email, segment, tags, district,
                        source, relationship_score, notes, last_contact_at, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (nm, co, ph_n, em_n, seg, tags, dist, src, sc, nt, now, now, now),
                )
                c_ids.append(int(cur.lastrowid))

            demo_deals = [
                ("Contrat Entretien Bureaux (6 mois)", c_ids[4], "Cabinet Horizon Conseils", "+22890114455", "Entretien & Nettoyage", 180000, "negociation", 75, "patron", "Relancer validation DG", db.today_str(), "2 passages / semaine"),
                ("Décoration + Traiteur Mariage 150 pax", c_ids[5], "Mireille Mensah", "", "Décoration", 450000, "devis", 55, "secretaire", "Confirmer choix thème floral", db.today_str(), "Devis envoyé par email"),
                ("Pack Infographie & Flyers Promo", c_ids[2], "M. Edem — TechZone", "+22892110033", "Infographie", 45000, "contacte", 30, "secretaire", "Envoyer 3 maquettes", db.today_str(), "Lancement promo fin d'année"),
                ("Livraisons Mensuelles Boutique Éclat", c_ids[0], "Mme Adjoa — Éclat Mode", "+22892110011", "Livraison", 85000, "gagne", 100, "patron", "Facturation fin de mois", db.today_str(), "Forfait 100 courses"),
                ("Location Mobilier Événementiel", c_ids[7], "Kossi Lawson", "+22891887766", "Location", 120000, "nouveau", 15, "secretaire", "Appeler pour confirmer dates", db.today_str(), "50 chaises + tables VIP"),
            ]
            for title, cid, cn, cph, pole, amt, st, prob, own, nxt, due, nt in demo_deals:
                conn.execute(
                    """
                    INSERT INTO deals (
                        title, contact_id, contact_name, contact_phone, service_pole,
                        amount, stage, probability, owner_username, next_action, due_date, notes,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (title, cid, cn, cph, pole, amt, st, prob, own, nxt, due, nt, now, now),
                )
    except (sqlite3.IntegrityError, sqlite3.OperationalError):
        return


def _find_contact_id(conn: sqlite3.Connection, phone: str, email: str) -> Optional[int]:
    if phone:
        row = conn.execute("SELECT id FROM contacts WHERE phone = ? AND phone != '' LIMIT 1", (phone,)).fetchone()
        if row:
            return int(row["id"])
    if email:
        row = conn.execute("SELECT id FROM contacts WHERE LOWER(email) = ? AND email != '' LIMIT 1", (email.lower(),)).fetchone()
        if row:
            return int(row["id"])
    return None


def upsert_contact_internal(
    conn: sqlite3.Connection,
    full_name: str,
    phone: str = "",
    email: str = "",
    company: str = "",
    segment: str = "prospect",
    tags: str = "",
    district: str = "",
    source: str = "manuel",
    notes: str = "",
) -> tuple[int, bool]:
    nm = (full_name or "").strip() or company.strip() or phone or email
    ph = db.normalize_phone(phone)
    em = _clean_email(email)
    now = db.now_iso()
    existing_id = _find_contact_id(conn, ph, em)
    if existing_id:
        cur = conn.execute("SELECT * FROM contacts WHERE id = ?", (existing_id,)).fetchone()
        merged_tags = sorted(
            {t.strip().lower() for t in (f"{cur['tags']},{tags}").split(",") if t.strip()}
        )
        new_phone = ph or cur["phone"]
        new_email = em or cur["email"]
        new_comp = company.strip() or cur["company"]
        new_dist = district.strip() or cur["district"]
        new_seg = segment.strip() if segment and cur["segment"] == "prospect" else cur["segment"]
        score = _compute_score(new_phone, new_email, new_seg, ",".join(merged_tags))
        conn.execute(
            """
            UPDATE contacts
            SET phone=?, email=?, company=?, district=?, segment=?, tags=?, relationship_score=?, updated_at=?
            WHERE id=?
            """,
            (new_phone, new_email, new_comp, new_dist, new_seg, ",".join(merged_tags), score, now, existing_id),
        )
        return existing_id, False

    clean_tags = ",".join(sorted({t.strip().lower() for t in (tags or "").split(",") if t.strip()}))
    score = _compute_score(ph, em, segment, clean_tags)
    cur = conn.execute(
        """
        INSERT INTO contacts (
            full_name, company, phone, email, segment, tags, district,
            source, relationship_score, notes, last_contact_at, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (nm[:120], company.strip()[:120], ph, em, (segment or "prospect").strip()[:40], clean_tags, district.strip()[:80], source[:40], score, notes.strip()[:500], now, now, now),
    )
    return int(cur.lastrowid), True


def sync_contacts_from_orders_and_merchants(actor: Dict[str, Any]) -> Dict[str, Any]:
    created = 0
    updated = 0
    with db.get_conn() as conn:
        merchants = conn.execute("SELECT * FROM merchants").fetchall()
        for m in merchants:
            _, is_new = upsert_contact_internal(
                conn,
                full_name=f"{m['contact_name'] or m['name']}",
                company=m["name"],
                phone=m["phone"],
                email=m["email"],
                segment="marchand",
                tags="marchand,ecommerce,livraison",
                district=m["address"],
                source="marchand",
            )
            created += 1 if is_new else 0
            updated += 0 if is_new else 1

        orders = conn.execute("SELECT sender_name, sender_phone, recipient_name, recipient_phone, pickup_district, dropoff_district FROM orders").fetchall()
        for o in orders:
            if o["sender_phone"]:
                _, is_new = upsert_contact_internal(
                    conn,
                    full_name=o["sender_name"],
                    phone=o["sender_phone"],
                    segment="client",
                    tags="expediteur,livraison",
                    district=o["pickup_district"],
                    source="commande",
                )
                created += 1 if is_new else 0
                updated += 0 if is_new else 1
            if o["recipient_phone"]:
                _, is_new = upsert_contact_internal(
                    conn,
                    full_name=o["recipient_name"],
                    phone=o["recipient_phone"],
                    segment="client",
                    tags="destinataire,livraison",
                    district=o["dropoff_district"],
                    source="commande",
                )
                created += 1 if is_new else 0
                updated += 0 if is_new else 1

    db.log_audit(actor["username"], actor["role"], "crm_sync", f"Sync contacts : +{created} créés, {updated} maj")
    return {"ok": True, "created": created, "updated": updated}


def list_contacts(
    channel: str = "",
    segment: str = "",
    tag: str = "",
    search: str = "",
    limit: int = 250,
) -> Dict[str, Any]:
    with db.get_conn() as conn:
        all_rows = [dict(r) for r in conn.execute("SELECT * FROM contacts ORDER BY relationship_score DESC, id DESC").fetchall()]

    wa_count = 0
    em_count = 0
    both_count = 0
    vip_count = 0
    tag_set = set()
    for r in all_rows:
        has_wa = bool((r.get("phone") or "").strip())
        has_em = "@" in (r.get("email") or "")
        if has_wa:
            wa_count += 1
        if has_em:
            em_count += 1
        if has_wa and has_em:
            both_count += 1
        if (r.get("segment") or "").lower() == "vip":
            vip_count += 1
        for t in (r.get("tags") or "").split(","):
            if t.strip():
                tag_set.add(t.strip().lower())

    ch = (channel or "").strip().lower()
    seg = (segment or "").strip().lower()
    tg = (tag or "").strip().lower()
    q = (search or "").strip().lower()

    items: List[Dict[str, Any]] = []
    for r in all_rows:
        has_wa = bool((r.get("phone") or "").strip())
        has_em = "@" in (r.get("email") or "")
        r["has_whatsapp"] = has_wa
        r["has_email"] = has_em
        if ch == "whatsapp" and not has_wa:
            continue
        if ch == "email" and not has_em:
            continue
        if ch == "both" and not (has_wa and has_em):
            continue
        if seg and (r.get("segment") or "").lower() != seg:
            continue
        if tg:
            row_tags = {t.strip().lower() for t in (r.get("tags") or "").split(",") if t.strip()}
            if tg not in row_tags:
                continue
        if q:
            hay = f"{r['full_name']} {r['company']} {r['phone']} {r['email']} {r['district']} {r['tags']}".lower()
            if q not in hay:
                continue
        items.append(r)

    return {
        "items": items[:limit],
        "counts": {
            "total": len(all_rows),
            "whatsapp": wa_count,
            "email": em_count,
            "both": both_count,
            "vip": vip_count,
            "all_tags": sorted(tag_set),
        },
    }


def create_or_update_contact(data: Dict[str, Any], actor: Dict[str, Any]) -> Dict[str, Any]:
    full_name = (data.get("full_name") or "").strip()
    phone = db.normalize_phone(data.get("phone") or "")
    email = _clean_email(data.get("email") or "")
    if not full_name:
        return {"ok": False, "error": "Le nom complet est obligatoire."}
    if not phone and not email:
        return {"ok": False, "error": "Renseignez au moins un numéro WhatsApp ou un email."}

    cid = data.get("id")
    company = (data.get("company") or "").strip()
    segment = (data.get("segment") or "prospect").strip().lower()
    tags = ",".join(sorted({t.strip().lower() for t in (data.get("tags") or "").split(",") if t.strip()}))
    district = (data.get("district") or "").strip()
    notes = (data.get("notes") or "").strip()
    source = (data.get("source") or "manuel").strip()
    score = _compute_score(phone, email, segment, tags)
    now = db.now_iso()

    with db.get_conn() as conn:
        if cid:
            conn.execute(
                """
                UPDATE contacts
                SET full_name=?, company=?, phone=?, email=?, segment=?, tags=?, district=?, notes=?, relationship_score=?, updated_at=?
                WHERE id=?
                """,
                (full_name, company, phone, email, segment, tags, district, notes, score, now, int(cid)),
            )
            out_id = int(cid)
            is_new = False
        else:
            out_id, is_new = upsert_contact_internal(
                conn, full_name, phone, email, company, segment, tags, district, source, notes
            )
        row = dict(conn.execute("SELECT * FROM contacts WHERE id = ?", (out_id,)).fetchone())

    db.log_audit(actor["username"], actor["role"], "contact_save", f"{full_name} ({'créé' if is_new else 'maj'})")
    return {"ok": True, "id": out_id, "created": is_new, "contact": row}


def get_contact_360(cid: int) -> Optional[Dict[str, Any]]:
    with db.get_conn() as conn:
        c = conn.execute("SELECT * FROM contacts WHERE id = ?", (int(cid),)).fetchone()
        if not c:
            return None
        contact = dict(c)
        notes = [dict(r) for r in conn.execute("SELECT * FROM contact_notes WHERE contact_id = ? ORDER BY id DESC", (int(cid),)).fetchall()]
        ph = contact.get("phone") or ""
        em = (contact.get("email") or "").lower()
        orders: List[Dict[str, Any]] = []
        if ph:
            orders = [dict(r) for r in conn.execute(
                "SELECT tracking_code, dropoff_district, delivery_fee, cod_amount, status, created_at FROM orders WHERE sender_phone = ? OR recipient_phone = ? ORDER BY id DESC LIMIT 20",
                (ph, ph),
            ).fetchall()]
        deals = [dict(r) for r in conn.execute(
            "SELECT * FROM deals WHERE contact_id = ? OR (contact_phone = ? AND contact_phone != '') ORDER BY id DESC LIMIT 20",
            (int(cid), ph),
        ).fetchall()]
        quotes: List[Dict[str, Any]] = []
        try:
            if ph or em:
                quotes = [dict(r) for r in conn.execute(
                    "SELECT quote_code, service_pole, total, status, created_at FROM quotes WHERE (client_phone = ? AND client_phone != '') OR (LOWER(client_email) = ? AND client_email != '') ORDER BY id DESC LIMIT 20",
                    (ph, em),
                ).fetchall()]
        except sqlite3.OperationalError:
            quotes = []

    digits = "".join(ch for ch in ph if ch.isdigit())
    contact["wa_url"] = f"https://wa.me/{digits}" if digits else ""
    return {"ok": True, "contact": contact, "notes": notes, "orders": orders, "deals": deals, "quotes": quotes}


def add_contact_note(cid: int, body: str, channel: str, actor: Dict[str, Any]) -> Dict[str, Any]:
    txt = (body or "").strip()
    if not txt:
        return {"ok": False, "error": "Note vide."}
    now = db.now_iso()
    with db.get_conn() as conn:
        if not conn.execute("SELECT id FROM contacts WHERE id = ?", (int(cid),)).fetchone():
            return {"ok": False, "error": "Contact introuvable."}
        conn.execute(
            "INSERT INTO contact_notes (contact_id, author, channel, body, created_at) VALUES (?, ?, ?, ?, ?)",
            (int(cid), actor["username"], (channel or "note")[:20], txt[:1000], now),
        )
        conn.execute("UPDATE contacts SET last_contact_at=?, updated_at=? WHERE id=?", (now, now, int(cid)))
    db.log_audit(actor["username"], actor["role"], "contact_note", f"Note ajoutée au contact #{cid}")
    return {"ok": True}


def import_contacts_csv(csv_text: str, actor: Dict[str, Any]) -> Dict[str, Any]:
    raw = (csv_text or "").strip()
    if not raw:
        return {"ok": False, "error": "Contenu CSV vide."}
    sample = raw.splitlines()[0]
    delim = ";" if sample.count(";") >= sample.count(",") else ("\t" if "\t" in sample else ",")
    reader = csv.DictReader(io.StringIO(raw), delimiter=delim)
    imported = 0
    updated = 0
    skipped = 0
    with db.get_conn() as conn:
        for row in reader:
            norm = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
            nm = norm.get("full_name") or norm.get("nom") or norm.get("name") or norm.get("client") or ""
            ph = norm.get("phone") or norm.get("telephone") or norm.get("téléphone") or norm.get("whatsapp") or norm.get("tel") or ""
            em = norm.get("email") or norm.get("mail") or norm.get("e-mail") or ""
            co = norm.get("company") or norm.get("entreprise") or norm.get("societe") or ""
            dist = norm.get("district") or norm.get("quartier") or norm.get("ville") or ""
            tags = norm.get("tags") or norm.get("tag") or "import"
            seg = norm.get("segment") or "prospect"
            if not (ph or em):
                skipped += 1
                continue
            _, is_new = upsert_contact_internal(conn, nm or co or ph or em, ph, em, co, seg, tags, dist, "import_csv")
            if is_new:
                imported += 1
            else:
                updated += 1
    db.log_audit(actor["username"], actor["role"], "crm_import_csv", f"+{imported} importés, {updated} maj, {skipped} ignorés")
    return {"ok": True, "imported": imported, "updated": updated, "skipped": skipped}


def list_deals(stage: str = "", search: str = "") -> Dict[str, Any]:
    sql = "SELECT * FROM deals WHERE 1=1"
    params: List[Any] = []
    if stage:
        sql += " AND stage = ?"
        params.append(stage)
    sql += " ORDER BY id DESC"
    with db.get_conn() as conn:
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    q = (search or "").strip().lower()
    if q:
        rows = [r for r in rows if q in f"{r['title']} {r['contact_name']} {r['service_pole']} {r['notes']}".lower()]

    total_value = 0.0
    weighted_value = 0.0
    won_value = 0.0
    by_stage: Dict[str, List[Dict[str, Any]]] = {s["id"]: [] for s in DEAL_STAGES}
    for r in rows:
        r["stage_label"] = STAGE_MAP.get(r["stage"], r["stage"])
        amt = float(r.get("amount") or 0)
        if r["stage"] not in ("perdu",):
            total_value += amt
            weighted_value += amt * (float(r.get("probability") or 0) / 100.0)
        if r["stage"] == "gagne":
            won_value += amt
        by_stage.setdefault(r["stage"], []).append(r)

    return {
        "items": rows,
        "stages": DEAL_STAGES,
        "by_stage": by_stage,
        "summary": {
            "count": len(rows),
            "pipeline_total": round(total_value, 2),
            "pipeline_weighted": round(weighted_value, 2),
            "won_total": round(won_value, 2),
        },
    }


def create_deal(data: Dict[str, Any], actor: Dict[str, Any]) -> Dict[str, Any]:
    title = (data.get("title") or "").strip()
    if not title:
        return {"ok": False, "error": "Le titre de l'opportunité est obligatoire."}
    stage = (data.get("stage") or "nouveau").strip().lower()
    if stage not in STAGE_MAP:
        stage = "nouveau"
    try:
        amount = max(0.0, float(data.get("amount") or 0))
    except Exception:
        amount = 0.0
    prob = int(data.get("probability") if data.get("probability") is not None else STAGE_PROB.get(stage, 15))
    cid = int(data["contact_id"]) if str(data.get("contact_id") or "").isdigit() else None
    cname = (data.get("contact_name") or "").strip()
    cphone = db.normalize_phone(data.get("contact_phone") or "")
    now = db.now_iso()
    with db.get_conn() as conn:
        if cid and not cname:
            c = conn.execute("SELECT full_name, phone FROM contacts WHERE id = ?", (cid,)).fetchone()
            if c:
                cname = c["full_name"]
                cphone = cphone or c["phone"]
        cur = conn.execute(
            """
            INSERT INTO deals (
                title, contact_id, contact_name, contact_phone, service_pole,
                amount, stage, probability, owner_username, next_action, due_date, notes,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                title[:140], cid, cname[:120], cphone,
                (data.get("service_pole") or "Livraison").strip()[:60],
                amount, stage, prob,
                (data.get("owner_username") or actor["username"]).strip()[:60],
                (data.get("next_action") or "").strip()[:180],
                (data.get("due_date") or db.today_str()).strip()[:20],
                (data.get("notes") or "").strip()[:600],
                now, now,
            ),
        )
        did = int(cur.lastrowid)
        row = dict(conn.execute("SELECT * FROM deals WHERE id = ?", (did,)).fetchone())
    db.log_audit(actor["username"], actor["role"], "deal_create", f"{title} ({db.fmt_fcfa(amount)})")
    return {"ok": True, "id": did, "deal": row}


def move_deal_stage(deal_id: int, stage: str, actor: Dict[str, Any]) -> Dict[str, Any]:
    st = (stage or "").strip().lower()
    if st not in STAGE_MAP:
        return {"ok": False, "error": "Étape invalide."}
    prob = STAGE_PROB[st]
    with db.get_conn() as conn:
        row = conn.execute("SELECT * FROM deals WHERE id = ?", (int(deal_id),)).fetchone()
        if not row:
            return {"ok": False, "error": "Opportunité introuvable."}
        conn.execute(
            "UPDATE deals SET stage=?, probability=?, updated_at=? WHERE id=?",
            (st, prob, db.now_iso(), int(deal_id)),
        )
        updated = dict(conn.execute("SELECT * FROM deals WHERE id = ?", (int(deal_id),)).fetchone())
    db.log_audit(actor["username"], actor["role"], "deal_stage", f"#{deal_id} → {STAGE_MAP[st]}")
    return {"ok": True, "deal": updated}
