/* Sab Safe prototype UI. Vanilla JS, no build step. All user text is escaped before insertion. */
"use strict";
const AI_NAMES = { claude: "Claude", gemini: "Gemini" };   // sources that are real model calls
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const inr = n => "₹" + new Intl.NumberFormat("en-IN").format(Math.round(n));
const pct = (v, d = 0) => (v >= 0 ? "+" : "") + (v * 100).toFixed(d) + "%";
const sleep = ms => new Promise(r => setTimeout(r, ms));

const state = {
  tab: "journey", merchants: [], samples: [], health: null, notice: null,
  lang: "hinglish", merchantId: "fashion-corner",
  consents: { settlement_read: true, ai_assess: true, photo_ai: true },
  s: null, chat: [], audit: [], seen: new Set(), busy: false, speak: false,
  whatif: {}, whatifRes: null, peak: false, payment: null,
  claimUi: null, claimResult: null, claimMode: false, selClaim: null, uploaded: null,
};

/* ---------------------------------------------------------------- strings */
const T = {
  pick: { hi: "अपनी दुकान चुनें", hinglish: "Apni dukaan chunein", en: "Choose a demo shop" },
  start: { hi: "शुरू करें", hinglish: "Shuru karein", en: "Start" },
  agree: { hi: "सहमत हूँ, आगे बढ़ें", hinglish: "Sahmat hoon, aage badhein", en: "I agree, continue" },
  required: { hi: "ज़रूरी", hinglish: "Zaroori", en: "Required" },
  optional: { hi: "वैकल्पिक", hinglish: "Optional", en: "Optional" },
  type: { hi: "अपना जवाब लिखिए या बोलिए…", hinglish: "Apna jawab likhiye ya boliye…", en: "Type or speak your answer…" },
  send: { hi: "भेजें", hinglish: "Bhejen", en: "Send" },
  photoUse: { hi: "इस दुकान की फ़ोटो इस्तेमाल करें", hinglish: "Is dukaan ki photo use karein", en: "Use this shop's photo" },
  upload: { hi: "अपनी फ़ोटो चुनें", hinglish: "Apni photo chunein", en: "Upload your own photo" },
  skip: { hi: "फ़ोटो छोड़ें", hinglish: "Photo chhodein", en: "Skip photo" },
  pay: { hi: "UPI से भुगतान करें", hinglish: "UPI se payment karein", en: "Pay with UPI" },
};
const t = k => (T[k] && (T[k][state.lang] || T[k].en)) || k;
const QR = {
  stock: { hi: ["हाँ, सही है", "नहीं, लगभग 3 लाख"], hinglish: ["Haan, sahi hai", "Nahi, lagbhag 3 lakh"], en: ["Yes, that's right", "No, about 3 lakh"] },
  hazards: {
    hi: ["गैस नहीं, एक्सटिंग्विशर नहीं, वायरिंग पुरानी है", "गैस है, एक्सटिंग्विशर है, वायरिंग ठीक है"],
    hinglish: ["Gas nahi, extinguisher nahi, wiring purani hai", "Gas hai, extinguisher hai, wiring theek hai"],
    en: ["No gas, no extinguisher, wiring is old", "Gas yes, extinguisher yes, wiring fine"],
  },
  premises: { hi: ["3 लोग हैं, रात को गार्ड नहीं", "अकेला हूँ, CCTV है"], hinglish: ["3 log hain, raat ko guard nahi", "Akela hoon, CCTV hai"], en: ["3 staff, no night guard", "Just me, CCTV yes"] },
};
/* Research-driven UI copy: say why each question is asked, say what the system is doing while it works (not a bare spinner),
   and show a claim tracker with named steps. Three languages, same as the rest of the merchant screens. */
const WHY = {
  stock: {
    hi: "क्यों पूछ रहे हैं: आपके Soundbox सेटलमेंट से माल का अंदाज़ा लगाया है। सही रकम से सही कवर मिलता है।",
    hinglish: "Kyun pooch rahe hain: aapke Soundbox settlement se maal ka andaza lagaya hai. Sahi amount se sahi cover milta hai.",
    en: "Why we ask: we estimated your stock from your Soundbox settlements. The right amount gives you the right cover.",
  },
  hazards: {
    hi: "क्यों पूछ रहे हैं: गैस, एक्सटिंग्विशर और वायरिंग से आग का जोखिम बदलता है। इससे कीमत थोड़ी बदल सकती है, पर बीमा कंपनी की तय सीमा से ज़्यादा कभी नहीं।",
    hinglish: "Kyun pooch rahe hain: gas, extinguisher aur wiring se aag ka risk badalta hai. Isse price thoda badal sakta hai, par insurer ki tay seema se zyada kabhi nahi.",
    en: "Why we ask: gas, a fire extinguisher and wiring change your fire risk. It can nudge the price, never beyond the insurer's filed band.",
  },
  premises: {
    hi: "क्यों पूछ रहे हैं: स्टाफ़ और रात की सुरक्षा से चोरी का जोखिम और स्टाफ़ कवर तय होता है।",
    hinglish: "Kyun pooch rahe hain: staff aur raat ki suraksha se chori ka risk aur staff cover tay hota hai.",
    en: "Why we ask: staff and night security shape your theft risk and the staff cover.",
  },
};
const STATUS = {
  msg: {
    hi: ["आपका जवाब पढ़ रहे हैं…", "नियमों से मिला रहे हैं…", "अगला सवाल तैयार कर रहे हैं…"],
    hinglish: ["Aapka jawab padh rahe hain…", "Rules se match kar rahe hain…", "Agla sawal taiyaar kar rahe hain…"],
    en: ["Reading your answer…", "Checking it against the rules…", "Preparing your next question…"],
  },
  photo: {
    hi: ["आपकी दुकान की फ़ोटो देख रहे हैं…", "सामान की भीड़ और फ़ोटो की क्वालिटी जाँच रहे हैं…", "आपका रिस्क पासपोर्ट बना रहे हैं…"],
    hinglish: ["Aapki dukaan ki photo dekh rahe hain…", "Saman ki bheed aur photo quality jaanch rahe hain…", "Aapka Risk Passport bana rahe hain…"],
    en: ["Looking at your shop photo…", "Checking clutter and photo quality…", "Building your Risk Passport…"],
  },
};
function statusBubble(kind) {
  const L = STATUS[kind][state.lang] || STATUS[kind].en;
  return `<div class="msg a typing status" role="status" aria-live="polite"><span class="dots"><i></i><i></i><i></i></span><span class="stat">${L.map(x => `<em>${esc(x)}</em>`).join("")}</span></div>`;
}
const MICTXT = {
  idle: { hi: "बोलने के लिए माइक दबाएँ", hinglish: "Bolne ke liye mic dabayein", en: "Tap the mic to speak" },
  live: { hi: "सुन रहे हैं… बोलिए", hinglish: "Sun rahe hain… boliye", en: "Listening… speak now" },
};
const TRK = {
  filed: { hi: "क्लेम दर्ज हुआ", hinglish: "Claim darj hua", en: "Claim filed" },
  ai: { hi: "AI ने फ़ोटो और जानकारी जाँची", hinglish: "AI ne photo aur jaankari jaanchi", en: "AI checked the photo and details" },
  human: { hi: "बीमा कंपनी का व्यक्ति देख रहा है", hinglish: "Insurer ka insaan review kar raha hai", en: "A person at the insurer is reviewing it" },
  surveyor_assigned: { hi: "सर्वेयर नियुक्त हुआ", hinglish: "Surveyor assign hua", en: "A surveyor is assigned" },
  info_requested: { hi: "आपसे और जानकारी चाहिए", hinglish: "Aapse aur jaankari chahiye", en: "More information needed from you" },
  decision: { hi: "फ़ैसला", hinglish: "Faisla", en: "Decision" },
  approved: { hi: "भुगतान के लिए मंज़ूर", hinglish: "Payment ke liye manzoor", en: "Approved for payment" },
  declined: { hi: "अस्वीकृत", hinglish: "Asweekrit", en: "Declined" },
};
function claimTracker(c) {
  const L = k => (TRK[k] || TRK.decision)[state.lang] || TRK[k].en;
  const st = c.status, decided = st === "approved" || st === "declined";
  const mid = st === "surveyor_assigned" || st === "info_requested" ? st : "human";
  const steps = [
    { label: L("filed"), s: "done" },
    { label: L("ai"), s: "done" },
    { label: L(decided ? "human" : mid), s: decided ? "done" : st === "info_requested" ? "warn" : "now" },
    { label: decided ? L(st) : L("decision"), s: decided ? (st === "approved" ? "good" : "bad") : "todo" },
  ];
  const mark = (x, i) => x.s === "done" || x.s === "good" ? "✓" : x.s === "bad" ? "✕" : x.s === "warn" ? "!" : String(i + 1);
  const note = c.decision && c.decision.note ? `<div class="trk-note">“${esc(c.decision.note)}”</div>` : "";
  return `<ol class="trk" aria-label="Claim progress">${steps.map((x, i) => `<li class="${x.s}"><span class="tdot">${mark(x, i)}</span><span class="tl">${esc(x.label)}</span></li>`).join("")}</ol>${note}`;
}
function countUp(el, from, to) {
  if (!el || from === to || (window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches)) return;
  const t0 = performance.now(), dur = 450;
  const tick = now => { const k = Math.min(1, (now - t0) / dur), e = 1 - Math.pow(1 - k, 3); el.textContent = inr(Math.round(from + (to - from) * e)); if (k < 1) requestAnimationFrame(tick); };
  requestAnimationFrame(tick);
}
function knowSheet(q) {
  const covered = q.lines.map(l => `<li>${esc(LINE[l.key])}${l.sum_insured ? ` <span class="muted">up to <span class="num">${inr(l.sum_insured)}</span></span>` : ""}</li>`).join("");
  const row = (cls, icon, title, body) => `<div class="krow"><span class="kic ${cls}" aria-hidden="true">${icon}</span><div><b>${title}</b>${body}</div></div>`;
  return `<details class="card know" open><summary><h3>Know your policy · one page</h3><span class="chip mute" style="margin:0">plain words</span></summary>
    ${row("g", "✓", "What is covered", `<ul>${covered}</ul>`)}
    ${row("r", "✕", "What is not covered", `<ul><li>Normal wear and tear, and slow damage over time</li><li>Losses caused on purpose</li><li>Anything the insurer's final policy wording lists as an exclusion</li></ul>`)}
    ${row("b", "→", "How to claim", `<div class="small">Tap <b>File a claim</b>, add a photo and a few words. The AI sorts the file. A person at the insurer decides, and the AI never rejects a claim. Large claims, above the legal limit, are assessed by a licensed surveyor.</div>`)}
    ${row("a", "?", "Questions or complaints", `<div class="small">Start with the insurer's grievance officer. The real policy names the contact and the next step if you are not satisfied.</div>`)}
    <div class="tiny muted" style="margin-top:8px">Modelled on the one-page “Know your policy” sheet that IRDAI requires for health and life insurance. Illustrative wording for this demo, not the insurer's policy document.</div></details>`;
}
const LINE = { fire: "Fire & allied perils (stock + fixtures)", burglary: "Burglary & theft (stock)", devices: "Electronics & Soundbox devices", accident: "Staff accident cover", liability: "Public liability (₹5 lakh)" };
const TRADE = { kirana: "General store", sweets: "Sweet shop", electronics: "Electronics", pharmacy: "Pharmacy", garments: "Garments" };
const COLORS = { kirana: "#0a4aa3", sweets: "#c7701b", electronics: "#5b4bc4", pharmacy: "#1f9254", garments: "#b13a7a" };
const WHATIF_KEY = { extinguisher: "extinguisher", wiring_concern: "wiring_fixed", night_cover: "night_cover", clutter: "tidy" };
const PURPOSE_NAME = { settlement_read: "Read settlements", ai_assess: "AI understands my answers", photo_ai: "AI reads my shop photos" };

async function api(path, { method = "GET", json, form, headers } = {}) {
  const opt = { method, headers: { ...(headers || {}) } };
  if (json !== undefined) { opt.body = JSON.stringify(json); opt.headers["content-type"] = "application/json"; }
  if (form) opt.body = form;
  const r = await fetch("/api" + path, opt);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) {
    const d = data.detail;
    const msg = typeof d === "string" ? d : Array.isArray(d) ? ((d[0] && d[0].msg) || "invalid input") : (d && d.error) || "request failed";
    const e = new Error(msg);
    e.data = data; e.status = r.status; throw e;
  }
  // every session view carries the live AI status, so the badge shows a degraded model as soon as a call fails
  if (data && data.ai && state.health) { state.health.ai = data.ai; renderBadge(); }
  return data;
}
function toast(msg, ms = 3200) { const el = $("#toast"); el.textContent = msg; el.classList.remove("hide"); clearTimeout(toast._t); toast._t = setTimeout(() => el.classList.add("hide"), ms); }
window.__caption = (text) => { const c = $("#caption"); if (!text) { c.classList.add("hide"); return; } $("div", c).textContent = text; c.classList.remove("hide"); };

/* ---------------------------------------------------------------- shell */
function renderBadge() {
  const b = $("#aiBadge"), ai = state.health && state.health.ai;
  if (!ai) return;
  b.className = "badge " + (ai.ai_core ? "ai" : "off");
  b.innerHTML = `<span class="dot"></span>${esc(ai.label)}`;
  b.title = ai.detail;
}
function setTab(tab) {
  state.tab = tab;
  $$("#nav button").forEach(b => b.classList.toggle("on", b.dataset.tab === tab));
  for (const id of ["journey", "reviewer", "pilot", "trust"]) $("#tab-" + id).classList.toggle("hide", id !== tab);
  if (tab === "reviewer") loadClaims();
  if (tab === "pilot") loadPilot();
  if (tab === "trust") loadTrust();
}
$("#nav").addEventListener("click", e => { const b = e.target.closest("button"); if (b) setTab(b.dataset.tab); });
$("#restartBtn").addEventListener("click", () => resetJourney());
$("#speakBtn").addEventListener("click", () => { state.speak = !state.speak; $("#speakBtn").textContent = state.speak ? "🔊 On" : "🔈 Off"; if (state.speak && !("speechSynthesis" in window)) toast("This browser has no speech synthesis"); });

function speak(text) {
  if (!state.speak || !("speechSynthesis" in window)) return;
  const u = new SpeechSynthesisUtterance(text); u.lang = /[ऀ-ॿ]/.test(text) ? "hi-IN" : "en-IN";
  speechSynthesis.cancel(); speechSynthesis.speak(u);
}

function resetJourney() {
  Object.assign(state, { s: null, chat: [], audit: [], seen: new Set(), whatif: {}, whatifRes: null, peak: false, payment: null, claimUi: null, claimResult: null, claimMode: false, uploaded: null });
  render(); renderTrace();
}

/* ---------------------------------------------------------------- journey router */
function render() {
  if (state.trkTimer) { clearInterval(state.trkTimer); state.trkTimer = null; }
  const body = $("#phoneBody"), foot = $("#phoneFoot");
  foot.classList.add("hide"); foot.innerHTML = "";
  const s = state.s;
  $("#phoneTitle").textContent = s ? s.merchant.name : "Soundbox merchant app";
  $("#phoneSub").textContent = s ? `${TRADE[s.merchant.trade]} · ${s.merchant.city} · ${s.merchant.soundbox_id}` : "Shop cover in minutes";
  if (!s) return renderHome(body);
  if (state.claimMode) return state.claimResult ? renderClaimResult(body) : renderClaimForm(body);
  switch (s.step) {
    case "consent": return renderConsent(body);
    case "stock": case "hazards": case "premises": return renderChat(body, foot);
    case "photo": return renderPhoto(body);
    case "review": return renderReview(body);
    case "paid": return renderPolicy(body);
    case "revoked": body.innerHTML = `<div class="card"><h3>Consent withdrawn</h3><p class="muted">Your answers and photos for this session were deleted and nothing further will be processed. Policy records, if any, are kept only as the law requires.</p><button class="btn block" id="again">Start again</button></div>`;
      $("#again").onclick = resetJourney; return;
  }
}

/* ---------------------------------------------------------------- home */
function renderHome(body) {
  body.innerHTML = `
    <div class="card" style="background:linear-gradient(135deg,#002e6e 0,#0a4aa3 70%,#0b6bd1 100%);color:#e6f1ff;border:0;border-top:4px solid #00baf2">
      <div class="k" style="color:#a9d4f5">Shown on the Soundbox app</div>
      <h3 style="font-size:22px;margin:4px 0 2px;color:#fff">Sab Safe</h3>
      <div style="color:#8fe0ff;font-weight:600;margin-bottom:6px">Dukaan ka bima, apni zubaan mein.</div>
      <div>Cover for your shop, stock and staff in about two minutes. Speak in Hindi, Hinglish or English.</div>
    </div>
    <div class="k" style="margin:6px 2px">${esc(t("pick"))}</div>
    <div id="mlist">${state.merchants.map(m => `
      <button class="mcard ${m.id === state.merchantId ? "on" : ""}" data-m="${esc(m.id)}">
        <span class="avatar" style="background:${COLORS[m.trade]}">${esc(m.name[0])}</span>
        <span style="flex:1"><b>${esc(m.name)}</b><br><span class="muted small">${esc(TRADE[m.trade])} · ${esc(m.city)} · ${m.vintage_years} yrs · ${esc(m.soundbox_id)}</span></span>
      </button>`).join("")}</div>
    <div class="k" style="margin:10px 2px 6px">Language</div>
    <div>${[["hi", "हिन्दी"], ["hinglish", "Hinglish"], ["en", "English"]].map(([k, v]) => `<button class="chip ${state.lang === k ? "on" : ""}" data-l="${k}">${v}</button>`).join("")}</div>
    <button class="btn block" id="startBtn" data-t="start" style="margin-top:12px">${esc(t("start"))}</button>
    <p class="muted tiny" style="margin-top:10px">Demo merchants and settlements are synthetic. Nothing here is a real Paytm or insurer system.</p>`;
  $$(".mcard", body).forEach(b => b.onclick = () => { state.merchantId = b.dataset.m; renderHome(body); });
  $$("[data-l]", body).forEach(b => b.onclick = () => { state.lang = b.dataset.l; renderHome(body); });
  $("#startBtn").onclick = async () => {
    try {
      const s = await api("/sessions", { method: "POST", json: { merchant_id: state.merchantId, language: state.lang } });
      state.s = s; state.chat = []; await refreshAudit(); render();
    } catch (e) { toast(e.message); }
  };
}

/* ---------------------------------------------------------------- consent */
function renderConsent(body) {
  const lang = state.s.language === "hi" ? "hi" : "en";
  const P = state.notice.purposes;
  body.innerHTML = `
    <div class="card"><h3>${lang === "hi" ? "आपकी अनुमति" : "Your permission"}</h3>
      <div class="muted small">${lang === "hi" ? "आप हर चीज़ अलग से चुन सकते हैं और कभी भी वापस ले सकते हैं।" : "Choose each one separately. You can withdraw any time."}</div></div>
    ${Object.entries(P).map(([k, v]) => `
      <label class="consent"><input type="checkbox" data-p="${k}" ${state.consents[k] ? "checked" : ""}>
        <span>${esc(v[lang])}<br><span class="chip ${v.required ? "warn" : "mute"}" style="margin:4px 0 0">${esc(v.required ? t("required") : t("optional"))}</span></span></label>`).join("")}
    <button class="btn block" id="agree" data-t="agree">${esc(t("agree"))}</button>
    <p class="muted tiny" style="margin-top:8px">Notice version <span class="mono">${esc(state.notice.version)}</span>. Your settlement history is read only after you agree.</p>`;
  $$("input[data-p]", body).forEach(i => i.onchange = () => { state.consents[i.dataset.p] = i.checked; $("#agree").disabled = !(state.consents.settlement_read && state.consents.ai_assess); });
  $("#agree").disabled = !(state.consents.settlement_read && state.consents.ai_assess);
  $("#agree").onclick = async () => {
    const purposes = Object.keys(state.consents).filter(k => state.consents[k]);
    try {
      state.s = await api(`/sessions/${state.s.id}/consent`, { method: "POST", json: { purposes } });
      state.chat = [{ role: "a", text: state.s.question }]; speak(state.s.question);
      await refreshAudit(); render();
    } catch (e) { toast(e.message); }
  };
}

/* ---------------------------------------------------------------- chat */
function sparkline(weekly, w = 300, h = 54) {
  const min = Math.min(...weekly), max = Math.max(...weekly), rng = max - min || 1;
  const pts = weekly.map((v, i) => `${(i / (weekly.length - 1) * (w - 8) + 4).toFixed(1)},${(h - 6 - (v - min) / rng * (h - 14)).toFixed(1)}`);
  return `<svg viewBox="0 0 ${w} ${h}" width="100%" height="${h}" role="img" aria-label="Weekly settlements, last 26 weeks"><polyline fill="none" stroke="#0a4aa3" stroke-width="2.2" stroke-linejoin="round" points="${pts.join(" ")}"/><circle cx="${pts[pts.length - 1].split(",")[0]}" cy="${pts[pts.length - 1].split(",")[1]}" r="4" fill="#00baf2" stroke="#fff" stroke-width="1.5"/></svg>`;
}
function understoodChips(m) {
  const lab = { stock_confirmed: "Estimate OK", stock_value_inr: "Stock", lpg_or_fryer: "Gas/fryer", extinguisher: "Extinguisher", wiring_concern: "Wiring problem", staff: "Staff", night_cover: "Night guard/CCTV" };
  const fmt = (k, v) => k === "stock_value_inr" ? inr(v) : typeof v === "boolean" ? (v ? "yes" : "no") : v;
  const ok = Object.entries(m.understood || {}).map(([k, v]) => `<span class="chip good">✓ ${esc(lab[k] || k)}: ${esc(fmt(k, v))}</span>`);
  const bad = (m.rejected || []).map(r => `<span class="chip bad" title="${esc(r.reason)}">✗ ${esc(lab[r.field] || r.field)} rejected</span>`);
  const x = m.extraction || {};
  const src = AI_NAMES[x.source] ? `<span class="chip info">${AI_NAMES[x.source]} · ${x.latency_ms} ms</span>` : `<span class="chip warn" title="${esc(x.note || "")}">offline rules (not AI)</span>`;
  return `<div class="under">${ok.join("")}${bad.join("")}${src}</div>`;
}
function renderChat(body, foot) {
  const s = state.s, pre = s.pre;
  body.innerHTML = `
    <div class="card"><div class="row between"><span class="k">Soundbox settlements, last 26 weeks</span><span class="chip mute" style="margin:0">synthetic</span></div>
      ${pre ? sparkline(pre.settlement.weekly) : ""}
      <div class="small muted">Typical day ${pre ? inr(pre.settlement.typical_daily) : ""} · estimated stock ${pre ? inr(pre.stock_estimate.low) + " – " + inr(pre.stock_estimate.high) : ""}</div></div>
    <div id="msgs">${state.chat.map(m => `<div class="msg ${m.role}">${esc(m.text)}</div>${m.role === "u" && m.info ? understoodChips(m.info) : ""}`).join("")}${state.busy ? statusBubble("msg") : ""}</div>`;
  const qr = (QR[s.step] || {})[state.lang] || [];
  const why = (WHY[s.step] || {})[state.lang];
  foot.classList.remove("hide");
  foot.innerHTML = `
    ${why ? `<div class="why" data-t="why"><span class="wi" aria-hidden="true">i</span><span>${esc(why)}</span></div>` : ""}
    <div class="chips">${qr.map(q => `<button class="chip" data-q="${esc(q)}">${esc(q)}</button>`).join("")}</div>
    <div class="inputrow"><button class="mic" id="micBtn" title="${esc(MICTXT.idle[state.lang] || MICTXT.idle.en)}" aria-label="${esc(MICTXT.idle[state.lang] || MICTXT.idle.en)}"><svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0"/><path d="M12 18v3"/></svg></button>
      <input type="text" id="chatIn" data-t="chat" placeholder="${esc(t("type"))}" autocomplete="off" ${state.busy ? "disabled" : ""}>
      <button class="btn" id="sendBtn" ${state.busy ? "disabled" : ""}>${esc(t("send"))}</button></div>
    <div class="mic-hint" id="micHint" aria-live="polite">${esc(MICTXT.idle[state.lang] || MICTXT.idle.en)}</div>`;
  const input = $("#chatIn", foot);
  const send = () => { const v = input.value.trim(); if (v) sendMessage(v); };
  $("#sendBtn", foot).onclick = send;
  input.onkeydown = e => { if (e.key === "Enter") send(); };
  $$("[data-q]", foot).forEach(b => b.onclick = () => { input.value = b.dataset.q; send(); });
  setupMic($("#micBtn", foot), input, send);
  body.scrollTop = body.scrollHeight;
  if (!state.busy) input.focus({ preventScroll: true });
}
function setupMic(btn, input, send) {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) { btn.title = "Voice input needs a browser with speech recognition (Chrome)"; btn.onclick = () => toast("Voice input needs Chrome or another browser with speech recognition."); return; }
  btn.onclick = () => {
    const r = new SR(); r.lang = state.s.language === "en" ? "en-IN" : "hi-IN"; r.interimResults = false;
    const hint = $("#micHint"), say = k => { if (hint) hint.textContent = MICTXT[k][state.lang] || MICTXT[k].en; };
    r.onstart = () => { btn.classList.add("rec"); say("live"); }; r.onend = () => { btn.classList.remove("rec"); say("idle"); };
    r.onresult = e => { input.value = e.results[0][0].transcript; send(); };
    r.onerror = () => toast("Could not hear you. Please try again or type.");
    r.start();
  };
}
async function sendMessage(text) {
  state.chat.push({ role: "u", text }); state.busy = true; render();
  try {
    const r = await api(`/sessions/${state.s.id}/message`, { method: "POST", json: { text } });
    state.busy = false; state.s = r;
    state.chat[state.chat.length - 1].info = { understood: r.understood, rejected: r.rejected, extraction: r.extraction };
    state.chat.push({ role: "a", text: r.reply }); speak(r.reply);
  } catch (e) {
    state.busy = false; state.chat.push({ role: "a", text: "Sorry, something went wrong: " + e.message });
  }
  await refreshAudit(); render();
}

/* ---------------------------------------------------------------- photo */
function renderPhoto(body) {
  const s = state.s, sample = `${s.merchant.id}_baseline`;
  body.innerHTML = `
    <div class="card"><h3>${esc(state.s.question)}</h3></div>
    <div class="card"><div class="thumbs"><button class="thumb on" id="useSample" data-t="photo-sample"><img src="/samples/${esc(sample)}.jpg" alt="Sample shop photo">${esc(t("photoUse"))}</button></div>
      <p class="muted tiny" style="margin-top:8px">Sample photos are illustrations drawn for this demo, not real shops.</p>
      <button class="btn block" id="doSample" style="margin-top:8px">${esc(t("photoUse"))}</button>
      <label class="btn ghost block" style="text-align:center;margin-top:8px;display:block">${esc(t("upload"))}<input type="file" id="fileIn" accept="image/jpeg,image/png,image/webp" class="sr"></label>
      <button class="btn alt block" id="skipPhoto" style="margin-top:8px">${esc(t("skip"))}</button></div>`;
  const go = async (form) => {
    body.innerHTML = `<div class="card"><h3>Reading your photo…</h3>${statusBubble("photo")}</div>`;
    try { state.s = await api(`/sessions/${state.s.id}/photo`, { method: "POST", form }); state.whatif = {}; state.whatifRes = null; }
    catch (e) { toast(e.message); }
    await refreshAudit(); render();
  };
  $("#doSample", body).onclick = () => { const f = new FormData(); f.append("sample", sample); go(f); };
  $("#fileIn", body).onchange = e => { if (e.target.files[0]) { const f = new FormData(); f.append("file", e.target.files[0]); go(f); } };
  $("#skipPhoto", body).onclick = () => { const f = new FormData(); f.append("skip", "true"); go(f); };
}

/* ---------------------------------------------------------------- review: passport + quote */
function ring(score, band) {
  const col = { Strong: "#1f9254", Standard: "#0a4aa3", Elevated: "#d98a1c", High: "#c23a3a" }[band] || "#0a4aa3";
  const C = 2 * Math.PI * 44, d = C * score / 100;
  return `<div class="ring"><svg width="104" height="104" viewBox="0 0 104 104"><circle cx="52" cy="52" r="44" fill="none" stroke="#dfe8f1" stroke-width="10"/><circle cx="52" cy="52" r="44" fill="none" stroke="${col}" stroke-width="10" stroke-linecap="round" stroke-dasharray="${d} ${C}"/></svg><div class="n"><b>${score}</b><span>${esc(band)}</span></div></div>`;
}
function meter(g) {
  const lo = -0.2, hi = 0.5, pos = v => ((Math.min(hi, Math.max(lo, v)) - lo) / (hi - lo) * 100);
  const askedOff = g.requested > hi;
  const side = v => pos(v) > 78 ? " right" : pos(v) < 18 ? " left" : "";
  return `<div class="meter" aria-label="Loading versus filed band">
    <div class="bar" style="background:#dfe8f1"></div>
    <div class="band" style="left:${pos(g.band_min)}%;width:${pos(g.band_max) - pos(g.band_min)}%;background:var(--teal-soft)"></div>
    <div class="pin applied${side(g.applied)}" style="left:${pos(g.applied)}%">applied ${pct(g.applied)}</div>
    ${g.clamped ? `<div class="pin asked${side(g.requested)}" style="left:${pos(g.requested)}%;top:-2px">${"AI asked " + pct(g.requested) + (askedOff ? " ▸" : "")}</div>` : ""}
  </div>
  <div class="row between tiny muted"><span>${pct(lo)}</span><span style="color:var(--teal);font-weight:700">insurer's filed band ${pct(g.band_min)} … ${pct(g.band_max)}</span><span>${pct(hi)}</span></div>`;
}
function renderReview(body) {
  const b = state.s.build, p = b.passport, q = b.quote, g = q.guardrail, lang = state.s.language;
  const reasonTxt = r => lang === "hi" ? r.text_hi : r.text_en;
  const adviceTxt = a => lang === "hi" ? a.text_hi : a.text_en;
  const total = q.total + (state.peak && q.peak_topup ? q.peak_topup.premium : 0);
  const w = state.whatifRes;
  body.innerHTML = `
    <div class="card"><div class="row" style="gap:14px">${ring(p.score, p.band)}
      <div><div class="k">Risk Passport</div><h3 style="font-size:17px;margin:2px 0 4px">${esc(p.band)} · Suraksha Score ${p.score}</h3>
      <div class="muted small">Higher is safer. A typical shop scores 70. Built from your answers, photo and settlement pattern.</div></div></div>
      <div style="margin-top:10px"><div class="k">Why</div>${p.reasons.length ? p.reasons.map(r => `<div class="reason"><span class="arrow ${r.direction === "raises" ? "up" : "down"}">${r.direction === "raises" ? "↑" : "↓"}</span><span>${esc(reasonTxt(r))}</span></div>`).join("") : `<div class="muted small">Nothing unusual compared with a typical shop.</div>`}</div>
      ${p.referral.required ? `<div class="flag red" data-t="referral"><b>Surveyor visit recommended.</b> ${esc(p.referral.reason)}</div>` : ""}
      ${b.flags.map(f => `<div class="flag">${esc(f.text)}</div>`).join("")}
    </div>
    ${p.advice.length ? `<div class="card"><h3>What if I fix this?</h3><div class="muted small">Tick what you could do. The score and price update; nothing is bought.</div>
      ${p.advice.map(a => `<label class="toggle"><input type="checkbox" data-w="${WHATIF_KEY[a.feature]}" ${state.whatif[WHATIF_KEY[a.feature]] ? "checked" : ""}><span style="flex:1">${esc(adviceTxt(a))}</span><span class="chip good" style="margin:0">risk −${a.risk_reduction_pct}%</span></label>`).join("")}
      <div id="whatifOut" class="small" style="margin-top:8px">${w ? whatifText(w, p, q) : ""}</div></div>` : ""}
    ${knowSheet(q)}
    <div class="card"><h3>Your quote</h3>
      <div class="small muted" style="margin-bottom:6px">${esc(q.rate_card.insurer)} · rate card ${esc(q.rate_card.version)}</div>
      ${q.lines.map(l => `<div class="qline"><span>${esc(LINE[l.key])}${l.sum_insured ? `<br><span class="muted tiny">Sum insured ${inr(l.sum_insured)}</span>` : ""}</span><b class="num">${inr(l.premium)}</b></div>`).join("")}
      <div class="qline"><span>Base premium (filed rates)</span><b class="num">${inr(q.subtotal)}</b></div>
      <div class="qline"><span>Risk loading ${pct(g.applied, 1)}${g.clamped ? ` <span class="chip warn" style="margin:0 0 0 4px">capped by filed band</span>` : ""}</span><b class="num">${inr(q.loading_amount)}</b></div>
      <div class="qline"><span>GST 18%</span><b class="num">${inr(q.gst)}</b></div>
      ${meter(g)}
      <div class="muted tiny">The AI can only <i>ask</i> for a loading. The insurer's filed band decides how much is applied.</div>
      ${q.peak_topup ? `<label class="toggle" style="margin-top:10px"><input type="checkbox" id="peak" ${state.peak ? "checked" : ""}><span style="flex:1">Festival-season top-up: extra ${inr(q.peak_topup.extra_sum_insured)} stock cover for 60 days<br><span class="muted tiny">your sales spike ${(b.settlement.peak_ratio).toFixed(2)}× in peak weeks</span></span><b class="num">${inr(q.peak_topup.premium)}</b></label>` : ""}
      <div class="qtotal"><span>Total for 1 year</span><span data-t="total">${inr(total)}</span></div>
      <div class="muted tiny">≈ ${inr(total / 12)} a month. Premium is collected in full, in advance, before cover starts.</div>
      <button class="btn block" id="payBtn" data-t="pay" style="margin-top:12px">${esc(t("pay"))} · ${inr(total)}</button>
      <div class="banner sim" style="margin:10px 0 0">Simulated payment. No money moves in this demo.</div></div>`;
  countUp($('[data-t="total"]', body), state.lastTotal || 0, total); state.lastTotal = total;
  $$("input[data-w]", body).forEach(i => i.onchange = async () => {
    state.whatif[i.dataset.w] = i.checked;
    try { state.whatifRes = await api(`/sessions/${state.s.id}/whatif`, { method: "POST", json: { extinguisher: false, wiring_fixed: false, night_cover: false, tidy: false, ...state.whatif } }); } catch (e) { toast(e.message); }
    $("#whatifOut").innerHTML = whatifText(state.whatifRes, p, q);
  });
  const pk = $("#peak", body); if (pk) pk.onchange = () => { state.peak = pk.checked; renderReview(body); };
  $("#payBtn", body).onclick = async (ev) => {
    const btn = ev.currentTarget; if (btn.disabled) return; btn.disabled = true;     // single flight; the server is idempotent too
    try { const r = await api(`/sessions/${state.s.id}/pay`, { method: "POST", json: { peak_topup: state.peak } }); state.s = r; state.payment = r.payment; await refreshAudit(); render(); }
    catch (e) { toast(e.message); btn.disabled = false; }
  };
}
function whatifText(w, p, q) {
  const move = `Score <b>${p.score} → ${w.score}</b> (${esc(w.band)})`;
  if (w.saving > 0) return `${move} · Premium <b class="num">${inr(q.total)} → ${inr(w.total)}</b> <span class="chip good" style="margin:0">save ${inr(w.saving)} / year</span>`;
  if (w.clamped) return `${move} · Premium unchanged at ${inr(q.total)}. The model still asks for ${pct(w.requested_loading)}, above the filed ceiling, so the price stays at the ceiling until the request falls below it.`;
  return `${move} · Premium ${inr(w.total)}.`;
}

/* ---------------------------------------------------------------- policy + claims */
/* Real counts from this session's audit log. No time-to-cover figure: it would measure how slowly a demo is narrated. */
function scoreboard() {
  const a = state.audit, n = t => a.filter(e => e.type === t).length;
  const r = a.filter(e => e.type === "risk_assessment").slice(-1)[0];
  return `<div class="score" data-t="score"><div><b>${n("extraction")}</b><span>answers read</span></div><div><b>${n("photo_observed")}</b><span>shop photo</span></div><div><b>0</b><span>forms filled</span></div><div><b>Never</b><span>AI set the price</span></div></div>
    ${r ? `<div class="muted tiny" style="margin:-4px 0 10px">The AI asked for ${pct(r.payload.requested_loading, 0)}; the insurer's filed band applied ${pct(r.payload.applied_loading, 0)}.</div>` : ""}`;
}
function renderPolicy(body) {
  const s = state.s, pol = s.policy, b = s.build, q = b.quote;
  const lines = Object.fromEntries(q.lines.map(l => [l.key, l.sum_insured]));
  body.innerHTML = `
    <div class="banner ok"><b>Cover is active now (simulated).</b> In a live build, cover starts once the premium reaches the insurer. Claims in the first 24 hours go to a surveyor.</div>
    ${scoreboard()}
    <div class="card policy"><div class="k">Shop policy (demo)</div><h3 style="font-size:20px;color:#fff;margin:2px 0 8px" class="mono" data-t="policy-id">${esc(pol.id)}</h3>
      <div class="row between"><span>${esc(s.merchant.name)}</span><span>${esc(s.merchant.city)}</span></div>
      <hr style="border:0;border-top:1px solid #ffffff33;margin:10px 0">
      <div class="row between"><span class="k">Starts</span><b class="num">${esc(pol.start_at.replace("T", " "))}</b></div>
      <div class="row between"><span class="k">Ends</span><b class="num">${esc(pol.end_at.slice(0, 10))}</b></div>
      <div class="row between"><span class="k">Fire cover</span><b class="num">${inr(lines.fire)}</b></div>
      <div class="row between"><span class="k">Burglary cover</span><b class="num">${inr(lines.burglary)}</b></div>
      <div class="row between"><span class="k">Premium paid</span><b class="num">${inr(pol.total_paid)}</b></div>
      ${state.payment ? `<div class="tiny" style="margin-top:8px;color:#a9d4f5">${esc(state.payment.note)} Ref <span class="mono">${esc(state.payment.ref)}</span></div>` : ""}</div>
    <button class="btn block" id="fileClaim" data-t="file-claim">File a claim</button>
    <button class="btn ghost block" id="revokeBtn" style="margin-top:8px">Withdraw my consent</button>
    <p class="muted tiny" style="margin-top:8px">A renewal reminder would be set up here in a real build, with the premium paid before the new term starts. It is not modelled in this prototype.</p>`;
  $("#fileClaim", body).onclick = () => { openClaim(); };
  $("#revokeBtn", body).onclick = revoke;
}
async function revoke() {
  if (!confirm("Withdraw consent? Photos and answers are deleted unless a policy exists.")) return;
  try { const r = await api(`/sessions/${state.s.id}/consent/revoke`, { method: "POST" }); state.s = r.session; toast(r.purged.length ? "Deleted: " + [...new Set(r.purged)].join(", ") : "Consent withdrawn. Policy record retained for servicing."); await refreshAudit(); state.claimMode = false; render(); }
  catch (e) { toast(e.message); }
}
const CLAIM_DESC = {
  fire: "A short circuit started a small fire near the rear rack. Some stock was burnt and the rest is smoke damaged.",
  theft: "The shutter lock was broken overnight and stock was stolen from the shelves.",
  water: "Water entered the shop through the roof during heavy rain and damaged stock on the lower shelves.",
  other: "Describe what happened, what was damaged and roughly when.",
};
function openClaim() {
  state.claimMode = true; state.claimResult = null;
  state.claimUi = state.claimUi || { loss: "fire", amount: 18000, desc: CLAIM_DESC.fire, sample: `${state.s.merchant.id}_fire`, days: 30 };
  render();
}
function claimSamples(loss) {
  const m = state.s.merchant.id;
  const lst = loss === "theft" ? [`${m}_theft`, `${m}_unchanged`] : [`${m}_fire`, `${m}_unchanged`, "blurry_claim"];
  return lst.map(n => state.samples.find(x => x.name === n)).filter(Boolean);
}
function renderClaimForm(body) {
  const c = state.claimUi, pol = state.s.policy;
  body.innerHTML = `
    <div class="row between"><h3>File a claim</h3><button class="chip" id="backPol" style="margin:0">← Policy</button></div>
    <div class="k" style="margin-top:8px">What happened?</div>
    <div>${["fire", "theft", "water", "other"].map(k => `<button class="chip ${c.loss === k ? "on" : ""}" data-loss="${k}">${k[0].toUpperCase() + k.slice(1)}</button>`).join("")}</div>
    <div class="k" style="margin:6px 0 4px">Amount claimed (₹)</div><input type="number" id="cAmt" value="${c.amount}" min="1000" step="1000">
    <div class="k" style="margin:10px 0 4px">Describe the loss</div><textarea id="cDesc" rows="3">${esc(c.desc)}</textarea>
    <div class="k" style="margin:10px 0 4px">Photo of the damage</div>
    <div class="thumbs">${claimSamples(c.loss).map(x => `<button class="thumb ${c.sample === x.name ? "on" : ""}" data-s="${esc(x.name)}"><img src="${esc(x.url)}" alt=""><span>${esc(x.label.replace(/\s*\(.*\)/, ""))}</span></button>`).join("")}</div>
    <label class="btn ghost block" style="text-align:center;margin-top:8px;display:block">${state.uploaded ? "Photo chosen: " + esc(state.uploaded.name) : esc(t("upload"))}<input type="file" id="cFile" accept="image/jpeg,image/png,image/webp" class="sr"></label>
    <div class="k" style="margin:10px 0 4px">Demo clock</div>
    <select id="cDays"><option value="0" ${c.days == 0 ? "selected" : ""}>Just bought the policy (0 days)</option><option value="30" ${c.days == 30 ? "selected" : ""}>30 days after cover started</option><option value="120" ${c.days == 120 ? "selected" : ""}>120 days after cover started</option></select>
    <div class="muted tiny">Demo only: lets you test a claim at different points in the policy year. Cover started ${esc(pol.start_at.replace("T", " "))}.</div>
    <button class="btn block" id="submitClaim" data-t="submit-claim" style="margin-top:12px">Submit claim</button>`;
  $("#backPol", body).onclick = () => { state.claimMode = false; render(); };
  $$("[data-loss]", body).forEach(b => b.onclick = () => { const k = b.dataset.loss; c.loss = k; c.desc = CLAIM_DESC[k]; c.sample = k === "theft" ? `${state.s.merchant.id}_theft` : `${state.s.merchant.id}_fire`; c.amount = Number($("#cAmt").value) || c.amount; state.uploaded = null; renderClaimForm(body); });
  $$("[data-s]", body).forEach(b => b.onclick = () => { c.sample = b.dataset.s; state.uploaded = null; c.amount = Number($("#cAmt").value) || c.amount; c.desc = $("#cDesc").value; renderClaimForm(body); });
  $("#cFile", body).onchange = e => { state.uploaded = e.target.files[0] || null; if (state.uploaded) c.sample = null; c.amount = Number($("#cAmt").value) || c.amount; c.desc = $("#cDesc").value; renderClaimForm(body); };
  $("#cDays", body).onchange = e => { c.days = Number(e.target.value); };
  $("#submitClaim", body).onclick = async (ev) => {
    const btn = ev.currentTarget; if (btn.disabled) return; btn.disabled = true;     // single flight: no double submit
    c.amount = Number($("#cAmt").value); c.desc = $("#cDesc").value; c.days = Number($("#cDays").value);
    const f = new FormData(); f.append("loss_type", c.loss); f.append("amount", c.amount); f.append("description", c.desc); f.append("demo_days_elapsed", c.days);
    if (state.uploaded) f.append("file", state.uploaded); else f.append("sample", c.sample);
    c.key = c.key || ((crypto.randomUUID && crypto.randomUUID()) || String(Date.now()) + Math.random());
    try { state.claimResult = await api(`/policies/${pol.id}/claims`, { method: "POST", form: f, headers: { "Idempotency-Key": c.key } }); c.key = null; await refreshAudit(); render(); }
    catch (e) { toast(e.message); btn.disabled = false; }
  };
}
const ROUTE = { fast_track: "FAST TRACK", needs_info: "NEEDS MORE INFO", surveyor: "SURVEYOR REVIEW" };
function signalChips(sigs) {
  const cls = { hard: "bad", soft: "warn", info: "mute" };
  return sigs.map(x => `<div class="flag ${x.severity === "hard" ? "red" : ""}" style="${x.severity === "info" ? "border-color:#b9cde3;background:#eef4fa" : ""}"><span class="chip ${cls[x.severity]}" style="margin:0 6px 0 0">${esc(x.severity)}</span>${esc(x.text)}</div>`).join("");
}
function renderClaimResult(body) {
  const c = state.claimResult, tr = c.triage;
  body.innerHTML = `
    <div class="row between"><h3>Claim ${esc(c.id)}</h3><button class="chip" id="backPol" style="margin:0">← Policy</button></div>
    <div class="card" style="margin-top:8px"><div class="k">Where your claim is</div><div id="trackerBox" data-t="tracker">${claimTracker(c)}</div></div>
    <div class="card"><div class="k">AI triage recommends</div><div style="margin:6px 0"><span class="route ${tr.route}" data-t="route">${ROUTE[tr.route]}</span></div>
      <div class="small">${esc(tr.reason)}</div>
      ${tr.requests.length ? tr.requests.map(r => `<div class="flag" style="margin-top:8px"><b>We need from you:</b> ${esc(r)}</div>`).join("") : ""}</div>
    <div class="photos">${c.baseline_url ? `<figure><img src="${esc(c.baseline_url)}" alt="Onboarding photo"><figcaption>Onboarding photo</figcaption></figure>` : ""}<figure><img src="${esc(c.photo_url)}" alt="Claim photo"><figcaption>Claim photo</figcaption></figure></div>
    <div class="card" style="margin-top:12px"><h3>What the checks found</h3>${signalChips(tr.signals) || '<div class="muted small">No flags.</div>'}
      <div class="muted tiny" style="margin-top:6px">Signals are screening evidence, not proof. ${tr.ai_used ? "A vision model also looked at the photo." : "No vision model was used in this run."}</div></div>
    <div class="banner ok"><b>Never auto-rejected.</b> A human reviewer makes every decision.</div>
    <button class="btn block" id="toReviewer" data-t="to-reviewer">Open in reviewer console</button>
    <button class="btn ghost block" id="another" style="margin-top:8px">File another claim</button>`;
  // keep the tracker honest: ask the server for the claim's real status, now and every few seconds while this screen is open
  const refreshTracker = async () => {
    if (document.hidden || state.tab !== "journey" || state.claimResult !== c) return;
    try { const f = await api(`/claims/${c.id}`); c.status = f.status; c.decision = f.decision; const box = $("#trackerBox"); if (box) box.innerHTML = claimTracker(c); } catch { /* keep the last known state */ }
  };
  refreshTracker(); state.trkTimer = setInterval(refreshTracker, 4000);
  $("#backPol", body).onclick = () => { state.claimMode = false; state.claimResult = null; render(); };
  $("#another", body).onclick = () => { state.claimResult = null; render(); };
  $("#toReviewer", body).onclick = () => { state.selClaim = c.id; setTab("reviewer"); };
}

/* ---------------------------------------------------------------- under the hood trace */
async function refreshAudit() {
  if (!state.s) { state.audit = []; return; }
  try { const a = await api(`/audit?session_id=${state.s.id}`); state.audit = a.entries; } catch { /* ignore */ }
  renderTrace();
}
function kv(o) { return Object.entries(o).map(([k, v]) => `<span class="chip">${esc(k)}=${esc(typeof v === "boolean" ? (v ? "yes" : "no") : v)}</span>`).join(""); }
function describe(e) {
  const p = e.payload;
  switch (e.type) {
    case "session_started": return ["Session started", `merchant <code>${esc(p.merchant)}</code> · language ${esc(p.language)}`];
    case "consent_granted": return ["Consent recorded", `${p.purposes.map(x => `<span class="chip good">${esc(x)}</span>`).join("")}<br>notice <code>${esc(p.notice_version)}</code>`];
    case "settlement_read": return ["Settlements read, after consent", `${p.days} days → typical ${inr(p.typical_daily)}/day → stock estimate ${inr(p.stock_estimate.low)} – ${inr(p.stock_estimate.high)}`];
    case "extraction": {
      const src = AI_NAMES[p.source] ? `<span class="chip good">${AI_NAMES[p.source]}</span>` : `<span class="chip warn">offline rules, not AI</span>`;
      return [`AI read the answer (${esc(p.step)})`, `${src}<code>${esc(e.model_version)}</code> · ${p.latency_ms} ms<br>${Object.keys(p.fields).length ? kv(p.fields) : '<span class="muted">nothing usable found</span>'}${(p.rejected || []).map(r => `<span class="chip bad">rejected ${esc(r.field)}: ${esc(r.reason)}</span>`).join("")}${p.note ? `<br><span class="chip warn">${esc(p.note)}</span>` : ""}<br><span class="tiny">Validator: only whitelisted, range-checked fields reach underwriting.</span>`];
    }
    case "photo_observed": return ["Shop photo read", `<code>${esc(e.model_version)}</code> · source ${esc(p.source)}<br>${kv(Object.fromEntries(Object.entries(p.observations).filter(([k, v]) => v !== null && k !== "notes")))}`];
    case "photo_skipped": return ["Photo skipped", "Quote built without a photo; a surveyor may inspect."];
    case "risk_assessment": return ["Risk model + guardrail", `<code>${esc(e.model_version)}</code> (trained on synthetic data)<br>Score <b>${p.score}</b> (${esc(p.band)}) · AI asked <b>${pct(p.requested_loading, 1)}</b> → applied <b>${pct(p.applied_loading, 1)}</b> ${p.clamped ? '<span class="chip bad">CLAMPED by filed band</span>' : '<span class="chip good">inside band</span>'}${p.referral ? '<span class="chip warn">surveyor referral</span>' : ""}<br>${p.reasons.map(r => `<span class="chip">${r.delta > 0 ? "↑" : "↓"} ${esc(r.feature)} ${r.delta > 0 ? "+" : ""}${r.delta}</span>`).join("")}<br>Total ${inr(p.total)} · rate card <code>${esc(p.rate_card)}</code>`];
    case "policy_issued": return ["Policy issued", `<code>${esc(p.policy_id)}</code> · ${inr(p.total)} · simulated payment <code>${esc(p.payment_ref)}</code>`];
    case "claim_triage": return ["Claim triaged by AI", `route <b>${esc(p.route)}</b> · ${p.vlm_used ? "vision model used" : "rules only"}<br>${p.signals.map(x => { const [c, sev] = x.split(":"); return `<span class="chip ${sev === "hard" ? "bad" : sev === "soft" ? "warn" : ""}">${esc(c)}</span>`; }).join("")}<br><span class="chip good">auto-reject: never</span><span class="chip good">human review required</span>`];
    case "claim_decision": return ["Human decision", `<b>${esc(p.action)}</b> by ${esc(p.by)}${p.note ? `<br>“${esc(p.note)}”` : ""}<br>AI had recommended <code>${esc(p.ai_recommended_route)}</code>`];
    case "consent_revoked": return ["Consent withdrawn", `purged: ${esc([...new Set(p.purged)].join(", ") || "nothing")}${p.retained && p.retained.length ? `<br>retained: ${esc(p.retained.join("; "))}` : ""}`];
    default: return [e.type, ""];
  }
}
/* Live pipeline: a step lights up only when this session has actually used it. In offline mode the "AI reads" step
   says so, so the strip can never claim an AI that did not run. */
function renderPipe(freshTypes) {
  const ev = state.audit, of = t => ev.filter(e => e.type === t);
  const ext = of("extraction"), ph = of("photo_observed"), risk = of("risk_assessment"), tri = of("claim_triage"), dec = of("claim_decision");
  const reads = ext.concat(ph), aiN = reads.filter(e => AI_NAMES[e.payload.source]).length, ruleN = reads.length - aiN;
  const rejected = ext.reduce((n, e) => n + (e.payload.rejected || []).length, 0);
  const r = risk[risk.length - 1], pending = tri.length - dec.length;
  const fresh = (...types) => (types.some(t => freshTypes.has(t)) ? " fresh" : "");
  const step = (cls, label, n, ...types) => `<span class="${cls}${fresh(...types)}">${label}${n ? `<b>${n}</b>` : ""}</span>`;
  const parts = [
    step(ext.length ? "lit" : "idle", "Merchant speaks / types", ext.length ? `×${ext.length}` : "", "extraction"),
    aiN ? step("lit", "AI reads", `×${aiN}`, "extraction", "photo_observed")
      : ruleN ? step("warn", "Offline rules read (not AI)", `×${ruleN}`, "extraction", "photo_observed")
      : step("idle", "AI reads", "", "extraction"),
    step(reads.length ? "lit" : "idle", "code validates", reads.length ? (rejected ? `×${reads.length} · ${rejected} rejected` : `×${reads.length}`) : "", "extraction"),
    step(r ? "lit" : "idle", "filed rate card prices", r ? "×1" : "", "risk_assessment"),
    r ? (r.payload.clamped ? step("warn", "guardrail clamped", `${pct(r.payload.requested_loading, 0)} → ${pct(r.payload.applied_loading, 0)}`, "risk_assessment")
                           : step("lit", "guardrail: inside band", "", "risk_assessment"))
      : step("idle", "guardrail clamps", "", "risk_assessment"),
    pending > 0 ? step("wait", "human decides claims", `${pending} pending`, "claim_triage")
      : dec.length ? step("lit", "human decided", `×${dec.length}`, "claim_decision")
      : step("idle", "human decides claims", "", "claim_decision"),
  ];
  $("#pipe").innerHTML = parts.join("<i>→</i>");
}
function renderTrace() {
  const el = $("#trace");
  renderPipe(new Set(state.audit.filter(e => !state.seen.has(e.hash)).map(e => e.type)));
  if (!state.audit.length) { el.innerHTML = `<div class="empty">Pick a merchant and start. The trace fills in as you go.</div>`; return; }
  el.innerHTML = state.audit.slice().reverse().map(e => { const [title, html] = describe(e); const fresh = !state.seen.has(e.hash); state.seen.add(e.hash); return `<div class="ev ${esc(e.type)}${fresh ? " new" : ""}"><div class="t">${esc(title)}<span>${esc(e.ts.slice(11))}</span></div><div>${html}</div><div class="h">hash ${esc(e.hash ? e.hash.slice(0, 12) : "")} ← ${esc(e.prev_hash.slice(0, 8))}</div></div>`; }).join("");
}

/* ---------------------------------------------------------------- reviewer tab */
async function loadClaims() {
  const list = await api("/claims");
  const el = $("#claimList");
  el.innerHTML = list.length ? list.map(c => `<button class="qitem ${state.selClaim === c.id ? "on" : ""}" data-c="${esc(c.id)}"><div class="row between"><b>${esc(c.merchant_name)}</b><span class="route ${c.triage.route}" style="font-size:11px">${ROUTE[c.triage.route]}</span></div><div class="muted small">${esc(c.loss_type)} · ${inr(c.amount)} · <span class="mono">${esc(c.id)}</span> · ${esc(c.status.replace("_", " "))}</div></button>`).join("") : `<div class="muted small">No claims yet. File one from the merchant journey.</div>`;
  $$("[data-c]", el).forEach(b => b.onclick = () => { state.selClaim = b.dataset.c; loadClaims(); });
  if (!state.selClaim && list.length) state.selClaim = list[0].id;
  const cur = list.find(c => c.id === state.selClaim);
  renderClaimDetail(cur);
}
/* "What changed" visual aid: both photos are shrunk to the same grid and the pixels that differ are tinted red on the
   claim photo. Same-origin images only, computed in the browser, nothing is sent anywhere. Not evidence: a different
   camera angle or light shows up too. */
function loadImg(src) { return new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = no; i.src = src; }); }
async function changeMap(baseUrl, claimUrl) {
  const [a, b] = await Promise.all([loadImg(baseUrl), loadImg(claimUrl)]);
  // Smoke or a dark room dims the whole frame, so raw colour differences flag everything. Compare brightness-normalised
  // luminance on a coarse grid instead (checked on the sample photos: unchanged 1%, theft 21%, fire 24%).
  const W = 120, H = Math.max(1, Math.round(W * b.naturalHeight / b.naturalWidth));
  const lum = img => {
    const c = document.createElement("canvas"); c.width = W; c.height = H;
    const x = c.getContext("2d", { willReadFrequently: true }); x.drawImage(img, 0, 0, W, H);
    const d = x.getImageData(0, 0, W, H).data, out = new Float32Array(W * H);
    for (let i = 0; i < out.length; i++) out[i] = .299 * d[i * 4] + .587 * d[i * 4 + 1] + .114 * d[i * 4 + 2];
    let m = 0; out.forEach(v => { m += v; }); m /= out.length;
    let s = 0; out.forEach(v => { s += (v - m) ** 2; }); s = Math.sqrt(s / out.length) + 1e-6;
    return out.map(v => (v - m) / s);
  };
  const A = lum(a), B = lum(b), OW = 240, OH = Math.round(OW * H / W), sx = OW / W, sy = OH / H;
  const out = document.createElement("canvas"); out.width = OW; out.height = OH;
  const ox = out.getContext("2d"); ox.drawImage(b, 0, 0, OW, OH);
  ox.fillStyle = "rgba(255,255,255,.5)"; ox.fillRect(0, 0, OW, OH);
  ox.fillStyle = "rgba(220,38,52,.55)";
  let changed = 0;
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    if (Math.abs(A[y * W + x] - B[y * W + x]) > 1.0) { changed++; ox.fillRect(x * sx, y * sy, Math.ceil(sx), Math.ceil(sy)); }
  }
  return { url: out.toDataURL("image/png"), pct: Math.round(changed / (W * H) * 100) };
}
function renderClaimDetail(c) {
  const el = $("#claimDetail");
  if (!c) { el.innerHTML = `<div class="muted">Select a claim, or file one in the Merchant journey tab.</div>`; return; }
  const tr = c.triage, ev = tr.evidence, dec = c.decision;
  el.innerHTML = `
    <div class="row between"><h2>${esc(c.id)} · ${esc(c.merchant_name)}</h2><span class="route ${tr.route}">${ROUTE[tr.route]}</span></div>
    <div class="muted small">${esc(c.loss_type)} claim for <b class="num">${inr(c.amount)}</b> · filed ${esc(c.created_at.replace("T", " "))}${tr.demo_days_elapsed ? ` · demo clock +${tr.demo_days_elapsed} days` : ""}</div>
    <p style="background:#eef4fa;border-radius:12px;padding:10px 12px;margin:10px 0">“${esc(c.description || "(no description)")}”</p>
    <div class="photos${c.baseline_url ? " three" : ""}" id="photoRow" ${c.baseline_url ? "" : 'style="max-width:560px"'}>${c.baseline_url ? `<figure><img src="${esc(c.baseline_url)}" alt=""><figcaption>Onboarding photo</figcaption></figure>` : ""}<figure><img src="${esc(c.photo_url)}" alt=""><figcaption>Claim photo</figcaption></figure></div>
    <h3 style="margin:16px 0 6px">AI triage: ${esc(tr.reason)}</h3>
    ${tr.surveyor_mandatory ? `<div class="banner warn"><b>Licensed surveyor required.</b> The amount is above ${inr(tr.surveyor_mandatory_above_inr)} (Insurance Act s.64UM). The AI only prepared the file.</div>`
      : tr.surveyor_mandatory_above_inr ? `<div class="muted tiny" style="margin:4px 0 8px">No surveyor is legally required below ${inr(tr.surveyor_mandatory_above_inr)}; the insurer's claims officer can decide on this evidence pack.</div>` : ""}
    ${signalChips(tr.signals)}
    <table style="margin-top:10px"><tr><th>Measured</th><th>Value</th></tr>
      ${[["Structure match vs onboarding photo (NCC)", ev.ncc_vs_baseline], ["Brightness vs onboarding photo", ev.brightness_ratio], ["Dark-pixel rise", ev.dark_fraction_rise], ["Shelf-edge drop", ev.edge_drop], ["Hours since cover started", ev.hours_since_cover_start], ["Photo sharpness / brightness", ev.quality ? `${ev.quality.sharpness} / ${ev.quality.brightness}` : null], ["Perceptual hash", ev.dhash]].filter(r => r[1] !== undefined && r[1] !== null).map(r => `<tr><td>${esc(r[0])}</td><td class="mono">${esc(r[1])}</td></tr>`).join("")}</table>
    ${ev.vlm ? `<p class="small"><b>Vision model (${esc(ev.vlm.model)}):</b> ${esc(ev.vlm.summary)}</p>` : ""}
    <div style="margin-top:14px;border-top:1px solid var(--line);padding-top:12px">
      ${dec ? `<div class="banner ok"><b>Decision: ${esc(dec.action.replace(/_/g, " "))}</b> by ${esc(dec.by)} at ${esc(dec.at.replace("T", " "))}${dec.note ? `<br>“${esc(dec.note)}”` : ""}<br><span class="tiny">AI had recommended ${esc(dec.ai_recommended_route)}.</span></div>` : `
      <div class="k">Reviewer decision (a person decides, not the AI)</div>
      <textarea id="decNote" rows="2" placeholder="Note (required to decline)" style="margin:6px 0"></textarea>
      <div class="row" style="flex-wrap:wrap">
        <button class="btn" data-d="approve_for_payment">Approve for payment</button>
        <button class="btn alt" data-d="request_info">Request info</button>
        <button class="btn ghost" data-d="send_surveyor">Send surveyor</button>
        <button class="btn danger" data-d="decline">Decline</button></div>`}</div>`;
  if (c.baseline_url) changeMap(c.baseline_url, c.photo_url).then(m => {
    const row = $("#photoRow", el);
    if (row && !row.querySelector(".chg") && state.selClaim === c.id) row.insertAdjacentHTML("beforeend", `<figure class="chg"><img src="${m.url}" alt="Map of changed areas"><figcaption>What changed: ${m.pct}% of the frame, after matching brightness. A visual aid, not proof.</figcaption></figure>`);
  }).catch(() => { /* a visual aid only: if it cannot be drawn, the two photos are still shown */ });
  $$("[data-d]", el).forEach(b => b.onclick = async () => {
    try { await api(`/claims/${c.id}/decision`, { method: "POST", json: { action: b.dataset.d, note: $("#decNote").value } }); toast("Decision recorded and logged"); loadClaims(); refreshAudit(); }
    catch (e) { toast(e.message); }
  });
}
$("#refreshClaims").onclick = loadClaims;

/* ---------------------------------------------------------------- pilot tab */
async function loadPilot() {
  const p = await api("/pilot");
  const side = (name, d, sim) => {
    const max = Math.max(1, ...d.funnel.map(f => f.n));
    return `<div class="panel" style="margin-bottom:16px">${sim ? '<div class="banner sim"><b>SIMULATED cohort.</b> Generated to fill this console. It is not evidence for anything.</div>' : '<div class="banner warn"><b>Live demo sessions.</b> Only what people clicked through in this running instance.</div>'}
      <h2>${esc(name)}</h2>
      ${d.funnel.map(f => `<div class="row" style="margin:6px 0"><div style="width:110px" class="small">${esc(f.stage.replace("_", " "))}</div><div style="flex:1"><div class="bar ${sim ? "sim" : ""}" style="width:${Math.max(4, f.n / max * 100)}%">${f.n}</div></div></div>`).join("")}
      <div class="row between" style="margin-top:12px;flex-wrap:wrap;gap:10px">
        ${d.verdict === "INSUFFICIENT SAMPLE" ? `<div><div class="k">Offer → paid</div><div style="font-size:28px;font-weight:700">—</div><div class="muted small">${d.paid} of ${d.offers} offers. A rate needs at least ${p.rule.min_offers} offers.</div></div>` : `<div><div class="k">Offer → paid</div><div style="font-size:28px;font-weight:700">${(d.rate * 100).toFixed(1)}%</div><div class="muted small">95% interval ${(d.ci95[0] * 100).toFixed(1)}% – ${(d.ci95[1] * 100).toFixed(1)}% · ${d.paid} of ${d.offers}</div></div>`}
        <span class="verdict ${esc(d.verdict.split(" ")[0])}">${esc(d.verdict)}</span></div></div>`;
  };
  $("#pilotBody").innerHTML = `<div class="grid2" style="grid-template-columns:1fr 1fr">
    <div>${side("Simulated pilot cohort", p.simulated, true)}${side("Live demo sessions", p.live, false)}</div>
    <div class="panel"><h2>The pilot, decided in advance</h2>
      <p><b>Question:</b> will Soundbox merchants who are shown an instant, personalised shop cover actually buy it?</p>
      <p><b>One metric:</b> ${esc(p.metric)}.</p>
      <p><b>Decision rule, fixed before the pilot starts:</b><br>${esc(p.rule.text)}</p>
      <table><tr><th>Window</th><td>45 days</td></tr><tr><th>Sample</th><td>about 5,000 merchants shown the offer in one or two cities</td></tr><tr><th>Control</th><td>holdout merchants see no offer</td></tr><tr><th>Also watched</th><td>claim fast-track share, surveyor rate, complaints</td></tr></table>
      <p class="muted small" style="margin-top:12px">${esc(p.note)}</p></div></div>`;
}

/* ---------------------------------------------------------------- consent + audit tab */
async function loadTrust() {
  const a = await api("/audit?limit=60");
  const cons = state.s ? (await api(`/sessions/${state.s.id}`)).consents : [];
  $("#trustBody").innerHTML = `<div class="grid2" style="grid-template-columns:1fr 1fr">
    <div>
      <div class="panel" style="margin-bottom:16px"><h2>Consent ledger</h2>${state.s ? `<div class="muted small">Session <span class="mono">${esc(state.s.id)}</span> · ${esc(state.s.merchant.name)}</div>
        <table style="margin-top:8px"><tr><th>Purpose</th><th>Granted</th><th>Expires</th><th>Status</th></tr>${cons.map(c => `<tr><td>${esc(PURPOSE_NAME[c.purpose] || c.purpose)}</td><td class="mono">${esc(c.granted_at.slice(0, 16).replace("T", " "))}</td><td class="mono">${esc(c.expires_at.slice(0, 10))}</td><td>${c.revoked_at ? '<span class="chip bad">revoked</span>' : '<span class="chip good">active</span>'}</td></tr>`).join("") || '<tr><td colspan="4" class="muted">No consent given yet.</td></tr>'}</table>
        ${cons.some(c => !c.revoked_at) ? `<button class="btn danger" id="revokeTrust" style="margin-top:10px">Withdraw consent</button>` : ""}` : `<div class="muted">Start a journey to see its consent ledger.</div>`}</div>
      <div class="panel"><h2>What the AI can and cannot do</h2><table>
        <tr><th>Can</th><td>Read the merchant's words and photos; propose a risk loading; recommend a claims route</td></tr>
        <tr><th>Cannot</th><td>Set a price outside the insurer's filed band; reject a claim; read data the merchant did not consent to; change its own limits</td></tr>
        <tr><th>Always</th><td>Leaves a hash-chained log entry with model version, input digest, reasons and guardrail result</td></tr></table></div></div>
    <div class="panel"><div class="row between"><h2>Audit log</h2><span class="chip ${a.verify.ok ? "good" : "bad"}" style="margin:0" data-t="verify">${a.verify.ok ? "✓ chain verified" : "✗ chain broken at #" + a.verify.broken_at} · ${a.verify.entries} entries</span></div>
      <div class="muted small" style="margin-bottom:8px">Each entry hashes the previous one. Editing any past row breaks verification. Latest first.</div>
      <div style="max-height:620px;overflow:auto"><table><tr><th>Time</th><th>Event</th><th>Model</th><th>Hash</th></tr>${a.entries.slice().reverse().map(e => `<tr><td class="mono">${esc(e.ts.slice(5, 16).replace("T", " "))}</td><td>${esc(e.type)}<br><span class="muted tiny">${esc(e.session_id || "")}</span></td><td class="mono tiny">${esc(e.model_version)}</td><td class="mono tiny">${esc(e.hash.slice(0, 10))}</td></tr>`).join("")}</table></div></div></div>`;
  const rb = $("#revokeTrust"); if (rb) rb.onclick = async () => { await revoke(); loadTrust(); };
}

/* ---------------------------------------------------------------- boot */
(async function init() {
  try {
    [state.health, state.merchants, state.samples, state.notice] = await Promise.all([api("/health"), api("/merchants"), api("/samples"), api("/consent/notice")]);
  } catch (e) { toast("Could not reach the API: " + e.message, 8000); }
  renderBadge(); render();
})();
