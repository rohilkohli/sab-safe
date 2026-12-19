/* Sab Safe prototype: the merchant-app shell around the journey.
   This stands in for the host app a Soundbox merchant already opens every day (home, Soundbox, settlements, tabs), so that
   Sab Safe is judged as a feature inside that app and not as a separate website. The home numbers are synthetic.
   No third-party logo or wordmark is used. Every reported figure names its source. Vanilla JS, no build step.
   Loaded after app.js: it uses app.js globals (state, api, render, esc, inr, pct, sleep, toast, TRADE, COLORS, openClaim, refreshAudit). */
"use strict";

/* ---------------------------------------------------------------- sources for the problem story */
const SRC = {
  yourstory: { name: "YourStory", url: "https://yourstory.com/smbstory/insurance-companies-unlock-untouched-msme-sector-business-protection" },
  knn: { name: "KNN, citing NI-MSME", url: "https://knnindia.co.in/news/newsdetails/msme/survey-reveals-low-insurance-awareness-among-indian-small-businesses" },
  gic: { name: "General Insurance Council", url: "https://www.gicouncil.in/news-media/gic-in-the-news/msme-fire-claims-in-india-fixing-under-insurance-and-document-readiness/" },
  ilo: { name: "ILO", url: "https://www.ilo.org/resource/article/emerging-insight-why-insurance-failed-adequately-support-small-business" },
  scale: { name: "Paytm blog, May 2026", url: "https://paytm.com/blog/payments/paytm-merchant-payments-network-1-51-crore-storefronts/" },
  anchor: { name: "YourStory, Nov 2025", url: "https://yourstory.com/2025/11/paytms-q2-ai-soundbox-cautious-postpaid-revival-bnpl-lending" },
  settle: { name: "Paytm business help", url: "https://business.paytm.com/blog/merchant-support" },
  shop: { name: "Paytm Business", url: "https://paytm.business" },
};
const srcLink = k => `<a class="src" href="${SRC[k].url}" target="_blank" rel="noopener noreferrer">${esc(SRC[k].name)}</a>`;

/* ---------------------------------------------------------------- strings (Hindi, Hinglish, English) */
const H = {
  hello: { hi: "नमस्ते", hinglish: "Namaste", en: "Hello" },
  yday: { hi: "कल का कलेक्शन", hinglish: "Kal ka collection", en: "Yesterday's collection" },
  settleToday: { hi: "आज बैंक में आएगा", hinglish: "Aaj bank mein aayega", en: "Settles to your bank today" },
  vsWeek: { hi: "पिछले हफ़्ते से", hinglish: "pichhle hafte se", en: "vs last week" },
  viewAll: { hi: "सभी देखें ›", hinglish: "Sab dekhein ›", en: "View all ›" },
  recentPay: { hi: "हाल के पेमेंट", hinglish: "Haal ke payments", en: "Recent payments" },
  qaQr: { hi: "QR दिखाएँ", hinglish: "QR dikhayein", en: "Show QR" },
  qaSettle: { hi: "सेटलमेंट", hinglish: "Settlement", en: "Settlements" },
  qaSoundbox: { hi: "Soundbox", hinglish: "Soundbox", en: "Soundbox" },
  qaCover: { hi: "Sab Safe", hinglish: "Sab Safe", en: "Sab Safe" },
  sbOnline: { hi: "कनेक्टेड · 94%", hinglish: "Connected · 94%", en: "Connected · 94%" },
  tabHome: { hi: "होम", hinglish: "Home", en: "Home" },
  tabSettle: { hi: "सेटलमेंट", hinglish: "Settlement", en: "Settlements" },
  tabQr: { hi: "मेरा QR", hinglish: "Mera QR", en: "My QR" },
  tabBima: { hi: "Sab Safe", hinglish: "Sab Safe", en: "Sab Safe" },
  qrTitle: { hi: "दुकान QR (डेमो)", hinglish: "Dukaan QR (demo)", en: "Shop QR (demo)" },
  qrSub: { hi: "ग्राहक किसी भी UPI ऐप से स्कैन कर सकते हैं", hinglish: "Customer kisi bhi UPI app se scan kar sakte hain", en: "Customers can scan with any UPI app" },
  qrNote: { hi: "यह डेमो QR चित्र है। असली पेमेंट कोड नहीं है।", hinglish: "Yeh demo QR chitra hai. Asli payment code nahi hai.", en: "Demo QR illustration for this prototype. Not a real payment code." },
  qrShare: { hi: "QR शेयर करें", hinglish: "QR share karein", en: "Share QR" },
  qrCopied: { hi: "डेमो QR जानकारी कॉपी हो गई", hinglish: "Demo QR jaankari copy ho gayi", en: "Demo QR details copied" },
  sbPlay: { hi: "▶ सुनिए: दिन के अंत में Soundbox संदेश", hinglish: "▶ Suniye: din ke ant mein Soundbox sandesh", en: "▶ Hear closing-time Soundbox offer" },
  sbPay: { hi: "आज का कुल कलेक्शन {n} — कल बैंक में आएगा", hinglish: "Aaj ka total collection {n} — kal bank mein aayega", en: "Today's total collection {n} — settles tomorrow" },
  sbNudge: {
    hi: "क्या आपकी दुकान का माल कवर में है? Sab Safe से दो मिनट में देखिए।",
    hinglish: "Kya aapki dukaan ka maal cover mein hai? Sab Safe se do minute mein dekhiye.",
    en: "Is your shop's stock covered? Check in two minutes with Sab Safe.",
  },
  snTitleGrow: { hi: "बिक्री इस हफ़्ते {d} बढ़ी है", hinglish: "Bikri is hafte {d} badhi hai", en: "Sales are up {d} this week" },
  snBodyGrow: {
    hi: "क्या दुकान का बढ़ा हुआ माल कवर में है? अपने सेटलमेंट से सही कवर देखिए।",
    hinglish: "Kya dukaan ka badha hua maal cover mein hai? Apne settlement se sahi cover dekhiye.",
    en: "Is your extra stock covered? Size your cover from your settlements.",
  },
  snTitleBase: { hi: "सेटलमेंट से सही कवर", hinglish: "Settlement se sahi cover", en: "Size cover from settlements" },
  snBodyBase: {
    hi: "लंबे फ़ॉर्म नहीं। दो मिनट में बोलकर देखिए कि आपके माल का सही कवर कितना होगा।",
    hinglish: "Lambe form nahi. Do minute mein bolkar dekhiye ki aapke maal ka sahi cover kitna hoga.",
    en: "No long forms. Check the right cover for your stock by voice in two minutes.",
  },
  sbYes: { hi: "हाँ, दिखाइए", hinglish: "Haan, dikhaiye", en: "Yes, show me" },
  sbLater: { hi: "बाद में", hinglish: "Baad mein", en: "Later" },
  ssNew: { hi: "नया", hinglish: "Naya", en: "New" },
  ssLine: {
    hi: "आपकी दुकान, माल और स्टाफ़ का कवर। बोलकर, दो मिनट में।",
    hinglish: "Aapki dukaan, maal aur staff ka cover. Bolkar, do minute mein.",
    en: "Cover for your shop, stock and staff. By voice, in two minutes.",
  },
  ssStat: { hi: "लगभग 85% छोटे कारोबार बिना बीमा के हैं", hinglish: "Lagbhag 85% chhote karobaar bina bima ke hain", en: "Nearly 85% of small businesses are uninsured" },
  ssCta: { hi: "कवर देखिए · 2 मिनट", hinglish: "Cover dekhiye · 2 minute", en: "See my cover · 2 min" },
  ssWhy: { hi: "यह क्यों ज़रूरी है?", hinglish: "Yeh kyun zaroori hai?", en: "Why this matters" },
  ssActive: { hi: "कवर चालू है", hinglish: "Cover chalu hai", en: "Cover is active" },
  ssView: { hi: "पॉलिसी देखिए", hinglish: "Policy dekhiye", en: "View policy" },
  ssClaim: { hi: "नुकसान हुआ? क्लेम करें", hinglish: "Nuksaan hua? Claim karein", en: "Had a loss? File a claim" },
  ssNewQuote: { hi: "नया कोटेशन (डेमो)", hinglish: "Naya quote (demo)", en: "New quote (demo)" },
  demoShop: { hi: "डेमो: दुकान बदलिए", hinglish: "Demo: dukaan badlein", en: "Demo: switch shop" },
  setTitle: { hi: "सेटलमेंट", hinglish: "Settlements", en: "Settlements" },
  settled: { hi: "बैंक में पहुँचा", hinglish: "Bank mein pahunch gaya", en: "Settled" },
  arriving: { hi: "आज आएगा", hinglish: "Aaj aayega", en: "Arriving today" },
  setTrust: {
    hi: "Sab Safe आपके सेटलमेंट तभी पढ़ता है जब आप हाँ कहते हैं। आप कभी भी वापस ले सकते हैं।",
    hinglish: "Sab Safe aapke settlement tabhi padhta hai jab aap haan kehte hain. Aap kabhi bhi wapas le sakte hain.",
    en: "Sab Safe reads your settlements only when you say yes. You can withdraw any time.",
  },
  hubTag: { hi: "दुकान का बीमा, अपनी ज़ुबान में।", hinglish: "Dukaan ka bima, apni zubaan mein.", en: "Shop insurance, in your own language." },
  hubProb: { hi: "समस्या", hinglish: "Samasya", en: "The problem" },
  hubHow: { hi: "कैसे काम करता है", hinglish: "Kaise kaam karta hai", en: "How it works" },
  hubFix: { hi: "Sab Safe में", hinglish: "Sab Safe mein", en: "In Sab Safe" },
  hubTrust: {
    hi: "AI कीमत तय नहीं करता। कीमत बीमा कंपनी की तय दर से बनती है, और क्लेम का फ़ैसला इंसान करता है।",
    hinglish: "AI price tay nahi karta. Price insurer ki tay dar se banta hai, aur claim ka faisla insaan karta hai.",
    en: "The AI does not set the price. The price comes from the insurer's filed rates, and a person decides every claim.",
  },
};
const hs = k => (H[k] && (H[k][state.lang] || H[k].en)) || k;
const pick3 = o => o[state.lang] || o.en;

/* The problem, each row with its reported figure, the source, and what Sab Safe does about it. */
const PROB = [
  { stat: { hi: "85%", hinglish: "85%", en: "85%" }, src: "yourstory",
    text: { hi: "छोटे कारोबार बिना बीमा के हैं।", hinglish: "chhote karobaar bina bima ke hain.", en: "of small businesses are uninsured." },
    fix: { hi: "बीमा वहीं, जहाँ आप रोज़ आते हैं: Soundbox ऐप में, बोलकर, दो मिनट में।", hinglish: "Bima wahin, jahan aap roz aate hain: Soundbox app mein, bolkar, do minute mein.", en: "Cover right where you already are: the Soundbox app, by voice, in two minutes." } },
  { stat: { hi: "₹12 / ₹20 लाख", hinglish: "₹12 / ₹20 lakh", en: "₹12 of ₹20 lakh" }, src: "gic",
    text: { hi: "तक का क्लेम, जब नुकसान ₹20 लाख था और माल की सिर्फ़ 60% कीमत बताई गई थी।", hinglish: "tak ka claim, jab nuksaan ₹20 lakh tha aur maal ki sirf 60% keemat bataayi gayi thi.", en: "is the most paid on a ₹20 lakh loss when only 60% of the stock value was declared." },
    fix: { hi: "माल का अंदाज़ा आपके सेटलमेंट से लगता है, आप पक्का करते हैं। सही रकम, सही कवर।", hinglish: "Maal ka andaza aapke settlement se lagta hai, aap pakka karte hain. Sahi amount, sahi cover.", en: "We estimate your stock from your settlements and you confirm it. Right amount, right cover." } },
  { stat: { hi: "गलतफ़हमी", hinglish: "Galatfehmi", en: "Misplaced trust" }, src: "ilo",
    text: { hi: "कई कारोबारी मान लेते हैं कि कुछ सामान कवर है, जबकि नहीं होता।", hinglish: "Kai karobaari maan lete hain ki kuch saaman cover hai, jabki nahi hota.", en: "Many firms wrongly believed some uninsured assets were covered." },
    fix: { hi: "हम पूछते हैं कि बैंक की पॉलिसी पहले से है या नहीं, और एक पन्ने में बताते हैं क्या कवर नहीं है।", hinglish: "Hum poochte hain ki bank ki policy pehle se hai ya nahi, aur ek page mein batate hain kya cover nahi hai.", en: "We ask whether your lender already insures you, and one page says what is not covered." } },
  { stat: { hi: "कागज़ गुम", hinglish: "Kaagaz gum", en: "Papers lost" }, src: "gic",
    text: { hi: "आग के बाद कागज़ अक्सर गुम या जल जाते हैं, इससे क्लेम में देरी और विवाद होते हैं।", hinglish: "Aag ke baad kaagaz aksar gum ya jal jaate hain, isse claim mein deri aur vivaad hote hain.", en: "After a fire, documents are often missing or destroyed, which delays claims and causes disputes." },
    fix: { hi: "दुकान की फ़ोटो पहले से रहती है। क्लेम फ़ोन से, फ़ोटो के साथ। AI छाँटता है, इंसान फ़ैसला करता है।", hinglish: "Dukaan ki photo pehle se rehti hai. Claim phone se, photo ke saath. AI chhaanta hai, insaan faisla karta hai.", en: "Your shop photo is on file in advance. Claim from your phone with a photo. The AI sorts it; a person decides." } },
];
const MOMENTS = [
  { t: { hi: "पता चला", hinglish: "Pata chala", en: "You notice" }, d: { hi: "Soundbox या होम स्क्रीन पर एक सवाल: क्या माल कवर में है?", hinglish: "Soundbox ya home screen par ek sawal: kya maal cover mein hai?", en: "A question on the Soundbox or home screen: is your stock covered?" } },
  { t: { hi: "समझा", hinglish: "Samjha", en: "You understand" }, d: { hi: "चार आसान सवाल, बोलकर। हर सवाल के साथ वजह बताई जाती है।", hinglish: "Chaar aasaan sawal, bolkar. Har sawal ke saath wajah batayi jaati hai.", en: "Four easy questions, by voice. Every question says why it is asked." } },
  { t: { hi: "कोटेशन", hinglish: "Quote", en: "Your quote" }, d: { hi: "बीमा कंपनी की तय दर से कीमत, और साफ़ लिखा कि क्या कवर है, क्या नहीं।", hinglish: "Insurer ki tay dar se price, aur saaf likha ki kya cover hai, kya nahi.", en: "A price from the insurer's filed rates, and plainly what is and is not covered." } },
  { t: { hi: "भुगतान", hinglish: "Bhugtaan", en: "You pay" }, d: { hi: "UPI से प्रीमियम पहले, फिर कवर चालू (डेमो में भुगतान नकली है)।", hinglish: "UPI se premium pehle, phir cover chalu (demo mein payment nakli hai).", en: "Premium by UPI first, then cover starts (the payment is simulated in this demo)." } },
  { t: { hi: "कुछ हो जाए तो", hinglish: "Kuch ho jaye to", en: "If something happens" }, d: { hi: "फ़ोन से फ़ोटो और दो लाइन। AI छाँटता है, इंसान फ़ैसला करता है।", hinglish: "Phone se photo aur do line. AI chhaanta hai, insaan faisla karta hai.", en: "A photo and two lines from your phone. The AI sorts it; a person decides." } },
];

/* ---------------------------------------------------------------- icons (stroke, 24px grid) */
const ICON = {
  home: '<path d="M3 11l9-8 9 8"/><path d="M5 10v10h5v-6h4v6h5V10"/>',
  list: '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 8h8M8 12h8M8 16h5"/>',
  qr: '<rect x="3" y="3" width="7" height="7" rx="1.2"/><rect x="14" y="3" width="7" height="7" rx="1.2"/><rect x="3" y="14" width="7" height="7" rx="1.2"/><path d="M14 14h3v3h-3zM20 14v3M14 20h3M20 20h.01"/>',
  shield: '<path d="M12 3l8 3v6c0 4.5-3.2 8-8 9-4.8-1-8-4.5-8-9V6l8-3z"/><path d="M8.5 12l2.5 2.5 4.5-5"/>',
  speaker: '<path d="M4 9v6h4l5 4V5L8 9H4z"/><path d="M16 9a4 4 0 010 6M18.5 6.5a8 8 0 010 11"/>',
  wallet: '<rect x="3" y="6" width="18" height="13" rx="2.5"/><path d="M3 10h18M16 14.5h2"/>',
};
const svg = (name, px = 22) => `<svg viewBox="0 0 24 24" width="${px}" height="${px}" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICON[name]}</svg>`;

/* ---------------------------------------------------------------- journey stepper (merchant-facing) */
const PHASE = [
  { hi: "अनुमति", hinglish: "Anumati", en: "Consent" },
  { hi: "सवाल", hinglish: "Sawal", en: "Questions" },
  { hi: "फ़ोटो", hinglish: "Photo", en: "Photo" },
  { hi: "कोटेशन", hinglish: "Quote", en: "Quote" },
  { hi: "कवर", hinglish: "Cover", en: "Cover" },
];
const PHASE_OF = { consent: 0, stock: 1, hazards: 1, premises: 1, cover: 1, photo: 2, review: 3, paid: 4 };
const Q_ORDER = ["stock", "hazards", "premises", "cover"];
function renderStepper() {
  const el = $("#stepper"), s = state.s;
  if (!s || state.claimMode || !(s.step in PHASE_OF)) { el.classList.add("hide"); el.innerHTML = ""; return; }
  const cur = PHASE_OF[s.step], qi = Q_ORDER.indexOf(s.step);
  el.classList.remove("hide");
  el.innerHTML = PHASE.map((p, i) => {
    const st = i < cur || (i === cur && s.step === "paid") ? "done" : i === cur ? "now" : "todo";
    const label = pick3(p) + (st === "now" && qi >= 0 ? ` ${qi + 1}/4` : "");
    return `<li class="${st}"${st === "now" ? ' aria-current="step"' : ""}><span class="sd">${st === "done" ? "✓" : i + 1}</span><span>${esc(label)}</span></li>`;
  }).join("");
}

/* ---------------------------------------------------------------- host app: tabs and data */
const merchantNow = () => state.merchants.find(m => m.id === state.merchantId) || state.merchants[0];
function renderHostTabs() {
  const el = $("#hostTabs");
  const tabs = [["home", "home", "tabHome"], ["settle", "list", "tabSettle"], ["qr", "qr", "tabQr"], ["bima", "shield", "tabBima"]];
  el.innerHTML = tabs.map(([k, ic, lb]) => `<button class="${state.hostTab === k ? "on" : ""}" data-ht="${k}"${state.hostTab === k ? ' aria-current="page"' : ""}>${svg(ic)}<span>${esc(hs(lb))}</span></button>`).join("");
  $$("button", el).forEach(b => b.onclick = () => { state.hostTab = b.dataset.ht; render(); });
}
async function loadHome(id) {
  if (state.home[id] !== undefined) return;
  try { state.home[id] = await api(`/merchants/${encodeURIComponent(id)}/home`); }
  catch (e) { state.home[id] = false; toast("Home numbers unavailable: " + e.message); }
}
function renderHost(body) {
  renderHostTabs();
  const id = state.merchantId, d = state.home[id];
  if (d === undefined) {
    body.innerHTML = `<div class="skel" aria-hidden="true"><i></i><i></i><i></i></div>`;
    loadHome(id).then(() => { if (!state.s && state.merchantId === id) render(); });
    return;
  }
  body.scrollTop = 0;
  if (state.hostTab === "settle") return hostSettle(body, d);
  if (state.hostTab === "qr") return hostQr(body);
  if (state.hostTab === "bima") return hostBima(body);
  return hostHome(body, d);
}
async function startJourney(opts = {}) {
  try {
    if ("speechSynthesis" in window) speechSynthesis.cancel();
    if (opts && opts.voiceOn) {
      state.speak = true;
      const sb = $("#speakBtn"); if (sb) sb.textContent = "🔊 On";
    }
    const s = await api("/sessions", { method: "POST", json: { merchant_id: state.merchantId, language: state.lang } });
    state.s = s; state.chat = []; await refreshAudit(); render();
  } catch (e) { toast(e.message); }
}
async function openPolicy(thenClaim) {
  try {
    state.s = await api(`/sessions/${encodeURIComponent(state.policies[state.merchantId])}`); state.chat = [];
    await refreshAudit();
    if (thenClaim) openClaim(); else render();
  } catch (e) { toast(e.message); }
}
function voice(text) {     // explicit action by the person (they tapped play), so it speaks even if the reply read-aloud toggle is off
  if (typeof playTtsOrBrowser === "function") return playTtsOrBrowser(text, state.lang);
  if (!("speechSynthesis" in window)) return;
  const u = new SpeechSynthesisUtterance(text); u.lang = /[ऀ-ॿ]/.test(text) ? "hi-IN" : "en-IN";
  speechSynthesis.cancel(); speechSynthesis.speak(u);
}
const wkLoc = () => (state.lang === "hi" ? "hi-IN" : "en-IN");
const dayOf = iso => new Date(iso + "T00:00:00");

/* ---------------------------------------------------------------- host app: home */
function collCard(d) {
  const max = Math.max(...d.daily.map(x => x.amount)) || 1, up = d.delta >= 0;
  const p1 = Math.max(20, d.demo_payment || 250);
  const p2 = Math.max(10, Math.round(p1 * 0.6 / 10) * 10);
  return `<div class="p4b-hero">
    <div class="row between">
      <div class="row" style="gap:7px"><span class="live-dot" aria-hidden="true"></span><span class="p4b-hk">${esc(hs("yday"))}</span></div>
      <button type="button" class="p4b-link" id="viewAllSet">${esc(hs("viewAll"))}</button>
    </div>
    <div class="p4b-amt-row">
      <div class="p4b-big num" id="collAmt">${inr(d.yesterday)}</div>
      <span class="p4b-trend ${up ? "up" : "dn"}">${pct(d.delta, 0)} ${esc(hs("vsWeek"))}</span>
    </div>
    <div class="p4b-sub">${esc(hs("settleToday"))}</div>
    <div class="cbars p4b-bars" role="img" aria-label="${esc(d.daily.map(x => dayOf(x.date).toLocaleDateString(wkLoc(), { weekday: "short" }) + " " + inr(x.amount)).join(", "))}">${d.daily.map((x, idx) =>
      `<span class="cb" style="--i:${idx}"><span class="cbt"><i style="height:${Math.max(5, Math.round(x.amount / max * 44))}px"></i></span><em>${esc(dayOf(x.date).toLocaleDateString(wkLoc(), { weekday: "short" }))}</em></span>`).join("")}</div>
    <div class="p4b-feed">
      <div class="p4b-fk"><span>${esc(hs("recentPay"))}</span><span class="tiny muted">synthetic</span></div>
      <div class="p4b-tx"><span class="p4b-txi">₹</span><div><b>UPI · Customer</b><div class="tiny muted">Just now</div></div><span class="num p4b-txa">+${inr(p1)}</span></div>
      <div class="p4b-tx"><span class="p4b-txi">₹</span><div><b>UPI · Soundbox</b><div class="tiny muted">18 min ago</div></div><span class="num p4b-txa">+${inr(p2)}</span></div>
    </div>
  </div>`;
}
function ssCard(m, pid) {
  if (pid) return `<div class="ss on">
    <div class="row between"><span class="ssh"><span class="ssi">${svg("shield", 18)}</span>Sab Safe</span><span class="chip good" style="margin:0">● ${esc(hs("ssActive"))}</span></div>
    <button class="btn block" id="viewPol" style="margin-top:12px">${esc(hs("ssView"))}</button>
    <button class="btn ghost block" id="claimQuick" style="margin-top:8px">${esc(hs("ssClaim"))}</button>
    <button class="lnk" id="newQuote">${esc(hs("ssNewQuote"))}</button>
  </div>`;
  return `<div class="ss">
    <div class="row between"><span class="ssh"><span class="ssi">${svg("shield", 18)}</span>Sab Safe</span><span class="newtag">${esc(hs("ssNew"))}</span></div>
    <div class="sst">${esc(hs("ssLine"))}</div>
    <div class="ssstat"><span class="num">85%</span><span>${esc(hs("ssStat"))}<br>${srcLink("yourstory")} <span class="muted tiny">(reported)</span></span></div>
    <button class="btn block" id="startBtn" data-t="start">${esc(hs("ssCta"))}</button>
    <button class="lnk" id="whyBtn">${esc(hs("ssWhy"))}</button>
  </div>`;
}
function hostHome(body, d) {
  const m = merchantNow(), pid = state.policies[m.id];
  const first = m.owner.split(" ")[0], honor = state.lang === "hi" ? " जी" : state.lang === "hinglish" ? " ji" : "";
  body.innerHTML = `<div class="p4b-home p4b-stagger">
    <div class="p4b-top">
      <div class="greet"><div><div class="p4b-hi">${esc(hs("hello"))}</div><b class="gname">${esc(first + honor)}</b></div>
        <div class="langs" role="group" aria-label="Language">${[["hi", "हिन्दी"], ["hinglish", "Hinglish"], ["en", "English"]].map(([k, v]) => `<button class="chip ${state.lang === k ? "on" : ""}" data-l="${k}" aria-pressed="${state.lang === k}">${v}</button>`).join("")}</div></div>
    </div>
    <div class="p4b-wrap">
      ${d ? collCard(d) : ""}
      <div class="p4b-grid" role="group" aria-label="Quick actions">
        <button type="button" class="p4b-qa" id="qaQr"><span class="p4b-qai">${svg("qr", 20)}</span><span>${esc(hs("qaQr"))}</span></button>
        <button type="button" class="p4b-qa" id="qaSet"><span class="p4b-qai">${svg("wallet", 20)}</span><span>${esc(hs("qaSettle"))}</span></button>
        <button type="button" class="p4b-qa" id="qaSbx"><span class="p4b-qai">${svg("speaker", 20)}</span><span>${esc(hs("qaSoundbox"))}</span></button>
        <button type="button" class="p4b-qa" id="qaCov"><span class="p4b-qai">${svg("shield", 20)}${pid ? "" : '<i class="p4b-newdot" aria-hidden="true"></i>'}</span><span>${esc(hs("qaCover"))}</span></button>
      </div>
      ${ssCard(m, pid)}
      <div class="card sbx" id="sbxCard">
        <div class="row between">
          <div class="row"><span class="sbi">${svg("speaker", 20)}</span><div><b>Soundbox</b><div class="muted tiny mono">${esc(m.soundbox_id)}</div></div></div>
          <span class="p4b-status"><span class="live-dot" aria-hidden="true"></span>${esc(hs("sbOnline"))}</span>
        </div>
        <div class="sb-eq" aria-hidden="true"><i></i><i></i><i></i><i></i><i></i></div>
        <button class="btn alt block" id="sbPlay" style="margin-top:8px">${esc(hs("sbPlay"))}</button>
        <div id="sbVoice" class="voice" aria-live="polite"></div>
        <div class="tiny muted" style="margin-top:8px">Simulated voice from your browser. A real Soundbox offer would need the merchant's opt-in and the device maker's approval.</div>
      </div>
      <div class="k" style="margin:8px 2px 6px">${esc(hs("demoShop"))}</div>
      <div class="shopsw">${state.merchants.map(x => `<button class="swb ${x.id === m.id ? "on" : ""}" data-m="${esc(x.id)}" aria-pressed="${x.id === m.id}" title="${esc(x.name)}"><span class="avatar sm" style="background:${COLORS[x.trade]}">${esc(x.name[0])}</span><span>${esc(x.name.split(" ")[0])}</span></button>`).join("")}</div>
      <p class="muted tiny" style="margin:6px 2px 0">Demo merchants and numbers are synthetic. This home screen stands in for the host app's own dashboard. Nothing here is a real payments or insurer system.</p>
    </div>
  </div>`;
  if (d && !state.counted[m.id]) { state.counted[m.id] = true; countUp($("#collAmt", body), 0, d.yesterday); }
  $$("[data-l]", body).forEach(b => b.onclick = () => { state.lang = b.dataset.l; render(); });
  $$(".swb", body).forEach(b => b.onclick = () => {
    state.merchantId = b.dataset.m;
    const x = state.merchants.find(y => y.id === b.dataset.m); if (x && x.default_language) state.lang = x.default_language;
    render();
  });
  const va = $("#viewAllSet", body); if (va) va.onclick = () => { state.hostTab = "settle"; render(); };
  $("#qaQr", body).onclick = () => { state.hostTab = "qr"; render(); };
  $("#qaSet", body).onclick = () => { state.hostTab = "settle"; render(); };
  $("#qaSbx", body).onclick = () => { const c = $("#sbxCard", body); if (c) c.scrollIntoView({ behavior: "smooth", block: "center" }); playSoundbox(); };
  $("#qaCov", body).onclick = () => { if (pid) openPolicy(false); else startJourney(); };
  const go = $("#startBtn", body); if (go) go.onclick = startJourney;
  const why = $("#whyBtn", body); if (why) why.onclick = () => { state.hostTab = "bima"; render(); };
  const vp = $("#viewPol", body); if (vp) vp.onclick = () => openPolicy(false);
  const cq = $("#claimQuick", body); if (cq) cq.onclick = () => openPolicy(true);
  const nq = $("#newQuote", body); if (nq) nq.onclick = () => { delete state.policies[m.id]; render(); };
  $("#sbPlay", body).onclick = playSoundbox;
}
async function playSoundbox() {
  const el = $("#sbVoice");
  if (!el || state.sbBusy) return;
  const card = $("#sbxCard");
  state.sbBusy = true;
  if (card) card.classList.add("playing");
  const d = state.home[state.merchantId], closing = hs("sbPay").replace("{n}", inr((d && d.yesterday) || 12400)), nudge = hs("sbNudge");
  const alive = () => document.body.contains(el);
  el.classList.add("live");
  el.innerHTML = `<div class="vline">${svg("speaker", 16)}<span>${esc(closing)}</span></div>`;
  el.scrollIntoView({ block: "nearest", behavior: "smooth" });     // the voice box sits below the button, so bring it into view
  voice(closing);
  await sleep(2300);
  if (!alive()) { state.sbBusy = false; if (card) card.classList.remove("playing"); return; }
  el.insertAdjacentHTML("beforeend", `<div class="vline nudge">${svg("shield", 16)}<span>${esc(nudge)}</span></div>
    <div class="vact"><button class="btn sm" id="sbYes">${esc(hs("sbYes"))}</button><button class="chip" id="sbLater" style="margin:0">${esc(hs("sbLater"))}</button></div>`);
  el.scrollIntoView({ block: "nearest", behavior: "smooth" });
  voice(nudge);
  state.sbBusy = false;
  setTimeout(() => { if (card) card.classList.remove("playing"); }, 2600);
  $("#sbYes", el).onclick = () => { if (card) card.classList.remove("playing"); startJourney({ voiceOn: true }); };
  $("#sbLater", el).onclick = () => { if ("speechSynthesis" in window) speechSynthesis.cancel(); if (card) card.classList.remove("playing"); el.classList.remove("live"); el.innerHTML = ""; };
}

/* ---------------------------------------------------------------- host app: shop QR (demo illustration) */
function demoQrSvg() {
  const cells = [];
  for (let y = 0; y < 9; y++) for (let x = 0; x < 9; x++) {
    const corner = (x < 3 && y < 3) || (x > 5 && y < 3) || (x < 3 && y > 5);
    if (corner || ((x * 7 + y * 13) % 3 === 0)) cells.push(`<rect x="${14 + x * 12}" y="${14 + y * 12}" width="9" height="9" rx="2" fill="#002970"/>`);
  }
  return `<svg class="p4b-qr-svg" viewBox="0 0 136 136" width="168" height="168" role="img" aria-label="Demo QR illustration">
    <rect x="2" y="2" width="132" height="132" rx="14" fill="#fff" stroke="#dfe8f1" stroke-width="2"/>
    ${cells.join("")}
    <circle cx="68" cy="68" r="15" fill="#00baf2"/>
    <text x="68" y="73" text-anchor="middle" fill="#002970" font-size="14" font-weight="700" font-family="Poppins,sans-serif">₹</text>
  </svg>`;
}
function hostQr(body) {
  const m = merchantNow(), pid = state.policies[m.id];
  body.innerHTML = `<div class="p4b-pad p4b-stagger">
    <div class="card p4b-qr">
      <div class="k">${esc(hs("qrTitle"))}</div>
      <h3 style="font-size:20px;margin:4px 0 2px">${esc(m.name)}</h3>
      <div class="muted small">${esc(m.city)} · <span class="mono">${esc(m.soundbox_id)}</span></div>
      <div class="p4b-qr-box">${demoQrSvg()}</div>
      <div class="small" style="color:var(--teal);font-weight:600">${esc(hs("qrSub"))}</div>
      <div class="tiny muted" style="margin-top:4px">${esc(hs("qrNote"))}</div>
      <button class="btn alt block" id="shareQr" style="margin-top:14px">${esc(hs("qrShare"))}</button>
    </div>
    ${pid ? "" : `<div class="card snudge"><div class="row" style="gap:10px;align-items:flex-start"><span class="ssi">${svg("shield", 18)}</span><div><b>Sab Safe</b><div class="small muted">${esc(hs("ssLine"))}</div></div></div><button class="btn sm block" id="qrCovBtn" style="margin-top:10px">${esc(hs("ssCta"))}</button></div>`}
  </div>`;
  $("#shareQr", body).onclick = async () => {
    const txt = `${m.name} (${m.city}) · ${m.soundbox_id} — Demo QR (Sab Safe prototype)`;
    try { if (navigator.clipboard && navigator.clipboard.writeText) await navigator.clipboard.writeText(txt); } catch { /* ignore */ }
    toast(hs("qrCopied"));
  };
  const qc = $("#qrCovBtn", body); if (qc) qc.onclick = () => startJourney();
}

/* ---------------------------------------------------------------- host app: settlements */
function hostSettle(body, d) {
  if (!d) { body.innerHTML = `<div class="card"><h3>${esc(hs("setTitle"))}</h3><div class="muted">Numbers are unavailable right now.</div></div>`; return; }
  const rows = d.daily.slice().reverse().map((x, i) => {
    const dt = dayOf(x.date);
    return `<div class="setl"><div><b>${esc(dt.toLocaleDateString(wkLoc(), { day: "numeric", month: "short" }))}</b><div class="muted tiny">${esc(dt.toLocaleDateString(wkLoc(), { weekday: "long" }))}</div></div>
      <div class="num">${inr(x.amount)}</div><span class="chip ${i === 0 ? "info" : "good"}">${esc(hs(i === 0 ? "arriving" : "settled"))}</span></div>`;
  }).join("");
  const hasPol = !!state.policies[state.merchantId];
  const grow = d.delta > 0;
  const nudgeHtml = hasPol ? "" : `<div class="card snudge">
    <div class="row" style="align-items:flex-start;gap:10px"><span class="ssi">${svg("shield", 18)}</span>
      <div style="flex:1"><b>${esc(grow ? hs("snTitleGrow").replace("{d}", pct(d.delta, 0)) : hs("snTitleBase"))}</b>
        <div class="small muted" style="margin-top:2px">${esc(hs(grow ? "snBodyGrow" : "snBodyBase"))}</div></div></div>
    <button class="btn sm block" id="setNudgeBtn" style="margin-top:10px">${esc(hs("ssCta"))}</button>
  </div>`;
  body.innerHTML = `<div class="card"><h3>${esc(hs("setTitle"))}</h3>${rows}
      <div class="tiny muted" style="margin-top:8px">Settled to the bank the next day, as in the host app's help pages (${srcLink("settle")}). Synthetic numbers.</div></div>
    ${nudgeHtml}
    <div class="card trustc"><div class="row" style="align-items:flex-start;gap:10px"><span class="ssi">${svg("shield", 18)}</span><div>${esc(hs("setTrust"))}</div></div></div>`;
  const sn = $("#setNudgeBtn", body); if (sn) sn.onclick = () => startJourney();
}

/* ---------------------------------------------------------------- host app: Sab Safe hub (problem first) */
function hostBima(body) {
  const pid = state.policies[state.merchantId];
  body.innerHTML = `
    <div class="hub-h"><h3>Sab Safe</h3><div class="hubtag">${esc(hs("hubTag"))}</div></div>
    <div class="k" style="margin:2px 2px 8px">${esc(hs("hubProb"))}</div>
    ${PROB.map(p => `<div class="prob"><div class="ps">${esc(pick3(p.stat))}</div><div>${esc(pick3(p.text))} ${srcLink(p.src)}</div>
      <div class="pf"><b>${esc(hs("hubFix"))}</b>${esc(pick3(p.fix))}</div></div>`).join("")}
    <div class="tiny muted" style="margin:-2px 2px 12px">Reported figures from the linked sources. This prototype did not measure them.</div>
    <div class="k" style="margin:6px 2px 8px">${esc(hs("hubHow"))}</div>
    <ol class="moments">${MOMENTS.map(x => `<li><b>${esc(pick3(x.t))}</b><div class="small">${esc(pick3(x.d))}</div></li>`).join("")}</ol>
    <div class="card trustc"><div class="row" style="align-items:flex-start;gap:10px"><span class="ssi">${svg("shield", 18)}</span><div>${esc(hs("hubTrust"))}</div></div></div>
    ${pid ? `<button class="btn block" id="viewPol">${esc(hs("ssView"))}</button>` : `<button class="btn block" id="startBtn" data-t="start">${esc(hs("ssCta"))}</button>`}`;
  const go = $("#startBtn", body); if (go) go.onclick = startJourney;
  const vp = $("#viewPol", body); if (vp) vp.onclick = () => openPolicy(false);
}

/* ---------------------------------------------------------------- right panel before the journey starts: the problem, for the room */
function storyHtml() {
  const row = p => `<div class="srow"><div class="st">${esc(p.stat.en)}</div><div>${esc(p.text.en)} ${srcLink(p.src)}<div class="fx">→ ${esc(p.fix.en)}</div></div></div>`;
  return `<div class="story">
    <div class="eyebrow">The problem</div>
    <div class="lede">Small shops are uninsured, underinsured, or wrongly sure they are covered.</div>
    ${PROB.map(row).join("")}
    <div class="tiny" style="color:var(--hood-mut);margin-top:4px">Reported figures from the linked sources. This prototype did not measure them.</div>
    <div class="eyebrow">Why the Soundbox is the place to fix it</div>
    <ul>
      <li>One payments network reports 1.51 crore merchant subscriptions, and its Soundbox speaks 11 Indian languages. ${srcLink("scale")}</li>
      <li>YourStory's read of that company's Q2 call: each Soundbox subscription is an anchor point and a gateway for cross-selling loans, insurance and marketing. ${srcLink("anchor")}</li>
      <li>Daily settlements already show how big a shop is, so cover can be sized from data, not from a form.</li>
    </ul>
    <div class="eyebrow">What is not new, and what is</div>
    <p>Shop insurance is already sold inside payments apps. ${srcLink("shop")} What is new here is the how: the AI listens in the merchant's language, code prices inside the insurer's filed band, a person decides every claim, and each step leaves an audit trail.</p>
    <div class="tryit">Try it on the left: tap <b>See my cover</b>, or play the Soundbox offer first. The trace fills in here as you go.</div>
  </div>`;
}
