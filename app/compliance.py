"""DPDP-style consent: purpose-limited, versioned, expiring and revocable."""
from __future__ import annotations

NOTICE_VERSION = "dpdp-notice-2026-12-demo"
REQUIRED = ("settlement_read", "ai_assess")
OPTIONAL = ("photo_ai",)

PURPOSES = {
    "settlement_read": {
        "required": True,
        "en": "Read my last 6 months of Paytm settlement totals to estimate my stock and price my cover. Used only for this quote and my policy.",
        "hi": "मेरी पिछले 6 महीनों की Paytm सेटलमेंट रकम पढ़ें, ताकि माल का अंदाज़ा और प्रीमियम तय हो सके। सिर्फ़ इसी कोट और पॉलिसी के लिए।",
    },
    "ai_assess": {
        "required": True,
        "en": "Use an AI model to understand what I say or type during onboarding. The AI only reads my answers; it cannot set my price.",
        "hi": "ऑनबोर्डिंग में मेरी बात समझने के लिए AI मॉडल इस्तेमाल करें। AI सिर्फ़ मेरे जवाब पढ़ता है; वह मेरा प्रीमियम तय नहीं कर सकता।",
    },
    "photo_ai": {
        "required": False,
        "en": "Analyse my shop photos (now and in a future claim) to check fire, theft and wiring risk. Optional: without it, a surveyor may inspect instead.",
        "hi": "मेरी दुकान की फ़ोटो (अभी और क्लेम में) देखकर आग, चोरी और वायरिंग का जोखिम जाँचें। वैकल्पिक: इसके बिना सर्वेयर जाँच कर सकता है।",
    },
}


def missing_required(active: set[str]) -> list[str]:
    return [p for p in REQUIRED if p not in active]
