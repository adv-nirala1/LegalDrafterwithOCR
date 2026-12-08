"""
Automatic document classification for Indian ID cards and legal court/impugned orders.
Supports:
  - aadhaar
  - pan
  - driving_licence
  - voter_id
  - passport
  - ration_card
  - generic_id
  - bail_order (lower court bail rejection order)
  - impugned_order (administrative/departmental/quasi-judicial order for Writ)
  - custom
"""
from __future__ import annotations

import re

DOC_TYPE_KEYWORDS: dict[str, list[str]] = {
    "bail_order": [
        "जमानत आवेदन",
        "भारतीय नागरिक सुरक्षा संहिता",
        "अपर सेशन न्यायाधीश",
        "अभियोजन",
        "आवेदक/आरोपी",
        "निरस्त किया जाता है",
        "bail application",
        "sessions judge",
        "483",
        "439 cr",
        "judicial custody",
        "bail rejected",
        "crime no",
        "थाना",
        "अपराध क्रमांक",
    ],
    "impugned_order": [
        "impugned order",
        "office of the",
        "joint director",
        "collector",
        "show cause",
        "disciplinary",
        "suspension",
        "termination",
        "promotion",
        "representation",
        "demand notice",
        "sale notice",
        "sarfaesi",
        "कार्यालय",
        "आदेश",
        "अभ्यावेदन",
        "निलंबन",
    ],
    "aadhaar": [
        "aadhaar",
        "aadhar",
        "uidai",
        "unique identification authority",
        "mera aadhaar",
        "आधार",
        "मेरा आधार",
        "भारतीय विशिष्ट पहचान प्राधिकरण",
    ],
    "pan": [
        "income tax department",
        "permanent account number",
        "govt. of india",
        "आयकर विभाग",
        "पैन",
    ],
    "driving_licence": [
        "driving licence",
        "driving license",
        "union of india",
        "transport department",
        "dl no",
        "mcwg",
        "lmv",
        "form 7",
        "ड्राइविंग लाइसेंस",
    ],
    "voter_id": [
        "election commission of india",
        "elector",
        "electoral",
        "epic",
        "identity card",
        "भारत निर्वाचन आयोग",
        "मतदाता",
        "निर्वाचन",
    ],
    "passport": [
        "republic of india",
        "passport",
        "type p",
        "ind",
        "nationality",
        "पासपोर्ट",
        "भारत गणराज्य",
    ],
    "ration_card": [
        "ration card",
        "food and civil supplies",
        "nfsa",
        "antyodaya",
        "bpl",
        "राशन कार्ड",
        "खाद्य",
    ],
}

DOC_NUMBER_PATTERNS: dict[str, re.Pattern[str]] = {
    "aadhaar": re.compile(r"\b(\d{4}\s?\d{4}\s?\d{4})\b"),
    "pan": re.compile(r"\b([A-Z]{5}\d{4}[A-Z])\b"),
    "voter_id": re.compile(r"\b([A-Z]{3}\d{7})\b"),
    "driving_licence": re.compile(r"\b([A-Z]{2}[- ]?\d{2}[- ]?\d{4}[- ]?\d{5,9})\b"),
    "passport": re.compile(r"\b([A-PR-WYa-pr-wy][0-9]{7})\b"),
}


def classify_document(text: str) -> str:
    """Classify OCR text into one of the supported ID or legal order categories."""
    if not text or not text.strip():
        return "custom"
    lower = text.lower()

    # Check legal orders first when text is substantial (> 200 chars)
    if len(lower) > 180:
        bail_hits = sum(1 for kw in DOC_TYPE_KEYWORDS["bail_order"] if kw in lower)
        if bail_hits >= 2:
            return "bail_order"
        impugned_hits = sum(1 for kw in DOC_TYPE_KEYWORDS["impugned_order"] if kw in lower)
        if impugned_hits >= 2:
            return "impugned_order"

    scores: dict[str, int] = {}
    for doc_type in ("aadhaar", "pan", "driving_licence", "voter_id", "passport", "ration_card"):
        scores[doc_type] = sum(1 for kw in DOC_TYPE_KEYWORDS[doc_type] if kw in lower)

    best_type = max(scores, key=lambda k: scores[k])
    if scores[best_type] > 0:
        return best_type

    for doc_type, pattern in DOC_NUMBER_PATTERNS.items():
        if pattern.search(text):
            return doc_type

    if any(k in lower for k in ("identity", "id card", "dob", "date of birth", "father", "address")):
        return "generic_id"
    return "custom"
