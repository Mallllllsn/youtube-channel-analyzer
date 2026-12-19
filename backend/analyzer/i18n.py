"""Hindi / Hinglish / English strings for main outputs."""
from __future__ import annotations

LANGS = ("hi", "hinglish", "en")

S = {
    "doctor_title": {
        "hi": "चैनल डॉक्टर (नियम-आधारित, सबूत के साथ)",
        "hinglish": "Channel Doctor (rule-based, saboot ke saath)",
        "en": "Channel Doctor (rule-based, evidence-backed)",
    },
    "plan_title": {
        "hi": "30 दिन का विकास प्लान",
        "hinglish": "30 din ka growth plan",
        "en": "30-day growth plan",
    },
    "weak_evidence": {
        "hi": "कमज़ोर सबूत — सिर्फ़ संकेत है, पक्का नियम नहीं",
        "hinglish": "kamzor saboot — sirf sanket hai, pakka niyam nahi",
        "en": "weak evidence — a hint, not a proven rule",
    },
    "score_note": {
        "hi": "यह score हमारे तय नियमों से बना है, YouTube का आधिकारिक formula नहीं है। हर हिस्से का formula और सबूत नीचे है।",
        "hinglish": "Ye score hamare tay niyamo se bana hai, YouTube ka official formula nahi hai. Har hisse ka formula aur saboot neeche hai.",
        "en": "This score uses our published rules, not an official YouTube formula. Formula and evidence for each part are below.",
    },
    "from_your_data": {
        "hi": "आपके data से", "hinglish": "Aapke data se",
        "en": "From your data"},
    "general_tip": {
        "hi": "आम सलाह", "hinglish": "Aam salah", "en": "General tip"},
    "not_enough_data": {
        "hi": "data अभी कम है", "hinglish": "data abhi kam hai",
        "en": "not enough data yet"},
    "week": {"hi": "हफ़्ता", "hinglish": "Hafta", "en": "Week"},
}


def t(key: str, lang: str) -> str:
    return S.get(key, {}).get(lang) or S.get(key, {}).get("en", key)


def pick(lang: str, hi: str, hinglish: str, en: str) -> str:
    return {"hi": hi, "hinglish": hinglish, "en": en}.get(lang, en)
