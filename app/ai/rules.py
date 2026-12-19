"""Offline rule-based Hinglish/Hindi/English parser.

This is NOT AI. It exists so the app and the tests run with no API key, and as a fallback when the
model call fails. The UI labels any response produced here as "offline rules".
"""
from __future__ import annotations

import re

_DEV_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

NEG = {"nahi", "nahin", "nhi", "nahii", "no", "not", "na", "nope", "without", "bina", "none", "dont", "don", "doesn", "doesnt", "didn", "isn", "aren", "wasn", "weren", "never", "havent", "haven", "isnt", "arent", "lack", "missing",
       "नहीं", "नही", "ना", "बिना", "नहि"}
YES = {"haan", "han", "ha", "haa", "yes", "yeah", "yep", "ji", "sahi", "theek", "thik", "correct", "ok", "okay",
       "right", "हाँ", "हां", "हा", "जी", "सही", "ठीक", "बिल्कुल"}
CLAUSE_SPLIT = re.compile(r"[,;.\n]|\b(?:aur|and|lekin|par|but|magar|jabki)\b|(?:और|लेकिन|पर|मगर)")

LPG_KW = ["gas", "cylinder", "cylindar", "silendar", "lpg", "bhatti", "fryer", "kadhai", "kadai", "chulha", "chulah",
          "stove", "tandoor", "गैस", "सिलेंडर", "सिलिंडर", "भट्टी", "कढ़ाई", "कड़ाही", "चूल्हा", "फ्रायर", "तंदूर"]
EXT_KW = ["extinguisher", "extinguishar", "extingisher", "exting", "fire safety", "agni", "bujhane", "bujhaane",
          "एक्सटिंग्विशर", "अग्निशामक", "आग बुझाने", "बुझाने", "फायर"]
WIRING_KW = ["wiring", "wire", "taar", "board", "extension", "spark", "वायरिंग", "तार", "बिजली"]
WIRING_BAD = ["purani", "puraani", "old", "kharab", "spark", "overload", "loose", "dheeli", "tuta", "ढीली", "पुरानी",
              "खराब", "स्पार्क", "ओवरलोड", "problem", "issue", "dikkat", "pareshani", "दिक्कत", "परेशानी", "समस्या"]
WIRING_GOOD = ["theek", "thik", "sahi", "nayi", "nayee", "naya", "new", "good", "fine", "ठीक", "सही", "नई", "नया"]
GUARD_KW = ["guard", "watchman", "chowkidar", "cctv", "camera", "alarm", "गार्ड", "चौकीदार", "कैमरा", "सीसीटीवी", "अलार्म"]
STAFF_KW = ["staff", "log", "people", "persons", "members", "aadmi", "employee", "worker", "naukar", "kaamgaar", "kamgar", "helper",
            "ladke", "ladka", "karmchari", "स्टाफ", "लोग", "आदमी", "नौकर", "कर्मचारी", "कारीगर", "लड़के", "हेल्पर"]
ALONE_KW = ["akela", "akele", "akeli", "alone", "sirf main", "sirf mai", "अकेला", "अकेले", "अकेली"]
NOTHING = {"kuch nahi", "kuch nahin", "nothing", "none", "कुछ नहीं", "कुछ नही", "kuch bhi nahi"}
# "I don't know" must never be read as a plain "no": the merchant may already be insured through the lender.
DONT_KNOW = ["pata nahi", "pata nhi", "pta nahi", "nahi pata", "nhi pata", "nahin pata", "maloom nahi", "malum nahi", "yaad nahi", "not sure", "dont know", "don't know",
             "do not know", "no idea", "unsure", "i am not certain", "dekhna padega", "dekhne padenge", "check karna",
             "पता नहीं", "पता नही", "मालूम नहीं", "याद नहीं", "देखना पड़ेगा", "देखने पड़ेंगे"]
# On the lender-cover question only, "maybe" also means "not sure": keep fire in the quote and tell them to ask the bank.
COVER_UNSURE = DONT_KNOW + ["shayad", "maybe", "perhaps", "शायद"]
# "saade teen lakh" = 3.5 lakh. The Devanagari word is spelled three ways: nukta as a separate mark, precomposed, or no nukta.
HALF_MORE = {"saade", "sade", "\u0938\u093e\u0922\u093c\u0947", "\u0938\u093e\u095d\u0947", "\u0938\u093e\u0922\u0947"}

NUM_WORDS = {
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "chhe": 6, "chhah": 6, "che": 6,
    "saat": 7, "aath": 8, "nau": 9, "das": 10, "gyarah": 11, "barah": 12, "pandrah": 15, "bees": 20, "pachis": 25,
    "tees": 30, "chalis": 40, "pachas": 50, "pachaas": 50, "sau": 100,
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पाँच": 5, "पांच": 5, "छह": 6, "छः": 6, "सात": 7, "आठ": 8, "नौ": 9,
    "दस": 10, "बारह": 12, "पंद्रह": 15, "बीस": 20, "पच्चीस": 25, "तीस": 30, "चालीस": 40, "पचास": 50, "सौ": 100,
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "twelve": 12, "fifteen": 15, "twenty": 20, "fifty": 50,
}
SPECIAL = {"dedh": 1.5, "डेढ़": 1.5, "डेढ": 1.5, "dhai": 2.5, "ढाई": 2.5, "sava": 1.25, "सवा": 1.25, "aadha": 0.5, "आधा": 0.5}
UNITS = {"crore": 10_000_000, "cr": 10_000_000, "karod": 10_000_000, "करोड़": 10_000_000, "करोड": 10_000_000,
         "lakh": 100_000, "lakhs": 100_000, "lac": 100_000, "lacs": 100_000, "लाख": 100_000,
         "hazaar": 1_000, "hazar": 1_000, "hajar": 1_000, "thousand": 1_000, "k": 1_000, "हज़ार": 1_000, "हजार": 1_000}


def norm(text: str) -> str:
    t = text.translate(_DEV_DIGITS).lower().replace("₹", " ").replace("rs.", " ").replace("rs", " ")
    return re.sub(r"\s+", " ", t).strip()


def tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9\.]+|[ऀ-ॿ]+", norm(text))


def has_devanagari(text: str) -> bool:
    return bool(re.search(r"[ऀ-ॿ]", text))


def parse_amount(text: str) -> int | None:
    """INR amount from phrases like '8 lakh', 'dedh lakh', 'आठ लाख', '800000', '2.5 lakh'."""
    toks = tokens(text)
    for i, tk in enumerate(toks):
        if tk in UNITS:
            unit = UNITS[tk]
            prev = toks[i - 1] if i > 0 else None
            if prev is not None:
                half = i > 1 and toks[i - 2] in HALF_MORE
                if half and re.fullmatch(r"\d+(\.\d+)?", prev):
                    return int((float(prev) + 0.5) * unit)
                if half and prev in NUM_WORDS:
                    return int((NUM_WORDS[prev] + 0.5) * unit)
                if re.fullmatch(r"\d+(\.\d+)?", prev):
                    return int(float(prev) * unit)
                if prev in SPECIAL:
                    return int(SPECIAL[prev] * unit)
                if prev in NUM_WORDS:
                    return int(NUM_WORDS[prev] * unit)
            m = re.fullmatch(r"(\d+(?:\.\d+)?)(k|l|lakh|cr)", tk)
            if m:
                return int(float(m.group(1)) * {"k": 1_000, "l": 100_000, "lakh": 100_000, "cr": 10_000_000}[m.group(2)])
    for tk in toks:
        m = re.fullmatch(r"(\d+(?:\.\d+)?)(k|l|lakh|lac|cr)", tk)
        if m:
            return int(float(m.group(1)) * {"k": 1_000, "l": 100_000, "lakh": 100_000, "lac": 100_000, "cr": 10_000_000}[m.group(2)])
    for tk in toks:
        if re.fullmatch(r"\d{5,9}", tk):
            return int(tk)
    return None


def parse_small_int(text: str) -> int | None:
    for tk in tokens(text):
        if re.fullmatch(r"\d{1,2}", tk):
            return int(tk)
    for tk in tokens(text):
        if tk in NUM_WORDS and NUM_WORDS[tk] <= 50:
            return NUM_WORDS[tk]
    return None


def _clauses(text: str) -> list[str]:
    return [c.strip() for c in CLAUSE_SPLIT.split(norm(text)) if c and c.strip()]


def _clause_has(clause: str, kws: list[str]) -> bool:
    return any(k in clause for k in kws)


def _negated(clause: str) -> bool:
    return any(t in NEG for t in tokens(clause))


def _unsure(text: str) -> bool:
    n = norm(text)
    return any(k in n for k in DONT_KNOW)


def presence(text: str, kws: list[str]) -> bool | None:
    """True/False if a clause mentions the keyword (False when negated), None when not mentioned.
    A clause that says "no idea" / "pata nahi" is not an answer, so it is skipped: unknown is never read as "no"."""
    found = None
    for c in _clauses(text):
        if _clause_has(c, kws) and not _unsure(c):
            found = not _negated(c)
            if found is False:
                return False
    return found


def yes_no(text: str) -> bool | None:
    t = tokens(text)
    for tk in t:
        if tk in NEG:
            return False
    for tk in t:
        if tk in YES:
            return True
    return None


def nothing_said(text: str) -> bool:
    n = norm(text)
    return any(p in n for p in NOTHING)


def extract(step: str, text: str) -> dict:
    out: dict = {}
    if step == "stock":
        amt = parse_amount(text)
        yn = yes_no(text)
        if amt is not None:
            out["stock_confirmed"] = False
            out["stock_value_inr"] = amt
        elif yn is not None and not _unsure(text):
            out["stock_confirmed"] = yn
    elif step == "hazards":
        lpg, ext = presence(text, LPG_KW), presence(text, EXT_KW)
        if lpg is None and ext is None and nothing_said(text):
            lpg, ext = False, False
        if lpg is not None:
            out["lpg_or_fryer"] = lpg
        if ext is not None:
            out["extinguisher"] = ext
        for c in _clauses(text):
            if _clause_has(c, WIRING_KW) and not _unsure(c):
                if _clause_has(c, WIRING_BAD) and not _negated(c):
                    out["wiring_concern"] = True
                elif _clause_has(c, WIRING_GOOD) or _negated(c):
                    out["wiring_concern"] = False
    elif step == "premises":
        n = norm(text)
        if any(k in n for k in ALONE_KW):
            out["staff"] = 0
        else:
            for c in _clauses(text):
                if _clause_has(c, STAFF_KW) or (len(_clauses(text)) == 1 and not _clause_has(c, GUARD_KW)):
                    num = parse_small_int(c)
                    if num is not None:
                        out["staff"] = num
                        break
                    if _clause_has(c, STAFF_KW) and _negated(c):
                        out["staff"] = 0
                        break
        g = presence(text, GUARD_KW)
        if g is not None:
            out["night_cover"] = g
        elif nothing_said(text):
            out["night_cover"] = False
    elif step == "cover":
        n = norm(text)
        if any(k in n for k in COVER_UNSURE):
            out["existing_fire_cover"] = False        # keep them covered for now, but say so out loud in the quote
            out["existing_cover_unsure"] = True
        else:
            yn = yes_no(text)
            if yn is not None:
                out["existing_fire_cover"] = yn
    return out


ACK = {
    "hi": ["ठीक है, समझ गया।", "ठीक है।", "जी, नोट कर लिया।"],
    "hinglish": ["Theek hai, samajh gaya.", "Theek hai.", "Ji, note kar liya."],
    "en": ["Got it.", "Okay.", "Noted."],
}
