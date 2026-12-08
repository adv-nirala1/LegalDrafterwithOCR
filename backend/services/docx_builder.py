"""
Chhattisgarh High Court Rules, 2007 compliant DOCX generator using python-docx.
Produces court-ready .docx files directly openable in ONLYOFFICE DesktopEditors:
  - Legal / Foolscap page: 8.5 x 14 inches
  - Margins: Top 2.0 in, Left 2.0 in, Right 1.0 in, Bottom 1.0 in (R.123)
  - Font: Times New Roman 14 pt (English) / Mangal 16 pt (Hindi Devanagari), 1.5 line spacing
  - Exact visual alignment matching High Court Bail (Part A-F + Paras 1-8 + Grounds + Prayer)
    and Writ Petitions (Fixed Paras 1-7 + Dynamic 8 Facts, 9 Grounds, 10 Reliefs)
  - Index with dynamic PAGEREF fields, Synopsis, Dates & Events, Certificate, Affidavit & Verification
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

from backend.config import DOCX_DIR
from backend.extractors.legal_drafter import KINDS, WRIT_BOILERPLATE

DEVANAGARI_RE = re.compile(r"([\u0900-\u097F]+)")


def _lines(val: Any) -> list[str]:
    if isinstance(val, list):
        return [str(x).strip() for x in val if str(x).strip()]
    return [ln.strip() for ln in str(val or "").splitlines() if ln.strip()]


def _add_runs(p, text: str, *, bold: bool = False, underline: bool = False) -> None:
    parts = [x for x in DEVANAGARI_RE.split(str(text or "")) if x != ""]
    if not parts:
        parts = [""]
    for part in parts:
        is_hi = bool(DEVANAGARI_RE.match(part))
        r = p.add_run(part)
        r.bold = bold
        r.underline = underline
        r.font.name = "Mangal" if is_hi else "Times New Roman"
        r.font.size = Pt(16 if is_hi else 14)
        r.font.color.rgb = RGBColor(0, 0, 0)
        rPr = r._r.get_or_add_rPr()
        rFonts = rPr.find(qn("w:rFonts"))
        if rFonts is None:
            rFonts = OxmlElement("w:rFonts")
            rPr.insert(0, rFonts)
        rFonts.set(qn("w:ascii"), "Times New Roman")
        rFonts.set(qn("w:hAnsi"), "Times New Roman")
        rFonts.set(qn("w:cs"), "Mangal")


def _add_p(
    doc: Document,
    text: str = "",
    *,
    bold: bool = False,
    underline: bool = False,
    align: WD_ALIGN_PARAGRAPH = WD_ALIGN_PARAGRAPH.JUSTIFY,
    after_pt: int = 6,
    left_in: float = 0.0,
    hanging_in: float = 0.0,
    page_break: bool = False,
    keep_next: bool = False,
    bookmark: tuple[int, str] | None = None,
):
    p = doc.add_paragraph()
    p.alignment = align
    pf = p.paragraph_format
    pf.space_before = Pt(0)
    pf.space_after = Pt(after_pt)
    pf.line_spacing = 1.5
    if left_in:
        pf.left_indent = Inches(left_in)
    if hanging_in:
        pf.first_line_indent = Inches(-hanging_in)
    if page_break:
        pf.page_break_before = True
    if keep_next:
        pf.keep_with_next = True

    if bookmark:
        bm_id, bm_name = bookmark
        start = OxmlElement("w:bookmarkStart")
        start.set(qn("w:id"), str(bm_id))
        start.set(qn("w:name"), bm_name)
        p._p.append(start)

    if text:
        _add_runs(p, text, bold=bold, underline=underline)

    if bookmark:
        bm_id, _ = bookmark
        end = OxmlElement("w:bookmarkEnd")
        end.set(qn("w:id"), str(bm_id))
        p._p.append(end)
    return p


def _add_pageref_field(p, bm_name: str) -> None:
    for kind, text in (("begin", None), ("instr", f" PAGEREF {bm_name} \\h "), ("separate", None), ("text", "1"), ("end", None)):
        r = p.add_run()
        r.font.name = "Times New Roman"
        r.font.size = Pt(14)
        if kind == "instr":
            instr = OxmlElement("w:instrText")
            instr.set(qn("xml:space"), "preserve")
            instr.text = text
            r._r.append(instr)
        elif kind == "text":
            t = OxmlElement("w:t")
            t.text = text
            r._r.append(t)
        else:
            fld = OxmlElement("w:fldChar")
            fld.set(qn("w:fldCharType"), kind)
            r._r.append(fld)


def _set_table_borders(table, bordered: bool = True) -> None:
    tblPr = table._tbl.tblPr
    val = "single" if bordered else "none"
    sz = ' w:sz="4" w:space="0" w:color="000000"' if bordered else ""
    borders = parse_xml(
        f"<w:tblBorders {nsdecls('w')}>"
        f'<w:top w:val="{val}"{sz}/>'
        f'<w:left w:val="{val}"{sz}/>'
        f'<w:bottom w:val="{val}"{sz}/>'
        f'<w:right w:val="{val}"{sz}/>'
        f'<w:insideH w:val="{val}"{sz}/>'
        f'<w:insideV w:val="{val}"{sz}/>'
        "</w:tblBorders>"
    )
    tblPr.append(borders)


def _make_table(
    doc: Document,
    col_widths_in: list[float],
    rows: list[list[Any]],
    *,
    bordered: bool = True,
    header_bold: bool = False,
    aligns: list[WD_ALIGN_PARAGRAPH] | None = None,
):
    tbl = doc.add_table(rows=len(rows), cols=len(col_widths_in))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    _set_table_borders(tbl, bordered=bordered)

    for r_idx, row in enumerate(rows):
        tr = tbl.rows[r_idx]
        trPr = tr._tr.get_or_add_trPr()
        trPr.append(OxmlElement("w:cantSplit"))
        if header_bold and r_idx == 0:
            trPr.append(OxmlElement("w:tblHeader"))

        for c_idx, cell_val in enumerate(row):
            cell = tr.cells[c_idx]
            cell.width = Inches(col_widths_in[c_idx])
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.line_spacing = 1.35
            p.alignment = aligns[c_idx] if aligns and c_idx < len(aligns) else WD_ALIGN_PARAGRAPH.LEFT
            bold = header_bold and r_idx == 0
            if isinstance(cell_val, tuple) and cell_val[0] == "PAGEREF":
                _add_pageref_field(p, cell_val[1])
            elif isinstance(cell_val, list):
                for line_i, line in enumerate(cell_val):
                    if line_i > 0:
                        p = cell.add_paragraph()
                        p.paragraph_format.space_before = Pt(0)
                        p.paragraph_format.space_after = Pt(2)
                        p.paragraph_format.line_spacing = 1.35
                        p.alignment = aligns[c_idx] if aligns and c_idx < len(aligns) else WD_ALIGN_PARAGRAPH.LEFT
                    _add_runs(p, line, bold=bold)
            else:
                _add_runs(p, str(cell_val), bold=bold)
    return tbl


def _court_header(doc: Document, subtitle: str, *, page_break: bool = False, bookmark: tuple[int, str] | None = None):
    _add_p(
        doc,
        "IN THE HON'BLE HIGH COURT OF CHHATTISGARH AT BILASPUR",
        bold=True,
        underline=True,
        align=WD_ALIGN_PARAGRAPH.CENTER,
        after_pt=2,
        page_break=page_break,
        bookmark=bookmark,
    )
    _add_p(doc, subtitle, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, after_pt=8)


def _short_cause_title(doc: Document, k: dict[str, Any], pname: str, resp_short: str):
    _make_table(
        doc,
        [1.5, 0.25, 3.75],
        [[k["pl"], ":", pname or "[Party Name]"]],
        bordered=False,
        aligns=[WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.LEFT],
    )
    _add_p(doc, "VERSUS", bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, after_pt=2)
    _make_table(
        doc,
        [1.5, 0.25, 3.75],
        [[k["rl"], ":", resp_short or "State of Chhattisgarh & others"]],
        bordered=False,
        aligns=[WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.LEFT],
    )


def _signature_block(doc: Document, place: str, date_str: str, counsel: str, who: str):
    _add_p(doc, "", after_pt=6)
    _make_table(
        doc,
        [2.75, 2.75],
        [[
            [place.upper() or "BILASPUR", f"DATE : {date_str or '.__.2026'}"],
            [counsel or "[Counsel Name]", f"COUNSEL FOR THE {who.upper()}"],
        ]],
        bordered=False,
        aligns=[WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.RIGHT],
    )


def build_chc_docx(case_data: dict[str, Any], filename: str | None = None) -> Path:
    """Generate a Chhattisgarh High Court Rules 2007 compliant .docx file."""
    doc = Document()

    # Enable automatic field updates on open (Index PAGEREF numbers)
    settings = doc.settings.element
    update_fields = OxmlElement("w:updateFields")
    update_fields.set(qn("w:val"), "true")
    settings.append(update_fields)

    # Legal 8.5 x 14 in, 2" top/left, 1" right/bottom
    section = doc.sections[0]
    section.page_width = Inches(8.5)
    section.page_height = Inches(14.0)
    section.top_margin = Inches(2.0)
    section.left_margin = Inches(2.0)
    section.right_margin = Inches(1.0)
    section.bottom_margin = Inches(1.0)

    kind = (case_data.get("kind") or "BAIL").upper()
    k = KINDS.get(kind, KINDS["BAIL"])
    f = case_data.get("fields") if isinstance(case_data.get("fields"), dict) else {}

    def get(key: str, default: str = "") -> str:
        return str(case_data.get(key) or f.get(key) or default)

    year = get("year", "2026")
    case_no = get("case_no") or get("caseNo") or "        "
    case_line = f"{k['n']} {case_no} / {year}"
    pname = get("pname", "[Party Name]")
    ppart = get("ppart", pname)
    resp_lines = _lines(get("resp", "State of Chhattisgarh"))
    resp_short = (
        re.sub(r"^\d+[.)]\s*", "", resp_lines[0]).split(",")[0]
        + (" & others" if len(resp_lines) > 1 else "")
        if resp_lines
        else "State of Chhattisgarh"
    )
    district = get("district", "")
    counsel = get("counsel", "")
    place = get("place", "BILASPUR")
    draft_date = get("draft_date") or get("date") or ""
    synopsis = get("synopsis", "")
    events = [
        [p.strip() for p in ln.split("|", 1)] if "|" in ln else ["", ln]
        for ln in _lines(get("events", ""))
    ]
    annex_list = []
    for i, ln in enumerate(_lines(get("annex", "")), start=1):
        parts = [p.strip() for p in ln.split("|")]
        annex_list.append((f"{k['mp']}{i}", parts[1] if len(parts) > 1 else parts[0]))

    bm_counter = 1

    def next_bm(name: str) -> tuple[int, str]:
        nonlocal bm_counter
        bm_counter += 1
        return (bm_counter, name)

    # ==========================================================
    # 1. INDEX PAGE
    # ==========================================================
    _court_header(doc, case_line)
    _short_cause_title(doc, k, pname, resp_short)
    _add_p(doc, "I N D E X", bold=True, underline=True, align=WD_ALIGN_PARAGRAPH.CENTER, after_pt=6, keep_next=True)

    idx_rows: list[list[Any]] = [["S.No.", "PARTICULARS", "ANNEX.", "PAGE"]]
    sr = 1
    if synopsis or events:
        idx_rows.append([str(sr), "Synopsis with List of Dates & Events", "", ("PAGEREF", "bm_syn")])
        sr += 1
    idx_rows.append([str(sr), k["d"], "", ("PAGEREF", "bm_pet")])
    sr += 1
    idx_rows.append([str(sr), "Affidavit in support", "", ("PAGEREF", "bm_aff")])
    sr += 1
    for mark, desc in annex_list:
        idx_rows.append([str(sr), f"Copy of {desc}", mark, ""])
        sr += 1
    idx_rows.append([str(sr), "Vakalatnama / Memo of Appearance", "", ""])

    _make_table(
        doc,
        [0.55, 3.05, 0.95, 0.95],
        idx_rows,
        bordered=True,
        header_bold=True,
        aligns=[WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.CENTER],
    )
    _signature_block(doc, place, draft_date, counsel, k["who"])

    # ==========================================================
    # 2. SYNOPSIS & DATES AND EVENTS
    # ==========================================================
    if synopsis or events:
        _court_header(doc, case_line, page_break=True, bookmark=next_bm("bm_syn"))
        _short_cause_title(doc, k, pname, resp_short)
        _add_p(doc, "S Y N O P S I S", bold=True, underline=True, align=WD_ALIGN_PARAGRAPH.CENTER, after_pt=6, keep_next=True)
        if synopsis:
            _add_p(doc, synopsis)
        if events:
            _add_p(doc, "DATES AND EVENTS", bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, after_pt=4, keep_next=True)
            _make_table(
                doc,
                [1.3, 4.2],
                [["DATE", "EVENTS"], *events],
                bordered=True,
                header_bold=True,
                aligns=[WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.LEFT],
            )
        _signature_block(doc, place, draft_date, counsel, k["who"])

    # ==========================================================
    # 3. MAIN PETITION / BAIL APPLICATION
    # ==========================================================
    _court_header(doc, case_line, page_break=True, bookmark=next_bm("bm_pet"))
    if district:
        _add_p(doc, f"DISTRICT : {district.upper()}", bold=True, underline=True, align=WD_ALIGN_PARAGRAPH.CENTER, after_pt=6)

    _make_table(
        doc,
        [1.5, 0.25, 3.75],
        [[k["pl"], ":", ppart]],
        bordered=False,
        aligns=[WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.LEFT],
    )
    _add_p(doc, "VERSUS", bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, after_pt=2)
    resp_formatted = [
        f"{i}. {re.sub(r'^[0-9]+[.)] *', '', r)}" if len(resp_lines) > 1 else re.sub(r"^\d+[.)]\s*", "", r)
        for i, r in enumerate(resp_lines, start=1)
    ] or ["State of Chhattisgarh"]
    _make_table(
        doc,
        [1.5, 0.25, 3.75],
        [[k["rl"], ":", resp_formatted]],
        bordered=False,
        aligns=[WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.LEFT],
    )

    _add_p(doc, k["t"], bold=True, underline=True, align=WD_ALIGN_PARAGRAPH.CENTER, after_pt=8, keep_next=True)

    is_writ = k.get("st") == "writ"
    is_bail = kind in ("BAIL", "ABAIL")

    if is_bail:
        # Part A - F tables matching the High Court bail application template
        _add_p(doc, "PART – A : CASE DETAILS", bold=True, align=WD_ALIGN_PARAGRAPH.LEFT, after_pt=4, keep_next=True)
        _make_table(
            doc,
            [2.0, 3.5],
            [
                ["FIR / Crime No. & Date", f"{get('crimeNo', '____')} dated {get('firDate', '____')}" + (f" (S.T. No. {get('stNo')})" if get("stNo") else "")],
                ["Police Station, District & State", f"{get('ps', '____')}, District {district or '____'}, Chhattisgarh"],
                ["Sections Invoked", get("offence", "[Sections invoked]")],
            ],
            bordered=True,
        )
        _add_p(doc, "PART – B : CUSTODY & PROCEDURAL COMPLIANCE", bold=True, align=WD_ALIGN_PARAGRAPH.LEFT, after_pt=4, keep_next=True)
        _make_table(
            doc,
            [2.0, 3.5],
            [
                ["Date of Arrest", get("arrestDate", "[dd.mm.yyyy]")],
                ["Final Report / Charge Sheet", get("chargeSheetDate", "[Status / date]")],
            ],
            bordered=True,
        )
        _add_p(doc, "PART – E : PREVIOUS BAIL APPLICATIONS", bold=True, align=WD_ALIGN_PARAGRAPH.LEFT, after_pt=4, keep_next=True)
        _make_table(
            doc,
            [2.0, 3.5],
            [["Lower Court Order", get("baNo", "[Sessions Court B.A. No. & Date]")]],
            bordered=True,
        )
        _add_p(doc, "The applicant named above respectfully begs to submit as under:", after_pt=6)

        facts = _lines(get("facts", ""))
        for idx, para in enumerate(facts, start=1):
            _add_p(doc, f"{idx}.\t{para}", left_in=0.45, hanging_in=0.45)

        grounds = _lines(get("grounds", ""))
        if grounds:
            _add_p(doc, "G R O U N D S", bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, after_pt=4, keep_next=True)
            for idx, g in enumerate(grounds):
                letter = chr(97 + (idx % 26))
                _add_p(doc, f"{letter}.\t{g}", left_in=0.45, hanging_in=0.45)

        _add_p(doc, "P R A Y E R", bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, after_pt=4, keep_next=True)
        for r_line in _lines(get("reliefs", "Grant regular bail to the applicant.")):
            _add_p(doc, r_line)

    elif is_writ:
        # Fixed Paras 1 to 7 + Dynamic Paras 8, 9, 10
        _add_p(doc, "The petitioner most humbly begs to submit as under: -", after_pt=6)
        fixed = [
            ("1. PARTICULARS OF THE PETITIONER:", "As mentioned above in the Cause title."),
            ("2. PARTICULARS OF THE RESPONDENTS:", "As mentioned above in the Cause title."),
            ("3. PARTICULARS OF THE CAUSE/ORDER AGAINST WHICH THE PETITION IS MADE:", get("orderTxt", "[Impugned order details]")),
        ]
        for head, body in fixed:
            _add_p(doc, head, bold=True, align=WD_ALIGN_PARAGRAPH.LEFT, after_pt=2, keep_next=True)
            _add_p(doc, body)

        _add_p(doc, "SUBJECT MATTER IN BRIEF", bold=True, align=WD_ALIGN_PARAGRAPH.LEFT, after_pt=2, keep_next=True)
        _add_p(doc, get("brief", synopsis or "[Brief subject matter]"))

        fixed_4_7 = [
            ("4. WHETHER CAVEAT FILED, IF YES, WHETHER COPY OF THE PETITION SUPPLIED TO THE CAVEATOR:", get("caveat", WRIT_BOILERPLATE["caveat"])),
            ("5. DETAILS OF REMEDIES EXHAUSTED:", get("remedies", WRIT_BOILERPLATE["remedies"])),
            ("6. MATTER NOT PREVIOUSLY FILED OR PENDING WITH ANY OTHER COURT OF LAW:", get("prev", WRIT_BOILERPLATE["prev"])),
            ("7. DELAY, IF ANY, IN FILING THE PETITION:", get("delay", WRIT_BOILERPLATE["delay"])),
        ]
        for head, body in fixed_4_7:
            _add_p(doc, head, bold=True, align=WD_ALIGN_PARAGRAPH.LEFT, after_pt=2, keep_next=True)
            _add_p(doc, body)

        for num, heading, key in (
            (8, "8. FACTS OF THE CASE:", "facts"),
            (9, "9. GROUNDS:", "grounds"),
            (10, "10. RELIEF(S) SOUGHT:", "reliefs"),
        ):
            _add_p(doc, heading, bold=True, align=WD_ALIGN_PARAGRAPH.LEFT, after_pt=4, keep_next=True)
            for idx, item in enumerate(_lines(get(key, "")), start=1):
                _add_p(doc, f"{num}.{idx}\t{item}", left_in=0.55, hanging_in=0.55)

        _add_p(doc, "An affidavit is filed herewith in support of this writ petition.")
    else:
        _add_p(doc, f"The {k['who']} most humbly and respectfully submits as under:-")
        for idx, item in enumerate(_lines(get("facts", "")), start=1):
            _add_p(doc, f"{idx}.\t{item}", left_in=0.45, hanging_in=0.45)
        if _lines(get("grounds", "")):
            _add_p(doc, "GROUNDS", bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, after_pt=4, keep_next=True)
            for idx, item in enumerate(_lines(get("grounds", "")), start=1):
                _add_p(doc, f"{idx}.\t{item}", left_in=0.45, hanging_in=0.45)
        _add_p(doc, "PRAYER", bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, after_pt=4, keep_next=True)
        for idx, item in enumerate(_lines(get("reliefs", "")), start=1):
            _add_p(doc, f"{idx}.\t{item}", left_in=0.45, hanging_in=0.45)

    _signature_block(doc, place, draft_date, counsel, k["who"])

    # Certificate
    _add_p(doc, "C E R T I F I C A T E", bold=True, underline=True, align=WD_ALIGN_PARAGRAPH.CENTER, after_pt=4, keep_next=True)
    _add_p(doc, "It is certified that due care has been taken in the case to comply with the provisions of Chhattisgarh High Court Rules.")
    _signature_block(doc, place, draft_date, counsel, k["who"])

    # ==========================================================
    # 4. AFFIDAVIT & VERIFICATION
    # ==========================================================
    _court_header(doc, case_line, page_break=True, bookmark=next_bm("bm_aff"))
    _short_cause_title(doc, k, pname, resp_short)
    _add_p(doc, "A F F I D A V I T", bold=True, underline=True, align=WD_ALIGN_PARAGRAPH.CENTER, after_pt=6, keep_next=True)
    _add_p(doc, f"I, {ppart}, do hereby state on oath as under:-")
    aff_paras = [
        f"That, I am the {k['who']} in the instant matter and as such I am fully conversant with the facts and circumstances of the case.",
        "That, the accompanying application/petition has been drafted by my counsel as per my instructions and I have understood the same.",
        "That, the contents of the petition/application are true and correct to my personal knowledge and belief, and on the basis of record.",
    ]
    for i, ap in enumerate(aff_paras, start=1):
        _add_p(doc, f"{i}.\t{ap}", left_in=0.45, hanging_in=0.45)
    _add_p(doc, "DEPONENT", bold=True, align=WD_ALIGN_PARAGRAPH.RIGHT, after_pt=8)

    _add_p(doc, "V E R I F I C A T I O N", bold=True, underline=True, align=WD_ALIGN_PARAGRAPH.CENTER, after_pt=4, keep_next=True)
    _add_p(
        doc,
        f"I, {pname}, the above named deponent, do hereby verify that the contents of paragraphs 1 to {len(aff_paras)} "
        f"of the aforesaid affidavit are true to my personal knowledge and belief. "
        f"Verified and signed on this ____ day of __________ {year} at {place}.",
    )
    _add_p(doc, "DEPONENT", bold=True, align=WD_ALIGN_PARAGRAPH.RIGHT, after_pt=4)

    safe_name = re.sub(r"[^\w\-]+", "_", filename or f"{pname}_{kind}")[:60].strip("_") or "legal_draft"
    out_path = DOCX_DIR / f"{safe_name}.docx"
    doc.save(str(out_path))
    return out_path
