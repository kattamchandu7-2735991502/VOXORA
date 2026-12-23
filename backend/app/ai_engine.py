from __future__ import annotations

import base64
import json
import math
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import httpx
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy.orm import Session

from .config import settings
from .models import Attachment, Department, Grievance, User

try:
    import pytesseract
    from PIL import Image

    HAS_TESSERACT = True
except Exception:
    HAS_TESSERACT = False


DEPARTMENTS_CANONICAL: list[str] = [
    "Water Supply",
    "Electricity",
    "Roads and Infrastructure",
    "Sanitation",
    "Healthcare",
    "Education",
    "Public Safety",
    "Municipal Services",
    "Agriculture",
    "Transportation",
    "Pensions and Welfare",
    "Corruption",
    "Other Government Services",
]

# Curated multilingual training corpus for local scikit-learn TF-IDF + LogisticRegression
TRAINING_CORPUS: list[tuple[str, str]] = [
    # Water Supply
    ("no drinking water supply in our ward for three days dry taps", "Water Supply"),
    ("water pipeline burst leaking heavily flooding the street", "Water Supply"),
    ("contaminated muddy foul smelling drinking water coming from tap", "Water Supply"),
    ("low water pressure overhead tank empty morning supply stopped", "Water Supply"),
    ("broken water valve pipe leakage wasting clean water near main road", "Water Supply"),
    ("damaged underground water pipe line leaking water onto asphalt road", "Water Supply"),
    ("borewell pump broken colony water shortage tanker needed", "Water Supply"),
    ("पानी की सप्लाई बंद है नल में गंदा पानी आ रहा है पाइपलाइन फट गई", "Water Supply"),
    ("త్రాగునీరు రావడం లేదు పైప్‌లైన్ పగిలిపోయి నీరు లీక్ అవుతోంది", "Water Supply"),
    ("குடிநீர் விநியோகம் இல்லை குழாய் உடைந்து தண்ணீர் கசிவு", "Water Supply"),
    ("ಕುಡಿಯುವ ನೀರು ಬರುತ್ತಿಲ್ಲ ಪೈಪ್‌ಲೈನ್ ಒಡೆದಿದೆ", "Water Supply"),
    ("കുടിവെള്ളം ലഭിക്കുന്നില്ല പൈപ്പ് പൊട്ടി വെള്ളം ഒഴുകുന്നു", "Water Supply"),
    ("পানীয় জল আসছে না পাইপলাইন ফেটে জল লিক হচ্ছে", "Water Supply"),
    ("paani nahi aa raha pipe phat gaya leakage", "Water Supply"),
    ("neellu ravatledu pipeline pagilipoyindi", "Water Supply"),
    # Electricity
    ("power cut blackout electricity outage since morning transformer burst", "Electricity"),
    ("streetlights not working dark road broken lamp pole at night", "Electricity"),
    ("voltage fluctuation burning appliances loose hanging electric wire", "Electricity"),
    ("electricity meter billing error wrong high power bill", "Electricity"),
    ("sparking electric pole short circuit live wire danger", "Electricity"),
    ("street light outage near bus stop safety issue", "Electricity"),
    ("बिजली गुल है स्ट्रीट लाइट खराब है ट्रांसफार्मर जल गया", "Electricity"),
    ("కరెంట్ పోయింది వీధి దీపాలు పని చేయడం లేదు ట్రాన్స్‌ఫార్మర్ పాడైంది", "Electricity"),
    ("மின்சாரம் இல்லை தெரு விளக்குகள் எரியவில்லை", "Electricity"),
    ("ವಿದ್ಯುತ್ ಇಲ್ಲ ಬೀದಿ ದೀಪಗಳು ಕೆಲಸ ಮಾಡುತ್ತಿಲ್ಲ", "Electricity"),
    ("വൈദ്യുതി ഇല്ല തെരുവ് വിളക്ക് കത്തുന്നില്ല", "Electricity"),
    ("বিদ্যুৎ নেই স্ট্রিটলাইট কাজ করছে না", "Electricity"),
    # Roads and Infrastructure
    ("huge potholes damaged road near school children injured", "Roads and Infrastructure"),
    ("broken footpath asphalt caved in sunken road waterlogging", "Roads and Infrastructure"),
    ("road resurfacing repair needed after excavation trench left open", "Roads and Infrastructure"),
    ("bridge railing damaged culvert collapsed traffic blocked", "Roads and Infrastructure"),
    ("unpaved muddy road speed breaker missing accident prone junction", "Roads and Infrastructure"),
    ("सड़क पर बड़े गड्ढे हैं स्कूल के पास रास्ता खराब है", "Roads and Infrastructure"),
    ("రోడ్డు గుంతల మయం అయింది పాఠశాల వద్ద రోడ్డు పాడైంది", "Roads and Infrastructure"),
    ("சாலையில் பெரிய பள்ளங்கள் உள்ளன பழுதுபார்க்க வேண்டும்", "Roads and Infrastructure"),
    ("ರಸ್ತೆಯಲ್ಲಿ ದೊಡ್ಡ ಗುಂಡಿಗಳಿವೆ ದುರಸ್ತಿ ಬೇಕು", "Roads and Infrastructure"),
    ("റോഡിൽ വലിയ കുഴികൾ ഉണ്ട് നന്നാക്കണം", "Roads and Infrastructure"),
    ("রাস্তায় বড় গর্ত আছে মেরামত দরকার", "Roads and Infrastructure"),
    # Sanitation
    ("garbage pileup overflowing dustbin waste not collected for week", "Sanitation"),
    ("blocked sewage drain overflowing gutter foul smell mosquitoes", "Sanitation"),
    ("stagnant dirty water mud sludge breeding ground dengue risk", "Sanitation"),
    ("public toilet filthy broken door no cleaning staff", "Sanitation"),
    ("dead animal carcass lying on street sanitation clearance needed", "Sanitation"),
    ("कचरा ढेर नाली जाम बदबू गंदा पानी जमा है", "Sanitation"),
    ("చెత్త కుప్పలు డ్రైనేజీ పొంగిపొర్లుతోంది మురికి నీరు నిలిచింది", "Sanitation"),
    ("குப்பை குவியல் சாக்கடை அடைப்பு துர்நாற்றம்", "Sanitation"),
    ("ಕಸದ ರಾಶಿ ಚರಂಡಿ ಕಟ್ಟಿಕೊಂಡಿದೆ ದುರ್ವಾಸನೆ", "Sanitation"),
    ("മാലിന്യ കൂമ്പാരം ഓട അടഞ്ഞു കെട്ടിനിൽക്കുന്ന വെള്ളം", "Sanitation"),
    ("আবর্জনার স্তূপ নর্দমা বন্ধ দুর্গন্ধ", "Sanitation"),
    # Healthcare
    ("government hospital medicine out of stock no doctor at PHC", "Healthcare"),
    ("ambulance delay emergency ward staff absent dengue outbreak", "Healthcare"),
    ("vaccination camp closed clinic hygiene poor diagnostic machine broken", "Healthcare"),
    ("सरकारी अस्पताल में डॉक्टर नहीं दवाइयां खत्म एम्बुलेंस देर", "Healthcare"),
    ("ప్రభుత్వ ఆసుపత్రిలో మందులు లేవు డాక్టర్ అందుబాటులో లేరు", "Healthcare"),
    ("அரசு மருத்துவமனையில் மருந்து இல்லை மருத்துவர் இல்லை", "Healthcare"),
    # Education
    ("government school building roof leaking no benches toilets broken", "Education"),
    ("teacher absent mid day meal quality poor scholarship delayed", "Education"),
    ("textbooks not distributed classroom electricity fans broken", "Education"),
    ("सरकारी स्कूल की छत टपक रही है शिक्षक नहीं हैं", "Education"),
    ("ప్రభుత్వ పాఠశాలలో ఉపాధ్యాయులు లేరు మరుగుదొడ్లు పాడయ్యాయి", "Education"),
    # Public Safety
    ("chain snatching theft dark lane police patrol needed urgent", "Public Safety"),
    ("illegal parking blocking fire exit rash driving accident hotspot", "Public Safety"),
    ("missing CCTV camera harassment eve teasing near metro station", "Public Safety"),
    ("traffic signal broken causing collisions pedestrian crossing unsafe", "Public Safety"),
    ("चोरी अपराध पुलिस गश्त ट्रैफिक सिग्नल खराब है", "Public Safety"),
    ("పోలీసు పెట్రోలింగ్ కావాలి ట్రాఫిక్ సిగ్నల్ పని చేయడం లేదు", "Public Safety"),
    # Municipal Services
    ("birth certificate death certificate delay property tax portal error", "Municipal Services"),
    ("building permission trade license stalled encroachment on park", "Municipal Services"),
    ("stray dog menace park maintenance playground equipment broken", "Municipal Services"),
    ("जन्म प्रमाण पत्र प्रॉपर्टी टैक्स पार्क अतिक्रमण", "Municipal Services"),
    ("జనన ధ్రువీకరణ పత్రం ఆలస్యం ఆస్తి పన్ను సమస్య", "Municipal Services"),
    # Agriculture
    ("crop damage heavy rain compensation subsidy pending fertilizer shortage", "Agriculture"),
    ("irrigation canal blocked dry farmland seed distribution delay", "Agriculture"),
    ("minimum support price procurement center closed mandi payment delayed", "Agriculture"),
    ("फसल नुकसान मुआवजा खाद की कमी सिंचाई नहर बंद", "Agriculture"),
    ("పంట నష్టం పరిహారం ఎరువుల కొరత కాలువ నీరు లేదు", "Agriculture"),
    # Transportation
    ("public bus route cancelled irregular frequency overcrowded depot", "Transportation"),
    ("bus shelter broken auto overcharging meter tampering", "Transportation"),
    ("metro feeder bus delay railway level crossing jammed", "Transportation"),
    ("सरकारी बस बंद है समय पर नहीं आती बस स्टॉप टूटा", "Transportation"),
    ("ఆర్టీసీ బస్సు రావడం లేదు బస్ షెల్టర్ పాడైంది", "Transportation"),
    # Pensions and Welfare
    ("old age pension widow pension not credited for three months", "Pensions and Welfare"),
    ("ration card eKYC issue food grain denied at fair price shop", "Pensions and Welfare"),
    ("PM Awas housing subsidy disability benefit DBT failed", "Pensions and Welfare"),
    ("वृद्धावस्था पेंशन नहीं मिली राशन कार्ड समस्या", "Pensions and Welfare"),
    ("వృద్ధాప్య పెన్షన్ రాలేదు రేషన్ కార్డు సమస్య", "Pensions and Welfare"),
    # Corruption
    ("official demanded bribe to issue certificate or clear file", "Corruption"),
    ("misappropriation of funds tender fraud kickback ghost workers", "Corruption"),
    ("extortion by inspector unauthorized fee demanded no receipt", "Corruption"),
    ("अधिकारी ने रिश्वत मांगी भ्रष्टाचार अवैध पैसे", "Corruption"),
    ("లంచం అడిగారు అవినీతి అధికారిపై ఫిర్యాదు", "Corruption"),
    # Other Government Services
    ("aadhaar updation camp issue passport verification delay citizen portal", "Other Government Services"),
    ("general civic grievance feedback inter agency coordination inquiry", "Other Government Services"),
    ("document attestation delay government office closed during working hours", "Other Government Services"),
]

# Keyword clues for explainable evidence signals & multi-dept detection
SECTOR_KEYWORDS: dict[str, list[str]] = {
    "Water Supply": ["water", "pipeline", "pipe", "leak", "tap", "borewell", "tanker", "drinking", "पाइप", "पानी", "नल", "నీరు", "పైప్", "தண்ணீர்", "குழாய்", "ನೀರು", "വെള്ളം", "জল"],
    "Electricity": ["electric", "power", "streetlight", "street light", "lamp", "transformer", "voltage", "wire", "blackout", "pole", "बिजली", "लाइट", "కరెంట్", "దీపాలు", "மின்சாரம்", "ವಿದ್ಯುತ್", "വൈദ്യുതി", "বিদ্যুৎ"],
    "Roads and Infrastructure": ["road", "pothole", "asphalt", "footpath", "culvert", "bridge", "trench", "resurface", "excavation", "caved", "सड़क", "गड्ढे", "రోడ్డు", "గుంత", "சாலை", "ರಸ್ತೆ", "റോഡ്", "রাস্তা"],
    "Sanitation": ["garbage", "drain", "sewage", "gutter", "mud", "sludge", "stagnant", "waste", "dustbin", "toilet", "smell", "mosquito", "clearance", "कचरा", "नाली", "చెత్త", "డ్రైనేజీ", "మురికి", "குப்பை", "சாக்கடை", "ಕಸ", "മാലിന്യ", "আবর্জনা"],
    "Healthcare": ["hospital", "clinic", "doctor", "medicine", "ambulance", "phc", "dengue", "vaccine", "अस्पताल", "दवा", "ఆసుపత్రి", "మందు", "மருத்துவமனை"],
    "Education": ["school", "teacher", "classroom", "scholarship", "textbook", "mid day meal", "roof leak", "स्कूल", "शिक्षक", "పాఠశాల", "ఉపాధ్యాయులు"],
    "Public Safety": ["police", "theft", "crime", "cctv", "signal", "traffic", "harassment", "accident", "safety", "patrol", "पुलिस", "चोरी", "పోలీసు", "ట్రాఫిక్"],
    "Municipal Services": ["certificate", "birth", "death", "property tax", "license", "encroachment", "park", "stray dog", "प्रमाण पत्र", "टैक्स", "ధ్రువీకరణ", "పన్ను"],
    "Agriculture": ["crop", "farmer", "fertilizer", "irrigation", "canal", "subsidy", "mandi", "seed", "फसल", "खाद", "పంట", "ఎరువు"],
    "Transportation": ["bus", "metro", "depot", "auto", "fare", "transport", "shelter", "बस", "బస్సు"],
    "Pensions and Welfare": ["pension", "ration", "welfare", "dbt", "widow", "housing", "awas", "disability", "पेंशन", "राशन", "పెన్షన్", "రేషన్"],
    "Corruption": ["bribe", "corruption", "fraud", "extortion", "kickback", "unauthorized fee", "रिश्वत", "भ्रष्टाचार", "లంచం", "అవినీతి"],
    "Other Government Services": ["aadhaar", "passport", "attestation", "office closed", "portal", "general"],
}

URGENCY_CRITICAL_TERMS = ["burst", "live wire", "electrocut", "collapse", "flood", "hospital", "emergency", "school children", "injured", "accident", "bribe", "sewage overflow", "dengue", "sparking", "transformer burst", "no water", "3 days", "three days", "week", "fallen electric pole", "exposed wire"]
URGENCY_HIGH_TERMS = ["leak", "pothole", "outage", "blackout", "dark", "blocked", "stagnant", "garbage pile", "pension stopped", "urgent", "broken", "drainage"]
URGENCY_LOW_TERMS = ["notice board", "signage", "update camp", "schedule", "timing", "certificate correction", "receipt mismatch", "general inquiry", "feedback", "suggestion", "bench", "painting"]

NEGATIVE_SENTIMENT_TERMS = ["angry", "frustrated", "worst", "terrible", "pathetic", "horrible", "nobody cares", "suffering", "dangerous", "urgent", "please help", "fed up", "disgusting", "परेशान", "ఖాతా", "అన్యాయం"]
SPAM_TERMS = ["free money", "lottery", "win cash", "click here", "buy now", "casino", "viagra", "crypto giveaway", "test test test", "asdf", "qwerty"]

SIMPLE_TRANSLATION_HINTS: dict[str, str] = {
    "hi": "Hindi text detected — summary generated in English by local engine.",
    "te": "Telugu text detected — summary generated in English by local engine.",
    "ta": "Tamil text detected — summary generated in English by local engine.",
    "kn": "Kannada text detected — summary generated in English by local engine.",
    "ml": "Malayalam text detected — summary generated in English by local engine.",
    "bn": "Bengali text detected — summary generated in English by local engine.",
}

# Build local scikit-learn classifier once on module import
_vectorizer = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, token_pattern=r"(?u)\b\w+\b")
_train_texts = [t for t, _ in TRAINING_CORPUS]
_train_labels = [l for _, l in TRAINING_CORPUS]
_X_train = _vectorizer.fit_transform(_train_texts)
_clf = LogisticRegression(C=3.0, max_iter=1000)
_clf.fit(_X_train, _train_labels)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _keyword_scores(text: str) -> dict[str, int]:
    low = text.lower()
    scores: dict[str, int] = {}
    for sector, kws in SECTOR_KEYWORDS.items():
        hits = 0
        for kw in kws:
            if kw in low:
                hits += 1
        if hits:
            scores[sector] = hits
    return scores


def detect_spam_risk(text: str) -> float:
    low = text.lower().strip()
    if not low:
        return 0.0
    risk = 0.0
    for term in SPAM_TERMS:
        if term in low:
            risk += 0.45
    words = re.findall(r"\w+", low)
    if len(words) >= 6 and len(set(words)) / max(1, len(words)) < 0.3:
        risk += 0.4
    if re.search(r"(https?://\S+.*){2,}", low):
        risk += 0.3
    return round(min(0.98, risk), 2)


def extract_ocr_text(file_path: Path) -> str:
    if not HAS_TESSERACT:
        return ""
    try:
        img = Image.open(file_path)
        return pytesseract.image_to_string(img).strip()[:1200]
    except Exception:
        return ""


def _build_multi_dept_plan(primary: str, combined_text: str, extra_detected: list[str], dept_map: dict[str, Department]) -> list[dict[str, Any]]:
    low = combined_text.lower()
    plan: list[dict[str, Any]] = []

    has_elec = any(w in low for w in ["electric", "eletric", "pole", "wire", "power", "no light", "voltage", "transformer", "current", "blackout", "కరెంట్", "విద్యుత్", "బిజ్లీ", "बिजली"])
    has_water = any(w in low for w in ["water", "pipeline", "pipe", "leak", "borewell", "pump", "tank", "drinking", "tap", "నీరు", "నీటి", "పైప్", "पानी", "पाइप"])
    has_road = any(w in low for w in ["road", "pothole", "asphalt", "caved", "resurface", "street", "block", "traffic", "vehicle", "రోడ్డు", "రహదారి", "सड़क"])
    has_san = any(w in low for w in ["mud", "garbage", "drain", "sewage", "stagnant", "waste", "sludge", "చెత్త", "డ్రైనేజీ", "మురికి", "कचरा", "नाली"])

    # Case 1: Electricity failure affecting Water Supply (ALWAYS detect both departments!)
    if has_elec and has_water:
        needed = []
        if primary != "Electricity" and dept_map.get("Electricity"):
            needed.append("Electricity")
        if primary != "Water Supply" and dept_map.get("Water Supply"):
            needed.append("Water Supply")
        step_num = 2
        for other in needed:
            other_dept = dept_map.get(other)
            if other_dept:
                plan.append({
                    "sector": other,
                    "department_id": other_dept.id,
                    "role": "Supporting (Coordinated)",
                    "task": (
                        "Restore water pumping, overhead tank supply & arrange emergency tanker if delayed"
                        if other == "Water Supply"
                        else "Restore electrical supply & check pump motor feeder power/voltage"
                    ),
                    "is_conditional": False,
                    "condition_question": "",
                    "depends_on_step": 1,
                    "step_order": step_num,
                    "rule": (
                        "Coordinated Electricity + Water Supply issue: both departments receive tasks simultaneously under one Grievance ID."
                    ),
                })
                step_num += 1
        if has_san and primary != "Sanitation" and dept_map.get("Sanitation"):
            plan.append({
                "sector": "Sanitation",
                "department_id": dept_map["Sanitation"].id,
                "role": "Supporting (Coordinated)",
                "task": "Clear stagnant water, mud, or drainage overflow",
                "is_conditional": False,
                "condition_question": "",
                "depends_on_step": 1,
                "step_order": step_num,
                "rule": "Sanitation task added automatically from complaint details.",
            })
            step_num += 1
        if has_road and primary != "Roads and Infrastructure" and dept_map.get("Roads and Infrastructure"):
            plan.append({
                "sector": "Roads and Infrastructure",
                "department_id": dept_map["Roads and Infrastructure"].id,
                "role": "Supporting (Sequential)",
                "task": "Inspect & restore road surface after utility repair",
                "is_conditional": False,
                "condition_question": "",
                "depends_on_step": max(1, step_num - 1),
                "step_order": step_num,
                "rule": "Unlocks after utility repairs complete.",
            })
        return plan

    # Case 2: Fallen electric pole / exposed wire across road
    if has_elec and has_road and any(w in low for w in ["pole", "wire", "spark", "fallen", "hanging", "obstruction", "vehicle"]):
        rds = dept_map.get("Roads and Infrastructure")
        if primary != "Roads and Infrastructure" and rds:
            plan.append({
                "sector": "Roads and Infrastructure",
                "department_id": rds.id,
                "role": "Supporting (Sequential)",
                "task": "Clear fallen pole debris, manage road obstruction & repair damaged stretch",
                "is_conditional": False,
                "condition_question": "",
                "depends_on_step": 1,
                "step_order": 2,
                "rule": "Clearance begins once Electricity Department certifies power isolation & safety.",
            })
        elif primary == "Roads and Infrastructure" and dept_map.get("Electricity"):
            plan.append({
                "sector": "Electricity",
                "department_id": dept_map["Electricity"].id,
                "role": "Supporting (Safety First)",
                "task": "Isolate live wires, secure fallen electric pole & restore power",
                "is_conditional": False,
                "condition_question": "",
                "depends_on_step": 1,
                "step_order": 2,
                "rule": "Immediate electrical safety response required alongside road clearance.",
            })
        return plan

    # Case 2B: Drainage leakage / sewage overflow + Road damage -> BOTH Sanitation (Drainage) & Roads!
    has_drain = any(w in low for w in ["drain", "drainage", "sewage", "gutter", "sewer", "sludge", "stagnant", "overflow", "డ్రైనేజీ", "మురికి", "नाली", "सीवेज"])
    if has_drain and has_road and not has_water:
        if primary == "Roads and Infrastructure":
            san = dept_map.get("Sanitation")
            if san:
                plan.append({
                    "sector": "Sanitation",
                    "department_id": san.id,
                    "role": "Supporting (Coordinated)",
                    "task": "Stop drainage/sewage leakage, unblock drain & clear stagnant water/sludge",
                    "is_conditional": False,
                    "condition_question": "",
                    "depends_on_step": 1,
                    "step_order": 2,
                    "rule": "Drainage leakage + road problem: BOTH Sanitation (Drainage) and Roads receive tasks under one Complaint ID.",
                })
        else:
            rds = dept_map.get("Roads and Infrastructure")
            if rds:
                plan.append({
                    "sector": "Roads and Infrastructure",
                    "department_id": rds.id,
                    "role": "Supporting (Coordinated)",
                    "task": "Repair damaged road surface, potholes & restore safe vehicle flow after drain repair",
                    "is_conditional": False,
                    "condition_question": "",
                    "depends_on_step": 1,
                    "step_order": 2,
                    "rule": "Drainage leakage + road problem: BOTH Sanitation (Drainage) and Roads receive tasks under one Complaint ID.",
                })
        return plan

    # Case 3: Damaged water pipeline -> Sanitation (conditional) -> Roads
    is_water_pipeline_road = (
        primary == "Water Supply"
        and has_water
        and (has_road or has_san or "Roads and Infrastructure" in extra_detected or "Sanitation" in extra_detected)
    )

    # Also handle drainage + water + road when Sanitation is detected primary
    if primary == "Sanitation" and has_drain and has_water and has_road:
        wtr = dept_map.get("Water Supply")
        rds = dept_map.get("Roads and Infrastructure")
        if wtr:
            plan.append({
                "sector": "Water Supply",
                "department_id": wtr.id,
                "role": "Supporting (Coordinated)",
                "task": "Check nearby drinking water line for contamination or leakage",
                "is_conditional": False,
                "condition_question": "",
                "depends_on_step": 1,
                "step_order": 2,
                "rule": "Parallel check for water contamination risk.",
            })
        if rds:
            plan.append({
                "sector": "Roads and Infrastructure",
                "department_id": rds.id,
                "role": "Supporting (Sequential)",
                "task": "Repair & resurface damaged road once drainage leakage is fixed",
                "is_conditional": False,
                "condition_question": "",
                "depends_on_step": 1,
                "step_order": 3 if wtr else 2,
                "rule": "Unlocks after drainage leak clearance.",
            })
        return plan

    if is_water_pipeline_road:
        san = dept_map.get("Sanitation")
        rds = dept_map.get("Roads and Infrastructure")
        plan.append({
            "sector": "Sanitation",
            "department_id": san.id if san else None,
            "role": "Supporting (Conditional)",
            "task": "Remove accumulated mud & stagnant water",
            "is_conditional": True,
            "condition_question": "Mud/water clearance needed?",
            "depends_on_step": 1,
            "step_order": 2,
            "rule": "Unlocked to PENDING if Step 1 officer answers Yes; auto-marked NOT_REQUIRED if No.",
        })
        plan.append({
            "sector": "Roads and Infrastructure",
            "department_id": rds.id if rds else None,
            "role": "Supporting (Sequential)",
            "task": "Repair & resurface damaged road",
            "is_conditional": False,
            "condition_question": "",
            "depends_on_step": 2,
            "step_order": 3,
            "rule": "Stays BLOCKED_BY_DEPENDENCY until Step 1 (and active Step 2) finishes.",
        })
        return plan

    step = 2
    for sec in extra_detected:
        if sec == primary:
            continue
        dept = dept_map.get(sec)
        if not dept:
            continue
        task_map = {
            "Sanitation": "Clear accumulated debris, mud, or waste at site",
            "Roads and Infrastructure": "Inspect and repair road surface/trench damage",
            "Electricity": "Ensure electrical safety, power supply & restore lighting",
            "Public Safety": "Deploy traffic/safety barricading & patrol",
            "Water Supply": "Inspect water lines, pumps & restore supply",
            "Healthcare": "Conduct public health inspection & preventive fogging",
        }
        plan.append({
            "sector": sec,
            "department_id": dept.id,
            "role": "Supporting",
            "task": task_map.get(sec, f"Coordinate supporting inspection for {sec}"),
            "is_conditional": False,
            "condition_question": "",
            "depends_on_step": 1,
            "step_order": step,
            "rule": "Unlocked once Lead Nodal step completes.",
        })
        step += 1
        if step > 4:
            break
    return plan


def _call_optional_live_llm(
    text: str,
    voice_transcript: str,
    language: str,
    attachments: list[Attachment],
) -> Optional[dict[str, Any]]:
    """Attempts optional live LLM/Vision call when LLM_API_KEY is configured. Returns None on fallback."""
    if not settings.has_live_llm:
        return None
    prompt = (
        "You are VOXORA's civic grievance multimodal classifier. "
        f"Departments: {', '.join(DEPARTMENTS_CANONICAL)}. "
        "Return strict JSON with keys: detected_issue, primary_sector, additional_sectors (array of strings), "
        "confidence_score (0..1), priority (LOW|MEDIUM|HIGH|CRITICAL), sentiment (Urgent|Frustrated|Concerned|Neutral), "
        "translated_text, summary, conflict_alert (string, empty if none), image_findings (string). "
        f"Language: {language}. Citizen text: {text}. Voice transcript: {voice_transcript}."
    )
    try:
        if settings.LLM_PROVIDER == "gemini":
            parts: list[dict[str, Any]] = [{"text": prompt}]
            for att in attachments[:3]:
                if att.file_type == "image":
                    fpath = settings.UPLOAD_DIR / att.stored_filename
                    if fpath.exists():
                        b64 = base64.b64encode(fpath.read_bytes()).decode("ascii")
                        parts.append({"inline_data": {"mime_type": att.mime_type, "data": b64}})
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.LLM_MODEL}:generateContent?key={settings.LLM_API_KEY}"
            resp = httpx.post(url, json={"contents": [{"parts": parts}]}, timeout=12.0)
            if resp.status_code != 200:
                return None
            raw = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
            m = re.search(r"\{.*\}", raw, re.DOTALL)
            if not m:
                return None
            data = json.loads(m.group(0))
            data["_used_vision"] = any(a.file_type == "image" for a in attachments)
            return data
        else:
            headers = {"Authorization": f"Bearer {settings.LLM_API_KEY}", "Content-Type": "application/json"}
            payload = {
                "model": settings.LLM_MODEL,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.1,
            }
            resp = httpx.post(f"{settings.OPENAI_BASE_URL}/chat/completions", headers=headers, json=payload, timeout=12.0)
            if resp.status_code != 200:
                return None
            raw = resp.json()["choices"][0]["message"]["content"]
            m = re.search(r"\{.*\}", raw, re.DOTALL)
            if not m:
                return None
            data = json.loads(m.group(0))
            data["_used_vision"] = False
            return data
    except Exception:
        return None


def _match_officers_for_sectors(
    db: Session,
    sector_names: list[str],
    state: str,
    district: str,
    ward: str,
    dept_map: dict[str, Department],
) -> list[dict[str, Any]]:
    matched: list[dict[str, Any]] = []
    for sec in sector_names:
        dept = dept_map.get(sec)
        if not dept:
            continue
        officers = (
            db.query(User)
            .filter(User.role == "officer", User.department_id == dept.id, User.is_active.is_(True))
            .all()
        )
        if not officers:
            continue

        def score_officer(o: User):
            active_load = (
                db.query(Grievance)
                .filter(
                    Grievance.assigned_officer_id == o.id,
                    Grievance.status.notin_(["RESOLVED", "SPAM_FLAGGED"]),
                )
                .count()
            )
            ward_match = 0 if (ward and o.ward.lower() == ward.lower()) else 1
            dist_match = 0 if (district and o.district.lower() == district.lower()) else 1
            state_match = 0 if (state and o.state.lower() == state.lower()) else 1
            return (state_match, dist_match, ward_match, active_load, o.id)

        ranked = sorted(officers, key=score_officer)
        best = ranked[0]
        active_load = (
            db.query(Grievance)
            .filter(
                Grievance.assigned_officer_id == best.id,
                Grievance.status.notin_(["RESOLVED", "SPAM_FLAGGED"]),
            )
            .count()
        )
        if ward and best.ward.lower() == ward.lower():
            reason = f"Exact ward match ({best.ward}) & least-loaded officer ({active_load} active)."
        elif district and best.district.lower() == district.lower():
            reason = f"District match ({best.district}) fallback & least-loaded ({active_load} active)."
        else:
            reason = f"Department-level fallback (least-loaded officer, {active_load} active)."

        matched.append({
            "officer_id": best.id,
            "full_name": best.full_name,
            "department_id": dept.id,
            "department_name": dept.name,
            "jurisdiction": f"{best.ward or best.district}, {best.district}, {best.state}".strip(", "),
            "active_load": active_load,
            "reason": reason,
        })
    return matched


def _find_duplicates(
    db: Session,
    combined_text: str,
    primary_sector: str,
    latitude: Optional[float],
    longitude: Optional[float],
) -> list[dict[str, Any]]:
    if not combined_text.strip():
        return []
    candidates = (
        db.query(Grievance)
        .filter(Grievance.status.notin_(["SPAM_FLAGGED"]))
        .order_by(Grievance.created_at.desc())
        .limit(120)
        .all()
    )
    if not candidates:
        return []
    corpus = [f"{g.title} {g.description} {g.voice_transcript}" for g in candidates]
    vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)
    try:
        mat = vec.fit_transform([combined_text] + corpus)
        sims = cosine_similarity(mat[0:1], mat[1:]).flatten()
    except Exception:
        return []

    now = datetime.now(timezone.utc)
    results: list[dict[str, Any]] = []
    for g, raw_sim in zip(candidates, sims):
        sim = float(raw_sim)
        dist_km: Optional[float] = None
        if latitude is not None and longitude is not None and g.latitude is not None and g.longitude is not None:
            dist_km = round(haversine_km(latitude, longitude, g.latitude, g.longitude), 2)
        created = g.created_at
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        time_diff_h = round(abs((now - created).total_seconds()) / 3600.0, 1)

        boost = 0.0
        reasons: list[str] = []
        if sim >= 0.18:
            reasons.append(f"Text similarity {int(sim * 100)}%")
        if g.category == primary_sector:
            boost += 0.12
            reasons.append("Same sector")
        if dist_km is not None and dist_km <= 2.5:
            boost += 0.22
            reasons.append(f"{dist_km} km away")
        elif dist_km is not None and dist_km <= 8.0:
            boost += 0.08
            reasons.append(f"{dist_km} km away")
        if time_diff_h <= 168:
            boost += 0.06
            reasons.append("Within 7 days")

        final_score = min(0.99, sim + boost)
        if final_score >= 0.42 and sim >= 0.14:
            results.append({
                "grievance_id": g.id,
                "tracking_id": g.tracking_id,
                "title": g.title,
                "status": g.status,
                "category": g.category,
                "similarity_pct": round(final_score * 100, 1),
                "geo_distance_km": dist_km,
                "time_diff_hours": time_diff_h,
                "reason": " · ".join(reasons) or "Similar wording and category",
            })

    results.sort(key=lambda x: x["similarity_pct"], reverse=True)
    return results[:4]


def analyze_multimodal(
    db: Session,
    text: str = "",
    voice_transcript: str = "",
    language: str = "en",
    state: str = "Telangana",
    district: str = "Hyderabad",
    mandal: str = "",
    ward: str = "",
    latitude: Optional[float] = None,
    longitude: Optional[float] = None,
    attachment_ids: Optional[list[int]] = None,
    image_labels: Optional[list[str]] = None,
) -> dict[str, Any]:
    depts = db.query(Department).filter(Department.is_active.is_(True)).all()
    dept_map = {d.name: d for d in depts}

    attachments: list[Attachment] = []
    if attachment_ids:
        attachments = db.query(Attachment).filter(Attachment.id.in_(attachment_ids)).all()

    ocr_snippets: list[str] = []
    vision_mode: str = "fallback"
    image_clues_text_parts: list[str] = list(image_labels or [])
    video_clues_text_parts: list[str] = []
    audio_clues_text_parts: list[str] = []

    for att in attachments:
        clean_name = re.sub(r"[_\-\.]+", " ", Path(att.original_filename).stem).strip()
        if att.extracted_text:
            ocr_snippets.append(att.extracted_text)
        if att.file_type == "image":
            if clean_name and not att.extracted_text:
                image_clues_text_parts.append(clean_name)
        elif att.file_type == "video":
            if clean_name:
                video_clues_text_parts.append(clean_name)
        elif att.file_type == "audio":
            if clean_name:
                audio_clues_text_parts.append(clean_name)

    if ocr_snippets:
        vision_mode = "ocr_only"
        image_clues_text_parts.extend(ocr_snippets)

    image_clue_str = " ".join(image_clues_text_parts).strip()
    video_clue_str = " ".join(video_clues_text_parts).strip()
    audio_clue_str = " ".join(audio_clues_text_parts).strip()
    combined_text = " ".join(
        p for p in [text.strip(), voice_transcript.strip(), image_clue_str, video_clue_str, audio_clue_str] if p
    ).strip()

    live = _call_optional_live_llm(text, voice_transcript, language, attachments)
    analysis_mode = "live_llm" if live else ("local_ml" if combined_text else "demo_rules")
    if live and live.get("_used_vision"):
        vision_mode = "live_vision"

    # Classification via local scikit-learn TF-IDF + LogisticRegression
    evidence_signals: list[dict[str, str]] = []
    text_kw = _keyword_scores(text)
    voice_kw = _keyword_scores(voice_transcript)
    img_kw = _keyword_scores(image_clue_str)
    vid_kw = _keyword_scores(video_clue_str)
    aud_kw = _keyword_scores(audio_clue_str)

    for sec, hits in sorted(text_kw.items(), key=lambda x: -x[1])[:2]:
        evidence_signals.append({"source": "text", "clue": f"{hits} clue(s) in written description", "matched_sector": sec})
    for sec, hits in sorted(voice_kw.items(), key=lambda x: -x[1])[:2]:
        evidence_signals.append({"source": "voice", "clue": f"{hits} clue(s) in voice transcript", "matched_sector": sec})
    for sec, hits in sorted(aud_kw.items(), key=lambda x: -x[1])[:2]:
        evidence_signals.append({"source": "audio", "clue": "Clue from uploaded audio filename/note (fallback mode)", "matched_sector": sec})
    for sec, hits in sorted(img_kw.items(), key=lambda x: -x[1])[:2]:
        label_src = "OCR text" if ocr_snippets else "photo caption/filename clue (fallback mode)"
        evidence_signals.append({"source": "image", "clue": f"Detected clue via {label_src}", "matched_sector": sec})
    for sec, hits in sorted(vid_kw.items(), key=lambda x: -x[1])[:2]:
        evidence_signals.append({"source": "video", "clue": "Clue from uploaded video filename/note (fallback mode)", "matched_sector": sec})
    if district or ward:
        evidence_signals.append({"source": "location", "clue": f"Jurisdiction context: {ward or district}, {district}, {state}", "matched_sector": "Routing"})

    if live and live.get("primary_sector") in dept_map:
        primary_sector = live["primary_sector"]
        confidence = float(live.get("confidence_score", 0.85))
        extra_detected = [s for s in live.get("additional_sectors", []) if s in dept_map and s != primary_sector]
    elif combined_text:
        vec_in = _vectorizer.transform([combined_text])
        probs = _clf.predict_proba(vec_in)[0]
        classes = _clf.classes_
        ranked_idx = probs.argsort()[::-1]

        # Blend ML probabilities slightly with explicit multilingual keyword hits
        combined_scores: dict[str, float] = {}
        all_kw = _keyword_scores(combined_text)
        max_kw = max(all_kw.values(), default=1)
        for idx in ranked_idx:
            sec = str(classes[idx])
            kw_bonus = 0.25 * (all_kw.get(sec, 0) / max_kw) if all_kw else 0.0
            combined_scores[sec] = float(probs[idx]) + kw_bonus

        ordered = sorted(combined_scores.items(), key=lambda x: -x[1])
        primary_sector = ordered[0][0]
        raw_conf = ordered[0][1]
        confidence = round(min(0.96, max(0.32, raw_conf)), 2)

        # Extra sectors if strongly hinted in keywords
        extra_detected = [
            sec for sec, hits in sorted(all_kw.items(), key=lambda x: -x[1])
            if sec != primary_sector and hits >= 1
        ][:3]
    else:
        primary_sector = "Other Government Services"
        confidence = 0.3
        extra_detected = []

    if primary_sector not in dept_map and depts:
        primary_sector = depts[0].name

    # Conflict alert: image suggests a problem not present in text/voice
    conflict_alert = ""
    if live and live.get("conflict_alert"):
        conflict_alert = str(live["conflict_alert"])
    elif (text or voice_transcript) and (img_kw or vid_kw or aud_kw):
        tv_sectors = set(text_kw.keys()) | set(voice_kw.keys())
        media_sectors = set(img_kw.keys()) | set(vid_kw.keys()) | set(aud_kw.keys())
        novel_media_sectors = [s for s in media_sectors if s not in tv_sectors and s != primary_sector]
        if novel_media_sectors:
            conflict_alert = (
                f"Uploaded photo/video/audio clues suggest an additional '{novel_media_sectors[0]}' issue not explicitly mentioned "
                f"in text/voice. Both departments have been included for review."
            )

    additional_sectors = _build_multi_dept_plan(primary_sector, combined_text, extra_detected, dept_map)
    all_target_sectors = [primary_sector] + [s["sector"] for s in additional_sectors]

    # Priority & urgency factors
    low = combined_text.lower()
    urgency_factors: list[str] = []
    if any(t in low for t in URGENCY_CRITICAL_TERMS):
        priority = "CRITICAL"
        urgency_factors.append("Critical public safety, health, or infrastructure hazard terms detected")
    elif any(t in low for t in URGENCY_HIGH_TERMS) or len(additional_sectors) >= 1:
        priority = "HIGH"
        if len(additional_sectors) >= 1:
            urgency_factors.append("Multi-department compound issue requires coordinated priority handling")
        if any(t in low for t in URGENCY_HIGH_TERMS):
            urgency_factors.append("Active service disruption or hazard terms present")
    elif any(t in low for t in URGENCY_LOW_TERMS) and not additional_sectors:
        priority = "LOW"
        urgency_factors.append("Routine administrative or minor service request")
    elif len(combined_text) > 160:
        priority = "MEDIUM"
        urgency_factors.append("Detailed ongoing civic disruption")
    else:
        priority = "MEDIUM"
        urgency_factors.append("Standard service-level civic grievance")

    if live and live.get("priority") in {"LOW", "MEDIUM", "HIGH", "CRITICAL"}:
        priority = live["priority"]

    # Sentiment (never decides priority alone)
    if live and live.get("sentiment"):
        sentiment = str(live["sentiment"])
    elif any(t in low for t in NEGATIVE_SENTIMENT_TERMS):
        sentiment = "Frustrated"
    elif priority == "CRITICAL":
        sentiment = "Urgent"
    else:
        sentiment = "Concerned" if len(combined_text) > 40 else "Neutral"

    # Completeness
    missing: list[str] = []
    if not text.strip() and not voice_transcript.strip():
        missing.append("Short text or voice description recommended")
    if not ward.strip():
        missing.append("Ward/landmark name helps faster field dispatch")
    if latitude is None or longitude is None:
        missing.append("Map pin improves duplicate & ward matching")
    if not attachments:
        missing.append("Photo evidence speeds up officer verification")
    completeness = {
        "score": max(25, 100 - len(missing) * 18),
        "missing_details": missing,
    }

    # Translation & summary
    if live and live.get("translated_text"):
        translated_text = str(live["translated_text"])
    elif language != "en" and combined_text:
        translated_text = f"[{SIMPLE_TRANSLATION_HINTS.get(language, 'Non-English input detected.')}] Original: {combined_text[:300]}"
    else:
        translated_text = combined_text[:400]

    if live and live.get("detected_issue"):
        detected_issue = str(live["detected_issue"])
    elif additional_sectors:
        detected_issue = f"{primary_sector} issue with downstream impact on {', '.join(s['sector'] for s in additional_sectors)}"
    else:
        detected_issue = f"{primary_sector} service grievance"

    if live and live.get("summary"):
        summary = str(live["summary"])
    else:
        loc_label = ", ".join(x for x in [ward, district, state] if x)
        summary = f"{detected_issue} reported in {loc_label or 'specified area'}. Priority assessed as {priority} ({int(confidence * 100)}% confidence)."

    spam_risk = detect_spam_risk(combined_text)
    verify_ai_badge = confidence < 0.58 or bool(conflict_alert) or spam_risk >= 0.45

    duplicates = _find_duplicates(db, combined_text, primary_sector, latitude, longitude)
    matched_officers = _match_officers_for_sectors(db, all_target_sectors, state, district, ward, dept_map)

    primary_dept = dept_map.get(primary_sector)
    return {
        "detected_issue": detected_issue,
        "primary_sector": primary_sector,
        "primary_department_id": primary_dept.id if primary_dept else None,
        "additional_sectors": additional_sectors,
        "is_multi_dept": len(additional_sectors) > 0,
        "confidence_score": confidence,
        "verify_ai_badge": verify_ai_badge,
        "evidence_signals": evidence_signals,
        "conflict_alert": conflict_alert,
        "matched_officers": matched_officers,
        "priority": priority,
        "urgency_factors": urgency_factors,
        "sentiment": sentiment,
        "sentiment_note": "Sentiment alone does not decide priority.",
        "duplicates": duplicates,
        "completeness": completeness,
        "translated_text": translated_text,
        "summary": summary,
        "spam_risk": spam_risk,
        "analysis_mode": analysis_mode,
        "vision_mode": vision_mode,
    }


def assistant_reply(db: Session, user: User, message: str, language: str = "en") -> dict[str, Any]:
    low = message.lower().strip()
    # Fetch ONLY this logged-in citizen's own complaints (strict privacy!)
    my_tickets = (
        db.query(Grievance)
        .filter(Grievance.citizen_id == user.id)
        .order_by(Grievance.created_at.desc())
        .limit(8)
        .all()
    )
    referenced: list[dict[str, Any]] = []

    if settings.has_live_llm:
        ticket_ctx = "; ".join(f"{t.tracking_id}: {t.title} [{t.status}]" for t in my_tickets[:5]) or "No complaints filed yet."
        try:
            prompt = (
                "You are VOXORA Assistant inside a citizen grievance portal. Never invent external government records. "
                f"Only reference these citizen complaints if asked: {ticket_ctx}. "
                f"Reply concisely in plain language ({language}) to: {message}"
            )
            if settings.LLM_PROVIDER == "gemini":
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.LLM_MODEL}:generateContent?key={settings.LLM_API_KEY}"
                resp = httpx.post(url, json={"contents": [{"parts": [{"text": prompt}]}]}, timeout=10.0)
                if resp.status_code == 200:
                    reply = resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
                    return {
                        "reply": reply,
                        "suggested_sector": None,
                        "referenced_tickets": [{"tracking_id": t.tracking_id, "status": t.status, "title": t.title} for t in my_tickets[:3]],
                        "analysis_mode": "live_llm",
                    }
        except Exception:
            pass

    # Local grounded assistant
    if any(k in low for k in ["status", "my complaint", "my ticket", "track", "vxr-", "pending", "resolved"]):
        if not my_tickets:
            return {
                "reply": "You haven't submitted any complaints yet under this account. Click 'Submit Grievance' to report an issue with text, voice, or photos.",
                "referenced_tickets": [],
                "analysis_mode": "local_ml",
            }
        # Check if a specific tracking ID is mentioned
        match_ticket = next((t for t in my_tickets if t.tracking_id.lower() in low), None)
        if match_ticket:
            referenced = [{"tracking_id": match_ticket.tracking_id, "status": match_ticket.status, "title": match_ticket.title}]
            return {
                "reply": (
                    f"{match_ticket.tracking_id} ('{match_ticket.title}') is currently **{match_ticket.status}**. "
                    f"Assigned to {match_ticket.primary_department.name if match_ticket.primary_department else match_ticket.category}. "
                    + ("It is a multi-department coordinated case." if match_ticket.is_multi_dept else "")
                ),
                "referenced_tickets": referenced,
                "analysis_mode": "local_ml",
            }
        lines = [f"• {t.tracking_id} — {t.title} ({t.status})" for t in my_tickets[:4]]
        referenced = [{"tracking_id": t.tracking_id, "status": t.status, "title": t.title} for t in my_tickets[:4]]
        return {
            "reply": "Here are your most recent complaints in VOXORA:\n" + "\n".join(lines),
            "referenced_tickets": referenced,
            "analysis_mode": "local_ml",
        }

    if any(k in low for k in ["how to submit", "voice", "photo", "image", "file", "multimodal"]):
        return {
            "reply": (
                "Go to **Submit Grievance** and use any combination of text, voice recording (live mic or audio upload), "
                "and photos/PDFs. Even image + voice works with zero typing. Before submitting, you'll review VOXORA's AI "
                "routing preview and can confirm or adjust the department."
            ),
            "suggested_sector": None,
            "referenced_tickets": [],
            "analysis_mode": "local_ml",
        }

    if any(k in low for k in ["multi", "pipeline", "sanitation", "roads", "sub-task", "subtask"]):
        return {
            "reply": (
                "For compound civic problems (like a damaged water pipeline affecting mud clearance and road resurfacing), "
                "VOXORA keeps everything under **one Grievance ID** with linked department sub-tasks. Dependent steps stay "
                "blocked until prerequisites finish, and closure is gated until every required step is resolved."
            ),
            "suggested_sector": "Water Supply",
            "referenced_tickets": [],
            "analysis_mode": "local_ml",
        }

    # Suggest department using local ML classifier
    analysis = analyze_multimodal(db, text=message, language=language)
    suggested = analysis["primary_sector"]
    extra_note = (
        f" It may also need supporting coordination with {', '.join(s['sector'] for s in analysis['additional_sectors'])}."
        if analysis["additional_sectors"]
        else ""
    )
    return {
        "reply": (
            f"Based on your description, the best department is **{suggested}** "
            f"(local ML confidence {int(analysis['confidence_score'] * 100)}%).{extra_note} "
            "You can open **Submit Grievance** to attach photos or voice and confirm routing. "
            "Note: I only read your own VOXORA account records and never invent external government data."
        ),
        "suggested_sector": suggested,
        "referenced_tickets": [],
        "analysis_mode": "local_ml",
    }
