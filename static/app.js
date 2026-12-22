const CSRF = document.body.dataset.csrf || "";
const ROLE = document.body.dataset.role || "";
let _dash = null;

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s || "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmtF = (n) => `${Math.round(Number(n || 0)).toLocaleString("fr-FR")} F`;

function toast(msg, isErr = false) {
  const el = $("toastBox");
  if (!el) return;
  el.textContent = msg;
  el.className = "toast" + (isErr ? " err" : "");
  setTimeout(() => el.classList.add("hidden"), 3400);
}

async function api(url, opts = {}) {
  const headers = Object.assign({ "X-CSRF-Token": CSRF }, opts.headers || {});
  if (opts.body && !(opts.body instanceof FormData) && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  const res = await fetch(url, Object.assign({}, opts, { headers }));
  const data = await res.json().catch(() => ({}));
  if (!res.ok || data.ok === false) throw new Error(data.error || `Erreur HTTP ${res.status}`);
  return data;
}

const TITLES = {
  dispatch: "📡 Tour de Contrôle & Dispatch Live",
  cod: "💰 Caisse COD Livreurs (Anti-Fraude)",
  merchants: "🛍️ Comptes Marchands & Reversements COD",
  expenses: "⛽ Dépenses, Carburant & Approbations SOP",
  report: "📊 Rapport Patron 19h30 & Journal d'Audit",
  admin: "⚙️ Grille Tarifaire Zones & Équipe",
};

document.querySelectorAll(".nav-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    const t = btn.dataset.tab;
    document.querySelectorAll(".nav-btn").forEach((b) => b.classList.toggle("active", b === btn));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === `tab-${t}`));
    if ($("pageTitle")) $("pageTitle").textContent = TITLES[t] || "";
  });
});

function closeOrderModal() { $("orderModal")?.classList.add("hidden"); }
$("openNewOrderBtn")?.addEventListener("click", () => $("orderModal")?.classList.remove("hidden"));

async function loadDashboard() {
  const st = $("fltStatus")?.value || "";
  const q = ($("fltSearch")?.value || "").trim();
  const params = new URLSearchParams();
  if (st) params.set("status", st);
  if (q) params.set("q", q);
  try {
    const d = await api(`/api/dashboard?${params.toString()}`);
    _dash = d;
    const k = d.report?.kpis || {};
    $("kpiInProg").textContent = String(k.in_progress_count ?? 0);
    $("kpiDeliveredSub").textContent = `${k.delivered_count ?? 0} livrée(s)`;
    $("kpiSuccess").textContent = `${k.success_rate ?? 100} %`;
    $("kpiAvgRating").textContent = k.avg_rating ? `Note ★ ${k.avg_rating}/5` : "Note ★ —";
    $("kpiRevFees").textContent = fmtF(k.revenue_fees);
    $("kpiNetSub").textContent = `Bénéfice net : ${fmtF(k.net_profit)}`;
    $("kpiCodTot").textContent = fmtF(k.cod_collected);
    $("kpiDriverDue").textContent = fmtF(k.total_driver_cash_due);
    $("kpiAlerts").textContent = String((k.open_rating_alerts_count || 0) + (k.pending_expenses_count || 0));
    $("kpiPendExpSub").textContent = `${k.pending_expenses_count || 0} dépense(s) en attente`;

    renderOrders(d.orders || [], d.users || []);
    renderCod(d.drivers_cash || [], d.report?.settlements || []);
    renderMerchants(d.merchants || [], d.payouts || []);
    renderExpenses(d.expenses || []);
    renderReport(d.report || {});
    if (ROLE === "patron") renderAdmin(d.zones || [], d.users || []);
  } catch (e) {
    toast(e.message, true);
  }
}

function renderOrders(orders, users) {
  const tbody = $("ordersTbody");
  if (!tbody) return;
  const drivers = users.filter((u) => u.role === "livreur" && u.active);
  if (!orders.length) {
    tbody.innerHTML = '<tr><td colspan="7" class="empty">Aucune commande trouvée.</td></tr>';
    return;
  }
  tbody.innerHTML = orders.map((o) => {
    const ph = (o.recipient_phone || "").replace(/\D/g, "");
    const trackUrl = `${window.location.origin}/suivi/${o.tracking_code}`;
    const waMsg = `Bonjour ${o.recipient_name}, suivi de votre colis ${o.tracking_code} (${o.status_label}) : ${trackUrl} — Code PIN de réception : ${o.delivery_pin}`;
    const waHref = ph ? `https://wa.me/${ph}?text=${encodeURIComponent(waMsg)}` : `https://wa.me/?text=${encodeURIComponent(waMsg)}`;
    const drvOpts = `<option value="">— Assigner —</option>` + drivers.map((dr) => `<option value="${dr.id}" ${Number(o.driver_id) === Number(dr.id) ? "selected" : ""}>${esc(dr.display_name)}</option>`).join("");
    return `
      <tr class="${o.sla_alert ? "sla-row" : ""}">
        <td>
          <strong><code>${esc(o.tracking_code)}</code></strong>
          ${o.sla_alert ? '<span class="badge b-bad">SLA!</span>' : ""}
          <div class="muted">PIN : <strong>${esc(o.delivery_pin)}</strong> · ${o.age_min} min</div>
        </td>
        <td>
          <div><strong>${esc(o.sender_name)}</strong> → ${esc(o.recipient_name)}</div>
          <div class="muted">${esc(o.package_desc)}</div>
        </td>
        <td>
          <strong>${esc(o.dropoff_district)}</strong>
          <div class="muted">${esc(o.service_type)} · ${esc(o.dropoff_address || "")}</div>
        </td>
        <td>
          <div>Frais : <strong>${fmtF(o.delivery_fee)}</strong></div>
          <div class="muted">COD : ${fmtF(o.cod_amount)} (${esc(o.payment_method)})</div>
        </td>
        <td>
          <select class="select" style="padding:5px 7px;font-size:12px;" data-assign="${o.id}">${drvOpts}</select>
        </td>
        <td>
          <span class="badge b-${esc(o.status)}">${esc(o.status_label)}</span>
          ${o.rating_stars ? `<div class="muted">${"★".repeat(o.rating_stars)}</div>` : ""}
        </td>
        <td style="white-space:nowrap;">
          <a href="${waHref}" target="_blank" class="btn btn-wa btn-sm" title="WhatsApp client">💬</a>
          <a href="/suivi/${encodeURIComponent(o.tracking_code)}" target="_blank" class="btn btn-light btn-sm" title="Suivi">🔍</a>
          <a href="/recu/${encodeURIComponent(o.tracking_code)}" target="_blank" class="btn btn-light btn-sm" title="Reçu PDF">🧾</a>
        </td>
      </tr>`;
  }).join("");

  tbody.querySelectorAll("[data-assign]").forEach((sel) => {
    sel.addEventListener("change", async () => {
      if (!sel.value) return;
      try {
        await api(`/api/orders/${sel.dataset.assign}/assign`, { method: "POST", body: JSON.stringify({ driver_id: Number(sel.value) }) });
        toast("Course assignée au livreur !");
        loadDashboard();
      } catch (e) { toast(e.message, true); }
    });
  });
}

function renderCod(driversCash, settlements) {
  $("codTbody").innerHTML = driversCash.length ? driversCash.map((c) => `
    <tr>
      <td><strong>${esc(c.display_name)}</strong><div class="muted">${esc(c.bike_plate || "")} · ${esc(c.phone)}</div></td>
      <td><span class="badge ${c.shift_status === "en_service" ? "b-ok" : ""}">${esc(c.shift_status)}</span></td>
      <td>${c.active_orders}</td>
      <td>${fmtF(c.expected_cash)}</td>
      <td>${fmtF(c.expected_mobile)}</td>
      <td><strong style="color:#d97706;">${fmtF(c.total_expected)}</strong><div class="muted">${c.unsettled_count} colis</div></td>
      <td><strong style="color:#059669;">${fmtF(c.commission_earned)}</strong></td>
      <td>
        ${c.unsettled_count > 0
          ? `<button type="button" class="btn btn-ok btn-sm" onclick="openSettle(${c.driver_id})">💰 Clôturer</button>`
          : '<span class="muted">Soldé ✓</span>'}
      </td>
    </tr>`).join("") : '<tr><td colspan="8" class="empty">Aucun livreur.</td></tr>';

  $("settlementsTbody").innerHTML = settlements.length ? settlements.map((s) => `
    <tr>
      <td><code>${esc(s.settlement_code)}</code></td>
      <td class="muted">${esc((s.created_at || "").slice(0, 16).replace("T", " "))}</td>
      <td>${esc(s.driver_name)}</td>
      <td>${fmtF(Number(s.expected_cash) + Number(s.expected_mobile))}</td>
      <td><strong>${fmtF(s.amount_received)}</strong></td>
      <td><span class="badge ${Number(s.variance) === 0 ? "b-ok" : "b-bad"}">${fmtF(s.variance)}</span></td>
      <td>${esc(s.validated_by)}</td>
    </tr>`).join("") : '<tr><td colspan="7" class="empty">Aucune clôture enregistrée.</td></tr>';
}

window.openSettle = (driverId) => {
  const c = (_dash?.drivers_cash || []).find((x) => Number(x.driver_id) === Number(driverId));
  if (!c) return;
  $("stDriverId").value = driverId;
  $("stAmount").value = Math.round(c.total_expected);
  $("settleInfo").innerHTML = `<strong>${esc(c.display_name)}</strong> · ${c.unsettled_count} colis livrés non soldés.<br />Attendu Cash : <strong>${fmtF(c.expected_cash)}</strong> · Mobile : <strong>${fmtF(c.expected_mobile)}</strong> · Total : <strong>${fmtF(c.total_expected)}</strong>`;
  $("settleModal").classList.remove("hidden");
};

$("settleForm")?.addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const r = await api("/api/cod/settle", {
      method: "POST",
      body: JSON.stringify({
        driver_id: Number($("stDriverId").value),
        amount_received: Number($("stAmount").value),
        payment_method: $("stMethod").value,
        payment_ref: $("stRef").value.trim(),
        notes: $("stNotes").value.trim(),
      }),
    });
    $("settleModal").classList.add("hidden");
    toast(r.variance_alert ? `⚠️ Clôture enregistrée avec ÉCART de ${fmtF(r.variance)} (notifié dans l'audit)` : `✅ Caisse clôturée sans écart (${r.settlement_code}) !`, r.variance_alert);
    loadDashboard();
  } catch (err) { toast(err.message, true); }
});

function renderMerchants(merchants, payouts) {
  $("merchantsTbody").innerHTML = merchants.length ? merchants.map((m) => `
    <tr>
      <td><strong>${esc(m.name)}</strong><div class="muted">${esc(m.contact_name)} · ${esc(m.phone)}</div></td>
      <td>${m.total_orders} total · <strong>${m.pending_orders_count} à solder</strong></td>
      <td>${fmtF(m.gross_cod_due)}</td>
      <td>${fmtF(m.fees_deducted)}</td>
      <td><strong style="color:#006e89;">${fmtF(m.net_payout_due)}</strong></td>
      <td><a href="/marchand/${encodeURIComponent(m.token)}" target="_blank" class="btn btn-light btn-sm">🔗 Ouvrir</a></td>
      <td>
        ${m.net_payout_due > 0
          ? `<button type="button" class="btn btn-primary btn-sm" onclick="payMerchant(${m.id}, '${esc(m.name)}', ${m.net_payout_due})">💸 Reverser</button>`
          : '<span class="muted">À jour ✓</span>'}
      </td>
    </tr>`).join("") : '<tr><td colspan="7" class="empty">Aucun marchand.</td></tr>';

  $("payoutsTbody").innerHTML = payouts.length ? payouts.map((p) => `
    <tr>
      <td><code>${esc(p.payout_code)}</code></td>
      <td><strong>${esc(p.merchant_name)}</strong></td>
      <td>${p.orders_count}</td>
      <td>${fmtF(p.gross_cod)}</td>
      <td>${fmtF(p.delivery_fees_deducted)}</td>
      <td><strong style="color:#059669;">${fmtF(p.net_payout)}</strong></td>
      <td>${esc(p.payment_method)} ${esc(p.payment_ref || "")}</td>
    </tr>`).join("") : '<tr><td colspan="7" class="empty">Aucun reversement effectué.</td></tr>';
}

window.payMerchant = async (id, name, amt) => {
  const ref = prompt(`Référence TMoney / Flooz / Cash pour reverser ${fmtF(amt)} à ${name} :`, "TM-REV-");
  if (ref === null) return;
  try {
    const r = await api(`/api/merchants/${id}/payout`, {
      method: "POST", body: JSON.stringify({ payment_method: "tmoney", payment_ref: ref }),
    });
    toast(`✅ Bordereau ${r.payout_code} validé : ${fmtF(r.net_payout)} reversés !`);
    loadDashboard();
  } catch (e) { toast(e.message, true); }
};

function renderExpenses(exps) {
  $("expensesTbody").innerHTML = exps.length ? exps.map((e) => {
    const bCls = e.status === "pending" ? "b-warn" : (e.status === "rejected" ? "b-bad" : "b-ok");
    const acts = (ROLE === "patron" && e.status === "pending")
      ? `<button class="btn btn-ok btn-sm" onclick="decideExp(${e.id},'approved')">✓</button> <button class="btn btn-danger btn-sm" onclick="decideExp(${e.id},'rejected')">✕</button>`
      : `<span class="muted">${esc(e.decided_by || "—")}</span>`;
    return `
      <tr>
        <td class="muted">${esc((e.created_at || "").slice(0, 16).replace("T", " "))}</td>
        <td><span class="badge">${esc(e.category)}</span></td>
        <td><strong>${esc(e.title)}</strong><div class="muted">${esc(e.bike_plate || "")}</div></td>
        <td><strong>${fmtF(e.amount)}</strong></td>
        <td>${esc(e.requested_by)}</td>
        <td><span class="badge ${bCls}">${esc(e.status)}</span></td>
        <td>${acts}</td>
      </tr>`;
  }).join("") : '<tr><td colspan="7" class="empty">Aucune dépense enregistrée.</td></tr>';
}

window.decideExp = async (id, decision) => {
  try {
    await api(`/api/expenses/${id}/decide`, { method: "POST", body: JSON.stringify({ decision }) });
    toast(decision === "approved" ? "Dépense approuvée." : "Dépense refusée.");
    loadDashboard();
  } catch (e) { toast(e.message, true); }
};

function renderReport(rep) {
  $("bossWaPreview").textContent = rep.whatsapp_summary || "";
  const digits = (rep.boss_whatsapp || "").replace(/\D/g, "");
  if (digits) $("sendBossWaBtn").href = `https://wa.me/${digits}?text=${encodeURIComponent(rep.whatsapp_summary || "")}`;

  const alerts = rep.open_rating_alerts || [];
  $("alertsList").innerHTML = alerts.length ? alerts.map((a) => `
    <div style="background:#fef2f2;border:1px solid #fecaca;border-radius:10px;padding:10px 12px;margin-bottom:8px;display:flex;justify-content:space-between;gap:10px;align-items:center;">
      <div>
        <strong><code>${esc(a.tracking_code)}</code> · ${"★".repeat(a.rating_stars)}</strong>
        <div class="muted">${esc(a.recipient_name)} : ${esc(a.rating_comment || "")}</div>
      </div>
      <button class="btn btn-ok btn-sm" onclick="resolveAlert(${a.id})">✓ Traiter</button>
    </div>`).join("") : '<div class="empty">Aucune alerte avis client ouverte 🎉</div>';

  const logs = rep.audit_logs || [];
  $("auditTbody").innerHTML = logs.map((l) => `
    <tr>
      <td class="muted">${esc((l.created_at || "").slice(0, 16).replace("T", " "))}</td>
      <td><strong>${esc(l.actor_username)}</strong></td>
      <td><span class="badge">${esc(l.actor_role)}</span></td>
      <td><code>${esc(l.action)}</code></td>
      <td class="muted">${esc(l.details)}</td>
    </tr>`).join("");
}

window.resolveAlert = async (oid) => {
  await api(`/api/orders/${oid}/resolve-alert`, { method: "POST" });
  toast("Alerte marquée comme traitée.");
  loadDashboard();
};

function renderAdmin(zones, users) {
  if ($("zonesTbody")) {
    $("zonesTbody").innerHTML = zones.map((z) => `<tr><td><strong>${esc(z.district)}</strong></td><td>${esc(z.zone_code)}</td><td>${fmtF(z.base_fee)}</td><td>+${fmtF(z.express_extra)}</td></tr>`).join("");
  }
  if ($("usersTbody")) {
    $("usersTbody").innerHTML = users.map((u) => `<tr><td><strong>${esc(u.display_name)}</strong><div class="muted">${esc(u.username)}</div></td><td><span class="badge">${esc(u.role)}</span></td><td>${esc(u.bike_plate || "—")}</td><td>${u.commission_pct}%</td></tr>`).join("");
  }
}

$("newOrderForm")?.addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const r = await api("/api/orders", {
      method: "POST",
      body: JSON.stringify({
        sender_name: $("noSender").value.trim(),
        sender_phone: $("noSenderPh").value.trim(),
        recipient_name: $("noRecip").value.trim(),
        recipient_phone: $("noRecipPh").value.trim(),
        pickup_district: $("noPickup").value,
        dropoff_district: $("noDropoff").value,
        dropoff_address: $("noAddr").value.trim(),
        service_type: $("noService").value,
        cod_amount: Number($("noCod").value || 0),
        fee_payer: $("noPayer").value,
        payment_method: $("noPayMethod").value,
        driver_id: $("noDriver").value || null,
        package_desc: $("noDesc").value.trim(),
      }),
    });
    closeOrderModal();
    $("newOrderForm").reset();
    toast(`✅ Commande ${r.order.tracking_code} créée (PIN : ${r.order.delivery_pin}) !`);
    loadDashboard();
  } catch (err) { toast(err.message, true); }
});

$("merchantForm")?.addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const r = await api("/api/merchants", {
      method: "POST",
      body: JSON.stringify({ name: $("mcName").value, contact_name: $("mcContact").value, phone: $("mcPhone").value, address: $("mcAddr").value }),
    });
    $("merchantForm").reset();
    toast(`Marchand créé ! Portail privé : /marchand/${r.token}`);
    loadDashboard();
  } catch (err) { toast(err.message, true); }
});

$("expForm")?.addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const r = await api("/api/expenses", {
      method: "POST",
      body: JSON.stringify({ category: $("exCat").value, title: $("exTitle").value, amount: Number($("exAmount").value), bike_plate: $("exPlate").value }),
    });
    $("expForm").reset();
    toast(r.status === "pending" ? "⏳ Soumise à la validation du Patron (> seuil SOP)." : "✅ Dépense enregistrée & validée !");
    loadDashboard();
  } catch (err) { toast(err.message, true); }
});

$("zoneForm")?.addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await api("/api/zones", { method: "POST", body: JSON.stringify({ district: $("znDist").value, zone_code: $("znCode").value, base_fee: Number($("znFee").value) }) });
    $("zoneForm").reset();
    toast("Tarif quartier enregistré !");
    loadDashboard();
  } catch (err) { toast(err.message, true); }
});

$("userForm")?.addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await api("/api/users", { method: "POST", body: JSON.stringify({ username: $("usUsername").value, display_name: $("usName").value, role: $("usRole").value, phone: $("usPhone").value, bike_plate: $("usPlate").value, password: $("usPass").value }) });
    $("userForm").reset();
    toast("Membre ajouté à l'équipe !");
    loadDashboard();
  } catch (err) { toast(err.message, true); }
});

$("refreshBtn")?.addEventListener("click", loadDashboard);
$("fltStatus")?.addEventListener("change", loadDashboard);
$("fltSearch")?.addEventListener("input", () => {
  clearTimeout(window._l360T);
  window._l360T = setTimeout(loadDashboard, 220);
});

loadDashboard();
