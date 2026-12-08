"""End-to-end verification suite for LegalDrafterOCR (unittest & pytest compatible)."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np
from fastapi.testclient import TestClient

_TMP_DIR = tempfile.mkdtemp(prefix="ldocr_test_")
os.environ["LDOCR_DATA_DIR"] = _TMP_DIR

from backend.database import get_db_manager  # noqa: E402
from backend.extractors.classifier import classify_document  # noqa: E402
from backend.extractors.id_extractor import extract_id_fields  # noqa: E402
from backend.extractors.legal_drafter import (  # noqa: E402
    check_chc_rules,
    draft_from_order,
    format_cause_title_from_id,
)
from backend.main import api  # noqa: E402
from backend.ocr.preprocess import preprocess_for_ocr  # noqa: E402
from backend.services.docx_builder import build_chc_docx  # noqa: E402


def _make_sample_id_png(path: Path) -> Path:
    img = np.full((420, 720, 3), 245, dtype=np.uint8)
    lines = [
        "GOVERNMENT OF INDIA",
        "UNIQUE IDENTIFICATION AUTHORITY OF INDIA",
        "Name: Rajesh Kumar",
        "Father's Name: Mahesh Kumar",
        "DOB: 15-09-1990",
        "Gender: Male",
        "Address: 12 Shanti Nagar, Raipur, Chhattisgarh 492001",
        "1234 5678 9012",
    ]
    y = 45
    for ln in lines:
        cv2.putText(img, ln, (24, y), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (20, 20, 20), 2, cv2.LINE_AA)
        y += 42
    cv2.imwrite(str(path), img)
    return path


class TestLegalDrafterOCR(unittest.TestCase):
    def test_preprocess_and_id_extraction(self):
        img = np.full((300, 500, 3), 220, dtype=np.uint8)
        cv2.putText(img, "INCOME TAX DEPARTMENT", (20, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 2)
        out = preprocess_for_ocr(img)
        self.assertGreater(out.shape[0], 0)
        self.assertGreater(out.shape[1], 0)

        aadhaar_txt = (
            "Government of India\nUnique Identification Authority\n"
            "Name: Rajesh Kumar\nFather's Name: Mahesh Kumar\n"
            "DOB: 15-09-1990\nMale\nAddress: 12 Shanti Nagar, Raipur, Chhattisgarh 492001\n"
            "1234 5678 9012"
        )
        self.assertEqual(classify_document(aadhaar_txt), "aadhaar")
        fields = extract_id_fields(aadhaar_txt, ocr_confidence=0.92)
        self.assertEqual(fields["name"], "Rajesh Kumar")
        self.assertEqual(fields["father_name"], "Mahesh Kumar")
        self.assertEqual(fields["pincode"], "492001")
        self.assertEqual(fields["district"], "Raipur")
        self.assertEqual(fields["aadhaar_number"], "1234 5678 9012")

        ct = format_cause_title_from_id(fields, role="APPLICANT")
        self.assertIn("Rajesh Kumar", ct["ppart"])
        self.assertIn("S/o Mahesh Kumar", ct["ppart"])
        self.assertIn("492001", ct["ppart"])

    def test_hindi_id_cause_title_is_english_and_relation_sensitive(self):
        cause_title = format_cause_title_from_id(
            {
                "name": "\u0930\u093e\u091c\u0947\u0936 \u0915\u0941\u092e\u093e\u0930",
                "father_name": "\u092e\u0939\u0947\u0936 \u0915\u0941\u092e\u093e\u0930",
                "age": "36",
                "address": "\u0917\u094d\u0930\u093e\u092e \u0936\u093e\u0902\u0924\u093f \u0928\u0917\u0930",
                "district": "\u0930\u093e\u092f\u092a\u0941\u0930",
                "pincode": "492001",
            }
        )
        self.assertIn("rajesh kumar, S/o mahesh kumar", cause_title["ppart"])
        self.assertIn("aged about 36 years", cause_title["ppart"])
        self.assertIn("R/o. (Residence of Village shanti nagar, PIN 492001) Dist. Raipur, State (C.G.)", cause_title["ppart"])
        self.assertFalse(any("\u0900" <= char <= "\u097f" for char in cause_title["ppart"]))

        daughter_title = format_cause_title_from_id(
            {"name": "Meena", "mother_name": "Lata", "raw_ocr_text": "D/O"}
        )
        wife_title = format_cause_title_from_id({"name": "Meena", "husband_name": "Ramesh"})
        self.assertIn("D/o Lata", daughter_title["ppart"])
        self.assertIn("W/o Ramesh", wife_title["ppart"])

    def test_legal_drafting_from_bail_and_impugned_orders(self):
        bail_order_hi = """
        जमानत आवेदन क्रमांक 1013/2026
        थाना बिर्रा, अपराध क्रमांक 61/2026
        अपराध अंतर्गत धारा 331(8), 109(1), 103(1), 61(2), 238 बी.एन.एस. धारा 25, 27 आर्म्स एक्ट
        CNR No. CGJC01-002157-2026
        सत्र प्रकरण क्रमांक 106/2026
        न्यायालय:- द्वितीय अपर सेशन न्यायाधीश, जांजगीर, जिला जांजगीर-चांपा (छ.ग.) आदेश दिनांक 09.10.2026
        गनपत बघेल वल्द स्व. रामप्रसाद, आयु 38 वर्ष
        निवासी ग्राम करही, वार्ड नंबर 11, थाना बिर्रा, जिला जांजगीर-चांपा (छ.ग.)
        दिनांक 24.04.2026 को प्रथम सूचना रिपोर्ट दर्ज हुई। दिनांक 27.05.2026 को गिरफ्तार किया गया।
        अंतिम प्रतिवेदन दिनांक 21.07.2026 को प्रस्तुत किया जा चुका है।
        अतः आवेदन पत्र अंतर्गत धारा 483 भारतीय नागरिक सुरक्षा संहिता 2023 को निरस्त किया जाता है।
        """
        self.assertEqual(classify_document(bail_order_hi), "bail_order")
        bail_draft = draft_from_order(bail_order_hi, kind="BAIL", counsel="G.K. Gujral", use_ollama=False)
        self.assertEqual(bail_draft["crimeNo"], "61/2026")
        self.assertIn("1013/2026", bail_draft["baNo"])
        self.assertEqual(bail_draft["arrestDate"], "27.05.2026")
        self.assertEqual(bail_draft["chargeSheetDate"], "21.07.2026")
        self.assertFalse(any("\u0900" <= char <= "\u097f" for char in bail_draft["pname"]))

        impugned = (
            "OFFICE OF THE JOINT DIRECTOR, EDUCATION DIVISION, RAIPUR\n"
            "Order No. JD/2026/441 dated 21.10.2026\n"
            "The representation dated 21.09.2026 for promotion is hereby rejected."
        )
        writ_draft = draft_from_order(
            impugned,
            kind="WPS",
            id_card={
                "name": "Shriram Sahu",
                "father_name": "Pose Lal Sahu",
                "age": "43",
                "address": "Ward 12, Nardha",
                "district": "Dhamtari",
                "state": "Chhattisgarh",
                "pincode": "492109",
            },
            counsel="Kaushal Yadav",
            use_ollama=False,
        )
        self.assertEqual(writ_draft["pname"], "Shriram Sahu")
        self.assertIn("21.10.2026", writ_draft["orderTxt"])
        self.assertTrue(writ_draft["caveat"])
        self.assertTrue(writ_draft["remedies"])

        checks = check_chc_rules(writ_draft)
        self.assertTrue(any(c["ref"] == "R.121" and c["status"] == "ok" for c in checks))

        bail_docx = build_chc_docx(bail_draft, filename="test_bail")
        writ_docx = build_chc_docx(writ_draft, filename="test_writ")
        self.assertTrue(bail_docx.exists() and bail_docx.stat().st_size > 5000)
        self.assertTrue(writ_docx.exists() and writ_docx.stat().st_size > 5000)

    def test_fastapi_endpoints(self):
        # Use tesseract in unit test so EasyOCR doesn't attempt network model download in offline sandbox
        dbm = get_db_manager()
        dbm.update_settings({"ocr_engine": "tesseract", "use_ollama": False})

        sample_png = _make_sample_id_png(Path(_TMP_DIR) / "aadhaar_sample.png")
        with TestClient(api) as client:
            r = client.get("/api/health")
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.json()["status"], "ok")

            auth_script = client.get("/legal-drafter/assets/js/pro.js?v=20261206")
            self.assertEqual(auth_script.status_code, 200)
            self.assertIn("window.PRO=(()=>{", auth_script.text)
            self.assertIn("function gate(){if(!gateTask)", auth_script.text)

            editor = client.get("/legal-drafter/index.html")
            self.assertEqual(editor.status_code, 200)
            self.assertIn("ocr-bridge.js", editor.text)
            self.assertIn('class="ld-app-nav"', editor.text)
            self.assertIn('id="ldSignOut"', editor.text)
            self.assertNotIn("<iframe", editor.text)

            legacy_dashboard = client.get("/dashboard", follow_redirects=False)
            self.assertEqual(legacy_dashboard.status_code, 307)
            self.assertEqual(legacy_dashboard.headers["location"], "/")

            home = client.get("/")
            self.assertIn('id="root"', home.text)
            self.assertIn("/workspace/assets/", home.text)
            app_bundle = next((Path(__file__).resolve().parents[1] / "backend/static/workspace/assets").glob("*.js"))
            bundle_text = app_bundle.read_text(encoding="utf-8")
            self.assertIn("Dashboard", bundle_text)
            self.assertIn("Library", bundle_text)
            self.assertIn("Start drafting by OCR", bundle_text)
            self.assertIn("legal-drafter/assets/js/pro.js", bundle_text)

            pro_core = client.get("/legal-drafter/assets/js/ld-core.js")
            self.assertEqual(pro_core.status_code, 200)
            self.assertIn("T:5.08,R:2.54,B:2.54,L:5.08", pro_core.text)
            self.assertIn("legal portrait", pro_core.text)
            self.assertIn("paperLabel=pf.paper", pro_core.text)
            self.assertIn("default margins, no headers/footers", pro_core.text)
            self.assertIn("page-break-before:always", pro_core.text)
            pro_css = client.get("/legal-drafter/assets/css/ld.css")
            self.assertEqual(pro_css.status_code, 200)
            self.assertIn("@media print{html,body", pro_css.text)

            ocr_page = client.get("/ocr/")
            self.assertEqual(ocr_page.status_code, 200)
            self.assertIn("OCR &amp; Tools", ocr_page.text)
            self.assertIn('data-tab="settings"', ocr_page.text)
            self.assertIn("auth-pending", ocr_page.text)
            self.assertIn('id="ocrDraftMode"', ocr_page.text)
            self.assertIn("Move identified text to autofill", ocr_page.text)
            self.assertIn("Continue drafting", ocr_page.text)
            self.assertIn('id="ocrProgressFooter"', ocr_page.text)
            self.assertIn('id="batchExistingDraft"', ocr_page.text)
            self.assertIn('data-continue-case="${c.id}"', ocr_page.text)
            self.assertIn("Continue in Legal Drafter", ocr_page.text)
            self.assertIn("function continueLegalCaseInPro(caseId)", ocr_page.text)
            self.assertNotIn('data-tab="search"', ocr_page.text)
            self.assertNotIn('data-tab="mobile"', ocr_page.text)
            self.assertNotIn('data-tab="scanner"', ocr_page.text)

            workspace = client.get("/workspace/")
            self.assertEqual(workspace.status_code, 200)
            self.assertIn("/workspace/assets/", workspace.text)

            with open(sample_png, "rb") as fh:
                up = client.post("/api/upload", files={"file": ("aadhaar_sample.png", fh, "image/png")})
            self.assertEqual(up.status_code, 200)
            doc = up.json()["document"]
            doc_id = doc["id"]
            self.assertTrue(doc.get("name"))
            self.assertIn("Kumar", doc.get("raw_ocr_text", ""))

            linked = client.post(f"/api/documents/{doc_id}/link-draft", json={"draft_id": "draft-test-1", "draft_type": "wps", "draft_name": "Test petition"})
            self.assertEqual(linked.status_code, 200)
            self.assertEqual(linked.json()["document"]["extracted_json"]["linked_draft"]["draft_id"], "draft-test-1")
            updated = client.put(f"/api/documents/{doc_id}", json={"name": doc["name"]})
            self.assertEqual(updated.status_code, 200)
            self.assertEqual(updated.json()["document"]["extracted_json"]["linked_draft"]["draft_id"], "draft-test-1")

            with open(sample_png, "rb") as fh:
                attached = client.post("/api/batch/attach", data={"draft_id": "draft-test-1", "draft_type": "wps", "draft_name": "Test petition"}, files=[("files", ("batch_attachment.png", fh, "image/png"))])
            self.assertEqual(attached.status_code, 200)
            self.assertEqual(attached.json()["attached"], 1)
            attached_doc = attached.json()["documents"][0]
            self.assertEqual(attached_doc["status"], "attached")
            self.assertEqual(attached_doc["ocr_engine"], "not-run")
            folder = Path(_TMP_DIR) / "batch_folder"
            folder.mkdir(exist_ok=True)
            folder_sample = folder / "folder_attachment.png"
            cv2.imwrite(str(folder_sample), cv2.imread(str(sample_png)))
            folder_result = client.post("/api/batch/attach-folder", json={"folder_path": str(folder), "draft_id": "draft-test-1", "draft_type": "wps", "draft_name": "Test petition"})
            self.assertEqual(folder_result.status_code, 200)
            self.assertEqual(folder_result.json()["attached"], 1)
            self.assertEqual(folder_result.json()["documents"][0]["status"], "attached")
            processed = client.post(f"/api/documents/{attached_doc['id']}/process")
            self.assertEqual(processed.status_code, 200)
            self.assertNotEqual(processed.json()["document"]["status"], "attached")
            self.assertEqual(processed.json()["document"]["extracted_json"]["linked_draft"]["draft_id"], "draft-test-1")

            extracted = client.post("/api/extract/text", json={"raw_text": "Name: Rajesh Kumar\nFather's Name: Mahesh Kumar\nDOB: 15-09-1990\nAddress: 12 Shanti Nagar, Raipur, Chhattisgarh 492001\n1234 5678 9012"})
            self.assertEqual(extracted.status_code, 200)
            self.assertEqual(extracted.json()["fields"]["name"], "Rajesh Kumar")
            self.assertEqual(extracted.json()["fields"]["father_name"], "Mahesh Kumar")
            formatted = client.post("/api/legal/cause-title/from-fields", json={"fields": extracted.json()["fields"], "role": "PETITIONER"})
            self.assertEqual(formatted.status_code, 200)
            self.assertIn("S/o Mahesh Kumar", formatted.json()["cause_title"]["ppart"])

            ct = client.post("/api/legal/cause-title", json={"document_id": doc_id, "role": "PETITIONER"})
            self.assertEqual(ct.status_code, 200)

            ms = client.post("/api/mobile/session").json()
            self.assertTrue(ms["session_id"].startswith("SESSION-"))
            self.assertIn("/mobile-upload/", ms["url"])
            self.assertIn("data:image/png;base64,", ms["qr_png"])

            page = client.get(f"/mobile-upload/{ms['session_id']}")
            self.assertEqual(page.status_code, 200)
            self.assertIn("Take Photo", page.text)

            with open(sample_png, "rb") as fh:
                mup = client.post(
                    f"/api/mobile/upload/{ms['session_id']}",
                    files={"file": ("phone_capture.png", fh, "image/png")},
                )
            self.assertEqual(mup.status_code, 200)
            self.assertEqual(mup.json()["status"], "completed")

            sr = client.get("/api/search?q=").json()
            self.assertGreaterEqual(len(sr["documents"]), 2)

            for fmt in ("json", "csv", "txt"):
                exp = client.get(f"/api/export?fmt={fmt}")
                assert exp.status_code == 200
                assert len(exp.content) > 10

            oo = client.get("/api/onlyoffice/status")
            self.assertEqual(oo.status_code, 200)

            dx = client.post(
                "/api/legal/export-docx",
                json={
                    "case_data": {
                        "kind": "WPS",
                        "pname": "Shriram Sahu",
                        "ppart": "Shriram Sahu, S/o Pose Lal Sahu, Aged about 43 years, R/o Dhamtari (C.G.)",
                        "resp": "State of Chhattisgarh",
                        "district": "Dhamtari",
                        "counsel": "Kaushal Yadav",
                        "draft_date": "06.12.2026",
                        "fields": {
                            "orderTxt": "Order dated 21.10.2026",
                            "brief": "Promotion matter",
                            "facts": "Fact 1\nFact 2",
                            "grounds": "Ground 1\nGround 2",
                            "reliefs": "Quash impugned order",
                        },
                    },
                    "open_in_onlyoffice": False,
                },
            )
            self.assertEqual(dx.status_code, 200)
            dl = client.get(dx.json()["download_url"])
            self.assertEqual(dl.status_code, 200)
            self.assertEqual(dl.content[:2], b"PK")


if __name__ == "__main__":
    unittest.main()
