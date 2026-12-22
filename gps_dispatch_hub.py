"""TOP SERVICES — Suivi GPS Temps Réel, Google Maps / Street View, IA Attribution par Proximité & Chat Clients."""

from __future__ import annotations

import math
import sqlite3
import urllib.parse
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import db

DEFAULT_LOME_GPS: Tuple[float, float] = (6.1375, 1.2123)

LOME_DISTRICTS_GPS: Dict[str, Tuple[float, float]] = {
    "Avédji": (6.1842, 1.1872),
    "Totsi": (6.1695, 1.2015),
    "Djidjolé": (6.1765, 1.1980),
    "Tokoin": (6.1538, 1.2185),
    "Nyékonakpoè": (6.1389, 1.2045),
    "Centre-Ville / Assivito": (6.1265, 1.2148),
    "Bè": (6.1408, 1.2420),
    "Hédzranawoé": (6.1730, 1.2330),
    "Kégué": (6.1912, 1.2392),
    "Agoè": (6.2185, 1.2045),
    "Adidogomé": (6.1858, 1.1635),
    "Légbassito": (6.2475, 1.1762),
    "Baguida": (6.1620, 1.3185),
    "Djagblé": (6.2712, 1.2470),
}


def resolve_district_coords(district: str) -> Tuple[float, float]:
    d = (district or "").strip().lower()
    if not d:
        return DEFAULT_LOME_GPS
    for k, coords in LOME_DISTRICTS_GPS.items():
        if k.lower() == d:
            return coords
    for k, coords in LOME_DISTRICTS_GPS.items():
        if k.lower() in d or d in k.lower():
            return coords
    return DEFAULT_LOME_GPS


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1 = math.radians(float(lat1))
    p2 = math.radians(float(lat2))
    dp = math.radians(float(lat2) - float(lat1))
    dl = math.radians(float(lng2) - float(lng1))
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.asin(math.sqrt(min(1.0, a))), 2)


def nearest_district(lat: float, lng: float) -> str:
    best_name = "Lomé"
    best_d = 9999.0
    for name, (dlat, dlng) in LOME_DISTRICTS_GPS.items():
        d = haversine_km(lat, lng, dlat, dlng)
        if d < best_d:
            best_d = d
            best_name = name
    return best_name


def google_maps_url(lat: float, lng: float) -> str:
    return f"https://www.google.com/maps/search/?api=1&query={float(lat):.6f},{float(lng):.6f}"


def street_view_url(lat: float, lng: float) -> str:
    return f"https://www.google.com/maps/@?api=1&map_action=pano&viewpoint={float(lat):.6f},{float(lng):.6f}"


def google_directions_url(o_lat: float, o_lng: float, d_lat: float, d_lng: float) -> str:
    return (
        f"https://www.google.com/maps/dir/?api=1"
        f"&origin={float(o_lat):.6f},{float(o_lng):.6f}"
        f"&destination={float(d_lat):.6f},{float(d_lng):.6f}"
        f"&travelmode=driving"
    )


def _safe_float(val: Any) -> Optional[float]:
    if val in (None, ""):
        return None
    try:
        return float(val)
    except Exception:
        return None


def _minutes_since(iso_ts: str) -> int:
    try:
        dt = datetime.fromisoformat(iso_ts)
        return max(0, int((datetime.now() - dt).total_seconds() // 60))
    except Exception:
        return 999


def init_schema() -> None:
    with db.get_conn() as conn:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(orders)").fetchall()}
        for col in ("pickup_lat", "pickup_lng", "dropoff_lat", "dropoff_lng"):
            if col not in cols:
                conn.execute(f"ALTER TABLE orders ADD COLUMN {col} REAL")

        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS driver_locations (
                driver_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                lat REAL NOT NULL,
                lng REAL NOT NULL,
                accuracy_m REAL DEFAULT 15,
                speed_kmh REAL DEFAULT 0,
                heading REAL DEFAULT 0,
                battery_pct INTEGER DEFAULT 100,
                zone_label TEXT DEFAULT '',
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS driver_location_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                driver_id INTEGER NOT NULL,
                lat REAL NOT NULL,
                lng REAL NOT NULL,
                speed_kmh REAL DEFAULT 0,
                recorded_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS order_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
                tracking_code TEXT NOT NULL,
                sender_type TEXT NOT NULL CHECK(sender_type IN ('client', 'equipe', 'livreur', 'systeme')),
                sender_name TEXT NOT NULL,
                body TEXT NOT NULL,
                lat REAL,
                lng REAL,
                is_read INTEGER DEFAULT 0,
                created_at TEXT NOT NULL
            );
            """
        )

        # Backfill missing GPS coordinates on existing orders
        missing = conn.execute(
            "SELECT id, pickup_district, dropoff_district, pickup_lat, dropoff_lat FROM orders WHERE pickup_lat IS NULL OR dropoff_lat IS NULL"
        ).fetchall()
        for row in missing:
            plat, plng = resolve_district_coords(row["pickup_district"])
            dlat, dlng = resolve_district_coords(row["dropoff_district"])
            conn.execute(
                "UPDATE orders SET pickup_lat=?, pickup_lng=?, dropoff_lat=?, dropoff_lng=? WHERE id=?",
                (plat, plng, dlat, dlng, int(row["id"])),
            )


def seed_demo() -> None:
    try:
        with db.get_conn() as conn:
            now = db.now_iso()
            initial_positions = {
                "koffi": (6.1538, 1.2185, 28.0, 92, "Tokoin"),
                "komi": (6.1842, 1.1872, 22.0, 84, "Avédji"),
                "yao": (6.1730, 1.2330, 0.0, 76, "Hédzranawoé"),
            }
            for uname, (lat, lng, spd, bat, zlbl) in initial_positions.items():
                u = conn.execute("SELECT id FROM users WHERE username = ?", (uname,)).fetchone()
                if not u:
                    continue
                uid = int(u["id"])
                if conn.execute("SELECT driver_id FROM driver_locations WHERE driver_id = ?", (uid,)).fetchone():
                    continue
                conn.execute(
                    """
                    INSERT INTO driver_locations (driver_id, lat, lng, accuracy_m, speed_kmh, heading, battery_pct, zone_label, updated_at)
                    VALUES (?, ?, ?, 10, ?, 90, ?, ?, ?)
                    """,
                    (uid, lat, lng, spd, bat, zlbl, now),
                )
                conn.execute(
                    "INSERT INTO driver_location_history (driver_id, lat, lng, speed_kmh, recorded_at) VALUES (?, ?, ?, ?, ?)",
                    (uid, lat, lng, spd, now),
                )

            if conn.execute("SELECT COUNT(*) FROM order_messages").fetchone()[0] == 0:
                o1 = conn.execute("SELECT id, tracking_code, recipient_name FROM orders WHERE tracking_code = 'COL-DEMO-1003'").fetchone()
                if o1:
                    conn.execute(
                        "INSERT INTO order_messages (order_id, tracking_code, sender_type, sender_name, body, is_read, created_at) VALUES (?, ?, 'client', ?, ?, 0, ?)",
                        (int(o1["id"]), o1["tracking_code"], o1["recipient_name"], "Bonjour, je suis à l'accueil de l'immeuble BIA au rez-de-chaussée.", now),
                    )
                o2 = conn.execute("SELECT id, tracking_code, sender_name FROM orders WHERE tracking_code = 'COL-DEMO-1005'").fetchone()
                if o2:
                    conn.execute(
                        "INSERT INTO order_messages (order_id, tracking_code, sender_type, sender_name, body, is_read, created_at) VALUES (?, ?, 'client', ?, ?, 0, ?)",
                        (int(o2["id"]), o2["tracking_code"], o2["sender_name"], "Merci de passer récupérer le pli urgent à Bè Klikamé dès qu'un livreur est proche.", now),
                    )
    except (sqlite3.IntegrityError, sqlite3.OperationalError):
        return


# ==============================================================================
# TÉLÉMÉTRIE GPS TEMPS RÉEL
# ==============================================================================


def update_driver_location(driver_id: int, lat: Any, lng: Any, payload: Dict[str, Any], actor: Dict[str, Any]) -> Dict[str, Any]:
    lat_f = _safe_float(lat)
    lng_f = _safe_float(lng)
    if lat_f is None or lng_f is None or not (-90 <= lat_f <= 90) or not (-180 <= lng_f <= 180):
        return {"ok": False, "error": "Coordonnées GPS invalides."}
    acc = _safe_float(payload.get("accuracy_m")) or 15.0
    spd = max(0.0, _safe_float(payload.get("speed_kmh")) or 0.0)
    hdg = _safe_float(payload.get("heading")) or 0.0
    try:
        bat = max(0, min(100, int(payload.get("battery_pct") if payload.get("battery_pct") is not None else 100)))
    except Exception:
        bat = 100
    zlbl = nearest_district(lat_f, lng_f)
    now = db.now_iso()

    with db.get_conn() as conn:
        u = conn.execute("SELECT id, display_name FROM users WHERE id = ?", (int(driver_id),)).fetchone()
        if not u:
            return {"ok": False, "error": "Livreur introuvable."}
        conn.execute(
            """
            INSERT INTO driver_locations (driver_id, lat, lng, accuracy_m, speed_kmh, heading, battery_pct, zone_label, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(driver_id) DO UPDATE SET
                lat=excluded.lat, lng=excluded.lng, accuracy_m=excluded.accuracy_m,
                speed_kmh=excluded.speed_kmh, heading=excluded.heading, battery_pct=excluded.battery_pct,
                zone_label=excluded.zone_label, updated_at=excluded.updated_at
            """,
            (int(driver_id), lat_f, lng_f, acc, spd, hdg, bat, zlbl, now),
        )
        conn.execute(
            "INSERT INTO driver_location_history (driver_id, lat, lng, speed_kmh, recorded_at) VALUES (?, ?, ?, ?, ?)",
            (int(driver_id), lat_f, lng_f, spd, now),
        )
    return {
        "ok": True,
        "location": {
            "driver_id": int(driver_id),
            "lat": lat_f,
            "lng": lng_f,
            "zone_label": zlbl,
            "speed_kmh": spd,
            "updated_at": now,
            "google_maps_url": google_maps_url(lat_f, lng_f),
            "street_view_url": street_view_url(lat_f, lng_f),
        },
    }


def simulate_live_movement() -> Dict[str, Any]:
    """Déplace légèrement les livreurs vers leurs livraisons actives pour démo live."""
    moved = 0
    now = db.now_iso()
    with db.get_conn() as conn:
        drivers = conn.execute("SELECT id FROM users WHERE role = 'livreur' AND active = 1").fetchall()
        for idx, d in enumerate(drivers):
            did = int(d["id"])
            loc = conn.execute("SELECT lat, lng FROM driver_locations WHERE driver_id = ?", (did,)).fetchone()
            if not loc:
                lat, lng = DEFAULT_LOME_GPS
            else:
                lat, lng = float(loc["lat"]), float(loc["lng"])
            order = conn.execute(
                "SELECT dropoff_lat, dropoff_lng, status FROM orders WHERE driver_id = ? AND status IN ('assignee','ramassee','en_route') ORDER BY id ASC LIMIT 1",
                (did,),
            ).fetchone()
            if order and order["dropoff_lat"] is not None and order["dropoff_lng"] is not None:
                tlat, tlng = float(order["dropoff_lat"]), float(order["dropoff_lng"])
                dist = haversine_km(lat, lng, tlat, tlng)
                if dist > 0.08:
                    lat += (tlat - lat) * 0.25
                    lng += (tlng - lng) * 0.25
                    spd = 26.0
                else:
                    lat += 0.0012 * (1 if idx % 2 == 0 else -1)
                    lng += 0.0012 * (-1 if idx % 2 == 0 else 1)
                    spd = 12.0
            else:
                lat += 0.0015 * (1 if idx % 2 == 0 else -1)
                lng += 0.0010 * (1 if idx == 1 else -1)
                spd = 18.0
            zlbl = nearest_district(lat, lng)
            conn.execute(
                """
                INSERT INTO driver_locations (driver_id, lat, lng, accuracy_m, speed_kmh, heading, battery_pct, zone_label, updated_at)
                VALUES (?, ?, ?, 10, ?, 90, 88, ?, ?)
                ON CONFLICT(driver_id) DO UPDATE SET
                    lat=excluded.lat, lng=excluded.lng, speed_kmh=excluded.speed_kmh,
                    zone_label=excluded.zone_label, updated_at=excluded.updated_at
                """,
                (did, round(lat, 6), round(lng, 6), spd, zlbl, now),
            )
            conn.execute(
                "INSERT INTO driver_location_history (driver_id, lat, lng, speed_kmh, recorded_at) VALUES (?, ?, ?, ?, ?)",
                (did, round(lat, 6), round(lng, 6), spd, now),
            )
            moved += 1
    return {"ok": True, "moved": moved, "state": get_live_map_state()}


def get_live_map_state() -> Dict[str, Any]:
    with db.get_conn() as conn:
        t_str = db.today_str()
        driver_rows = conn.execute(
            """
            SELECT u.id, u.username, u.display_name, u.phone, u.bike_plate,
                   l.lat, l.lng, l.speed_kmh, l.battery_pct, l.zone_label, l.updated_at AS gps_updated_at,
                   (SELECT status FROM driver_shifts s WHERE s.driver_id = u.id AND s.shift_date = ? ORDER BY s.id DESC LIMIT 1) AS shift_status,
                   (SELECT COUNT(*) FROM orders o WHERE o.driver_id = u.id AND o.status IN ('assignee','ramassee','en_route')) AS active_orders
            FROM users u
            LEFT JOIN driver_locations l ON l.driver_id = u.id
            WHERE u.role = 'livreur' AND u.active = 1
            ORDER BY u.id ASC
            """,
            (t_str,),
        ).fetchall()

        order_rows = conn.execute(
            """
            SELECT o.*, u.display_name AS driver_name, u.phone AS driver_phone
            FROM orders o
            LEFT JOIN users u ON u.id = o.driver_id
            WHERE o.status IN ('nouvelle','assignee','ramassee','en_route','reportee')
            ORDER BY o.id DESC
            """
        ).fetchall()

    drivers: List[Dict[str, Any]] = []
    for r in driver_rows:
        d = dict(r)
        if d.get("lat") is None or d.get("lng") is None:
            d["lat"], d["lng"] = DEFAULT_LOME_GPS
            d["has_gps"] = False
            d["age_min"] = 999
        else:
            d["has_gps"] = True
            d["age_min"] = _minutes_since(d.get("gps_updated_at") or "")
        d["shift_status"] = d.get("shift_status") or "hors_service"
        d["zone_label"] = d.get("zone_label") or nearest_district(d["lat"], d["lng"])
        d["google_maps_url"] = google_maps_url(d["lat"], d["lng"])
        d["street_view_url"] = street_view_url(d["lat"], d["lng"])
        drivers.append(d)

    drv_by_id = {int(d["id"]): d for d in drivers}
    orders: List[Dict[str, Any]] = []
    unassigned_recs: List[Dict[str, Any]] = []
    for r in order_rows:
        o = db._hydrate_order(r)
        plat = o.get("pickup_lat")
        plng = o.get("pickup_lng")
        dlat = o.get("dropoff_lat")
        dlng = o.get("dropoff_lng")
        if plat is None or plng is None:
            plat, plng = resolve_district_coords(o.get("pickup_district") or "")
        if dlat is None or dlng is None:
            dlat, dlng = resolve_district_coords(o.get("dropoff_district") or "")
        o["pickup_lat"], o["pickup_lng"] = float(plat), float(plng)
        o["dropoff_lat"], o["dropoff_lng"] = float(dlat), float(dlng)
        o["google_maps_url"] = google_maps_url(dlat, dlng)
        o["street_view_url"] = street_view_url(dlat, dlng)
        o["pickup_street_view_url"] = street_view_url(plat, plng)
        o["directions_url"] = google_directions_url(plat, plng, dlat, dlng)
        if o.get("driver_id") and int(o["driver_id"]) in drv_by_id:
            dl = drv_by_id[int(o["driver_id"])]
            dist = haversine_km(dl["lat"], dl["lng"], dlat, dlng)
            o["driver_distance_km"] = dist
            o["driver_eta_min"] = max(2, round((dist / 25.0) * 60))
            o["directions_url"] = google_directions_url(dl["lat"], dl["lng"], dlat, dlng)
        orders.append(o)

    for o in orders:
        if o["status"] == "nouvelle" or not o.get("driver_id"):
            recs = _rank_drivers_in_memory(o, drivers)
            if recs:
                unassigned_recs.append({
                    "order_id": o["id"],
                    "tracking_code": o["tracking_code"],
                    "pickup_district": o["pickup_district"],
                    "dropoff_district": o["dropoff_district"],
                    "recipient_name": o["recipient_name"],
                    "best": recs[0],
                })

    return {
        "ok": True,
        "updated_at": db.now_iso(),
        "center": {"lat": DEFAULT_LOME_GPS[0], "lng": DEFAULT_LOME_GPS[1]},
        "drivers": drivers,
        "orders": orders,
        "ai_recommendations": unassigned_recs,
        "summary": {
            "online_drivers": sum(1 for d in drivers if d["shift_status"] == "en_service" or d["has_gps"]),
            "active_orders": len(orders),
            "unassigned_orders": len(unassigned_recs),
        },
    }


# ==============================================================================
# IA D'ATTRIBUTION PAR PROXIMITÉ GPS
# ==============================================================================


def _rank_drivers_in_memory(
    order: Dict[str, Any],
    drivers: List[Dict[str, Any]],
    active_counts_override: Optional[Dict[int, int]] = None,
) -> List[Dict[str, Any]]:
    tlat = float(order.get("pickup_lat") or order.get("dropoff_lat") or DEFAULT_LOME_GPS[0])
    tlng = float(order.get("pickup_lng") or order.get("dropoff_lng") or DEFAULT_LOME_GPS[1])
    dlat = float(order.get("dropoff_lat") or tlat)
    dlng = float(order.get("dropoff_lng") or tlng)

    ranked: List[Dict[str, Any]] = []
    for d in drivers:
        did = int(d["id"])
        lat = float(d.get("lat") or DEFAULT_LOME_GPS[0])
        lng = float(d.get("lng") or DEFAULT_LOME_GPS[1])
        dist = haversine_km(lat, lng, tlat, tlng)
        eta_min = max(2, round((dist / 25.0) * 60))
        load = int(active_counts_override.get(did, d.get("active_orders", 0)) if active_counts_override is not None else d.get("active_orders", 0))

        # Score IA /100
        prox_pts = max(0.0, min(50.0, 50.0 - dist * 4.5))
        load_pts = max(0.0, 25.0 - load * 7.0)
        shift_pts = 15.0 if d.get("shift_status") == "en_service" else 6.0
        rel_pts = 10.0 if d.get("has_gps", True) else 5.0
        ai_score = int(round(min(100.0, prox_pts + load_pts + shift_pts + rel_pts)))

        reason = f"À {dist:.1f} km ({eta_min} min) · {load} course(s) active(s) · {d.get('zone_label') or 'Lomé'}"
        ranked.append({
            "driver_id": did,
            "username": d.get("username") or "",
            "display_name": d.get("display_name") or "",
            "bike_plate": d.get("bike_plate") or "",
            "zone_label": d.get("zone_label") or "",
            "shift_status": d.get("shift_status") or "hors_service",
            "active_orders": load,
            "dist_km": dist,
            "eta_min": eta_min,
            "ai_score": ai_score,
            "reason": reason,
            "directions_url": google_directions_url(lat, lng, dlat, dlng),
            "street_view_url": street_view_url(lat, lng),
        })

    ranked.sort(key=lambda x: (-x["ai_score"], x["dist_km"], x["active_orders"]))
    return ranked


def recommend_drivers_for_order(order_id: int) -> Dict[str, Any]:
    state = get_live_map_state()
    with db.get_conn() as conn:
        row = conn.execute("SELECT * FROM orders WHERE id = ?", (int(order_id),)).fetchone()
    if not row:
        return {"ok": False, "error": "Commande introuvable."}
    order = dict(row)
    if order.get("pickup_lat") is None or order.get("pickup_lng") is None:
        order["pickup_lat"], order["pickup_lng"] = resolve_district_coords(order.get("pickup_district") or "")
    if order.get("dropoff_lat") is None or order.get("dropoff_lng") is None:
        order["dropoff_lat"], order["dropoff_lng"] = resolve_district_coords(order.get("dropoff_district") or "")
    recs = _rank_drivers_in_memory(order, state["drivers"])
    return {
        "ok": True,
        "order": {
            "id": order["id"],
            "tracking_code": order["tracking_code"],
            "pickup_district": order["pickup_district"],
            "dropoff_district": order["dropoff_district"],
            "recipient_name": order["recipient_name"],
            "dropoff_lat": order["dropoff_lat"],
            "dropoff_lng": order["dropoff_lng"],
            "street_view_url": street_view_url(order["dropoff_lat"], order["dropoff_lng"]),
        },
        "recommendations": recs,
    }


def ai_auto_assign(order_id: Optional[int], actor: Dict[str, Any]) -> Dict[str, Any]:
    state = get_live_map_state()
    drivers = state["drivers"]
    if not drivers:
        return {"ok": False, "error": "Aucun livreur actif disponible."}

    load_map = {int(d["id"]): int(d.get("active_orders") or 0) for d in drivers}
    targets: List[Dict[str, Any]] = []
    if order_id:
        with db.get_conn() as conn:
            r = conn.execute("SELECT * FROM orders WHERE id = ?", (int(order_id),)).fetchone()
        if not r:
            return {"ok": False, "error": "Commande introuvable."}
        o = dict(r)
        if o.get("pickup_lat") is None:
            o["pickup_lat"], o["pickup_lng"] = resolve_district_coords(o.get("pickup_district") or "")
        if o.get("dropoff_lat") is None:
            o["dropoff_lat"], o["dropoff_lng"] = resolve_district_coords(o.get("dropoff_district") or "")
        targets = [o]
    else:
        targets = [o for o in state["orders"] if o["status"] == "nouvelle" or not o.get("driver_id")]

    assigned: List[Dict[str, Any]] = []
    for o in targets:
        recs = _rank_drivers_in_memory(o, drivers, active_counts_override=load_map)
        if not recs:
            continue
        best = recs[0]
        res = db.assign_order(int(o["id"]), int(best["driver_id"]), actor)
        if res.get("ok"):
            load_map[int(best["driver_id"])] = load_map.get(int(best["driver_id"]), 0) + 1
            assigned.append({
                "order_id": o["id"],
                "tracking_code": o["tracking_code"],
                "driver_id": best["driver_id"],
                "driver_name": best["display_name"],
                "dist_km": best["dist_km"],
                "eta_min": best["eta_min"],
                "ai_score": best["ai_score"],
            })

    if assigned:
        db.log_audit(actor["username"], actor["role"], "ai_auto_assign", f"IA proximité : {len(assigned)} colis attribué(s)")
    return {"ok": True, "assigned_count": len(assigned), "assignments": assigned}


# ==============================================================================
# BOÎTE UNIFIÉE COMMANDES CLIENTS & CHAT BIDIRECTIONNEL
# ==============================================================================


def list_order_messages(tracking_code: str, mark_read: bool = False) -> Dict[str, Any]:
    tc = (tracking_code or "").strip().upper()
    with db.get_conn() as conn:
        o = conn.execute("SELECT id, tracking_code FROM orders WHERE UPPER(tracking_code) = ?", (tc,)).fetchone()
        if not o:
            return {"ok": False, "error": "Commande introuvable."}
        if mark_read:
            conn.execute(
                "UPDATE order_messages SET is_read = 1 WHERE order_id = ? AND sender_type = 'client'",
                (int(o["id"]),),
            )
        rows = [dict(r) for r in conn.execute(
            "SELECT * FROM order_messages WHERE order_id = ? ORDER BY id ASC",
            (int(o["id"]),),
        ).fetchall()]
    for r in rows:
        if r.get("lat") is not None and r.get("lng") is not None:
            r["google_maps_url"] = google_maps_url(r["lat"], r["lng"])
            r["street_view_url"] = street_view_url(r["lat"], r["lng"])
    return {"ok": True, "tracking_code": o["tracking_code"], "messages": rows}


def post_order_message(
    tracking_code: str,
    sender_type: str,
    sender_name: str,
    body: str,
    lat: Any = None,
    lng: Any = None,
) -> Dict[str, Any]:
    tc = (tracking_code or "").strip().upper()
    txt = (body or "").strip()
    lat_f = _safe_float(lat)
    lng_f = _safe_float(lng)
    if not txt and lat_f is None:
        return {"ok": False, "error": "Message vide."}
    if not txt and lat_f is not None:
        txt = f"📍 Position GPS partagée ({lat_f:.5f}, {lng_f:.5f})"
    st = sender_type if sender_type in ("client", "equipe", "livreur", "systeme") else "client"
    now = db.now_iso()

    with db.get_conn() as conn:
        o = conn.execute("SELECT id, tracking_code FROM orders WHERE UPPER(tracking_code) = ?", (tc,)).fetchone()
        if not o:
            return {"ok": False, "error": "Commande introuvable."}
        oid = int(o["id"])
        is_read = 0 if st == "client" else 1
        cur = conn.execute(
            """
            INSERT INTO order_messages (order_id, tracking_code, sender_type, sender_name, body, lat, lng, is_read, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (oid, o["tracking_code"], st, (sender_name or st)[:80], txt[:1000], lat_f, lng_f, is_read, now),
        )
        # If client shares exact GPS pin, update parcel dropoff coordinates!
        if st == "client" and lat_f is not None and lng_f is not None:
            conn.execute(
                "UPDATE orders SET dropoff_lat=?, dropoff_lng=?, updated_at=? WHERE id=?",
                (lat_f, lng_f, now, oid),
            )
        msg = dict(conn.execute("SELECT * FROM order_messages WHERE id = ?", (int(cur.lastrowid),)).fetchone())
    if msg.get("lat") is not None and msg.get("lng") is not None:
        msg["google_maps_url"] = google_maps_url(msg["lat"], msg["lng"])
        msg["street_view_url"] = street_view_url(msg["lat"], msg["lng"])
    return {"ok": True, "message": msg}


def list_client_orders_hub(source_filter: str = "", search: str = "") -> Dict[str, Any]:
    q = (search or "").strip().lower()
    sf = (source_filter or "").strip().lower()

    with db.get_conn() as conn:
        order_rows = conn.execute(
            """
            SELECT o.*, u.display_name AS driver_name,
                   (SELECT COUNT(*) FROM order_messages m WHERE m.order_id = o.id AND m.sender_type = 'client' AND m.is_read = 0) AS unread_count,
                   (SELECT body FROM order_messages m WHERE m.order_id = o.id ORDER BY m.id DESC LIMIT 1) AS last_message
            FROM orders o
            LEFT JOIN users u ON u.id = o.driver_id
            ORDER BY unread_count DESC, o.id DESC
            LIMIT 100
            """
        ).fetchall()
        service_rows = []
        try:
            service_rows = [dict(r) for r in conn.execute(
                "SELECT id, title, contact_name, contact_phone, service_pole, amount, stage, notes, created_at FROM deals ORDER BY id DESC LIMIT 40"
            ).fetchall()]
        except sqlite3.OperationalError:
            service_rows = []

    orders: List[Dict[str, Any]] = []
    unread_total = 0
    for r in order_rows:
        o = db._hydrate_order(r)
        o["unread_count"] = int(r["unread_count"] or 0)
        o["last_message"] = r["last_message"] or ""
        unread_total += o["unread_count"]
        dlat = o.get("dropoff_lat")
        dlng = o.get("dropoff_lng")
        if dlat is None or dlng is None:
            dlat, dlng = resolve_district_coords(o.get("dropoff_district") or "")
        o["dropoff_lat"], o["dropoff_lng"] = float(dlat), float(dlng)
        o["google_maps_url"] = google_maps_url(dlat, dlng)
        o["street_view_url"] = street_view_url(dlat, dlng)
        o["is_client_web"] = (o.get("created_by") == "public_web")
        ph = "".join(ch for ch in (o.get("recipient_phone") or "") if ch.isdigit())
        o["wa_url"] = f"https://wa.me/{ph}?text={urllib.parse.quote('Bonjour ' + o['recipient_name'] + ', concernant votre colis ' + o['tracking_code'])}" if ph else ""

        if sf == "web" and not o["is_client_web"]:
            continue
        if sf == "unread" and o["unread_count"] == 0:
            continue
        if q:
            hay = f"{o['tracking_code']} {o['sender_name']} {o['recipient_name']} {o['dropoff_district']} {o['last_message']}".lower()
            if q not in hay:
                continue
        orders.append(o)

    services: List[Dict[str, Any]] = []
    for s in service_rows:
        ph = "".join(ch for ch in (s.get("contact_phone") or "") if ch.isdigit())
        s["wa_url"] = f"https://wa.me/{ph}?text={urllib.parse.quote('Bonjour ' + (s.get('contact_name') or '') + ', concernant votre demande ' + s['title'])}" if ph else ""
        if q and q not in f"{s['title']} {s['contact_name']} {s['service_pole']}".lower():
            continue
        services.append(s)

    return {
        "ok": True,
        "unread_total": unread_total,
        "orders": orders if sf != "services" else [],
        "service_requests": services if sf in ("", "services") else [],
    }


def get_public_tracking_live(tracking_code: str) -> Optional[Dict[str, Any]]:
    tc = (tracking_code or "").strip().upper()
    with db.get_conn() as conn:
        o = conn.execute(
            """
            SELECT o.*, u.display_name AS driver_name, u.phone AS driver_phone, u.bike_plate AS driver_bike,
                   l.lat AS driver_lat, l.lng AS driver_lng, l.speed_kmh AS driver_speed,
                   l.zone_label AS driver_zone, l.updated_at AS driver_gps_at
            FROM orders o
            LEFT JOIN users u ON u.id = o.driver_id
            LEFT JOIN driver_locations l ON l.driver_id = o.driver_id
            WHERE UPPER(o.tracking_code) = ?
            """,
            (tc,),
        ).fetchone()
    if not o:
        return None
    d = dict(o)
    dlat = d.get("dropoff_lat")
    dlng = d.get("dropoff_lng")
    if dlat is None or dlng is None:
        dlat, dlng = resolve_district_coords(d.get("dropoff_district") or "")
    plat = d.get("pickup_lat")
    plng = d.get("pickup_lng")
    if plat is None or plng is None:
        plat, plng = resolve_district_coords(d.get("pickup_district") or "")

    driver_live = None
    if d.get("driver_lat") is not None and d.get("driver_lng") is not None and d.get("status") in ("assignee", "ramassee", "en_route"):
        dist = haversine_km(d["driver_lat"], d["driver_lng"], dlat, dlng)
        driver_live = {
            "name": d.get("driver_name") or "",
            "bike_plate": d.get("driver_bike") or "",
            "lat": float(d["driver_lat"]),
            "lng": float(d["driver_lng"]),
            "speed_kmh": float(d.get("driver_speed") or 0),
            "zone_label": d.get("driver_zone") or "",
            "updated_at": d.get("driver_gps_at") or "",
            "distance_km": dist,
            "eta_min": max(2, round((dist / 25.0) * 60)),
        }

    msgs = list_order_messages(tc, mark_read=False).get("messages", [])
    return {
        "ok": True,
        "tracking_code": d["tracking_code"],
        "status": d["status"],
        "status_label": db.ORDER_STATUSES.get(d["status"], d["status"]),
        "pickup": {"district": d["pickup_district"], "lat": float(plat), "lng": float(plng)},
        "dropoff": {
            "district": d["dropoff_district"],
            "address": d["dropoff_address"],
            "lat": float(dlat),
            "lng": float(dlng),
            "google_maps_url": google_maps_url(dlat, dlng),
            "street_view_url": street_view_url(dlat, dlng),
        },
        "driver": driver_live,
        "messages": msgs,
    }
