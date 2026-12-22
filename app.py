"""Livraison 360° Autonome — Serveur Flask, RBAC, CSRF & API REST (Phase 1)."""

from __future__ import annotations

import io
import os
import secrets
import urllib.parse
from functools import wraps
from typing import Any, Callable, Dict, Optional

import openpyxl
from flask import (
    Flask,
    Response,
    abort,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    send_from_directory,
    session,
    url_for,
)
from werkzeug.utils import secure_filename

import db

ALLOWED_IMAGE_EXT = {"png", "jpg", "jpeg", "webp"}

app = Flask(__name__, template_folder="templates", static_folder="static")
app.secret_key = os.environ.get("SECRET_KEY") or "livraison360-dev-secret-change-in-prod"
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024
db.init_db()


def _ensure_csrf() -> str:
    tok = session.get("csrf_token")
    if not tok:
        tok = secrets.token_urlsafe(24)
        session["csrf_token"] = tok
    return tok


def _current_user() -> Optional[Dict[str, Any]]:
    uid = session.get("user_id")
    if not uid:
        return None
    return {
        "id": int(uid),
        "username": session.get("username") or "",
        "display_name": session.get("display_name") or "",
        "role": session.get("role") or "",
        "bike_plate": session.get("bike_plate") or "",
    }


def _verify_csrf() -> bool:
    expected = session.get("csrf_token") or ""
    provided = request.headers.get("X-CSRF-Token") or request.form.get("csrf_token") or ""
    return bool(expected and provided and secrets.compare_digest(expected, provided))


@app.before_request
def security_guard() -> Any:
    path = request.path or "/"
    if path.startswith(("/static/", "/healthz", "/commander", "/suivi/", "/marchand/", "/recu/", "/api/public/", "/uploads/pod/")):
        return None
    if path in ("/login", "/logout"):
        return None
    if request.method in ("POST", "PUT", "DELETE") and path.startswith("/api/"):
        if not _current_user():
            return jsonify({"ok": False, "error": "Authentification requise."}), 401
        if not _verify_csrf():
            return jsonify({"ok": False, "error": "Jeton CSRF invalide."}), 403
    return None


@app.after_request
def add_security_headers(resp: Response) -> Response:
    resp.headers["X-Frame-Options"] = "SAMEORIGIN"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return resp


def login_required(fn: Callable) -> Callable:
    @wraps(fn)
    def wrapper(*args, **kwargs):
        u = _current_user()
        if not u:
            if request.path.startswith("/api/"):
                return jsonify({"ok": False, "error": "Authentification requise."}), 401
            return redirect(url_for("login_page"))
        return fn(*args, **kwargs)
    return wrapper


def roles_required(*roles: str) -> Callable:
    def deco(fn: Callable) -> Callable:
        @wraps(fn)
        def wrapper(*args, **kwargs):
            u = _current_user()
            if not u:
                if request.path.startswith("/api/"):
                    return jsonify({"ok": False, "error": "Authentification requise."}), 401
                return redirect(url_for("login_page"))
            if u["role"] not in roles:
                if request.path.startswith("/api/"):
                    return jsonify({"ok": False, "error": "Accès refusé pour ce rôle."}), 403
                if u["role"] == "livreur":
                    return redirect(url_for("driver_mobile_page"))
                return "Accès refusé.", 403
            return fn(*args, **kwargs)
        return wrapper
    return deco


# ==============================================================================
# HEALTH & AUTH
# ==============================================================================


@app.route("/healthz", methods=["GET"])
def healthz():
    return jsonify({"ok": True, "service": "livraison-360", "version": "1.0-phase1"})


@app.route("/login", methods=["GET", "POST"])
def login_page():
    cfg = db.get_settings()
    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""
        user = db.authenticate_user(username, password)
        if not user:
            return render_template("login.html", settings=cfg, error="Identifiant ou mot de passe incorrect."), 401
        session.clear()
        session["user_id"] = user["id"]
        session["username"] = user["username"]
        session["display_name"] = user["display_name"]
        session["role"] = user["role"]
        session["bike_plate"] = user.get("bike_plate") or ""
        _ensure_csrf()
        db.log_audit(user["username"], user["role"], "login", "Connexion plateforme")
        if user["role"] == "livreur":
            return redirect(url_for("driver_mobile_page"))
        return redirect(url_for("dashboard_page"))
    return render_template("login.html", settings=cfg, error="")


@app.route("/logout", methods=["GET"])
def logout_page():
    u = _current_user()
    if u:
        db.log_audit(u["username"], u["role"], "logout", "Déconnexion")
    session.clear()
    return redirect(url_for("login_page"))


# ==============================================================================
# PAGES WEB (PUBLIC & INTERNES)
# ==============================================================================


@app.route("/", methods=["GET"])
@login_required
def dashboard_page():
    u = _current_user()
    if u["role"] == "livreur":
        return redirect(url_for("driver_mobile_page"))
    return render_template(
        "dashboard.html",
        user=u,
        settings=db.get_settings(),
        csrf_token=_ensure_csrf(),
        zones=db.list_zones(),
        drivers=db.list_users("livreur"),
        merchants=db.list_merchants_summary(),
    )


@app.route("/livreur", methods=["GET"])
@roles_required("livreur", "patron")
def driver_mobile_page():
    u = _current_user()
    return render_template(
        "driver_mobile.html",
        user=u,
        settings=db.get_settings(),
        csrf_token=_ensure_csrf(),
    )


@app.route("/commander", methods=["GET"])
def public_order_page():
    return render_template(
        "order_public.html",
        settings=db.get_settings(),
        zones=db.list_zones(),
    )


@app.route("/suivi/<tracking_code>", methods=["GET"])
def public_track_page(tracking_code: str):
    order = db.get_order_by_code(tracking_code)
    if not order:
        return "Numéro de suivi introuvable.", 404
    return render_template("track_public.html", settings=db.get_settings(), order=order)


@app.route("/recu/<tracking_code>", methods=["GET"])
def public_receipt_page(tracking_code: str):
    order = db.get_order_by_code(tracking_code)
    if not order:
        return "Reçu introuvable.", 404
    return render_template("receipt_print.html", settings=db.get_settings(), order=order)


@app.route("/marchand/<token>", methods=["GET"])
def public_merchant_portal_page(token: str):
    data = db.get_merchant_portal(token)
    if not data:
        return "Portail marchand introuvable.", 404
    return render_template("merchant_portal.html", settings=db.get_settings(), **data)


@app.route("/uploads/pod/<path:filename>", methods=["GET"])
def serve_pod_photo(filename: str):
    safe = secure_filename(filename)
    if not safe or safe != filename:
        abort(404)
    return send_from_directory(db.UPLOAD_DIR, safe)


# ==============================================================================
# API PUBLIQUE
# ==============================================================================


@app.route("/api/public/quote-fee", methods=["GET"])
def api_public_quote_fee():
    district = (request.args.get("district") or "").strip()
    service_type = (request.args.get("service_type") or "standard").strip()
    return jsonify(db.calculate_delivery_fee(district, service_type))


@app.route("/api/public/orders", methods=["POST"])
def api_public_create_order():
    data = request.get_json(force=True, silent=True) or {}
    res = db.create_order(data, actor_username="public_web", actor_role="public")
    if not res.get("ok"):
        return jsonify(res), 400
    o = res["order"]
    base = request.host_url.rstrip("/")
    track_url = f"{base}/suivi/{o['tracking_code']}"
    return jsonify({
        "ok": True,
        "order": o,
        "track_url": track_url,
    }), 201


@app.route("/api/public/track/<tracking_code>/rate", methods=["POST"])
def api_public_rate_order(tracking_code: str):
    data = request.get_json(force=True, silent=True) or {}
    res = db.rate_order(tracking_code, data.get("rating_stars") or 0, data.get("rating_comment") or "")
    if not res.get("ok"):
        return jsonify(res), 400
    return jsonify(res)


# ==============================================================================
# API TOUR DE CONTRÔLE (PATRON & SECRÉTAIRE)
# ==============================================================================


@app.route("/api/dashboard", methods=["GET"])
@roles_required("patron", "secretaire")
def api_dashboard():
    status = (request.args.get("status") or "").strip()
    q = (request.args.get("q") or "").strip()
    drv_raw = (request.args.get("driver_id") or "").strip()
    drv_id = int(drv_raw) if drv_raw.isdigit() else None
    orders = db.list_orders(status=status, driver_id=drv_id, search=q)
    report = db.build_executive_report()
    with db.get_conn() as conn:
        expenses = [dict(r) for r in conn.execute("SELECT * FROM expenses ORDER BY id DESC LIMIT 50").fetchall()]
        payouts = [dict(r) for r in conn.execute(
            "SELECT p.*, m.name AS merchant_name FROM merchant_payouts p JOIN merchants m ON m.id = p.merchant_id ORDER BY p.id DESC LIMIT 30"
        ).fetchall()]
    return jsonify({
        "orders": orders,
        "drivers_cash": db.get_driver_cash_summary(),
        "merchants": db.list_merchants_summary(),
        "payouts": payouts,
        "expenses": expenses,
        "zones": db.list_zones(),
        "users": db.list_users(),
        "report": report,
        "settings": db.get_settings(),
    })


@app.route("/api/orders", methods=["POST"])
@roles_required("patron", "secretaire")
def api_create_order():
    u = _current_user()
    data = request.get_json(force=True, silent=True) or {}
    res = db.create_order(data, actor_username=u["username"], actor_role=u["role"])
    if not res.get("ok"):
        return jsonify(res), 400
    return jsonify(res), 201


@app.route("/api/orders/<int:oid>/assign", methods=["POST"])
@roles_required("patron", "secretaire")
def api_assign_order(oid: int):
    data = request.get_json(force=True, silent=True) or {}
    try:
        did = int(data.get("driver_id") or 0)
    except Exception:
        did = 0
    res = db.assign_order(oid, did, _current_user())
    if not res.get("ok"):
        return jsonify(res), 400
    return jsonify(res)


@app.route("/api/orders/<int:oid>/status", methods=["POST"])
@roles_required("patron", "secretaire")
def api_order_status(oid: int):
    data = request.get_json(force=True, silent=True) or {}
    res = db.update_order_status(oid, data.get("status") or "", data, _current_user(), enforce_pod=False)
    if not res.get("ok"):
        return jsonify(res), 400
    return jsonify(res)


@app.route("/api/orders/<int:oid>/resolve-alert", methods=["POST"])
@roles_required("patron", "secretaire")
def api_resolve_alert(oid: int):
    return jsonify(db.resolve_order_alert(oid, _current_user()))


# ==============================================================================
# API LIVREUR MOBILE
# ==============================================================================


@app.route("/api/driver/me", methods=["GET"])
@roles_required("livreur", "patron")
def api_driver_me():
    u = _current_user()
    target_id = u["id"]
    if u["role"] == "patron" and request.args.get("driver_id", "").isdigit():
        target_id = int(request.args["driver_id"])
    orders = db.list_orders(driver_id=target_id, limit=80)
    cash_list = db.get_driver_cash_summary(target_id)
    cash = cash_list[0] if cash_list else {}
    return jsonify({"driver": u, "cash": cash, "orders": orders})


@app.route("/api/driver/checkin", methods=["POST"])
@roles_required("livreur", "patron")
def api_driver_checkin():
    data = request.get_json(force=True, silent=True) or {}
    return jsonify(db.record_driver_checkin(_current_user(), data))


@app.route("/api/driver/orders/<int:oid>/pod", methods=["POST"])
@roles_required("livreur", "patron")
def api_driver_order_pod(oid: int):
    if request.content_type and "multipart/form-data" in request.content_type:
        payload = dict(request.form)
        f = request.files.get("photo")
        if f and f.filename:
            ext = f.filename.rsplit(".", 1)[-1].lower() if "." in f.filename else ""
            if ext not in ALLOWED_IMAGE_EXT:
                return jsonify({"ok": False, "error": "Format photo non autorisé (PNG, JPG, WEBP)."}), 400
            fname = secure_filename(f"pod_{oid}_{secrets.token_hex(4)}.{ext}")
            f.save(os.path.join(db.UPLOAD_DIR, fname))
            payload["pod_photo"] = f"/uploads/pod/{fname}"
    else:
        payload = request.get_json(force=True, silent=True) or {}

    new_status = (payload.get("status") or "livree").strip().lower()
    res = db.update_order_status(oid, new_status, payload, _current_user(), enforce_pod=(new_status == "livree"))
    if not res.get("ok"):
        return jsonify(res), 400
    return jsonify(res)


# ==============================================================================
# CAISSE COD, MARCHANDS, DÉPENSES, RAPPORTS & ADMIN
# ==============================================================================


@app.route("/api/cod/drivers", methods=["GET"])
@roles_required("patron", "secretaire")
def api_cod_drivers():
    return jsonify({"items": db.get_driver_cash_summary()})


@app.route("/api/cod/settle", methods=["POST"])
@roles_required("patron", "secretaire")
def api_cod_settle():
    data = request.get_json(force=True, silent=True) or {}
    try:
        did = int(data.get("driver_id") or 0)
    except Exception:
        did = 0
    res = db.record_driver_settlement(did, data, _current_user())
    if not res.get("ok"):
        return jsonify(res), 400
    return jsonify(res), 201


@app.route("/api/merchants", methods=["GET", "POST"])
@roles_required("patron", "secretaire")
def api_merchants():
    if request.method == "POST":
        data = request.get_json(force=True, silent=True) or {}
        res = db.create_merchant(data, _current_user())
        if not res.get("ok"):
            return jsonify(res), 400
        return jsonify(res), 201
    return jsonify({"items": db.list_merchants_summary()})


@app.route("/api/merchants/<int:mid>/payout", methods=["POST"])
@roles_required("patron", "secretaire")
def api_merchant_payout(mid: int):
    data = request.get_json(force=True, silent=True) or {}
    res = db.record_merchant_payout(mid, data, _current_user())
    if not res.get("ok"):
        return jsonify(res), 400
    return jsonify(res), 201


@app.route("/api/expenses", methods=["GET", "POST"])
@roles_required("patron", "secretaire")
def api_expenses():
    if request.method == "POST":
        data = request.get_json(force=True, silent=True) or {}
        res = db.create_expense(data, _current_user())
        if not res.get("ok"):
            return jsonify(res), 400
        return jsonify(res), 201
    with db.get_conn() as conn:
        rows = [dict(r) for r in conn.execute("SELECT * FROM expenses ORDER BY id DESC LIMIT 100").fetchall()]
    return jsonify({"items": rows})


@app.route("/api/expenses/<int:eid>/decide", methods=["POST"])
@roles_required("patron")
def api_decide_expense(eid: int):
    data = request.get_json(force=True, silent=True) or {}
    res = db.decide_expense(eid, data.get("decision") or "", _current_user())
    if not res.get("ok"):
        return jsonify(res), 400
    return jsonify(res)


@app.route("/api/report/executive", methods=["GET"])
@roles_required("patron", "secretaire")
def api_executive_report():
    rep = db.build_executive_report()
    digits = "".join(ch for ch in (rep.get("boss_whatsapp") or "") if ch.isdigit())
    rep["wa_share_url"] = f"https://wa.me/{digits}?text={urllib.parse.quote(rep['whatsapp_summary'])}" if digits else ""
    return jsonify(rep)


@app.route("/api/export/orders.xlsx", methods=["GET"])
@roles_required("patron", "secretaire")
def api_export_orders_xlsx():
    orders = db.list_orders(limit=500)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Livraisons"
    ws.append([
        "Code Suivi", "Date", "Expéditeur", "Destinataire", "Tél Destinataire",
        "Quartier Livraison", "Service", "Frais Livraison", "COD Marchand",
        "Total à Encaisser", "Mode Paiement", "Livreur", "Statut", "PIN Vérifié",
        "Note Client", "Commentaire",
    ])
    for o in orders:
        ws.append([
            o["tracking_code"], o["created_at"][:16], o["sender_name"], o["recipient_name"],
            o["recipient_phone"], o["dropoff_district"], o["service_type"],
            o["delivery_fee"], o["cod_amount"], o["total_to_collect"],
            o["payment_method"], o.get("driver_name") or "", o["status"],
            "Oui" if o.get("pod_pin_verified") else "Non",
            o.get("rating_stars") or "", o.get("rating_comment") or "",
        ])
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return send_file(
        buf,
        as_attachment=True,
        download_name=f"livraisons_{db.today_str()}.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@app.route("/api/zones", methods=["POST"])
@roles_required("patron")
def api_save_zone():
    data = request.get_json(force=True, silent=True) or {}
    res = db.save_zone(data, _current_user())
    if not res.get("ok"):
        return jsonify(res), 400
    return jsonify(res), 201


@app.route("/api/users", methods=["POST"])
@roles_required("patron")
def api_create_user():
    data = request.get_json(force=True, silent=True) or {}
    res = db.create_user(data, _current_user())
    if not res.get("ok"):
        return jsonify(res), 400
    return jsonify(res), 201


if __name__ == "__main__":
    port = int(os.environ.get("PORT") or 5060)
    app.run(host="127.0.0.1", port=port, debug=False)
