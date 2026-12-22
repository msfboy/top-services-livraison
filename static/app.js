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
  crm: "👥 CRM Contacts (WhatsApp & Email séparés)",
  deals: "📈 Pipeline Commercial Kanban",
  catalog: "🗂️ Catalogue des 8 Services TOP SERVICES",
  quotes: "📄 Devis Officiels & Acceptation en Ligne",
  bookings: "📅 Rendez-vous & Visites Terrain",
  campaigns: "📣 Campagnes WhatsApp / Email & Relances",
  ambassadors: "🤝 Ambassadeurs, Pages Perso & Commissions",
  reviews: "⭐ Avis Clients & Score NPS",
  pilotage: "🧠 Pilotage Direction, Objectifs & Copilote IA",
  "team-ops": "✅ Plan Matin, Rapports Soir & SOPs",
  expenses: "⛽ Dépenses, Carburant & Approbations SOP",
  report: "📊 Rapport Patron 19h30 & Journal d'Audit",
  admin: "⚙️ Configuration, Tarifs, Équipe & SMTP",
};

document.querySelectorAll(".nav-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    const t = btn.dataset.tab;
    document.querySelectorAll(".nav-btn").forEach((b) => b.classList.toggle("active", b === btn));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === `tab-${t}`));
    if ($("pageTitle")) $("pageTitle").textContent = TITLES[t] || "";
    onTabActivated(t);
  });
});

function onTabActivated(t) {
  if (t === "crm") loadCrm();
  else if (t === "deals") loadDeals();
  else if (t === "catalog") loadCatalog();
  else if (t === "quotes") loadQuotes();
  else if (t === "bookings") loadBookings();
  else if (t === "campaigns") loadCampaigns();
  else if (t === "ambassadors") loadAmbassadors();
  else if (t === "reviews") loadReviews();
  else if (t === "pilotage") loadPilotage();
  else if (t === "team-ops") loadTeamOps();
  else if (t === "admin" && ROLE === "patron") loadSmtpSettings();
}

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

// ==============================================================================
// SUITE 360° — CRM, PIPELINE, CATALOGUE, DEVIS, RDV, CAMPAGNES, ÉQUIPE & IA
// ==============================================================================

let _crmChannel = "";

window.toggleCsvBox = () => $("csvImportBox")?.classList.toggle("hidden");
window.openContactModal = () => $("contactModal")?.classList.remove("hidden");
window.openDealModal = () => $("dealModal")?.classList.remove("hidden");
window.openQuoteModal = () => $("quoteModal")?.classList.remove("hidden");
$("openNewQuoteBtn")?.addEventListener("click", () => $("quoteModal")?.classList.remove("hidden"));

document.querySelectorAll("#crmChannelTabs .ch-pill").forEach((btn) => {
  btn.addEventListener("click", () => {
    _crmChannel = btn.dataset.ch || "";
    document.querySelectorAll("#crmChannelTabs .ch-pill").forEach((b) => b.classList.toggle("active", b === btn));
    loadCrm();
  });
});

async function loadCrm() {
  const seg = $("crmSegFlt")?.value || "";
  const q = ($("crmSearch")?.value || "").trim();
  const p = new URLSearchParams();
  if (_crmChannel) p.set("channel", _crmChannel);
  if (seg) p.set("segment", seg);
  if (q) p.set("q", q);
  try {
    const d = await api(`/api/crm/contacts?${p.toString()}`);
    const c = d.counts || {};
    $("crmCntAll").textContent = c.total ?? 0;
    $("crmCntWa").textContent = c.whatsapp ?? 0;
    $("crmCntEm").textContent = c.email ?? 0;
    $("crmCntBoth").textContent = c.both ?? 0;
    const tagSel = $("cpTag");
    if (tagSel && Array.isArray(c.all_tags)) {
      const cur = tagSel.value;
      tagSel.innerHTML = `<option value="">Tous tags</option>` + c.all_tags.map((t) => `<option value="${esc(t)}">${esc(t)}</option>`).join("");
      tagSel.value = cur;
    }
    const items = d.items || [];
    $("crmTbody").innerHTML = items.length ? items.map((x) => {
      const phD = (x.phone || "").replace(/\D/g, "");
      return `
        <tr>
          <td><strong>${esc(x.full_name)}</strong><div class="muted">${esc(x.company || "")} ${x.district ? "· " + esc(x.district) : ""}</div></td>
          <td>${x.has_whatsapp ? `<span class="badge b-wa">${esc(x.phone)}</span>` : '<span class="muted">—</span>'}</td>
          <td>${x.has_email ? `<span class="badge b-em">${esc(x.email)}</span>` : '<span class="muted">—</span>'}</td>
          <td><span class="badge">${esc(x.segment)}</span><div class="muted">${esc(x.tags || "")}</div></td>
          <td><strong>${x.relationship_score}</strong>/100</td>
          <td style="white-space:nowrap;">
            ${phD ? `<a href="https://wa.me/${phD}" target="_blank" class="btn btn-wa btn-sm">💬</a>` : ""}
            <button type="button" class="btn btn-light btn-sm" onclick="openContact360(${x.id})">👁️ 360°</button>
          </td>
        </tr>`;
    }).join("") : '<tr><td colspan="6" class="empty">Aucun contact pour ce filtre.</td></tr>';
  } catch (e) { toast(e.message, true); }
}

window.openContact360 = async (cid) => {
  try {
    const d = await api(`/api/crm/contacts/${cid}`);
    const c = d.contact;
    $("c360Title").textContent = `Fiche 360° — ${c.full_name}`;
    $("c360Body").innerHTML = `
      <div class="grid-2" style="margin-bottom:12px;">
        <div style="background:#faf6fc;padding:12px;border-radius:10px;font-size:13px;">
          <div><strong>Entreprise :</strong> ${esc(c.company || "—")}</div>
          <div><strong>WhatsApp :</strong> ${esc(c.phone || "—")}</div>
          <div><strong>Email :</strong> ${esc(c.email || "—")}</div>
          <div><strong>Quartier :</strong> ${esc(c.district || "—")} · <strong>Segment :</strong> ${esc(c.segment)}</div>
          <div style="margin-top:8px;">${c.wa_url ? `<a href="${c.wa_url}" target="_blank" class="btn btn-wa btn-sm">💬 Ouvrir WhatsApp</a>` : ""}</div>
        </div>
        <div style="background:#f8fafc;padding:12px;border-radius:10px;font-size:12.5px;">
          <div><strong>Score relationnel :</strong> ${c.relationship_score}/100</div>
          <div><strong>Commandes :</strong> ${(d.orders || []).length} · <strong>Deals :</strong> ${(d.deals || []).length} · <strong>Devis :</strong> ${(d.quotes || []).length}</div>
          <div style="margin-top:8px;"><strong>Notes récentes :</strong></div>
          ${(d.notes || []).slice(0, 3).map((n) => `<div class="note-item">${esc(n.body)} <span class="muted">(${esc(n.author)})</span></div>`).join("") || '<div class="muted">Aucune note.</div>'}
        </div>
      </div>
      <form onsubmit="submitContactNote(event, ${c.id})" style="display:flex;gap:8px;margin-bottom:12px;">
        <input id="c360NoteTxt" class="input" style="flex:1;" placeholder="Ajouter une note de suivi (appel, RDV, WhatsApp)…" required />
        <button type="submit" class="btn btn-primary btn-sm">+ Note</button>
      </form>
      ${(d.quotes || []).length ? `<div class="muted" style="font-weight:700;margin-bottom:4px;">Devis liés :</div>` + d.quotes.map((q) => `<a href="/devis/${esc(q.quote_code)}" target="_blank" class="badge b-em" style="margin-right:6px;text-decoration:none;">${esc(q.quote_code)} · ${fmtF(q.total)}</a>`).join("") : ""}
    `;
    $("c360Modal").classList.remove("hidden");
  } catch (e) { toast(e.message, true); }
};

window.submitContactNote = async (e, cid) => {
  e.preventDefault();
  try {
    await api(`/api/crm/contacts/${cid}/notes`, { method: "POST", body: JSON.stringify({ body: $("c360NoteTxt").value, channel: "note" }) });
    toast("Note ajoutée.");
    openContact360(cid);
  } catch (err) { toast(err.message, true); }
};

$("contactForm")?.addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await api("/api/crm/contacts", {
      method: "POST",
      body: JSON.stringify({
        full_name: $("cnName").value, company: $("cnComp").value, phone: $("cnPhone").value,
        email: $("cnEmail").value, segment: $("cnSeg").value, district: $("cnDist").value,
        tags: $("cnTags").value, notes: $("cnNotes").value,
      }),
    });
    $("contactModal").classList.add("hidden");
    $("contactForm").reset();
    toast("Contact enregistré dans le CRM !");
    loadCrm();
  } catch (err) { toast(err.message, true); }
});

$("syncCrmBtn")?.addEventListener("click", async () => {
  try {
    const r = await api("/api/crm/contacts/sync", { method: "POST" });
    toast(`✅ Sync réussie : +${r.created} nouveaux, ${r.updated} mis à jour !`);
    loadCrm();
  } catch (e) { toast(e.message, true); }
});

$("doImportCsvBtn")?.addEventListener("click", async () => {
  try {
    const r = await api("/api/crm/contacts/import-csv", { method: "POST", body: JSON.stringify({ csv_text: $("csvInput").value }) });
    toast(`Import terminé : +${r.imported} créés, ${r.updated} maj, ${r.skipped} ignorés.`);
    $("csvInput").value = "";
    toggleCsvBox();
    loadCrm();
  } catch (e) { toast(e.message, true); }
});

$("crmSegFlt")?.addEventListener("change", loadCrm);
$("crmSearch")?.addEventListener("input", () => { clearTimeout(window._crmT); window._crmT = setTimeout(loadCrm, 220); });

// --- DEALS KANBAN ---
async function loadDeals() {
  try {
    const d = await api("/api/deals");
    const sm = d.summary || {};
    $("dealsSummary").textContent = `Pipeline : ${fmtF(sm.pipeline_total)} · Pondéré : ${fmtF(sm.pipeline_weighted)} · Gagné : ${fmtF(sm.won_total)}`;
    const activeStages = (d.stages || []).filter((s) => s.id !== "perdu");
    $("kanbanBoard").innerHTML = activeStages.map((s) => {
      const cards = (d.by_stage && d.by_stage[s.id]) || [];
      return `
        <div class="kanban-col">
          <div class="kanban-head"><span>${esc(s.label)}</span><span>${cards.length}</span></div>
          ${cards.map((dl) => `
            <div class="deal-card">
              <strong>${esc(dl.title)}</strong>
              <div class="muted">${esc(dl.contact_name)} · ${esc(dl.service_pole)}</div>
              <div class="deal-amt">${fmtF(dl.amount)}</div>
              <select class="select" style="width:100%;padding:4px 6px;font-size:11.5px;" onchange="moveDeal(${dl.id}, this.value)">
                ${(d.stages || []).map((st) => `<option value="${st.id}" ${st.id === dl.stage ? "selected" : ""}>${esc(st.label)}</option>`).join("")}
              </select>
            </div>`).join("") || '<div class="muted" style="text-align:center;padding:10px;">—</div>'}
        </div>`;
    }).join("");
  } catch (e) { toast(e.message, true); }
}

window.moveDeal = async (did, stage) => {
  try {
    await api(`/api/deals/${did}/stage`, { method: "POST", body: JSON.stringify({ stage }) });
    toast("Opportunité déplacée !");
    loadDeals();
  } catch (e) { toast(e.message, true); }
};

$("dealForm")?.addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await api("/api/deals", {
      method: "POST",
      body: JSON.stringify({
        title: $("dlTitle").value, contact_name: $("dlCName").value, contact_phone: $("dlCPhone").value,
        service_pole: $("dlPole").value, amount: Number($("dlAmt").value || 0), stage: $("dlStage").value,
        next_action: $("dlNext").value,
      }),
    });
    $("dealModal").classList.add("hidden");
    $("dealForm").reset();
    toast("Opportunité ajoutée au Kanban !");
    loadDeals();
  } catch (err) { toast(err.message, true); }
});

// --- CATALOGUE 8 SERVICES ---
async function loadCatalog() {
  try {
    const d = await api("/api/catalog");
    $("catalogTbody").innerHTML = (d.items || []).map((it) => `
      <tr>
        <td><strong>${esc(it.icon)} ${esc(it.title)}</strong><div class="muted">${esc(it.short_desc || "")}</div></td>
        <td><span class="badge">${esc(it.category)}</span></td>
        <td><strong>${esc(it.price_label || fmtF(it.price))}</strong></td>
        <td>${it.commission_pct}% (${fmtF(it.commission_fcfa)})</td>
        <td><span class="badge ${it.active ? "b-ok" : "b-bad"}">${it.active ? "Actif" : "Masqué"}</span></td>
        <td><button type="button" class="btn btn-light btn-sm" onclick="toggleCatItem(${it.id})">${it.active ? "Masquer" : "Activer"}</button></td>
      </tr>`).join("");
  } catch (e) { toast(e.message, true); }
}

window.toggleCatItem = async (id) => {
  await api(`/api/catalog/${id}/toggle`, { method: "POST" });
  loadCatalog();
};

$("catForm")?.addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await api("/api/catalog", {
      method: "POST",
      body: JSON.stringify({ title: $("ctTitle").value, category: $("ctCat").value, price: Number($("ctPrice").value), commission_pct: Number($("ctComm").value), icon: $("ctIcon").value }),
    });
    $("catForm").reset();
    toast("Service ajouté au catalogue !");
    loadCatalog();
  } catch (err) { toast(err.message, true); }
});

// --- DEVIS ---
window.addQuoteLine = () => {
  const row = document.createElement("div");
  row.className = "grid-3 qt-line";
  row.style.cssText = "margin-bottom:6px;grid-template-columns:2fr 70px 130px;";
  row.innerHTML = `<input class="input qt-lbl" placeholder="Prestation *" required /><input class="input qt-qty" type="number" min="1" value="1" /><input class="input qt-price" type="number" min="0" placeholder="Prix unit." required />`;
  $("qtLinesWrap").appendChild(row);
};

async function loadQuotes() {
  try {
    const d = await api("/api/quotes");
    $("quotesTbody").innerHTML = (d.items || []).map((q) => {
      const ph = (q.client_phone || "").replace(/\D/g, "");
      const url = `${window.location.origin}/devis/${q.quote_code}`;
      const wa = `https://wa.me/${ph}?text=${encodeURIComponent(`Bonjour ${q.client_name}, voici votre devis TOP SERVICES ${q.quote_code} (${q.total_fmt}) : ${url}`)}`;
      return `
        <tr>
          <td><code>${esc(q.quote_code)}</code><div class="muted">${esc(q.created_at.slice(0, 10))}</div></td>
          <td><strong>${esc(q.client_name)}</strong><div class="muted">${esc(q.client_phone || "")}</div></td>
          <td>${esc(q.service_pole)}</td>
          <td><strong>${esc(q.total_fmt)}</strong></td>
          <td><span class="badge ${q.status === "accepte" ? "b-ok" : q.status === "refuse" ? "b-bad" : "b-warn"}">${esc(q.status)}</span></td>
          <td style="white-space:nowrap;">
            <a href="/devis/${encodeURIComponent(q.quote_code)}" target="_blank" class="btn btn-light btn-sm">📄 Voir</a>
            <a href="${wa}" target="_blank" class="btn btn-wa btn-sm">💬</a>
            ${q.status !== "accepte" ? `<button type="button" class="btn btn-ok btn-sm" onclick="markQuoteStatus(${q.id},'accepte')">✓</button>` : ""}
          </td>
        </tr>`;
    }).join("") || '<tr><td colspan="6" class="empty">Aucun devis.</td></tr>';
  } catch (e) { toast(e.message, true); }
}

window.markQuoteStatus = async (qid, status) => {
  await api(`/api/quotes/${qid}/status`, { method: "POST", body: JSON.stringify({ status }) });
  toast("Statut devis mis à jour !");
  loadQuotes();
};

$("quoteForm")?.addEventListener("submit", async (e) => {
  e.preventDefault();
  const items = Array.from(document.querySelectorAll("#qtLinesWrap .qt-line")).map((el) => ({
    label: el.querySelector(".qt-lbl").value.trim(),
    qty: Number(el.querySelector(".qt-qty").value || 1),
    unit_price: Number(el.querySelector(".qt-price").value || 0),
  })).filter((x) => x.label);
  try {
    const r = await api("/api/quotes", {
      method: "POST",
      body: JSON.stringify({
        client_name: $("qtClient").value, client_phone: $("qtPhone").value, client_email: $("qtEmail").value,
        service_pole: $("qtPole").value, discount: Number($("qtDisc").value || 0), ref_slug: $("qtRef").value,
        notes: $("qtNotes").value, items,
      }),
    });
    $("quoteModal").classList.add("hidden");
    $("quoteForm").reset();
    toast(`✅ Devis ${r.quote.quote_code} généré !`);
    loadQuotes();
    window.open(`/devis/${r.quote.quote_code}`, "_blank");
  } catch (err) { toast(err.message, true); }
});

// --- RENDEZ-VOUS ---
async function loadBookings() {
  try {
    const d = await api("/api/bookings");
    $("bookingsTbody").innerHTML = (d.items || []).map((b) => `
      <tr>
        <td><code>${esc(b.booking_code)}</code></td>
        <td><strong>${esc(b.client_name)}</strong><div class="muted">${esc(b.client_phone)}</div></td>
        <td>${esc(b.service_pole)}</td>
        <td><strong>${esc(b.booking_date)}</strong> · ${esc(b.time_slot)}</td>
        <td>${esc(b.location || "—")}</td>
        <td><span class="badge ${b.status === "confirme" || b.status === "effectue" ? "b-ok" : b.status === "annule" ? "b-bad" : "b-warn"}">${esc(b.status)}</span></td>
        <td style="white-space:nowrap;">
          <button class="btn btn-ok btn-sm" onclick="setBookingStatus(${b.id},'confirme')">✓</button>
          <button class="btn btn-light btn-sm" onclick="setBookingStatus(${b.id},'effectue')">Fait</button>
        </td>
      </tr>`).join("") || '<tr><td colspan="7" class="empty">Aucun rendez-vous.</td></tr>';
  } catch (e) { toast(e.message, true); }
}

window.setBookingStatus = async (bid, status) => {
  await api(`/api/bookings/${bid}/status`, { method: "POST", body: JSON.stringify({ status }) });
  toast("Statut RDV mis à jour.");
  loadBookings();
};

// --- CAMPAGNES WA / EMAIL & RELANCES ---
async function loadCampaigns() {
  try {
    const [tpls, camps, fups, aud] = await Promise.all([
      api("/api/campaigns/templates"),
      api("/api/campaigns"),
      api("/api/followups"),
      api(`/api/campaigns/preview?channel=${$("cpChannel").value}&segment=${$("cpSeg").value}&tag=${$("cpTag").value}`),
    ]);
    $("campTplBtns").innerHTML = (tpls.items || []).map((t, i) => `<button type="button" class="tpl-chip" data-ti="${i}">${esc(t.title)}</button>`).join("");
    $("campTplBtns").querySelectorAll("[data-ti]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const t = tpls.items[Number(btn.dataset.ti)];
        $("cpTitle").value = t.title;
        $("cpSubject").value = t.subject || "";
        $("cpBody").value = t.body;
        if (t.channel === "email" || t.channel === "whatsapp") {
          $("cpChannel").value = t.channel;
          toggleCampChannelUI();
        }
        refreshCampPreview();
      });
    });
    if (Array.isArray(aud.all_tags)) {
      const cur = $("cpTag").value;
      $("cpTag").innerHTML = `<option value="">Tous tags</option>` + aud.all_tags.map((t) => `<option value="${esc(t)}">${esc(t)}</option>`).join("");
      $("cpTag").value = cur;
    }
    $("cpAudCount").textContent = aud.count ?? 0;
    $("campsTbody").innerHTML = (camps.items || []).map((c) => `
      <tr>
        <td><strong>${esc(c.title)}</strong><div class="muted">${esc(c.created_at.slice(0, 16).replace("T", " "))}</div></td>
        <td><span class="badge ${c.channel === "whatsapp" ? "b-wa" : "b-em"}">${esc(c.channel)}</span></td>
        <td>${c.recipients_count}</td>
        <td>${c.sent_count}</td>
        <td><span class="badge ${c.status === "completed" ? "b-ok" : "b-warn"}">${esc(c.status)}</span></td>
        <td><button class="btn btn-light btn-sm" onclick="openCampLogs(${c.id})">Ouvrir</button></td>
      </tr>`).join("") || '<tr><td colspan="6" class="empty">Aucune campagne.</td></tr>';

    $("followupsBox").innerHTML = (fups.items || []).length ? fups.items.map((f) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:9px 10px;border:1px solid var(--border);border-radius:10px;margin-bottom:7px;">
        <div><span class="badge b-warn">${esc(f.type)}</span> <strong>${esc(f.title)}</strong><div class="muted">${esc(f.detail)}</div></div>
        ${f.wa_url ? `<a href="${f.wa_url}" target="_blank" class="btn btn-wa btn-sm">💬 Relancer</a>` : ""}
      </div>`).join("") : '<div class="empty">Aucune relance en attente 🎉</div>';
  } catch (e) { toast(e.message, true); }
}

function toggleCampChannelUI() {
  const isEm = $("cpChannel").value === "email";
  $("cpSubjWrap").classList.toggle("hidden", !isEm);
  $("cpSendNowLbl").classList.toggle("hidden", !isEm);
}

async function refreshCampPreview() {
  const ch = $("cpChannel").value;
  const d = await api(`/api/campaigns/preview?channel=${encodeURIComponent(ch)}&segment=${encodeURIComponent($("cpSeg").value)}&tag=${encodeURIComponent($("cpTag").value)}`);
  $("cpAudCount").textContent = d.count ?? 0;
  return d;
}

$("cpChannel")?.addEventListener("change", () => { toggleCampChannelUI(); refreshCampPreview(); });
$("cpSeg")?.addEventListener("change", refreshCampPreview);
$("cpTag")?.addEventListener("change", refreshCampPreview);
$("cpPreviewBtn")?.addEventListener("click", async () => {
  const d = await refreshCampPreview();
  const box = $("cpPreviewList");
  box.classList.toggle("hidden");
  box.innerHTML = (d.recipients || []).map((r) => `<div style="padding:3px 0;border-bottom:1px solid #eee;"><strong>${esc(r.name)}</strong> — <code>${esc(r.target)}</code></div>`).join("") || '<div class="muted">Aucun contact éligible.</div>';
});

$("campForm")?.addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const r = await api("/api/campaigns", {
      method: "POST",
      body: JSON.stringify({
        title: $("cpTitle").value, channel: $("cpChannel").value, segment: $("cpSeg").value,
        tag_filter: $("cpTag").value, subject: $("cpSubject").value, body: $("cpBody").value,
        send_now: $("cpSendNow").checked,
      }),
    });
    toast(`✅ Campagne créée (${r.logs.length} destinataires) !`);
    loadCampaigns();
    openCampLogs(r.campaign.id);
  } catch (err) { toast(err.message, true); }
});

window.openCampLogs = async (cid) => {
  const d = await api(`/api/campaigns/${cid}`);
  $("campLogsWrap").classList.remove("hidden");
  $("campLogsTitle").textContent = `Destinataires — ${d.campaign.title}`;
  $("campLogsTbody").innerHTML = (d.logs || []).map((l) => `
    <tr>
      <td><strong>${esc(l.recipient_name)}</strong></td>
      <td><code>${esc(l.target)}</code></td>
      <td><span class="badge ${l.status === "sent" ? "b-ok" : l.status === "failed" ? "b-bad" : "b-warn"}">${esc(l.status)}</span>${l.error_msg ? `<div class="muted">${esc(l.error_msg)}</div>` : ""}</td>
      <td style="white-space:nowrap;">
        ${l.wa_url ? `<a href="${l.wa_url}" target="_blank" class="btn btn-wa btn-sm">💬 Envoyer</a>` : ""}
        ${l.status !== "sent" ? `<button class="btn btn-ok btn-sm" onclick="markCampLogSent(${l.id}, ${cid})">✓ Fait</button>` : ""}
      </td>
    </tr>`).join("");
};

window.markCampLogSent = async (lid, cid) => {
  await api(`/api/campaigns/logs/${lid}/sent`, { method: "POST" });
  openCampLogs(cid);
  loadCampaigns();
};

// --- AMBASSADEURS & COMMISSIONS ---
async function loadAmbassadors() {
  try {
    const [ambs, comms] = await Promise.all([api("/api/ambassadors"), api("/api/commissions")]);
    $("ambTbody").innerHTML = (ambs.items || []).map((a) => `
      <tr>
        <td><strong>${esc(a.name)}</strong><div class="muted">${esc(a.role_type)} · ${esc(a.phone || "")}</div></td>
        <td><a href="/p/${encodeURIComponent(a.slug)}" target="_blank" class="badge b-em" style="text-decoration:none;">/p/${esc(a.slug)}</a></td>
        <td><strong>${a.commission_pct}%</strong></td>
        <td>${a.sales_count} (${fmtF(a.sales_total)})</td>
        <td style="color:var(--amber);font-weight:700;">${fmtF(a.commission_due)}</td>
        <td style="color:var(--ok);font-weight:700;">${fmtF(a.commission_paid)}</td>
      </tr>`).join("");
    $("commTbody").innerHTML = (comms.items || []).map((c) => `
      <tr>
        <td><strong>${esc(c.ambassador_name)}</strong></td>
        <td><code>${esc(c.source_ref)}</code></td>
        <td>${fmtF(c.sale_amount)}</td>
        <td><strong>${fmtF(c.commission_amount)}</strong> (${c.commission_pct}%)</td>
        <td><span class="badge ${c.status === "paid" ? "b-ok" : "b-warn"}">${esc(c.status)}</span></td>
        <td>${ROLE === "patron" && c.status !== "paid" ? `<button class="btn btn-ok btn-sm" onclick="payComm(${c.id})">Payer</button>` : "—"}</td>
      </tr>`).join("") || '<tr><td colspan="6" class="empty">Aucune commission.</td></tr>';
  } catch (e) { toast(e.message, true); }
}

window.payComm = async (cid) => {
  await api(`/api/commissions/${cid}/pay`, { method: "POST" });
  toast("Commission marquée payée !");
  loadAmbassadors();
};

$("ambForm")?.addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const r = await api("/api/ambassadors", {
      method: "POST",
      body: JSON.stringify({ name: $("abName").value, slug: $("abSlug").value, phone: $("abPhone").value, role_type: $("abRole").value, commission_pct: Number($("abPct").value || 10) }),
    });
    $("ambForm").reset();
    toast(`Page perso créée : /p/${r.ambassador.slug}`);
    loadAmbassadors();
  } catch (err) { toast(err.message, true); }
});

// --- AVIS & NPS ---
async function loadReviews() {
  try {
    const d = await api("/api/reviews");
    $("npsScore").textContent = d.nps ?? 0;
    $("npsAvg").textContent = d.avg_rating ? `★ ${d.avg_rating}/5` : "—";
    $("npsCount").textContent = `${d.count ?? 0} avis`;
    $("npsProm").textContent = d.promoters ?? 0;
    $("npsDet").textContent = d.detractors ?? 0;
    $("reviewsTbody").innerHTML = (d.items || []).map((r) => `
      <tr>
        <td><strong>${esc(r.client_name)}</strong></td>
        <td><span class="badge">${esc(r.service_pole)}</span></td>
        <td style="color:#d97706;font-weight:700;">${"★".repeat(r.rating)}</td>
        <td>${esc(r.comment || "—")}</td>
        <td class="muted">${esc(r.source)}</td>
      </tr>`).join("") || '<tr><td colspan="5" class="empty">Aucun avis.</td></tr>';
  } catch (e) { toast(e.message, true); }
}

// --- PILOTAGE & COPILOTE IA ---
async function loadPilotage() {
  try {
    const s = await api("/api/pilotage/war-room");
    $("plRevTot").textContent = fmtF(s.revenue.total);
    $("plRevSub").textContent = `Livraisons ${fmtF(s.revenue.delivery_fees)} + Devis ${fmtF(s.revenue.services_quotes)}`;
    $("plGoalPct").textContent = `${s.goal.revenue_pct} %`;
    $("plGoalBar").style.width = `${s.goal.revenue_pct}%`;
    $("plAutScore").textContent = `${s.autonomy.score}/100`;
    $("plAutSub").textContent = `${s.autonomy.sops_count} SOPs · PIN ${s.autonomy.pin_rate}% · Tâches ${s.autonomy.tasks_done}/${s.autonomy.tasks_total}`;
    $("plPipe").textContent = fmtF(s.pipeline_weighted);
    $("plPipeSub").textContent = `${s.pending_quotes_count} devis · ${s.pending_bookings_count} RDV en attente`;
    $("glRev").value = Math.round(s.goal.revenue_target || 2500000);
    $("glOrd").value = s.goal.orders_target || 300;
    $("glMer").value = s.goal.new_merchants_target || 15;
  } catch (e) { toast(e.message, true); }
}

window.askAiQuick = async (q) => {
  $("aiInput").value = q;
  $("aiForm").dispatchEvent(new Event("submit"));
};

$("aiForm")?.addEventListener("submit", async (e) => {
  e.preventDefault();
  const q = $("aiInput").value.trim();
  if (!q) return;
  const box = $("aiChatBox");
  box.innerHTML += `<div class="ai-msg user">${esc(q)}</div>`;
  $("aiInput").value = "";
  try {
    const r = await api("/api/ai/ask", { method: "POST", body: JSON.stringify({ question: q }) });
    box.innerHTML += `<div class="ai-msg bot">${esc(r.answer).replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>")}</div>`;
    box.scrollTop = box.scrollHeight;
  } catch (err) { toast(err.message, true); }
});

$("goalForm")?.addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await api("/api/pilotage/goals", { method: "POST", body: JSON.stringify({ revenue_target: Number($("glRev").value), orders_target: Number($("glOrd").value), new_merchants_target: Number($("glMer").value) }) });
    toast("Objectifs mensuels mis à jour !");
    loadPilotage();
  } catch (err) { toast(err.message, true); }
});

// --- ÉQUIPE (TÂCHES, BRIEF MATIN, RAPPORTS SOIR, SOPs) ---
async function loadTeamOps() {
  try {
    const [tasks, reps, sops] = await Promise.all([api("/api/team/tasks"), api("/api/team/reports"), api("/api/sops")]);
    const users = _dash?.users || [];
    if ($("tkUser") && users.length) {
      $("tkUser").innerHTML = users.map((u) => `<option value="${esc(u.username)}">${esc(u.display_name)}</option>`).join("");
      $("briefBtnsRow").innerHTML = users.map((u) => `
        <button type="button" class="btn btn-wa btn-sm" onclick="openTeamBrief('${esc(u.username)}','morning')">☀️ ${esc(u.username)}</button>
        <button type="button" class="btn btn-light btn-sm" onclick="openTeamBrief('${esc(u.username)}','evening')">🌙</button>`).join("");
    }
    $("tasksList").innerHTML = (tasks.items || []).map((t) => `
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;padding:8px 10px;border:1px solid var(--border);border-radius:9px;margin-bottom:6px;opacity:${t.status === "terminee" ? ".6" : "1"};">
        <label style="display:flex;align-items:center;gap:8px;cursor:pointer;font-size:13px;">
          <input type="checkbox" ${t.status === "terminee" ? "checked" : ""} onchange="toggleTeamTask(${t.id})" />
          <span><strong style="${t.status === "terminee" ? "text-decoration:line-through;" : ""}">${esc(t.title)}</strong><div class="muted">${esc(t.assignee_name)} · ${esc(t.due_time)} · ${esc(t.priority)}</div></span>
        </label>
      </div>`).join("") || '<div class="empty">Aucune tâche.</div>';

    $("dailyReportsBox").innerHTML = (reps.items || []).map((r) => `
      <div class="sop-card">
        <strong>${esc(r.display_name)}</strong> <span class="badge">${esc(r.mood)}</span> <span class="muted">${esc(r.report_date)} · ${r.deliveries_or_sales} réal.</span>
        <div class="sop-pre">${esc(r.done_summary)}</div>
        ${r.blockers ? `<div class="muted" style="color:#b91c1c;margin-top:4px;">⚠️ ${esc(r.blockers)}</div>` : ""}
      </div>`).join("") || '<div class="empty">Aucun rapport reçu.</div>';

    $("sopsList").innerHTML = (sops.items || []).map((s) => `
      <div class="sop-card">
        <div><code>${esc(s.code)}</code> <strong>${esc(s.title)}</strong> <span class="badge">${esc(s.category)}</span> <span class="muted">(${esc(s.owner_role)})</span></div>
        <div class="sop-pre">${esc(s.steps_text)}</div>
      </div>`).join("");
  } catch (e) { toast(e.message, true); }
}

window.toggleTeamTask = async (tid) => {
  await api(`/api/team/tasks/${tid}/toggle`, { method: "POST" });
  loadTeamOps();
};

window.openTeamBrief = async (username, kind) => {
  const d = await api(`/api/team/brief/${encodeURIComponent(username)}?kind=${kind}`);
  if (d.wa_url) window.open(d.wa_url, "_blank");
  else alert(d.message);
};

$("taskForm")?.addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await api("/api/team/tasks", { method: "POST", body: JSON.stringify({ assignee_username: $("tkUser").value, title: $("tkTitle").value, priority: $("tkPrio").value, due_time: $("tkDue").value }) });
    $("tkTitle").value = "";
    toast("Tâche ajoutée !");
    loadTeamOps();
  } catch (err) { toast(err.message, true); }
});

$("sopForm")?.addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await api("/api/sops", { method: "POST", body: JSON.stringify({ code: $("spCode").value, category: $("spCat").value, title: $("spTitle").value, owner_role: $("spRole").value, steps_text: $("spSteps").value }) });
    $("sopForm").reset();
    toast("SOP enregistrée !");
    loadTeamOps();
  } catch (err) { toast(err.message, true); }
});

// --- SMTP SETTINGS (PATRON) ---
async function loadSmtpSettings() {
  try {
    const d = await api("/api/settings");
    const s = d.settings || {};
    $("smHost").value = s.smtp_host || "smtp.gmail.com";
    $("smPort").value = s.smtp_port || "587";
    $("smEmail").value = s.smtp_email || "";
    $("smPass").value = s.smtp_password || "";
    $("smFrom").value = s.smtp_from_name || "TOP SERVICES";
  } catch (e) {}
}

$("smtpForm")?.addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await api("/api/settings", { method: "POST", body: JSON.stringify({ smtp_host: $("smHost").value, smtp_port: $("smPort").value, smtp_email: $("smEmail").value, smtp_password: $("smPass").value, smtp_from_name: $("smFrom").value }) });
    toast("Configuration SMTP enregistrée !");
  } catch (err) { toast(err.message, true); }
});

$("smTestBtn")?.addEventListener("click", async () => {
  try {
    const r = await api("/api/campaigns/test-email", { method: "POST", body: JSON.stringify({ to_email: $("smTestTo").value }) });
    toast(r.message || "Email de test envoyé !");
  } catch (err) { toast(err.message, true); }
});
