"""Conversation flow: what is asked at each step, in Hindi, Hinglish and English.

The code, not the model, decides which question comes next. The model only reads the answer.
"""
from __future__ import annotations

LANGS = ("hi", "hinglish", "en")


def inr(n: float) -> str:
    n = float(n)
    if n >= 1e7:
        return f"₹{n / 1e7:.2f} crore"
    if n >= 1e5:
        return f"₹{n / 1e5:.1f} lakh"
    return f"₹{int(round(n)):,}"


def pick(d: dict, lang: str) -> str:
    return d.get(lang) or d["en"]


def stock_question(lang: str, low: float, high: float, trade_label: str) -> str:
    return pick({
        "hi": f"आपके पिछले 6 महीनों के Soundbox सेटलमेंट देखकर लगता है कि दुकान में लगभग {inr(low)} से {inr(high)} का माल होगा। क्या यह सही है? अगर नहीं, तो अंदाज़न कितना माल है?",
        "hinglish": f"Aapke pichhle 6 mahine ke Soundbox settlement dekhkar lagta hai ki dukaan mein lagbhag {inr(low)} se {inr(high)} ka maal hoga. Kya yeh sahi hai? Agar nahi, to andaazan kitna maal hai?",
        "en": f"From your last 6 months of Soundbox settlements, your {trade_label} probably holds about {inr(low)} to {inr(high)} of stock. Is that right? If not, roughly how much is it?",
    }, lang)


QUESTIONS = {
    "stock_value": {
        "hi": "ठीक है। कृपया माल की अंदाज़न कीमत बताइए, जैसे \"8 लाख\" (कम से कम ₹10,000)।",
        "hinglish": "Theek hai. Kripya maal ki andaazan keemat batayein, jaise \"8 lakh\" (kam se kam ₹10,000).",
        "en": "Okay. Please tell me the approximate value of your stock, for example \"8 lakh\" (at least ₹10,000).",
    },
    "hazards": {
        "hi": "अब सुरक्षा के बारे में: क्या दुकान में गैस सिलेंडर, चूल्हा/भट्टी या कढ़ाई (फ्रायर) है? फायर एक्सटिंग्विशर है? और वायरिंग कैसी है?",
        "hinglish": "Ab suraksha ke baare mein: kya dukaan mein gas cylinder, chulha/bhatti ya kadhai (fryer) hai? Fire extinguisher hai? Aur wiring kaisi hai?",
        "en": "Now safety: is there a gas cylinder, stove/tandoor or deep fryer in the shop? Is there a fire extinguisher? And how is the wiring?",
    },
    "premises": {
        "hi": "दुकान में आपके अलावा कितने लोग काम करते हैं? और क्या रात को गार्ड या CCTV है?",
        "hinglish": "Dukaan mein aapke alawa kitne log kaam karte hain? Aur kya raat ko guard ya CCTV hai?",
        "en": "Besides you, how many people work in the shop? And is there a night guard or CCTV?",
    },
    "cover": {
        "hi": "एक और बात, ताकि आपको दो बार पैसे न देने पड़ें: क्या लोन के साथ बैंक ने इस दुकान की फायर पॉलिसी करवाई है? हाँ, नहीं, या पता नहीं?",
        "hinglish": "Ek aur baat, taaki aapko do baar paisa na dena pade: kya loan ke saath bank ne is dukaan ki fire policy karwayi hai? Haan, nahi, ya pata nahi?",
        "en": "One more thing, so you do not pay twice: did your bank or lender make you take a fire policy for this shop, for example with a loan? Yes, no, or not sure?",
    },
    "photo": {
        "hi": "आख़िर में, दुकान के अंदर की एक साफ़ फ़ोटो भेजिए। यही आगे क्लेम में तुलना के काम आएगी।",
        "hinglish": "Aakhir mein, dukaan ke andar ki ek saaf photo bhejiye. Yehi aage claim mein tulna ke kaam aayegi.",
        "en": "Last step: send one clear photo of the inside of your shop. It is also what a future claim photo is compared with.",
    },
    "review": {
        "hi": "आपका रिस्क पासपोर्ट और कोट तैयार है। नीचे देखिए।",
        "hinglish": "Aapka Risk Passport aur quote taiyaar hai. Neeche dekhiye.",
        "en": "Your Risk Passport and quote are ready. See below.",
    },
}

CLARIFY = {
    "stock_confirmed": {
        "hi": "क्या यह अंदाज़ा सही है? \"हाँ\" बोलिए, या अपना अंदाज़ा बताइए।",
        "hinglish": "Kya yeh andaaza sahi hai? \"Haan\" boliye, ya apna andaaza batayein.",
        "en": "Is that estimate right? Say \"yes\", or tell me your own figure."},
    "lpg_or_fryer": {
        "hi": "क्या दुकान में गैस सिलेंडर, चूल्हा या कढ़ाई है? हाँ या नहीं बताइए।",
        "hinglish": "Kya dukaan mein gas cylinder, chulha ya kadhai hai? Haan ya nahi batayein.",
        "en": "Is there a gas cylinder, stove or fryer in the shop? Yes or no please."},
    "extinguisher": {
        "hi": "क्या दुकान में फायर एक्सटिंग्विशर है? हाँ या नहीं बताइए।",
        "hinglish": "Kya dukaan mein fire extinguisher hai? Haan ya nahi batayein.",
        "en": "Is there a fire extinguisher in the shop? Yes or no please."},
    "wiring_concern": {
        "hi": "और वायरिंग कैसी है? पुरानी, ढीली या स्पार्क करने वाली है, या ठीक है?",
        "hinglish": "Aur wiring kaisi hai? Purani, dheeli ya spark karne wali hai, ya theek hai?",
        "en": "And the wiring: is it old, loose or sparking, or is it fine?"},
    "staff": {
        "hi": "आपके अलावा कितने लोग काम करते हैं? संख्या बताइए (अकेले हों तो 0)।",
        "hinglish": "Aapke alawa kitne log kaam karte hain? Sankhya batayein (akele hon to 0).",
        "en": "How many people work with you? Give a number (0 if you work alone)."},
    "night_cover": {
        "hi": "क्या रात को गार्ड या CCTV है? हाँ या नहीं बताइए।",
        "hinglish": "Kya raat ko guard ya CCTV hai? Haan ya nahi batayein.",
        "en": "Is there a night guard or CCTV? Yes or no please."},
    "existing_fire_cover": {
        "hi": "क्या बैंक या लोन के साथ इस दुकान की फायर पॉलिसी पहले से है? हाँ, नहीं, या पता नहीं बताइए।",
        "hinglish": "Kya bank ya loan ke saath is dukaan ki fire policy pehle se hai? Haan, nahi, ya pata nahi batayein.",
        "en": "Is there already a fire policy on this shop through your bank or a loan? Say yes, no, or not sure."},
}
NOT_UNDERSTOOD = {
    "hi": "माफ़ कीजिए, मैं समझ नहीं पाया।", "hinglish": "Maaf kijiye, main samajh nahi paya.", "en": "Sorry, I did not catch that.",
}
VALUE_REJECTED = {
    "hi": "वह रकम मैं इस्तेमाल नहीं कर सकता (₹10,000 से ₹5 करोड़ के बीच होनी चाहिए)।",
    "hinglish": "Woh rakam main istemaal nahi kar sakta (₹10,000 se ₹5 crore ke beech honi chahiye).",
    "en": "I can't use that amount (it must be between ₹10,000 and ₹5 crore).",
}

NEXT_STEP = {"stock": "hazards", "hazards": "premises", "premises": "cover", "cover": "photo"}

TRADE_LABEL = {"kirana": "general store", "sweets": "sweet shop", "electronics": "electronics shop",
               "pharmacy": "pharmacy", "garments": "garment shop"}
