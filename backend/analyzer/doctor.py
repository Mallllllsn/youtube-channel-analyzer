"""AI Channel Doctor — rule-based, evidence-backed (labelled as such).

Optional LLM hook: set CREATORLENS_LLM_KEY to enable a future LLM
explanation layer. Off by default; nothing is sent anywhere without it.
"""
from __future__ import annotations

import os

from .i18n import pick, t


def _weaknesses_public(a: dict) -> list[dict]:
    """Measured weaknesses from a public audit analysis dict."""
    w = []
    s = a.get("scores", {})
    if a.get("last_upload_days") is not None and a["last_upload_days"] > 14:
        w.append({"area": "activity", "severity": 3,
                  "evidence": f"last upload {a['last_upload_days']:.0f} days ago"})
    if a.get("max_gap_days") and a["max_gap_days"] > 14:
        w.append({"area": "consistency", "severity": 2,
                  "evidence": f"longest recent gap {a['max_gap_days']:.0f} days"})
    sa, la = a.get("short_avg_views"), a.get("long_avg_views")
    if sa and la and a.get("n_shorts", 0) >= 3 and a.get("n_longs", 0) >= 3:
        if sa > la * 1.5:
            w.append({"area": "shorts_first", "severity": 2,
                      "evidence": f"Shorts avg {sa:.0f} views vs long {la:.0f}"})
        elif la > sa * 1.5:
            w.append({"area": "long_first", "severity": 2,
                      "evidence": f"long avg {la:.0f} views vs Shorts {sa:.0f}"})
    if s.get("packaging") is not None and s["packaging"] < 60:
        w.append({"area": "packaging", "severity": 3,
                  "evidence": f"packaging score {s.get('packaging')}/100, "
                              f"avg title length {a.get('avg_title_len') or 0:.0f} chars"})
    g = a.get("growth_views_per_day_pct")
    if g is not None and g < -20:
        w.append({"area": "growth_down", "severity": 3,
                  "evidence": f"views/day of recent videos {g:.0f}% vs previous set (age-normalized)"})
    if not w:
        w.append({"area": "keep_going", "severity": 1,
                  "evidence": f"overall score {s.get('overall')}/100, no major measured weakness"})
    return sorted(w, key=lambda x: -x["severity"])


ACTIONS = {
    "activity": ("इस हफ़्ते 2 video डालो, फिर तय दिन रखो",
                 "Is hafte 2 video daalo, phir tay din rakho",
                 "Publish 2 videos this week, then fix upload days"),
    "consistency": ("एक ही दिन/समय पर डालने की लय बनाओ, बीच में लंबा अंतर न हो",
                    "Ek hi din/samya par daalne ki lay banao, lamba antar na ho",
                    "Fix a regular upload day/time; avoid long gaps"),
    "shorts_first": ("Shorts ज़्यादा चल रहे हैं — हर लंबे video से 2-3 Shorts काटो, मुख्य line से शुरू करो",
                     "Shorts zyada chal rahe hain — har lambe video se 2-3 Shorts kaato, mukhya line se shuru karo",
                     "Shorts outperform — cut 2-3 Shorts per long video, start at the main line"),
    "long_first": ("लंबे video ज़्यादा चल रहे हैं — लंबे पर ध्यान दो, Shorts सिर्फ़ झलक के लिए",
                   "Lambe video zyada chal rahe hain — lambe par dhyaan do",
                   "Long videos outperform — focus there, Shorts as teasers"),
    "packaging": ("Title 30-70 अक्षर, एक अंक या सवाल, thumbnail पर 3-4 बड़े शब्द",
                  "Title 30-70 akshar, ek ank ya sawaal, thumbnail par 3-4 bade shabd",
                  "Titles 30-70 chars with a number/question; 3-4 big words on thumbnail"),
    "growth_down": ("हाल के video की views/day गिरी है — सबसे चले video का विषय/ढंग दोहराओ, शुरुआत के 30 सेकंड कसो",
                    "Haal ke video ki views/day giri hai — sabse chale video ka vishay dohrao",
                    "Recent views/day fell — repeat your best video's topic/format, tighten first 30s"),
    "keep_going": ("लय बनाए रखो, हर हफ़्ते एक प्रयोग करो और नतीजा नापो",
                   "Lay banaye rakho, har hafte ek prayog karo aur natija naapo",
                   "Keep the rhythm; run one experiment a week and measure it"),
}


def doctor_public(a: dict, lang: str = "hi") -> dict:
    weaknesses = _weaknesses_public(a)
    # Doctor ki har salah measured weakness se banti hai = aapke data se.
    # (packaging wali salah me title-number hissa aam salah hai, isliye
    # use general_tip label milta hai.)
    recs = [{"area": w["area"], "evidence": w["evidence"],
             "evidence_label": ("general_tip" if w["area"] == "packaging"
                                else "from_your_data"),
             "evidence_label_text": t(
                 "general_tip" if w["area"] == "packaging"
                 else "from_your_data", lang),
             "action": pick(lang, *ACTIONS[w["area"]])} for w in weaknesses]
    return {"title": t("doctor_title", lang), "rule_based": True,
            "llm_enabled": bool(os.environ.get("CREATORLENS_LLM_KEY")),
            "recommendations": recs,
            "plan_30_days": plan_30_days(weaknesses, lang)}


def plan_30_days(weaknesses: list[dict], lang: str = "hi") -> dict:
    areas = [w["area"] for w in weaknesses]
    def act(area):
        return pick(lang, *ACTIONS[area])
    weeks = [
        {"week": 1, "focus": act(areas[0]),
         "measure": pick(lang, "हर video के 7 दिन के views लिखो",
                         "Har video ke 7 din ke views likho",
                         "Record 7-day views for every video")},
        {"week": 2, "focus": act(areas[1] if len(areas) > 1 else "packaging"),
         "measure": pick(lang, "Title/thumbnail बदले video का CTR देखो (Studio CSV)",
                         "Title/thumbnail badle video ka CTR dekho (Studio CSV)",
                         "Check CTR of repackaged videos (Studio CSV)")},
        {"week": 3, "focus": act("shorts_first" if "shorts_first" in areas else "consistency"),
         "measure": pick(lang, "Shorts बनाम लंबे की views/day तुलना करो",
                         "Shorts vs lambe ki views/day tulna karo",
                         "Compare Shorts vs long views/day")},
        {"week": 4, "focus": pick(lang, "सबसे अच्छे video जैसा एक और बनाओ, फिर दोबारा audit करो",
                                  "Sabse achche video jaisa ek aur banao, phir dobara audit karo",
                                  "Make one more like your best video, then re-audit"),
         "measure": pick(lang, "पुरानी रिपोर्ट से score और views/day मिलाओ",
                         "Purani report se score aur views/day milao",
                         "Compare score and views/day with the saved report")},
    ]
    return {"title": t("plan_title", lang), "weeks": weeks}
