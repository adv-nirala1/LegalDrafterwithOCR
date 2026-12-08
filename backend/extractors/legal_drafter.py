"""
Chhattisgarh High Court Legal Drafter engine (porting & expanding LegalDrafterPro):
  1. Converts scanned ID card fields -> Chhattisgarh HC Cause Title + Affidavit Deponent
  2. Parses Lower Court Bail Rejection Orders (Hindi / English, e.g. bail.pdf) ->
     Full High Court Regular/Anticipatory Bail Application (M.Cr.C. u/s 483 / 482 BNSS)
     with Part A-F tables, Paras 1-8, Grounds, Prayer, Synopsis, Dates & Events, Index, Affidavit
  3. Parses Impugned Orders ->
     Full Writ Petition (WP(S) / WP(C) under Art. 226) keeping fixed Paras 1-7 boilerplate
     and generating dynamic Para 8 (Facts), Para 9 (Grounds), Para 10 (Reliefs)
  4. Runs Chhattisgarh High Court Rules, 2007 compliance checks
Uses deterministic Hindi/English legal regex parsing + optional local Ollama refinement.
"""
from __future__ import annotations

import datetime
import re
from typing import Any

from backend.extractors.ollama_client import (
    draft_bail_with_ollama,
    draft_writ_with_ollama,
)

KINDS: dict[str, dict[str, Any]] = {
    "BAIL": {
        "n": "M.Cr.C. No.",
        "pl": "APPLICANT",
        "rl": "NON-APPLICANT",
        "t": "APPLICATION U/S. 483 OF B.N.S.S.\n(Regular Bail)",
        "d": "Application under Section 483 of BNSS with certificate",
        "mp": "A/",
        "who": "applicant",
        "crim": True,
        "aff": "bail",
    },
    "ABAIL": {
        "n": "M.Cr.C. (A) No.",
        "pl": "APPLICANT",
        "rl": "NON-APPLICANT",
        "t": "APPLICATION U/S. 482 OF B.N.S.S.\n(Anticipatory Bail)",
        "d": "Application under Section 482 of BNSS with certificate",
        "mp": "A/",
        "who": "applicant",
        "crim": True,
        "aff": "bail",
    },
    "WPS": {
        "n": "WRIT PETITION (S) NO.",
        "pl": "PETITIONER",
        "rl": "RESPONDENTS",
        "st": "writ",
        "t": "WRIT PETITION UNDER ARTICLE 226 OF THE CONSTITUTION OF INDIA",
        "d": "Writ petition under Article 226 of the Constitution of India with certificate and affidavit",
        "mp": "P/",
        "who": "petitioner",
    },
    "WPC": {
        "n": "WRIT PETITION (C) NO.",
        "pl": "PETITIONER",
        "rl": "RESPONDENTS",
        "st": "writ",
        "t": "WRIT PETITION UNDER ARTICLE 226 OF THE CONSTITUTION OF INDIA FOR ISSUANCE OF APPROPRIATE WRITS OF MANDAMUS AND CERTIORARI",
        "d": "Writ petition under Article 226 of the Constitution of India with certificate and affidavit",
        "mp": "P/",
        "who": "petitioner",
    },
    "CONT": {
        "n": "CONTEMPT CASE NO.",
        "pl": "APPLICANT",
        "rl": "RESPONDENTS (contemnor)",
        "t": "CONTEMPT PETITION UNDER ARTICLE 215 OF THE CONSTITUTION OF INDIA READ WITH SECTION 12 OF THE CONTEMPT OF COURTS ACT, 1971",
        "d": "Contempt petition under Article 215 read with Section 12 of Contempt of Courts Act, 1971",
        "mp": "C-",
        "who": "petitioner",
    },
    "SA": {
        "n": "S.A. No.",
        "pl": "APPELLANTS",
        "rl": "RESPONDENTS",
        "t": "SECOND APPEAL UNDER SECTION 100 OF CIVIL PROCEDURE CODE",
        "d": "Memo of appeal with certificate",
        "mp": "A/",
        "who": "appellant",
    },
    "CRR": {
        "n": "CRIMINAL REVISION NO.",
        "pl": "APPLICANT",
        "rl": "NON-APPLICANT",
        "t": "CRIMINAL REVISION UNDER SECTIONS 438/442 OF B.N.S.S., 2023",
        "d": "Criminal revision with certificate",
        "mp": "A/",
        "who": "applicant",
        "crim": True,
    },
    "CRMP": {
        "n": "CR.M.P. NO.",
        "pl": "PETITIONER",
        "rl": "RESPONDENTS",
        "t": "PETITION UNDER SECTION 528 OF B.N.S.S., 2023",
        "d": "Criminal miscellaneous petition with certificate",
        "mp": "A/",
        "who": "petitioner",
        "crim": True,
    },
}

WRIT_BOILERPLATE = {
    "caveat": "That no caveat has been filed in this case.",
    "remedies": (
        "That the petitioner declares that there is no other alternative efficacious remedy "
        "available to the petitioner except to approach this Hon'ble Court under Article 226 "
        "of the Constitution of India."
    ),
    "prev": (
        "The petitioner further declares that the subject matter of the instant petition "
        "is not previously filed or pending in any other court of law."
    ),
    "delay": (
        "That the present petition is being filed promptly after the impugned action/order, "
        "and there is no deliberate delay in filing this petition."
    ),
}


_DEVANAGARI_CONSONANTS = {
    "\u0915": "k", "\u0916": "kh", "\u0917": "g", "\u0918": "gh", "\u0919": "ng",
    "\u091a": "ch", "\u091b": "chh", "\u091c": "j", "\u091d": "jh", "\u091e": "ny",
    "\u091f": "t", "\u0920": "th", "\u0921": "d", "\u0922": "dh", "\u0923": "n",
    "\u0924": "t", "\u0925": "th", "\u0926": "d", "\u0927": "dh", "\u0928": "n",
    "\u092a": "p", "\u092b": "ph", "\u092c": "b", "\u092d": "bh", "\u092e": "m",
    "\u092f": "y", "\u0930": "r", "\u0932": "l", "\u0935": "v", "\u0936": "sh",
    "\u0937": "sh", "\u0938": "s", "\u0939": "h", "\u0933": "l",
}
_DEVANAGARI_VOWELS = {
    "\u0905": "a", "\u0906": "a", "\u0907": "i", "\u0908": "i", "\u0909": "u",
    "\u090a": "u", "\u090b": "ri", "\u090f": "e", "\u0910": "ai", "\u0913": "o", "\u0914": "au",
}
_DEVANAGARI_MATRAS = {
    "\u093e": "a", "\u093f": "i", "\u0940": "i", "\u0941": "u", "\u0942": "u",
    "\u0943": "ri", "\u0947": "e", "\u0948": "ai", "\u094b": "o", "\u094c": "au",
    "\u0945": "e", "\u0949": "o",
}
_HINDI_LABELS = {
    "\u091c\u093f\u0932\u093e": "Dist.", "\u091c\u093f\u0932\u0947": "District",
    "\u0917\u094d\u0930\u093e\u092e": "Village", "\u0917\u093e\u0902\u0935": "Village",
    "\u092a\u094b\u0938\u094d\u091f": "Post", "\u0924\u0939\u0938\u0940\u0932": "Tehsil",
    "\u0925\u093e\u0928\u093e": "Police Station", "\u092e\u094b\u0939\u0932\u094d\u0932\u093e": "Mohalla",
    "\u0935\u093e\u0930\u094d\u0921": "Ward", "\u092a\u093f\u0924\u093e": "Father",
    "\u092a\u0941\u0924\u094d\u0930": "son", "\u092a\u0924\u094d\u0928\u0940": "wife",
    "\u092a\u0941\u0924\u094d\u0930\u0940": "daughter", "\u0928\u093f\u0935\u093e\u0938\u0940": "Resident of",
    "\u0930\u093e\u092f\u092a\u0941\u0930": "Raipur", "\u092c\u093f\u0932\u093e\u0938\u092a\u0941\u0930": "Bilaspur",
    "\u0926\u0941\u0930\u094d\u0917": "Durg", "\u0915\u094b\u0930\u092c\u093e": "Korba",
    "\u0930\u093e\u092f\u0917\u0922\u093c": "Raigarh", "\u0927\u092e\u0924\u0930\u0940": "Dhamtari",
    "\u092e\u0939\u093e\u0938\u092e\u0941\u0902\u0926": "Mahasamund", "\u091c\u093e\u0902\u091c\u0917\u0940\u0930": "Janjgir",
}


def _english_legal_text(value: str) -> str:
    """Translate common Hindi address labels and transliterate remaining Devanagari locally."""
    text = value or ""
    has_devanagari = any("\u0900" <= char <= "\u097f" for char in text)
    for hindi, english in _HINDI_LABELS.items():
        text = text.replace(hindi, english)
    out: list[str] = []
    i = 0
    while i < len(text):
        char = text[i]
        if char in _DEVANAGARI_CONSONANTS:
            out.append(_DEVANAGARI_CONSONANTS[char])
            i += 1
            if i < len(text) and text[i] == "\u094d":
                i += 1
            elif i < len(text) and text[i] in _DEVANAGARI_MATRAS:
                out.append(_DEVANAGARI_MATRAS[text[i]])
                i += 1
            else:
                out.append("a")
        elif char in _DEVANAGARI_VOWELS:
            out.append(_DEVANAGARI_VOWELS[char])
            i += 1
        elif char in ("\u0902", "\u0901"):
            out.append("n")
            i += 1
        elif char == "\u0903":
            out.append("h")
            i += 1
        elif char == "\u093c":
            i += 1
        elif "\u0966" <= char <= "\u096f":
            out.append(str(ord(char) - ord("\u0966")))
            i += 1
        else:
            out.append(char)
            i += 1
    result = re.sub(r"\s+", " ", "".join(out)).strip()
    if not has_devanagari:
        return result
    source_words, english_words = text.split(), result.split()
    for index, source_word in enumerate(source_words):
        if index < len(english_words) and any("\u0900" <= char <= "\u097f" for char in source_word):
            english_words[index] = re.sub(r"a(?=[^A-Za-z]*$)", "", english_words[index])
    return " ".join(english_words)


def format_cause_title_from_id(doc: dict[str, Any], role: str = "PETITIONER") -> dict[str, str]:
    """Convert extracted ID fields into the Chhattisgarh HC English cause-title format."""
    name = _english_legal_text((doc.get("name") or "").strip()) or "[Name]"
    father = _english_legal_text((doc.get("father_name") or "").strip())
    husband = _english_legal_text((doc.get("husband_name") or "").strip())
    mother = _english_legal_text((doc.get("mother_name") or "").strip())
    age = _english_legal_text((doc.get("age") or "").strip()) or "_____"
    address = _english_legal_text((doc.get("address") or "").strip())
    district = _english_legal_text((doc.get("district") or "").strip())
    pincode = (doc.get("pincode") or "").strip()
    raw_text = doc.get("raw_ocr_text") or ""
    relation_value = (doc.get("relation") or "").strip().lower()

    if relation_value in {"d/o", "daughter", "daughter of"} or re.search(r"\bD/O\b|Daughter\s+of", raw_text, re.IGNORECASE):
        relation, relative = "D/o", mother or father or "[Parent Name]"
    elif husband or relation_value in {"w/o", "wife", "wife of"} or re.search(r"\bW/O\b|Wife\s+of", raw_text, re.IGNORECASE):
        relation, relative = "W/o", husband or father or "[Spouse Name]"
    elif mother and not father:
        relation, relative = "D/o", mother
    else:
        relation, relative = "S/o", father or "[Father Name]"

    relation = f"{relation} {relative}"
    residence = address or "[Residence]"
    if pincode and pincode not in address:
        residence = f"{residence}, PIN {pincode}"

    particulars = f"{name}, {relation}, aged about {age} years, R/o. (Residence of {residence})"
    if district:
        particulars += f" Dist. {district}"
    particulars += ", State (C.G.)"
    deponent_line = f"I, {particulars}"
    return {
        "role": role.upper(),
        "pname": name,
        "ppart": particulars,
        "district": district,
        "relation": relation.split(" ", 1)[0],
        "deponent_line": deponent_line,
        "cause_title_block": f"{role.upper()} : {particulars}",
    }


def _rx(pattern: str, text: str, group: int = 1) -> str:
    m = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
    return re.sub(r"\s+", " ", m.group(group)).strip(" :-.,") if m else ""


def parse_bail_order_deterministic(text: str, id_card: dict[str, Any] | None = None) -> dict[str, Any]:
    """Extract Chhattisgarh Sessions Court bail order fields (Hindi & English)."""
    ba_no = _rx(r"(?:जमानत आवेदन क्रमांक|B\.?A\.?\s*No\.?)\s*[:\-]?\s*([0-9]+/[0-9]{4})", text)
    crime_no = _rx(r"(?:अपराध क्रमांक|Crime\s*No\.?|FIR\s*No\.?)\s*[:\-]?\s*([0-9]+/[0-9]{4})", text)
    st_no = _rx(r"(?:सत्र प्रकरण क्रमांक|Sessions\s*(?:Trial|Case)\s*No\.?)\s*[:\-]?\s*([0-9]+/[0-9]{4})", text)
    cnr_no = _rx(r"CNR\s*No\.?\s*[:\-]?\s*([A-Z0-9\-]{10,25})", text)
    ps = _rx(r"(?:थाना|Police\s*Station|P\.S\.)\s*[:\-]?\s*([A-Za-z\u0900-\u097F]+)", text)
    district = _rx(r"(?:जिला|District)\s*[:\-]?\s*([A-Za-z\u0900-\u097F\-]+)", text)

    offence = _rx(
        r"(?:अपराध अंतर्गत धारा|Sections?|u/s)\s*([^\n]+?(?:बी\.एन\.एस\.?|BNS|IPC|आर्म्स एक्ट|Arms Act|NDPS|BNSS)[^\n]*)",
        text,
    )

    # Order date & Court
    order_date = _rx(r"(?:आदेश दिनांक|order\s*dated)\s*[:\-]?\s*(\d{2}\.\d{2}\.\d{4})", text)
    if not order_date:
        order_date = _rx(r"\b(\d{2}\.\d{2}\.\d{4})\b", text)
    court_name = _rx(r"(?:न्यायालय\s*[:\-]+|Court\s*of)\s*([^\n]+?(?:न्यायाधीश|Judge)[^\n,]*)", text)

    # Arrest, FIR, Charge-sheet dates from order narrative
    fir_date = _rx(r"(?:प्रथम सूचना रिपोर्ट|FIR|देहाती नालसी)[^.\n]{0,60}?(\d{2}\.\d{2}\.\d{4})", text) or _rx(r"दिनांक\s*(\d{2}\.\d{2}\.\d{4})\s*को\s*[^\n]{0,40}रिपोर्ट", text)
    arrest_date = _rx(r"(?:गिरफ्तार|arrested)[^.\n]{0,50}?(\d{2}\.\d{2}\.\d{4})", text) or _rx(r"(\d{2}\.\d{2}\.\d{4})\s*को\s*गिरफ्तार", text)
    final_report_date = _rx(r"(?:अंतिम प्रतिवेदन|Final\s*Report|Charge\s*sheet)[^.\n]{0,50}?(\d{2}\.\d{2}\.\d{4})", text)

    # Applicant details from Hindi or English cause title
    pname = ""
    ppart = ""
    if id_card and id_card.get("name"):
        ct = format_cause_title_from_id(id_card, "APPLICANT")
        pname = ct["pname"]
        ppart = ct["ppart"]
        if not district and ct["district"]:
            district = ct["district"]
    else:
        m_hi = re.search(
            r"([^\n]+?)\s+वल्द\s+([^\n,]+),\s*आयु\s*(\d{1,3})\s*वर्ष\s*\n?\s*निवासी\s+([^\n]+(?:\n[^\n]+)?)",
            text,
        )
        if m_hi:
            pname = m_hi.group(1).strip()
            father = m_hi.group(2).strip()
            age = m_hi.group(3).strip()
            addr = re.sub(r"\s*\n\s*", ", ", m_hi.group(4).strip())
            ppart = f"{pname} S/o {father}, Aged about {age} years, R/o {addr}"
        else:
            m_en = re.search(
                r"([A-Z][A-Za-z .]{2,45}),?\s+(?:S/o|W/o|D/o)\s+([A-Za-z .]{2,45}),?\s+Aged\s+(?:about\s+)?(\d{1,3})\s+years,?\s+R/o\s+([^\n]+)",
                text,
            )
            if m_en:
                pname = m_en.group(1).strip()
                ppart = m_en.group(0).strip()

    ps_disp = f"P.S. {ps}" if ps and not ps.lower().startswith("p.s") else (ps or "[Police Station]")
    dist_disp = district or "[District]"
    resp = f"State of Chhattisgarh, through {ps_disp}, District {dist_disp} (C.G.)"

    events: list[str] = []
    if fir_date:
        events.append(f"{fir_date} | FIR / Crime No. {crime_no or '____'} registered at {ps_disp}.")
    if arrest_date:
        events.append(f"{arrest_date} | Applicant arrested and sent to judicial custody.")
    if final_report_date:
        events.append(f"{final_report_date} | Final Report / Charge-sheet filed before the competent Court.")
    if order_date:
        events.append(f"{order_date} | Regular bail application (B.A. No. {ba_no or '____'}) rejected by {court_name or 'learned Sessions Court'}.")
    events.append(f"{datetime.date.today().strftime('%d.%m.%Y')} | Present application under Section 483 B.N.S.S. filed before this Hon'ble Court.")

    ba_desc = f"B.A. No. {ba_no}" if ba_no else "Bail Application"
    if cnr_no:
        ba_desc += f" (CNR No. {cnr_no})"
    if order_date:
        ba_desc += f" decided on {order_date}"

    grounds = [
        "That, the applicant is innocent and has been falsely implicated in the present case. There is no direct, independent or legally admissible evidence connecting the applicant with the alleged offence.",
        "That, the applicant was not named in the FIR / initial statements, and has been implicated solely on the basis of memorandum/disclosure statements of co-accused, which are inadmissible against the applicant under Sections 23 and 24 of the Bharatiya Sakshya Adhiniyam, 2023.",
        f"That, investigation is complete and Final Report has been filed{(' on ' + final_report_date) if final_report_date else ''}; custodial interrogation of the applicant is no longer required.",
        "That, the learned Sessions Court failed to appreciate the material contradictions in the prosecution case and rejected bail mechanically on the ground of gravity of offence without considering settled principles of bail jurisprudence (Sanjay Chandra v. CBI; Satender Kumar Antil v. CBI).",
        "That, the trial is likely to take considerable time for its conclusion as numerous prosecution witnesses remain to be examined.",
        "That, the applicant is a permanent resident of the address mentioned in the cause title, has no criminal antecedents, and undertakes to abide by all terms and conditions imposed by this Hon'ble Court.",
    ]

    reliefs = [
        f"Allow this application and grant regular bail to the applicant in connection with Crime No. {crime_no or '____'} registered at {ps_disp}, District {dist_disp} (C.G.)"
        + (f" (Sessions Trial No. {st_no})" if st_no else "")
        + ", on such terms and conditions as this Hon'ble Court may deem fit and proper."
    ]

    return {
        "kind": "BAIL",
        "pname": pname or "[Applicant Name]",
        "ppart": ppart or "[Name, S/o Father, Aged about __ years, R/o Address]",
        "resp": resp,
        "district": dist_disp,
        "crimeNo": crime_no,
        "ps": ps_disp,
        "offence": offence or "[Sections invoked]",
        "baNo": ba_desc,
        "stNo": st_no,
        "cnrNo": cnr_no,
        "courtBelow": f"{court_name or 'Learned Sessions Judge'}, {dist_disp}, {ba_desc}",
        "arrestDate": arrest_date,
        "firDate": fir_date,
        "chargeSheetDate": final_report_date,
        "coacc": "No other bail application of the applicant is pending; co-accused status to be verified from record.",
        "prev": (
            f"this is the First Application under Section 483 of the B.N.S.S. before this Hon'ble Court. "
            f"The applicant's regular bail application ({ba_desc}) was rejected by the Court of "
            f"{court_name or 'Sessions Judge'}, {dist_disp}."
        ),
        "synopsis": (
            f"That, the applicant has been arrested on {arrest_date or '____'} in connection with Crime No. "
            f"{crime_no or '____'} registered at {ps_disp}, District {dist_disp} (C.G.) for offences under "
            f"{offence or 'applicable sections'}. Investigation is complete and Final Report has been filed"
            f"{(' on ' + final_report_date) if final_report_date else ''}. The regular bail application "
            f"({ba_desc}) was rejected on {order_date or '____'}. Hence this application u/s 483 B.N.S.S."
        ),
        "events": "\n".join(events),
        "facts": "\n".join(
            [
                f"That, this is the First Application under Section 483 of B.N.S.S. arising out of Crime No. {crime_no or '____'} registered at {ps_disp}, District {dist_disp} (C.G.) for offences punishable under {offence or '____'}"
                + (f", pending as Sessions Trial No. {st_no}" if st_no else "")
                + ".",
                f"That, the applicant preferred a bail application ({ba_desc}) before the learned {court_name or 'Sessions Court'}, {dist_disp}, which has been rejected vide impugned order dated {order_date or '____'} (Annexure A/1).",
                f"That, the applicant was arrested on {arrest_date or '____'} and has been in judicial custody since then. Investigation is complete and Final Report has been filed{(' on ' + final_report_date) if final_report_date else ''}.",
                "That, as per instructions, there is no previous criminal antecedent against the present applicant except the instant case.",
                f"PROSECUTION STORY: As per the impugned order dated {order_date or '____'}, the FIR was registered at {ps_disp}{(' on ' + fir_date) if fir_date else ''}. The applicant is alleged to have been involved based on investigation/memorandum statements, which the applicant respectfully denies.",
            ]
        ),
        "grounds": "\n".join(grounds),
        "reliefs": "\n".join(reliefs),
        "annex": f"impugned | Certified copy of bail rejection order dated {order_date or '____'} in {ba_desc}\nfir | Copy of FIR No. {crime_no or '____'}\nfr | Copy of Final Report / Charge-sheet",
    }


def parse_impugned_order_deterministic(text: str, kind: str = "WPS", id_card: dict[str, Any] | None = None) -> dict[str, Any]:
    """Extract Writ Petition fields from an impugned order while keeping fixed Paras 1-7."""
    order_date = _rx(r"(?:order\s*dated|dated|दिनांक)\s*[:\-]?\s*(\d{1,2}[./-]\d{1,2}[./-]\d{4})", text) or _rx(r"\b(\d{2}[./]\d{2}[./]\d{4})\b", text)
    order_no = _rx(r"(?:Order\s*No\.?|Case\s*No\.?|No\.?|क्रमांक)\s*[:\-]?\s*([A-Za-z0-9/\-]{3,35})", text)
    authority = _rx(r"(?:Office of (?:the )?|passed by\s+(?:the )?|कार्यालय)\s*([^\n,]{5,80})", text) or "Respondent Authority"
    district = _rx(r"(?:District|जिला)\s*[:\-]?\s*([A-Za-z\- ]{3,30})", text)

    pname = "[Petitioner Name]"
    ppart = "[Name, S/o Father Name, Aged about __ years, R/o Address]"
    if id_card and id_card.get("name"):
        ct = format_cause_title_from_id(id_card, "PETITIONER")
        pname = ct["pname"]
        ppart = ct["ppart"]
        if not district and ct["district"]:
            district = ct["district"]

    dist_disp = district or "[District]"
    resp = (
        "State of Chhattisgarh, Through Secretary, Concerned Department, Mantralaya, Mahanadi Bhawan, Nava Raipur Atal Nagar, District Raipur (C.G.)\n"
        f"{authority}, District {dist_disp} (C.G.)"
    )

    order_txt = (
        f"That, the instant petition is preferred against the impugned order"
        + (f" No. {order_no}" if order_no else "")
        + f" dated {order_date or '____'} passed by {authority} (Annexure P/1), "
        f"whereby the legal right/claim of the petitioner has been arbitrarily rejected/adversely affected without following the principles of natural justice."
    )

    brief = (
        f"That, the petitioner is challenging the arbitrary and illegal order dated {order_date or '____'} "
        f"passed by {authority}, passed without proper opportunity of hearing and contrary to statutory rules and settled law. Hence this writ petition."
    )

    events = [
        f"{order_date or 'DD.MM.YYYY'} | Impugned order passed by {authority} (Annexure P/1).",
        f"{datetime.date.today().strftime('%d.%m.%Y')} | Present Writ Petition filed before this Hon'ble Court.",
    ]

    facts = [
        "That, the petitioner is a peace-loving citizen of India and is entitled to the protection of fundamental and constitutional rights enshrined in the Constitution of India.",
        f"That, the respondent authority ({authority}) passed the impugned order dated {order_date or '____'} (Annexure P/1) adversely affecting the petitioner.",
        "That, the impugned order was passed mechanically without affording a fair and reasonable opportunity of hearing and without considering the relevant records/rules.",
    ]

    grounds = [
        "That, the impugned order dated " + (order_date or "____") + " is arbitrary, illegal, non-speaking and violative of Articles 14, 16 and 21 of the Constitution of India.",
        "That, the respondent authority passed the impugned order in violation of the principles of natural justice (audi alteram partem) without assigning cogent reasons.",
        "That, the action of the respondents is contrary to the governing statutory rules and settled legal principles.",
    ]

    reliefs = [
        f"That, this Hon'ble Court may kindly be pleased to call for the entire records pertaining to the case for kind perusal.",
        f"That, this Hon'ble Court may kindly be pleased to issue a writ of certiorari or appropriate writ/order/direction quashing and setting aside the impugned order dated {order_date or '____'} (Annexure P/1) passed by {authority}.",
        "That, this Hon'ble Court may kindly be pleased to grant any other relief(s) deemed fit and proper in the facts and circumstances of the case.",
    ]

    return {
        "kind": kind if kind in ("WPS", "WPC") else "WPS",
        "pname": pname,
        "ppart": ppart,
        "resp": resp,
        "district": dist_disp,
        "orderTxt": order_txt,
        "brief": brief,
        "caveat": WRIT_BOILERPLATE["caveat"],
        "remedies": WRIT_BOILERPLATE["remedies"],
        "prev": WRIT_BOILERPLATE["prev"],
        "delay": WRIT_BOILERPLATE["delay"],
        "synopsis": brief,
        "events": "\n".join(events),
        "facts": "\n".join(facts),
        "grounds": "\n".join(grounds),
        "reliefs": "\n".join(reliefs),
        "annex": f"impugned | Copy of impugned order dated {order_date or '____'} passed by {authority}",
    }


def draft_from_order(
    order_text: str,
    *,
    kind: str = "BAIL",
    id_card: dict[str, Any] | None = None,
    counsel: str = "",
    place: str = "BILASPUR",
    use_ollama: bool = True,
    ollama_model: str = "qwen3:4b",
) -> dict[str, Any]:
    """Generate a full High Court draft structure from a scanned/uploaded court or impugned order."""
    kind = kind.upper()
    is_bail = kind in ("BAIL", "ABAIL", "CRR", "CRMP")
    base = (
        parse_bail_order_deterministic(order_text, id_card=id_card)
        if is_bail
        else parse_impugned_order_deterministic(order_text, kind=kind, id_card=id_card)
    )
    base["kind"] = kind
    if counsel:
        base["counsel"] = counsel
    base["place"] = place or "BILASPUR"
    base["date"] = datetime.date.today().strftime("%d.%m.%Y")
    base["year"] = str(datetime.date.today().year)

    ai_used = False
    if use_ollama and order_text.strip():
        ai_data = (
            draft_bail_with_ollama(order_text, model=ollama_model)
            if is_bail
            else draft_writ_with_ollama(order_text, model=ollama_model)
        )
        if ai_data:
            ai_used = True
            for k in ("pname", "ppart", "resp", "district", "crimeNo", "ps", "offence", "baNo", "stNo", "arrestDate", "firDate", "chargeSheetDate", "coacc", "prev", "orderTxt", "brief", "synopsis"):
                if ai_data.get(k):
                    base[k] = str(ai_data[k]).strip()
            if isinstance(ai_data.get("events"), list) and ai_data["events"]:
                base["events"] = "\n".join(str(x) for x in ai_data["events"] if x)
            if is_bail and isinstance(ai_data.get("prosecution_story"), list) and ai_data["prosecution_story"]:
                base["facts"] = "\n".join(str(x) for x in ai_data["prosecution_story"] if x)
            if not is_bail and isinstance(ai_data.get("facts"), list) and ai_data["facts"]:
                base["facts"] = "\n".join(str(x) for x in ai_data["facts"] if x)
            if isinstance(ai_data.get("grounds"), list) and ai_data["grounds"]:
                base["grounds"] = "\n".join(str(x) for x in ai_data["grounds"] if x)
            if isinstance(ai_data.get("reliefs"), list) and ai_data["reliefs"]:
                base["reliefs"] = "\n".join(str(x) for x in ai_data["reliefs"] if x)

            # Always preserve verified ID card cause title when explicitly linked
            if id_card and id_card.get("name"):
                ct = format_cause_title_from_id(id_card, KINDS.get(kind, KINDS["BAIL"])["pl"])
                base["pname"] = ct["pname"]
                base["ppart"] = ct["ppart"]
                if ct["district"]:
                    base["district"] = ct["district"]

    def englishize(value: Any) -> Any:
        if isinstance(value, str):
            return _english_legal_text(value)
        if isinstance(value, list):
            return [englishize(item) for item in value]
        if isinstance(value, dict):
            return {key: englishize(item) for key, item in value.items()}
        return value

    base = englishize(base)
    base["ai_enhanced"] = ai_used
    return base


def check_chc_rules(case_data: dict[str, Any]) -> list[dict[str, str]]:
    """Chhattisgarh High Court Rules, 2007 compliance checker (ported from LegalDrafterPro)."""
    kind = (case_data.get("kind") or "WPS").upper()
    f = case_data.get("fields") if isinstance(case_data.get("fields"), dict) else case_data
    pname = case_data.get("pname") or f.get("pname", "")
    ppart = case_data.get("ppart") or f.get("ppart", "")
    resp = case_data.get("resp") or f.get("resp", "")
    district = case_data.get("district") or f.get("district", "")
    counsel = case_data.get("counsel") or f.get("counsel", "")
    draft_date = case_data.get("draft_date") or f.get("date", "")

    results = [
        {"ref": "R.121", "rule": "Heading IN THE HIGH COURT OF CHHATTISGARH AT BILASPUR", "status": "ok", "msg": "Applied automatically by DOCX builder"},
        {"ref": "R.123(1),(2),(6)", "rule": "Legal 8.5x14, 2\" top/left margins, TNR 14pt / Mangal 16pt, 1.5 spacing", "status": "ok", "msg": "Applied automatically by DOCX builder"},
        {
            "ref": "R.123(3)",
            "rule": "Signed and dated by counsel",
            "status": "ok" if counsel and draft_date else "fail",
            "msg": "OK" if counsel and draft_date else "Counsel name and date are needed",
        },
        {
            "ref": "R.124",
            "rule": "District in CAPITALS, bold, underlined in cause title",
            "status": "ok" if district else "fail",
            "msg": "OK" if district else "Enter the district",
        },
        {
            "ref": "Content",
            "rule": "Parties, facts and prayer present",
            "status": "ok" if pname and ppart and resp and f.get("facts") and f.get("reliefs") else "fail",
            "msg": "OK" if pname and ppart and resp and f.get("facts") and f.get("reliefs") else "Complete parties, facts, and prayer",
        },
    ]

    blob = f"{pname} {ppart} {resp} {f.get('facts', '')} {f.get('grounds', '')}"
    if re.search(r"\[[^\]]{3,}\]", blob):
        results.append({"ref": "Blanks", "rule": "No bracketed placeholders left", "status": "warn", "msg": "Square-bracket placeholders remain (review before filing)"})

    if kind in ("BAIL", "ABAIL", "CRR", "CRMP"):
        has_crime = bool(f.get("crimeNo") and f.get("ps") and f.get("offence"))
        results.append({
            "ref": "Crime details",
            "rule": "Crime no., police station and offence stated",
            "status": "ok" if has_crime else "fail",
            "msg": "OK" if has_crime else "Crime no., police station or offence is empty",
        })
        results.append({
            "ref": "R.120(2),(3)",
            "rule": "Affidavit states co-accused bail status",
            "status": "ok" if f.get("coacc") else "warn",
            "msg": "OK" if f.get("coacc") else "State co-accused bail position or 'no co-accused'",
        })

    if kind in ("WPS", "WPC"):
        results.append({
            "ref": "R.43 / R.44",
            "rule": "Index, Synopsis, Paras 1-7 & Affidavit",
            "status": "ok" if f.get("synopsis") and f.get("events") and f.get("prev") else "warn",
            "msg": "OK" if f.get("synopsis") and f.get("events") and f.get("prev") else "Check synopsis, dates & events, and head 6",
        })
        results.append({
            "ref": "R.44(2),(3)",
            "rule": "Grounds stated specifically and distinctly",
            "status": "ok" if f.get("grounds") else "fail",
            "msg": "OK" if f.get("grounds") else "No grounds stated",
        })

    return results
