"""TOP SERVICES — Campagnes WhatsApp & Emailing Corporate + Relances Intelligentes."""

from __future__ import annotations

import smtplib
import sqlite3
import ssl
import urllib.parse
from email.message import EmailMessage
from typing import Any, Dict, List

import db

TEMPLATES: List[Dict[str, str]] = [
    {
        "id": "tpl-livraison",
        "title": "Offre Livraison Express E-Commerce",
        "channel": "whatsapp",
        "subject": "Partenariat Livraison Express à Lomé — TOP SERVICES",
        "body": "Bonjour {{nom}} 👋\n\nBesoin de livrer vos clients vite et sans stress à Lomé ?\nAvec *TOP SERVICES*, profitez de :\n✅ Preuve de livraison (Photo + Code PIN)\n✅ Suivi colis en temps réel\n✅ Reversement COD transparent\n\nRépondez simplement *OUI* pour recevoir notre grille tarifaire !\n📞 +228 99 450 995 / 90 184 940",
    },
    {
        "id": "tpl-8services",
        "title": "Présentation des 8 Services TOP SERVICES",
        "channel": "both",
        "subject": "Découvrez les 8 pôles de services TOP SERVICES Lomé",
        "body": "Bonjour {{nom}},\n\n*TOP SERVICES — L'efficacité au service de vos besoins* vous accompagne sur 8 pôles clés :\n1. Livraison (Colis, documents, repas)\n2. Location (Meubles, immeubles)\n3. Vente & Approvisionnement\n4. Intermédiaire de Services\n5. Infographie & Design\n6. Décoration Événementielle\n7. Restauration & Traiteur\n8. Entretien & Nettoyage Pro\n\nContact direct : +228 99 450 995 / topservices228@gmail.com",
    },
    {
        "id": "tpl-relance-devis",
        "title": "Relance Devis en Attente",
        "channel": "whatsapp",
        "subject": "Suivi de votre devis TOP SERVICES",
        "body": "Bonjour {{nom}}, nous faisons suite au devis TOP SERVICES que nous vous avons transmis récemment. Avez-vous des questions ou souhaitez-vous confirmer le démarrage ? Notre équipe reste à votre écoute au +228 99 450 995.",
    },
    {
        "id": "tpl-entretien",
        "title": "Offre Entretien & Nettoyage Bureaux",
        "channel": "email",
        "subject": "Offre Contrat Entretien & Nettoyage Pro — TOP SERVICES",
        "body": "Bonjour {{nom}},\n\nOffrez à vos équipes et clients des locaux impeccables toute l'année.\nTOP SERVICES propose des interventions ponctuelles ou des abonnements mensuels sur mesure (bureaux, boutiques, résidences).\n\nSouhaitez-vous un devis gratuit sous 24h ?\n\nBien cordialement,\nDirection TOP SERVICES\n+228 99 450 995 / 90 184 940",
    },
    {
        "id": "tpl-avis",
        "title": "Demande Avis Client 5★",
        "channel": "whatsapp",
        "subject": "Votre avis compte pour TOP SERVICES",
        "body": "Bonjour {{nom}} 🙏 Merci d'avoir fait confiance à *TOP SERVICES* ! Votre satisfaction est notre priorité. Pourriez-vous prendre 20 secondes pour nous laisser une note ? Chaque retour nous aide à nous améliorer. Merci !",
    },
]


def init_schema() -> None:
    with db.get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS campaigns (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                channel TEXT NOT NULL CHECK(channel IN ('whatsapp', 'email')),
                segment TEXT DEFAULT '',
                tag_filter TEXT DEFAULT '',
                subject TEXT DEFAULT '',
                body TEXT NOT NULL,
                recipients_count INTEGER DEFAULT 0,
                sent_count INTEGER DEFAULT 0,
                status TEXT DEFAULT 'ready',
                created_by TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS campaign_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                campaign_id INTEGER NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
                contact_id INTEGER,
                recipient_name TEXT DEFAULT '',
                target TEXT NOT NULL,
                status TEXT DEFAULT 'pending',
                error_msg TEXT DEFAULT '',
                sent_at TEXT DEFAULT ''
            );
            """
        )


def seed_demo() -> None:
    try:
        with db.get_conn() as conn:
            if conn.execute("SELECT COUNT(*) FROM campaigns").fetchone()[0] > 0:
                return
            now = db.now_iso()
            cur = conn.execute(
                """
                INSERT INTO campaigns (title, channel, segment, tag_filter, subject, body, recipients_count, sent_count, status, created_by, created_at)
                VALUES (?, 'whatsapp', 'marchand', '', '', ?, 3, 2, 'ready', 'patron', ?)
                """,
                ("Campagne Fidélisation Marchands Décembre", TEMPLATES[0]["body"], now),
            )
            cid = int(cur.lastrowid)
            for nm, ph, st in (
                ("Boutique Éclat Mode", "+22892110011", "sent"),
                ("Saveurs d'Avédji", "+22892110022", "sent"),
                ("TechZone Lomé", "+22892110033", "pending"),
            ):
                conn.execute(
                    "INSERT INTO campaign_logs (campaign_id, recipient_name, target, status, sent_at) VALUES (?, ?, ?, ?, ?)",
                    (cid, nm, ph, st, now if st == "sent" else ""),
                )
    except (sqlite3.IntegrityError, sqlite3.OperationalError):
        return


def list_templates() -> List[Dict[str, str]]:
    return list(TEMPLATES)


def _render_body(body: str, name: str) -> str:
    return (body or "").replace("{{nom}}", (name or "Cher client").strip())


def preview_audience(channel: str, segment: str = "", tag: str = "", body: str = "") -> Dict[str, Any]:
    import crm_hub
    ch = "email" if (channel or "").strip().lower() == "email" else "whatsapp"
    res = crm_hub.list_contacts(channel=ch, segment=segment, tag=tag, limit=300)
    recipients: List[Dict[str, Any]] = []
    for c in res["items"]:
        target = (c.get("email") or "") if ch == "email" else (c.get("phone") or "")
        if not target:
            continue
        rendered = _render_body(body, c.get("full_name") or "")
        wa_url = ""
        if ch == "whatsapp":
            digits = "".join(ch_d for ch_d in target if ch_d.isdigit())
            wa_url = f"https://wa.me/{digits}?text={urllib.parse.quote(rendered)}" if digits else ""
        recipients.append({
            "contact_id": c["id"],
            "name": c["full_name"],
            "company": c.get("company") or "",
            "segment": c.get("segment") or "",
            "target": target,
            "wa_url": wa_url,
        })
    return {
        "ok": True,
        "channel": ch,
        "count": len(recipients),
        "recipients": recipients,
        "all_tags": res["counts"]["all_tags"],
    }


def _send_smtp(cfg: Dict[str, str], to_email: str, subject: str, body: str) -> tuple[bool, str]:
    host = (cfg.get("smtp_host") or "smtp.gmail.com").strip()
    try:
        port = int(cfg.get("smtp_port") or 587)
    except Exception:
        port = 587
    user = (cfg.get("smtp_email") or "").strip()
    pwd = (cfg.get("smtp_password") or "").replace(" ", "").strip()
    from_name = (cfg.get("smtp_from_name") or "TOP SERVICES").strip()
    if not user or not pwd:
        return False, "SMTP non configuré (email ou mot de passe d'application manquant)."

    msg = EmailMessage()
    msg["Subject"] = subject or "Message TOP SERVICES"
    msg["From"] = f"{from_name} <{user}>"
    msg["To"] = to_email
    msg.set_content(body)
    try:
        if port == 465:
            ctx = ssl.create_default_context()
            with smtplib.SMTP_SSL(host, port, timeout=10, context=ctx) as server:
                server.login(user, pwd)
                server.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=10) as server:
                server.ehlo()
                server.starttls(context=ssl.create_default_context())
                server.ehlo()
                server.login(user, pwd)
                server.send_message(msg)
        return True, ""
    except Exception as exc:
        return False, str(exc)[:220]


def test_smtp_email(to_email: str, actor: Dict[str, Any]) -> Dict[str, Any]:
    target = (to_email or "").strip().lower()
    if "@" not in target:
        return {"ok": False, "error": "Adresse email de test invalide."}
    cfg = db.get_settings()
    ok, err = _send_smtp(
        cfg,
        target,
        "Test Email — Plateforme TOP SERVICES 360°",
        "Bonjour,\n\nLa configuration SMTP de votre plateforme TOP SERVICES fonctionne correctement.\n\nL'efficacité au service de vos besoins.",
    )
    db.log_audit(actor["username"], actor["role"], "smtp_test", f"Test vers {target} -> {'OK' if ok else err}")
    if not ok:
        return {"ok": False, "error": err}
    return {"ok": True, "message": f"Email de test envoyé à {target}."}


def create_campaign(data: Dict[str, Any], actor: Dict[str, Any]) -> Dict[str, Any]:
    title = (data.get("title") or "").strip()
    channel = "email" if (data.get("channel") or "").strip().lower() == "email" else "whatsapp"
    subject = (data.get("subject") or "").strip()
    body = (data.get("body") or "").strip()
    segment = (data.get("segment") or "").strip()
    tag = (data.get("tag_filter") or "").strip()
    send_now = bool(data.get("send_now"))

    if not title or not body:
        return {"ok": False, "error": "Titre et message obligatoires."}

    aud = preview_audience(channel, segment, tag, body)
    recipients = aud["recipients"]
    if not recipients:
        return {"ok": False, "error": f"Aucun contact avec {'email' if channel == 'email' else 'WhatsApp'} ne correspond à ce filtre."}

    now = db.now_iso()
    cfg = db.get_settings() if (channel == "email" and send_now) else {}
    sent_count = 0

    with db.get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO campaigns (title, channel, segment, tag_filter, subject, body, recipients_count, sent_count, status, created_by, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 0, 'ready', ?, ?)
            """,
            (title[:140], channel, segment, tag, subject[:160], body[:2500], len(recipients), actor["username"], now),
        )
        cid = int(cur.lastrowid)
        for rec in recipients:
            st = "pending"
            err = ""
            sent_at = ""
            if channel == "email" and send_now:
                ok_s, err_s = _send_smtp(cfg, rec["target"], subject or title, _render_body(body, rec["name"]))
                if ok_s:
                    st = "sent"
                    sent_at = db.now_iso()
                    sent_count += 1
                else:
                    st = "failed"
                    err = err_s
            conn.execute(
                """
                INSERT INTO campaign_logs (campaign_id, contact_id, recipient_name, target, status, error_msg, sent_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (cid, rec["contact_id"], rec["name"], rec["target"], st, err, sent_at),
            )
        final_status = "completed" if (channel == "email" and send_now and sent_count == len(recipients)) else "ready"
        conn.execute("UPDATE campaigns SET sent_count=?, status=? WHERE id=?", (sent_count, final_status, cid))

    db.log_audit(actor["username"], actor["role"], "campaign_create", f"{title} ({channel}, {len(recipients)} cibles)")
    return get_campaign_detail(cid)


def list_campaigns() -> List[Dict[str, Any]]:
    with db.get_conn() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM campaigns ORDER BY id DESC LIMIT 50").fetchall()]


def get_campaign_detail(cid: int) -> Dict[str, Any]:
    with db.get_conn() as conn:
        c = conn.execute("SELECT * FROM campaigns WHERE id = ?", (int(cid),)).fetchone()
        if not c:
            return {"ok": False, "error": "Campagne introuvable."}
        camp = dict(c)
        logs = [dict(r) for r in conn.execute("SELECT * FROM campaign_logs WHERE campaign_id = ? ORDER BY id ASC", (int(cid),)).fetchall()]
    for lg in logs:
        if camp["channel"] == "whatsapp":
            digits = "".join(ch_d for ch_d in (lg["target"] or "") if ch_d.isdigit())
            msg = _render_body(camp["body"], lg.get("recipient_name") or "")
            lg["wa_url"] = f"https://wa.me/{digits}?text={urllib.parse.quote(msg)}" if digits else ""
        else:
            lg["wa_url"] = ""
    return {"ok": True, "campaign": camp, "logs": logs}


def mark_log_sent(log_id: int, actor: Dict[str, Any]) -> Dict[str, Any]:
    now = db.now_iso()
    with db.get_conn() as conn:
        r = conn.execute("SELECT * FROM campaign_logs WHERE id = ?", (int(log_id),)).fetchone()
        if not r:
            return {"ok": False, "error": "Entrée introuvable."}
        conn.execute("UPDATE campaign_logs SET status='sent', sent_at=? WHERE id=?", (now, int(log_id)))
        cnt = conn.execute("SELECT COUNT(*) FROM campaign_logs WHERE campaign_id=? AND status='sent'", (r["campaign_id"],)).fetchone()[0]
        tot = conn.execute("SELECT recipients_count FROM campaigns WHERE id=?", (r["campaign_id"],)).fetchone()[0]
        conn.execute("UPDATE campaigns SET sent_count=?, status=? WHERE id=?", (cnt, "completed" if cnt >= tot else "ready", r["campaign_id"]))
    db.log_audit(actor["username"], actor["role"], "campaign_log_sent", f"Log #{log_id} marqué envoyé")
    return {"ok": True, "sent_count": cnt}


def get_smart_followups() -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    with db.get_conn() as conn:
        failed_orders = conn.execute(
            "SELECT tracking_code, recipient_name, recipient_phone, status, failure_reason FROM orders WHERE status IN ('echec','reportee') ORDER BY id DESC LIMIT 10"
        ).fetchall()
        for o in failed_orders:
            ph = "".join(ch for ch in (o["recipient_phone"] or "") if ch.isdigit())
            msg = f"Bonjour {o['recipient_name']}, concernant votre colis TOP SERVICES {o['tracking_code']}, quand pouvons-nous reprogrammer le passage ? Merci !"
            items.append({
                "type": "Colis à reprogrammer",
                "badge": "urgent",
                "title": f"{o['tracking_code']} — {o['recipient_name']}",
                "detail": o["failure_reason"] or o["status"],
                "wa_url": f"https://wa.me/{ph}?text={urllib.parse.quote(msg)}" if ph else "",
            })

        pending_quotes = conn.execute(
            "SELECT quote_code, client_name, client_phone, total, service_pole FROM quotes WHERE status = 'envoye' ORDER BY id DESC LIMIT 10"
        ).fetchall()
        for q in pending_quotes:
            ph = "".join(ch for ch in (q["client_phone"] or "") if ch.isdigit())
            msg = f"Bonjour {q['client_name']}, suite à notre devis {q['quote_code']} ({q['service_pole']} — {db.fmt_fcfa(q['total'])}), souhaitez-vous confirmer le démarrage avec TOP SERVICES ?"
            items.append({
                "type": "Devis en attente",
                "badge": "commercial",
                "title": f"{q['quote_code']} — {q['client_name']} ({db.fmt_fcfa(q['total'])})",
                "detail": f"Pôle {q['service_pole']}",
                "wa_url": f"https://wa.me/{ph}?text={urllib.parse.quote(msg)}" if ph else "",
            })

        pending_bookings = conn.execute(
            "SELECT booking_code, client_name, client_phone, service_pole, booking_date, time_slot FROM bookings WHERE status = 'en_attente' ORDER BY id DESC LIMIT 10"
        ).fetchall()
        for b in pending_bookings:
            ph = "".join(ch for ch in (b["client_phone"] or "") if ch.isdigit())
            msg = f"Bonjour {b['client_name']}, nous confirmons votre demande de RDV TOP SERVICES ({b['service_pole']}) prévu le {b['booking_date']} à {b['time_slot']}."
            items.append({
                "type": "RDV à confirmer",
                "badge": "rdv",
                "title": f"{b['booking_code']} — {b['client_name']}",
                "detail": f"{b['service_pole']} · {b['booking_date']} {b['time_slot']}",
                "wa_url": f"https://wa.me/{ph}?text={urllib.parse.quote(msg)}" if ph else "",
            })

        hot_deals = conn.execute(
            "SELECT title, contact_name, contact_phone, amount, stage FROM deals WHERE stage = 'negociation' ORDER BY id DESC LIMIT 10"
        ).fetchall()
        for d in hot_deals:
            ph = "".join(ch for ch in (d["contact_phone"] or "") if ch.isdigit())
            msg = f"Bonjour {d['contact_name']}, concernant « {d['title']} », nous sommes disponibles pour finaliser votre accord aujourd'hui avec TOP SERVICES."
            items.append({
                "type": "Opportunité chaude",
                "badge": "deal",
                "title": f"{d['title']} ({db.fmt_fcfa(d['amount'])})",
                "detail": f"Négociation · {d['contact_name']}",
                "wa_url": f"https://wa.me/{ph}?text={urllib.parse.quote(msg)}" if ph else "",
            })
    return items
