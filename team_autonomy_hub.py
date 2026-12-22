"""TOP SERVICES — Équipe (Plan Matin / Rapport Soir), SOPs, Ambassadeurs & Commissions, Avis NPS, War Room & Copilote IA."""

from __future__ import annotations

import re
import sqlite3
import urllib.parse
from datetime import datetime
from typing import Any, Dict, List, Optional

import db


def _month_key() -> str:
    return datetime.now().strftime("%Y-%m")


def _slugify(raw: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (raw or "").strip().lower()).strip("-")
    return s[:40] or "partenaire"


def init_schema() -> None:
    with db.get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS team_tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_date TEXT NOT NULL,
                assignee_username TEXT NOT NULL,
                assignee_name TEXT DEFAULT '',
                title TEXT NOT NULL,
                priority TEXT DEFAULT 'normale',
                status TEXT DEFAULT 'a_faire',
                due_time TEXT DEFAULT '17:00',
                created_by TEXT DEFAULT 'patron',
                completed_at TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS daily_reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                report_date TEXT NOT NULL,
                username TEXT NOT NULL,
                display_name TEXT DEFAULT '',
                role TEXT DEFAULT '',
                done_summary TEXT NOT NULL,
                deliveries_or_sales INTEGER DEFAULT 0,
                blockers TEXT DEFAULT '',
                plan_tomorrow TEXT DEFAULT '',
                mood TEXT DEFAULT 'bien',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sops (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT UNIQUE NOT NULL,
                category TEXT DEFAULT 'Opérations',
                title TEXT NOT NULL,
                steps_text TEXT NOT NULL,
                owner_role TEXT DEFAULT 'secretaire',
                updated_by TEXT DEFAULT 'patron',
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS ambassadors (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL,
                phone TEXT DEFAULT '',
                email TEXT DEFAULT '',
                role_type TEXT DEFAULT 'equipe',
                commission_pct REAL DEFAULT 10.0,
                active INTEGER DEFAULT 1,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS commissions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ambassador_slug TEXT NOT NULL,
                ambassador_name TEXT DEFAULT '',
                source_type TEXT DEFAULT 'devis',
                source_ref TEXT DEFAULT '',
                sale_amount REAL DEFAULT 0,
                commission_pct REAL DEFAULT 10.0,
                commission_amount REAL DEFAULT 0,
                status TEXT DEFAULT 'due',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS service_reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_name TEXT NOT NULL,
                client_phone TEXT DEFAULT '',
                service_pole TEXT DEFAULT 'Livraison',
                rating INTEGER NOT NULL,
                comment TEXT DEFAULT '',
                is_resolved INTEGER DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS monthly_goals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                month_key TEXT UNIQUE NOT NULL,
                revenue_target REAL DEFAULT 2500000,
                orders_target INTEGER DEFAULT 300,
                new_merchants_target INTEGER DEFAULT 15,
                updated_at TEXT NOT NULL
            );
            """
        )


def seed_demo() -> None:
    try:
        with db.get_conn() as conn:
            now = db.now_iso()
            t_str = db.today_str()

            if conn.execute("SELECT COUNT(*) FROM sops").fetchone()[0] == 0:
                sops_seed = [
                    ("SOP-01", "Livraison", "Prise de commande & Dispatch Express (< 5 min)", "1. Créer la commande dans le tableau de bord ou vérifier la commande Web.\n2. Vérifier le quartier & le calcul auto des frais.\n3. Assigner au livreur disponible le plus proche.\n4. Envoyer le lien de suivi + Code PIN au destinataire par WhatsApp.", "secretaire"),
                    ("SOP-02", "Sécurité COD", "Preuve de Livraison (POD) & Clôture Caisse 18h30", "1. Aucun colis n'est marqué « Livré » sans Code PIN vérifié (ou photo POD).\n2. Chaque livreur remet le cash encaissé + preuves TMoney/Flooz à la secrétaire.\n3. La secrétaire valide la clôture caisse dans l'onglet Caisse COD.\n4. Tout écart est immédiatement journalisé et notifié au Patron.", "secretaire"),
                    ("SOP-03", "Dépenses", "Plafond de Dépenses & Bons Carburant", "1. Toute dépense <= 5 000 FCFA (carburant courant) est auto-approuvée.\n2. Au-delà de 5 000 FCFA (maintenance, achat, avance), la validation du Patron est obligatoire.\n3. Enregistrer systématiquement la plaque moto concernée.", "patron"),
                    ("SOP-04", "Commercial", "Traitement des Devis & Demandes Multi-Services", "1. Rappeler tout nouveau prospect du catalogue sous 2 heures.\n2. Créer l'opportunité dans le Pipeline Kanban.\n3. Envoyer le devis officiel /devis/CODE avec lien d'acceptation en ligne.\n4. Relancer automatiquement à J+2 si le devis est encore en statut « envoyé ».", "secretaire"),
                    ("SOP-05", "Gouvernance", "Routine Quotidienne Équipe (08h00 / 19h30)", "1. 08h00 : Envoyer le plan du matin WhatsApp à chaque membre.\n2. 18h30 : Chaque membre soumet son rapport du soir via /rapport-equipe.\n3. 19h30 : Le Patron reçoit la synthèse exécutive consolidée sur WhatsApp.", "patron"),
                ]
                for code, cat, title, steps, role in sops_seed:
                    conn.execute(
                        "INSERT INTO sops (code, category, title, steps_text, owner_role, updated_by, updated_at) VALUES (?, ?, ?, ?, ?, 'patron', ?)",
                        (code, cat, title, steps, role, now),
                    )

            if conn.execute("SELECT COUNT(*) FROM ambassadors").fetchone()[0] == 0:
                amb_seed = [
                    ("patron", "Direction TOP SERVICES", "+22899450995", "topservices228@gmail.com", "equipe", 15.0),
                    ("secretaire", "Amina (Secrétaire)", "+22890184940", "amina@topservices228.tg", "equipe", 12.0),
                    ("koffi", "Koffi Mensah", "+22891001101", "", "equipe", 10.0),
                    ("amb-nadia", "Nadia Apporteur VIP", "+22892334455", "nadia.partner@gmail.com", "ambassadeur", 12.0),
                ]
                for slug, nm, ph, em, rt, pct in amb_seed:
                    conn.execute(
                        "INSERT INTO ambassadors (slug, name, phone, email, role_type, commission_pct, active, created_at) VALUES (?, ?, ?, ?, ?, ?, 1, ?)",
                        (slug, nm, ph, em, rt, pct, now),
                    )

            if conn.execute("SELECT COUNT(*) FROM commissions").fetchone()[0] == 0:
                conn.execute(
                    "INSERT INTO commissions (ambassador_slug, ambassador_name, source_type, source_ref, sale_amount, commission_pct, commission_amount, status, created_at) VALUES (?, ?, 'devis', 'DEV-DEMO-101', 85000, 10.0, 8500, 'due', ?)",
                    ("koffi", "Koffi Mensah", now),
                )

            if conn.execute("SELECT COUNT(*) FROM team_tasks").fetchone()[0] == 0:
                tasks_seed = [
                    ("secretaire", "Amina (Secrétaire)", "Confirmer le RDV Kossi Lawson (Location mobilier)", "haute", "a_faire", "10:00"),
                    ("secretaire", "Amina (Secrétaire)", "Relancer devis DEV-DEMO-102 (Cabinet Horizon)", "haute", "a_faire", "11:30"),
                    ("koffi", "Koffi Mensah", "Effectuer le pointage km matin & tournée Zone A", "normale", "terminee", "08:30"),
                    ("patron", "Direction TOP SERVICES", "Valider les dépenses > 5 000 F et clôturer 19h30", "normale", "a_faire", "18:30"),
                ]
                for un, an, title, prio, st, due in tasks_seed:
                    conn.execute(
                        "INSERT INTO team_tasks (task_date, assignee_username, assignee_name, title, priority, status, due_time, created_by, completed_at, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, 'patron', ?, ?)",
                        (t_str, un, an, title, prio, st, due, now if st == "terminee" else "", now),
                    )

            if conn.execute("SELECT COUNT(*) FROM daily_reports").fetchone()[0] == 0:
                conn.execute(
                    "INSERT INTO daily_reports (report_date, username, display_name, role, done_summary, deliveries_or_sales, blockers, plan_tomorrow, mood, created_at) VALUES (?, 'koffi', 'Koffi Mensah', 'livreur', 'Tournée Avédji-Tokoin terminée, 2 colis livrés avec PIN vérifié.', 2, 'Trafic dense vers Assivito à 12h', 'Démarrer à 08h00 avec ramassages Éclat Mode', 'excellent', ?)",
                    (t_str, now),
                )

            if conn.execute("SELECT COUNT(*) FROM service_reviews").fetchone()[0] == 0:
                rev_seed = [
                    ("Boutique Éclat Mode", "+22892110011", "Livraison", 5, "Service rapide, nos clients apprécient le lien de suivi !"),
                    ("M. Edem — TechZone", "+22892110033", "Infographie", 5, "Flyers livrés dans les délais, très professionnel."),
                    ("Mme Akossiwa", "+22891556644", "Entretien", 4, "Bureaux propres et équipe ponctuelle."),
                ]
                for cn, cph, pole, rat, com in rev_seed:
                    conn.execute(
                        "INSERT INTO service_reviews (client_name, client_phone, service_pole, rating, comment, is_resolved, created_at) VALUES (?, ?, ?, ?, ?, 0, ?)",
                        (cn, cph, pole, rat, com, now),
                    )

            conn.execute(
                "INSERT OR IGNORE INTO monthly_goals (month_key, revenue_target, orders_target, new_merchants_target, updated_at) VALUES (?, 2500000, 300, 15, ?)",
                (_month_key(), now),
            )
    except (sqlite3.IntegrityError, sqlite3.OperationalError):
        return


# ==============================================================================
# TÂCHES & RAPPORTS ÉQUIPE
# ==============================================================================


def list_tasks(task_date: str = "", assignee: str = "") -> List[Dict[str, Any]]:
    sql = "SELECT * FROM team_tasks WHERE 1=1"
    params: List[Any] = []
    if task_date:
        sql += " AND task_date = ?"
        params.append(task_date)
    if assignee:
        sql += " AND assignee_username = ?"
        params.append(assignee)
    sql += " ORDER BY CASE status WHEN 'a_faire' THEN 0 ELSE 1 END, due_time ASC, id DESC"
    with db.get_conn() as conn:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]


def create_task(data: Dict[str, Any], actor: Dict[str, Any]) -> Dict[str, Any]:
    title = (data.get("title") or "").strip()
    assignee = (data.get("assignee_username") or "secretaire").strip()
    if not title:
        return {"ok": False, "error": "Titre de tâche requis."}
    tdate = (data.get("task_date") or db.today_str()).strip()
    prio = (data.get("priority") or "normale").strip().lower()
    due = (data.get("due_time") or "17:00").strip()
    now = db.now_iso()
    with db.get_conn() as conn:
        u = conn.execute("SELECT display_name FROM users WHERE username = ?", (assignee,)).fetchone()
        aname = u["display_name"] if u else assignee
        cur = conn.execute(
            "INSERT INTO team_tasks (task_date, assignee_username, assignee_name, title, priority, status, due_time, created_by, completed_at, created_at) VALUES (?, ?, ?, ?, ?, 'a_faire', ?, ?, '', ?)",
            (tdate, assignee, aname, title[:180], prio, due[:10], actor["username"], now),
        )
        tid = int(cur.lastrowid)
        row = dict(conn.execute("SELECT * FROM team_tasks WHERE id = ?", (tid,)).fetchone())
    db.log_audit(actor["username"], actor["role"], "task_create", f"{aname}: {title}")
    return {"ok": True, "task": row}


def toggle_task(tid: int, actor: Dict[str, Any]) -> Dict[str, Any]:
    with db.get_conn() as conn:
        r = conn.execute("SELECT * FROM team_tasks WHERE id = ?", (int(tid),)).fetchone()
        if not r:
            return {"ok": False, "error": "Tâche introuvable."}
        new_st = "terminee" if r["status"] != "terminee" else "a_faire"
        comp_at = db.now_iso() if new_st == "terminee" else ""
        conn.execute("UPDATE team_tasks SET status=?, completed_at=? WHERE id=?", (new_st, comp_at, int(tid)))
        row = dict(conn.execute("SELECT * FROM team_tasks WHERE id = ?", (int(tid),)).fetchone())
    db.log_audit(actor["username"], actor["role"], "task_toggle", f"#{tid} → {new_st}")
    return {"ok": True, "task": row}


def build_morning_whatsapp_brief(username: str, base_url: str = "") -> Dict[str, Any]:
    t_str = db.today_str()
    with db.get_conn() as conn:
        u = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if not u:
            return {"ok": False, "error": "Membre introuvable."}
        tasks = [dict(r) for r in conn.execute(
            "SELECT * FROM team_tasks WHERE assignee_username = ? AND task_date = ? AND status = 'a_faire' ORDER BY due_time ASC",
            (username, t_str),
        ).fetchall()]
    lines = [
        f"☀️ *BONJOUR {(u['display_name'] or username).upper()} — PLAN D'ACTION TOP SERVICES*",
        f"📅 Date : {t_str}",
        "",
        "🎯 *Vos priorités du jour :*",
    ]
    if tasks:
        for i, t in enumerate(tasks, 1):
            lines.append(f"{i}. [{t['due_time']}] {t['title']} ({t['priority']})")
    else:
        lines.append("• Assurer le suivi fluide des opérations et relances du jour.")
    rep_link = f"{base_url.rstrip('/')}/rapport-equipe" if base_url else "/rapport-equipe"
    lines += [
        "",
        f"📝 *Rapport du soir (18h30)* : {rep_link}",
        "🚀 _Rapidité · Sécurité · Efficacité — TOP SERVICES_",
    ]
    msg = "\n".join(lines)
    digits = "".join(ch for ch in (u["phone"] or "") if ch.isdigit())
    return {
        "ok": True,
        "username": username,
        "display_name": u["display_name"],
        "message": msg,
        "wa_url": f"https://wa.me/{digits}?text={urllib.parse.quote(msg)}" if digits else "",
    }


def build_evening_reminder_whatsapp(username: str, base_url: str = "") -> Dict[str, Any]:
    with db.get_conn() as conn:
        u = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if not u:
            return {"ok": False, "error": "Membre introuvable."}
    rep_link = f"{base_url.rstrip('/')}/rapport-equipe" if base_url else "/rapport-equipe"
    msg = (
        f"🌙 *RAPPEL RAPPORT DU SOIR — TOP SERVICES*\n\n"
        f"Bonjour {u['display_name']}, merci de renseigner votre bilan de la journée "
        f"(réalisations, blocages, priorités de demain) en 1 minute ici :\n{rep_link}\n\n"
        f"Merci pour votre engagement ! 🙏"
    )
    digits = "".join(ch for ch in (u["phone"] or "") if ch.isdigit())
    return {"ok": True, "message": msg, "wa_url": f"https://wa.me/{digits}?text={urllib.parse.quote(msg)}" if digits else ""}


def submit_daily_report(data: Dict[str, Any]) -> Dict[str, Any]:
    username = (data.get("username") or "").strip()
    done = (data.get("done_summary") or "").strip()
    if not username or not done:
        return {"ok": False, "error": "Membre et résumé des réalisations requis."}
    try:
        metric = max(0, int(data.get("deliveries_or_sales") or 0))
    except Exception:
        metric = 0
    now = db.now_iso()
    with db.get_conn() as conn:
        u = conn.execute("SELECT display_name, role FROM users WHERE username = ?", (username,)).fetchone()
        dname = u["display_name"] if u else username
        role = u["role"] if u else "equipe"
        cur = conn.execute(
            """
            INSERT INTO daily_reports (report_date, username, display_name, role, done_summary, deliveries_or_sales, blockers, plan_tomorrow, mood, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                db.today_str(), username, dname, role, done[:1000], metric,
                (data.get("blockers") or "").strip()[:500],
                (data.get("plan_tomorrow") or "").strip()[:500],
                (data.get("mood") or "bien").strip()[:20], now,
            ),
        )
        rid = int(cur.lastrowid)
        row = dict(conn.execute("SELECT * FROM daily_reports WHERE id = ?", (rid,)).fetchone())
    db.log_audit(username, role, "daily_report", f"Rapport du soir soumis ({metric} réalisations)")
    return {"ok": True, "report": row}


def list_daily_reports(limit: int = 40) -> List[Dict[str, Any]]:
    with db.get_conn() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM daily_reports ORDER BY id DESC LIMIT ?", (limit,)).fetchall()]


# ==============================================================================
# SOPs
# ==============================================================================


def list_sops() -> List[Dict[str, Any]]:
    with db.get_conn() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM sops ORDER BY code ASC").fetchall()]


def save_sop(data: Dict[str, Any], actor: Dict[str, Any]) -> Dict[str, Any]:
    code = (data.get("code") or "").strip().upper()
    title = (data.get("title") or "").strip()
    steps = (data.get("steps_text") or "").strip()
    if not code or not title or not steps:
        return {"ok": False, "error": "Code, titre et étapes SOP requis."}
    now = db.now_iso()
    with db.get_conn() as conn:
        conn.execute(
            """
            INSERT INTO sops (code, category, title, steps_text, owner_role, updated_by, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(code) DO UPDATE SET
                category=excluded.category, title=excluded.title, steps_text=excluded.steps_text,
                owner_role=excluded.owner_role, updated_by=excluded.updated_by, updated_at=excluded.updated_at
            """,
            (code[:20], (data.get("category") or "Opérations").strip()[:40], title[:140], steps[:3000], (data.get("owner_role") or "secretaire").strip()[:30], actor["username"], now),
        )
        row = dict(conn.execute("SELECT * FROM sops WHERE code = ?", (code[:20],)).fetchone())
    db.log_audit(actor["username"], actor["role"], "sop_save", f"{code} — {title}")
    return {"ok": True, "sop": row}


# ==============================================================================
# AMBASSADEURS & COMMISSIONS
# ==============================================================================


def list_ambassadors_summary() -> List[Dict[str, Any]]:
    with db.get_conn() as conn:
        ambs = [dict(r) for r in conn.execute("SELECT * FROM ambassadors ORDER BY id ASC").fetchall()]
        comms = [dict(r) for r in conn.execute("SELECT * FROM commissions").fetchall()]
    for a in ambs:
        mine = [c for c in comms if c["ambassador_slug"] == a["slug"]]
        a["sales_count"] = len(mine)
        a["sales_total"] = round(sum(float(c["sale_amount"] or 0) for c in mine), 2)
        a["commission_due"] = round(sum(float(c["commission_amount"] or 0) for c in mine if c["status"] == "due"), 2)
        a["commission_paid"] = round(sum(float(c["commission_amount"] or 0) for c in mine if c["status"] == "paid"), 2)
    return ambs


def create_ambassador(data: Dict[str, Any], actor: Dict[str, Any]) -> Dict[str, Any]:
    name = (data.get("name") or "").strip()
    if not name:
        return {"ok": False, "error": "Nom requis."}
    slug = _slugify(data.get("slug") or name)
    try:
        pct = max(0.0, min(60.0, float(data.get("commission_pct") or 10)))
    except Exception:
        pct = 10.0
    now = db.now_iso()
    with db.get_conn() as conn:
        if conn.execute("SELECT id FROM ambassadors WHERE slug = ?", (slug,)).fetchone():
            return {"ok": False, "error": "Ce lien personnalisé (slug) existe déjà."}
        conn.execute(
            "INSERT INTO ambassadors (slug, name, phone, email, role_type, commission_pct, active, created_at) VALUES (?, ?, ?, ?, ?, ?, 1, ?)",
            (slug, name[:120], db.normalize_phone(data.get("phone") or ""), (data.get("email") or "").strip().lower(), (data.get("role_type") or "ambassadeur").strip()[:30], pct, now),
        )
        row = dict(conn.execute("SELECT * FROM ambassadors WHERE slug = ?", (slug,)).fetchone())
    db.log_audit(actor["username"], actor["role"], "ambassador_create", f"{name} (/p/{slug}, {pct}%)")
    return {"ok": True, "ambassador": row}


def get_ambassador_public_page(slug: str) -> Optional[Dict[str, Any]]:
    import catalog_quotes_hub
    s = (slug or "").strip().lower()
    with db.get_conn() as conn:
        a = conn.execute("SELECT * FROM ambassadors WHERE slug = ? AND active = 1", (s,)).fetchone()
        if not a:
            return None
        amb = dict(a)
        comms = [dict(r) for r in conn.execute("SELECT * FROM commissions WHERE ambassador_slug = ? ORDER BY id DESC", (s,)).fetchall()]
    catalog = catalog_quotes_hub.list_catalog(active_only=True)
    for item in catalog:
        pct = float(amb.get("commission_pct") or item.get("commission_pct") or 10)
        item["ambassador_pct"] = pct
        item["ambassador_gain"] = round(float(item["price"] or 0) * pct / 100.0)
        item["ambassador_gain_fmt"] = db.fmt_fcfa(item["ambassador_gain"])
    stats = {
        "sales_count": len(comms),
        "sales_total": sum(float(c["sale_amount"] or 0) for c in comms),
        "comm_due": sum(float(c["commission_amount"] or 0) for c in comms if c["status"] == "due"),
        "comm_paid": sum(float(c["commission_amount"] or 0) for c in comms if c["status"] == "paid"),
    }
    return {"ambassador": amb, "catalog": catalog, "stats": stats, "commissions": comms}


def record_commission(slug: str, source_type: str, source_ref: str, sale_amount: float, commission_pct: Optional[float] = None) -> Dict[str, Any]:
    s = (slug or "").strip().lower()
    if not s or sale_amount <= 0:
        return {"ok": False}
    with db.get_conn() as conn:
        a = conn.execute("SELECT * FROM ambassadors WHERE slug = ?", (s,)).fetchone()
        if not a:
            return {"ok": False, "error": "Ambassadeur introuvable."}
        # Avoid duplicate commission on same source_ref
        if source_ref and conn.execute("SELECT id FROM commissions WHERE ambassador_slug=? AND source_ref=?", (s, source_ref)).fetchone():
            return {"ok": True, "duplicate": True}
        pct = float(commission_pct if commission_pct is not None else a["commission_pct"])
        amt = round(float(sale_amount) * pct / 100.0, 2)
        conn.execute(
            "INSERT INTO commissions (ambassador_slug, ambassador_name, source_type, source_ref, sale_amount, commission_pct, commission_amount, status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, 'due', ?)",
            (s, a["name"], source_type[:30], source_ref[:60], float(sale_amount), pct, amt, db.now_iso()),
        )
    db.log_audit("system", "system", "commission_credit", f"{a['name']}: +{db.fmt_fcfa(amt)} ({source_ref})")
    return {"ok": True, "commission_amount": amt}


def list_commissions() -> List[Dict[str, Any]]:
    with db.get_conn() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM commissions ORDER BY id DESC LIMIT 100").fetchall()]


def mark_commission_paid(cid: int, actor: Dict[str, Any]) -> Dict[str, Any]:
    with db.get_conn() as conn:
        r = conn.execute("SELECT * FROM commissions WHERE id = ?", (int(cid),)).fetchone()
        if not r:
            return {"ok": False, "error": "Commission introuvable."}
        conn.execute("UPDATE commissions SET status='paid' WHERE id=?", (int(cid),))
    db.log_audit(actor["username"], actor["role"], "commission_paid", f"{r['ambassador_name']} — {db.fmt_fcfa(r['commission_amount'])}")
    return {"ok": True}


# ==============================================================================
# AVIS & NPS
# ==============================================================================


def create_service_review(data: Dict[str, Any]) -> Dict[str, Any]:
    cname = (data.get("client_name") or "").strip()
    try:
        rating = int(data.get("rating") or 0)
    except Exception:
        rating = 0
    if not cname or rating < 1 or rating > 5:
        return {"ok": False, "error": "Nom et note entre 1 et 5 étoiles requis."}
    now = db.now_iso()
    with db.get_conn() as conn:
        conn.execute(
            "INSERT INTO service_reviews (client_name, client_phone, service_pole, rating, comment, is_resolved, created_at) VALUES (?, ?, ?, ?, ?, 0, ?)",
            (cname[:120], db.normalize_phone(data.get("client_phone") or ""), (data.get("service_pole") or "Livraison").strip()[:60], rating, (data.get("comment") or "").strip()[:600], now),
        )
    db.log_audit("public_client", "public", "service_review", f"{cname} — {rating}★ ({data.get('service_pole')})")
    return {"ok": True, "rating": rating, "is_alert": rating <= 3}


def list_reviews_and_nps() -> Dict[str, Any]:
    items: List[Dict[str, Any]] = []
    with db.get_conn() as conn:
        for r in conn.execute("SELECT id, client_name, client_phone, service_pole, rating, comment, created_at FROM service_reviews ORDER BY id DESC").fetchall():
            d = dict(r)
            d["source"] = "service"
            items.append(d)
        for o in conn.execute("SELECT tracking_code, recipient_name, recipient_phone, rating_stars, rating_comment, delivered_at FROM orders WHERE rating_stars IS NOT NULL ORDER BY id DESC").fetchall():
            items.append({
                "id": o["tracking_code"],
                "client_name": o["recipient_name"],
                "client_phone": o["recipient_phone"],
                "service_pole": "Livraison",
                "rating": int(o["rating_stars"]),
                "comment": o["rating_comment"] or "",
                "created_at": o["delivered_at"] or "",
                "source": "colis",
            })
    ratings = [int(i["rating"]) for i in items if i.get("rating")]
    avg = round(sum(ratings) / len(ratings), 2) if ratings else 0.0
    promoters = sum(1 for x in ratings if x == 5)
    detractors = sum(1 for x in ratings if x <= 3)
    nps = round(((promoters - detractors) / len(ratings)) * 100) if ratings else 0
    return {
        "items": items,
        "count": len(ratings),
        "avg_rating": avg,
        "nps": nps,
        "promoters": promoters,
        "detractors": detractors,
    }


# ==============================================================================
# WAR ROOM, OBJECTIFS & COPILOTE IA
# ==============================================================================


def get_or_set_monthly_goal(data: Optional[Dict[str, Any]] = None, actor: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    mk = _month_key()
    with db.get_conn() as conn:
        if data:
            rev = max(100000.0, float(data.get("revenue_target") or 2500000))
            ords = max(1, int(data.get("orders_target") or 300))
            mer = max(1, int(data.get("new_merchants_target") or 15))
            conn.execute(
                """
                INSERT INTO monthly_goals (month_key, revenue_target, orders_target, new_merchants_target, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(month_key) DO UPDATE SET
                    revenue_target=excluded.revenue_target, orders_target=excluded.orders_target,
                    new_merchants_target=excluded.new_merchants_target, updated_at=excluded.updated_at
                """,
                (mk, rev, ords, mer, db.now_iso()),
            )
        row = conn.execute("SELECT * FROM monthly_goals WHERE month_key = ?", (mk,)).fetchone()
        goal = dict(row) if row else {"month_key": mk, "revenue_target": 2500000.0, "orders_target": 300, "new_merchants_target": 15}
    if data and actor:
        db.log_audit(actor["username"], actor["role"], "goal_update", f"Objectif {mk}: {db.fmt_fcfa(goal['revenue_target'])}")
    return goal


def build_war_room_snapshot() -> Dict[str, Any]:
    rep = db.build_executive_report()
    k = rep.get("kpis") or {}
    goal = get_or_set_monthly_goal()
    nps_info = list_reviews_and_nps()

    with db.get_conn() as conn:
        accepted_quotes_total = float(conn.execute("SELECT COALESCE(SUM(total), 0) FROM quotes WHERE status = 'accepte'").fetchone()[0] or 0)
        pending_quotes_cnt = int(conn.execute("SELECT COUNT(*) FROM quotes WHERE status = 'envoye'").fetchone()[0] or 0)
        deals_rows = conn.execute("SELECT amount, probability, stage FROM deals").fetchall()
        contacts_cnt = int(conn.execute("SELECT COUNT(*) FROM contacts").fetchone()[0] or 0)
        sops_cnt = int(conn.execute("SELECT COUNT(*) FROM sops").fetchone()[0] or 0)
        bookings_pend = int(conn.execute("SELECT COUNT(*) FROM bookings WHERE status = 'en_attente'").fetchone()[0] or 0)
        t_str = db.today_str()
        tasks_tot = int(conn.execute("SELECT COUNT(*) FROM team_tasks WHERE task_date = ?", (t_str,)).fetchone()[0] or 0)
        tasks_done = int(conn.execute("SELECT COUNT(*) FROM team_tasks WHERE task_date = ? AND status = 'terminee'", (t_str,)).fetchone()[0] or 0)
        reports_today = int(conn.execute("SELECT COUNT(*) FROM daily_reports WHERE report_date = ?", (t_str,)).fetchone()[0] or 0)
        pin_tot = int(conn.execute("SELECT COUNT(*) FROM orders WHERE status = 'livree'").fetchone()[0] or 0)
        pin_ok = int(conn.execute("SELECT COUNT(*) FROM orders WHERE status = 'livree' AND pod_pin_verified = 1").fetchone()[0] or 0)
        variances_cnt = int(conn.execute("SELECT COUNT(*) FROM cod_settlements WHERE variance != 0").fetchone()[0] or 0)
        merchants_cnt = int(conn.execute("SELECT COUNT(*) FROM merchants").fetchone()[0] or 0)

    pipeline_weighted = round(sum(float(d["amount"] or 0) * (float(d["probability"] or 0) / 100.0) for d in deals_rows if d["stage"] != "perdu"), 2)
    delivery_rev = float(k.get("revenue_fees") or 0)
    total_revenue = round(delivery_rev + accepted_quotes_total, 2)
    rev_pct = min(100, round((total_revenue / float(goal["revenue_target"] or 1)) * 100)) if goal.get("revenue_target") else 0
    ord_pct = min(100, round((int(k.get("delivered_count") or 0) / float(goal["orders_target"] or 1)) * 100)) if goal.get("orders_target") else 0

    # Score d'Autonomie Entreprise (/100)
    s_sop = min(20, sops_cnt * 4)
    s_tasks = 20 if tasks_tot == 0 else round((tasks_done / tasks_tot) * 20)
    s_rep = 20 if reports_today >= 1 else 0
    s_pin = 20 if pin_tot == 0 else round((pin_ok / pin_tot) * 20)
    s_cod = 20 if variances_cnt == 0 else 10
    autonomy_score = min(100, s_sop + s_tasks + s_rep + s_pin + s_cod)

    return {
        "updated_at": db.now_iso(),
        "company_name": db.get_settings().get("company_name", "TOP SERVICES"),
        "revenue": {
            "delivery_fees": delivery_rev,
            "services_quotes": accepted_quotes_total,
            "total": total_revenue,
            "net_profit": float(k.get("net_profit") or 0) + accepted_quotes_total,
        },
        "goal": {
            **goal,
            "revenue_pct": rev_pct,
            "orders_pct": ord_pct,
            "merchants_current": merchants_cnt,
        },
        "pipeline_weighted": pipeline_weighted,
        "pending_quotes_count": pending_quotes_cnt,
        "pending_bookings_count": bookings_pend,
        "contacts_count": contacts_cnt,
        "delivery_kpis": k,
        "nps": nps_info,
        "autonomy": {
            "score": autonomy_score,
            "sops_count": sops_cnt,
            "tasks_done": tasks_done,
            "tasks_total": tasks_tot,
            "reports_today": reports_today,
            "pin_rate": round((pin_ok / pin_tot) * 100) if pin_tot else 100,
            "zero_variance": variances_cnt == 0,
        },
        "drivers_cash": db.get_driver_cash_summary(),
        "open_rating_alerts": rep.get("open_rating_alerts") or [],
    }


def ask_ai_assistant(question: str) -> Dict[str, Any]:
    q = (question or "").strip().lower()
    snap = build_war_room_snapshot()
    rev = snap["revenue"]
    dk = snap["delivery_kpis"]
    aut = snap["autonomy"]
    nps = snap["nps"]
    drivers = snap["drivers_cash"]

    if any(w in q for w in ("livreur", "moto", "performance", "top", "flotte")):
        lines = ["🛵 **Analyse Performance Livreurs — TOP SERVICES**", ""]
        for d in sorted(drivers, key=lambda x: x.get("commission_earned", 0), reverse=True):
            lines.append(
                f"• **{d['display_name']}** ({d.get('bike_plate') or '—'}) : "
                f"{d.get('delivered_today', 0)} livrée(s), {d.get('active_orders', 0)} en cours, "
                f"caisse due {db.fmt_fcfa(d.get('total_expected', 0))}, commission {db.fmt_fcfa(d.get('commission_earned', 0))}."
            )
        lines.append("\n✅ **Action recommandée** : Vérifier et clôturer dès 18h30 les caisses non soldées.")
        intent = "livreurs"
    elif any(w in q for w in ("devis", "pipeline", "vente", "client", "commercial", "service")):
        lines = [
            "💼 **Analyse Commerciale & 8 Services**",
            f"• Contacts CRM actifs : **{snap['contacts_count']}**",
            f"• Pipeline pondéré : **{db.fmt_fcfa(snap['pipeline_weighted'])}**",
            f"• Devis acceptés : **{db.fmt_fcfa(rev['services_quotes'])}** ({snap['pending_quotes_count']} devis en attente de réponse)",
            f"• RDV en attente de confirmation : **{snap['pending_bookings_count']}**",
            "",
            "✅ **Action recommandée** : Ouvrir l'onglet *Campagnes → Relances Auto* et envoyer les relances WhatsApp sur les devis en attente.",
        ]
        intent = "commercial"
    elif any(w in q for w in ("alerte", "retard", "caisse", "cod", "fraude", "echec", "échec")):
        lines = [
            "🚨 **Audit Alertes, Caisse COD & Qualité**",
            f"• Caisse COD livreurs due : **{db.fmt_fcfa(dk.get('total_driver_cash_due', 0))}**",
            f"• Alertes avis ≤ 3★ ouvertes : **{len(snap['open_rating_alerts'])}**",
            f"• Dépenses en attente de validation Patron : **{dk.get('pending_expenses_count', 0)}**",
            f"• Taux de vérification PIN sur colis livrés : **{aut['pin_rate']} %**",
            "",
            "✅ **Action recommandée** : Traiter les alertes avis, valider les dépenses > 5 000 F et clôturer chaque caisse livreur avant fermeture.",
        ]
        intent = "alertes"
    elif any(w in q for w in ("autonomie", "équipe", "equipe", "sop", "organisation", "rapport")):
        lines = [
            f"🛡️ **Score d'Autonomie TOP SERVICES : {aut['score']}/100**",
            f"• Procédures SOP documentées : **{aut['sops_count']}**",
            f"• Tâches du jour terminées : **{aut['tasks_done']}/{aut['tasks_total']}**",
            f"• Rapports du soir soumis aujourd'hui : **{aut['reports_today']}**",
            f"• Sécurité PIN livraison : **{aut['pin_rate']} %**",
            f"• Discipline caisse COD : **{'Zéro écart ✅' if aut['zero_variance'] else 'Écart détecté ⚠️'}**",
            "",
            "✅ **Action recommandée** : Demander systématiquement le rapport du soir via `/rapport-equipe` à 18h30.",
        ]
        intent = "autonomie"
    elif any(w in q for w in ("message", "whatsapp", "prospection", "script", "relance")):
        lines = [
            "💬 **Script WhatsApp Prêt à Envoyer (Prospection Multi-Services)**",
            "",
            "« Bonjour ! *TOP SERVICES* accompagne les entreprises et particuliers de Lomé sur 8 pôles : Livraison Express sécurisée (PIN + Photo), Location, Vente, Infographie, Décoration, Restauration, Intermédiaire & Nettoyage Pro. Souhaitez-vous recevoir notre grille tarifaire ou un devis gratuit aujourd'hui ? 📞 +228 99 450 995 »",
        ]
        intent = "script"
    else:
        lines = [
            f"📊 **Synthèse Exécutive en Direct — {snap['company_name']}**",
            f"• **CA Total consolidé** : **{db.fmt_fcfa(rev['total'])}** (Livraisons : {db.fmt_fcfa(rev['delivery_fees'])} + Devis acceptés : {db.fmt_fcfa(rev['services_quotes'])})",
            f"• **Avancement objectif mensuel** : **{snap['goal']['revenue_pct']} %** de {db.fmt_fcfa(snap['goal']['revenue_target'])}",
            f"• **Courses en cours** : {dk.get('in_progress_count', 0)} · **Taux de succès** : {dk.get('success_rate', 100)} %",
            f"• **Caisse COD à clôturer** : {db.fmt_fcfa(dk.get('total_driver_cash_due', 0))}",
            f"• **Satisfaction NPS** : **{nps['nps']}** (moyenne ★ {nps['avg_rating']}/5 sur {nps['count']} avis)",
            f"• **Score d'Autonomie** : **{aut['score']}/100**",
            "",
            "💡 Posez-moi une question précise sur : *livreurs*, *devis/pipeline*, *alertes/caisse*, *autonomie* ou demandez un *script WhatsApp*.",
        ]
        intent = "synthese"

    return {"ok": True, "intent": intent, "answer": "\n".join(lines), "snapshot": {"revenue_total": rev["total"], "autonomy_score": aut["score"], "nps": nps["nps"]}}
