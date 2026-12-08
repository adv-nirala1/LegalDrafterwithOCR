"""
Structured field extraction for Indian identity documents:
Aadhaar, PAN, Driving Licence, Voter ID, Passport, Ration Card, Generic ID.
Extracts:
  name, father_name, mother_name, husband_name, dob, age, gender,
  mobile_number, address, city, district, state, pincode,
  document_number, aadhaar_number, pan_number, dl_number, voter_number, passport_number
"""
from __future__ import annotations

import datetime
import re
from typing import Any

from backend.extractors.classifier import DOC_NUMBER_PATTERNS, classify_document

PINCODE_RE = re.compile(r"\b([1-8]\d{5})\b")
MOBILE_RE = re.compile(r"(?:\+91[\s\-]?)?\b([6-9]\d{9})\b")
DOB_RE = re.compile(
    r"(?:DOB|D\.O\.B\.?|Date\s*of\s*Birth|जन्म\s*तिथि|Year\s*of\s*Birth|YOB)\s*[:\-/]?\s*(\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}|\d{4})",
    re.IGNORECASE,
)
GENERIC_DATE_RE = re.compile(r"\b(\d{1,2}[/\-.]\d{1,2}[/\-.]\d{4})\b")
AGE_RE = re.compile(r"\b(?:Age|आयु)\s*[:\-]?\s*(\d{1,3})\b", re.IGNORECASE)
GENDER_RE = re.compile(r"\b(Male|Female|Transgender|MALE|FEMALE|पुरुष|महिला|अन्य)\b")

INDIAN_STATES = [
    "Chhattisgarh", "Madhya Pradesh", "Maharashtra", "Odisha", "Jharkhand",
    "Uttar Pradesh", "Bihar", "Delhi", "Rajasthan", "Gujarat", "Karnataka",
    "Tamil Nadu", "Telangana", "Andhra Pradesh", "West Bengal", "Punjab",
    "Haryana", "Uttarakhand", "Himachal Pradesh", "Assam", "Kerala", "Goa",
]

CG_DISTRICTS = [
    "Raipur", "Bilaspur", "Durg", "Korba", "Janjgir-Champa", "Janjgir", "Champa",
    "Raigarh", "Surguja", "Ambikapur", "Jashpur", "Dhamtari", "Mahasamund",
    "Rajnandgaon", "Kabirdham", "Kawardha", "Bemetara", "Balod", "Baloda Bazar",
    "Gariyaband", "Kanker", "Bastar", "Jagdalpur", "Kondagaon", "Dantewada",
    "Sukma", "Bijapur", "Narayanpur", "Mungeli", "Surajpur", "Balrampur",
    "Koriya", "Sakti", "Sarangarh", "Gaurela-Pendra-Marwahi", "Mohla-Manpur",
    "Khairagarh", "Manendragarh",
]

GENDER_MAP = {
    "male": "Male",
    "female": "Female",
    "transgender": "Transgender",
    "पुरुष": "Male",
    "महिला": "Female",
    "अन्य": "Transgender",
}

_STOP_WORDS = re.compile(
    r"\b(DOB|D\.O\.B|Date of Birth|Gender|Male|Female|Address|Father|Mother|Husband|S/O|D/O|W/O|C/O|PIN)\b",
    re.IGNORECASE,
)


def normalise_doc_number(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", value or "").upper()


def _age_from_dob(dob: str) -> str:
    if re.fullmatch(r"\d{4}", dob or ""):
        y = int(dob)
        age = datetime.date.today().year - y
        return str(age) if 0 < age < 120 else ""
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y-%m-%d", "%Y/%m/%d"):
        try:
            born = datetime.datetime.strptime(dob.strip(), fmt).date()
            today = datetime.date.today()
            years = today.year - born.year - ((today.month, today.day) < (born.month, born.day))
            if 0 < years < 120:
                return str(years)
        except ValueError:
            continue
    return ""


def _find_labelled(text: str, patterns: list[str]) -> str:
    for pat in patterns:
        m = re.search(rf"{pat}\s*[:\-]?\s*([A-Za-z\u0900-\u097F][^\n]{{1,70}})", text, re.IGNORECASE)
        if m:
            val = _STOP_WORDS.split(m.group(1).strip())[0].strip(" ,:-.")
            if 1 < len(val) <= 75:
                return val
    return ""


def _find_address(text: str) -> str:
    m = re.search(r"(?:Address|पता|R/o|Resident\s*of)\s*[:\-]?\s*(.+)", text, re.IGNORECASE)
    if m:
        start = m.start(1)
        lines = [ln.strip() for ln in text[start:].splitlines() if ln.strip()]
        collected: list[str] = []
        for ln in lines[:5]:
            collected.append(ln)
            if PINCODE_RE.search(ln):
                break
        return ", ".join(collected)[:280]
    # Also try S/O, C/O block on Aadhaar back side
    m2 = re.search(r"(?:S/O|C/O|D/O|W/O)\s*[:\-]?\s*[^\n]+\n(.+)", text, re.IGNORECASE)
    if m2:
        lines = [ln.strip() for ln in text[m2.start(1):].splitlines() if ln.strip()]
        collected = []
        for ln in lines[:4]:
            collected.append(ln)
            if PINCODE_RE.search(ln):
                break
        return ", ".join(collected)[:280]
    return ""


def _extract_location(address: str, full_text: str) -> tuple[str, str, str, str]:
    blob = f"{address}\n{full_text}"
    pincode = ""
    pm = PINCODE_RE.search(address) or PINCODE_RE.search(full_text)
    if pm:
        pincode = pm.group(1)

    state = ""
    for st in INDIAN_STATES:
        if re.search(rf"\b{re.escape(st)}\b", blob, re.IGNORECASE):
            state = st
            break

    district = ""
    dm = re.search(r"(?:Dist(?:rict)?|जिला)\s*[:.\-]?\s*([A-Za-z\- ]{3,30})", blob, re.IGNORECASE)
    if dm:
        district = dm.group(1).strip(" ,.-")
    if not district:
        for d in CG_DISTRICTS:
            if re.search(rf"\b{re.escape(d)}\b", blob, re.IGNORECASE):
                district = d
                if not state:
                    state = "Chhattisgarh"
                break

    city = ""
    if address:
        parts = [p.strip() for p in address.split(",") if p.strip()]
        for p in parts:
            if re.search(r"^(?:Vill|Village|Gram|Post|Ward|Tehsil|Block|Raipur|Bilaspur|Durg|Korba)", p, re.IGNORECASE):
                city = re.sub(r"^(?:Vill(?:age)?|Gram)\s*[:.\-]?\s*", "", p, flags=re.IGNORECASE).strip()
                break
        if not city and len(parts) >= 2:
            city = parts[-2] if not PINCODE_RE.search(parts[-2]) else parts[0]

    return city[:80], district[:80], state[:80], pincode


def _guess_aadhaar_or_pan_name(text: str, doc_type: str) -> str:
    """Fallback heuristic when 'Name:' label isn't printed (standard Aadhaar & PAN cards)."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    skip = re.compile(
        r"(government of india|unique identification|uidai|income tax|permanent account|"
        r"govt\.? of india|aadhaar|election|department|signature|father|dob|year of birth|"
        r"male|female|^\d+$|^[A-Z]{5}\d{4}[A-Z]$)",
        re.IGNORECASE,
    )
    candidates = [ln for ln in lines if not skip.search(ln) and re.fullmatch(r"[A-Za-z.\s]{3,45}", ln)]
    if doc_type in ("aadhaar", "pan") and candidates:
        return candidates[0].strip()
    return ""


def extract_id_fields(text: str, *, ocr_confidence: float = 0.0) -> dict[str, Any]:
    """Extract structured identity fields from OCR text using regex/heuristics."""
    doc_type = classify_document(text)

    name = _find_labelled(text, [r"(?:Full\s*)?Name", r"नाम"])
    if not name:
        name = _guess_aadhaar_or_pan_name(text, doc_type)

    father_name = _find_labelled(text, [r"Father'?s?\s*Name", r"S/O", r"Son\s*of", r"D/O", r"Daughter\s*of", r"पिता(?:\s*का\s*नाम)?", r"वल्द"])
    husband_name = _find_labelled(text, [r"Husband'?s?\s*Name", r"W/O", r"Wife\s*of", r"पति(?:\s*का\s*नाम)?"])
    mother_name = _find_labelled(text, [r"Mother'?s?\s*Name", r"माता(?:\s*का\s*नाम)?"])

    dob_m = DOB_RE.search(text) or GENERIC_DATE_RE.search(text)
    dob = dob_m.group(1) if dob_m else ""

    age_m = AGE_RE.search(text)
    age = age_m.group(1) if age_m else (_age_from_dob(dob) if dob else "")

    gender_m = GENDER_RE.search(text)
    gender = GENDER_MAP.get(gender_m.group(1).lower(), "") if gender_m else ""

    mobile_m = MOBILE_RE.search(text)
    mobile_number = mobile_m.group(1) if mobile_m else ""

    address = _find_address(text)
    city, district, state, pincode = _extract_location(address, text)

    aadhaar_m = DOC_NUMBER_PATTERNS["aadhaar"].search(text)
    pan_m = DOC_NUMBER_PATTERNS["pan"].search(text)
    dl_m = DOC_NUMBER_PATTERNS["driving_licence"].search(text)
    voter_m = DOC_NUMBER_PATTERNS["voter_id"].search(text)
    passport_m = DOC_NUMBER_PATTERNS["passport"].search(text)

    aadhaar_number = aadhaar_m.group(1) if aadhaar_m and doc_type != "pan" else ""
    pan_number = pan_m.group(1) if pan_m else ""
    dl_number = dl_m.group(1) if dl_m and doc_type == "driving_licence" else ""
    voter_number = voter_m.group(1) if voter_m and doc_type == "voter_id" else ""
    passport_number = passport_m.group(1) if passport_m and doc_type == "passport" else ""

    doc_num_map = {
        "aadhaar": aadhaar_number,
        "pan": pan_number,
        "driving_licence": dl_number,
        "voter_id": voter_number,
        "passport": passport_number,
    }
    document_number = doc_num_map.get(doc_type) or aadhaar_number or pan_number or voter_number or dl_number or passport_number

    return {
        "document_type": doc_type,
        "name": name,
        "father_name": father_name,
        "mother_name": mother_name,
        "husband_name": husband_name,
        "dob": dob,
        "age": age,
        "gender": gender,
        "mobile_number": mobile_number,
        "address": address,
        "city": city,
        "district": district,
        "state": state,
        "pincode": pincode,
        "document_number": document_number,
        "aadhaar_number": aadhaar_number,
        "pan_number": pan_number,
        "dl_number": dl_number,
        "voter_number": voter_number,
        "passport_number": passport_number,
        "confidence": round(ocr_confidence, 3),
    }
