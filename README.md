# LegalDrafterOCR — Smart Document OCR, Auto-Fill & Chhattisgarh High Court Legal Drafter

A lightweight, **100% offline-first** local web application combining:
1. **Smart Document OCR & Auto-Fill System** (File Upload, Mobile Phone QR Scan over local Wi-Fi, NAPS2/WIA Hardware Scanner, OpenCV 7-stage Preprocessing, EasyOCR English+Hindi + Tesseract fallback, Local Ollama `qwen3`/`llama3`/`mistral` extraction, no-OCR case-linked batch attachments, explicit OCR on demand, Watch Folder Daemon, SQLite/SQLAlchemy Storage, Audit Log, JSON/CSV/TXT Export).
2. **Legal Drafter Pro (Chhattisgarh High Court, Bilaspur)**:
   - **ID Card → Cause Title**: Scan Aadhaar/PAN/Voter ID/DL/Passport and insert formatted `Name, S/o Father, Aged about Age years, R/o Residence` into Cause Title & Affidavit.
   - **Lower Court Bail Rejection Order → High Court Bail Application (M.Cr.C. u/s 483 B.N.S.S.)**: Upload Hindi or English Sessions Court rejection order (`bail.pdf`) to auto-draft Part A–F tables, Paras 1–8, Grounds, Prayer, Synopsis, Dates & Events, Index, Certificate & Affidavit.
   - **Impugned Order → Writ Petition (WP(S) / WP(C) under Art. 226)**: Preserves fixed Chhattisgarh HC Paras 1–7 and dynamically drafts Para 8 (Facts), Para 9 (Grounds), and Para 10 (Reliefs).
   - **Chhattisgarh High Court Rules, 2007** compliance checker & court-formatted `.docx` generator (`8.5" × 14"` Legal, `2"` top/left margins, `Times New Roman 14pt` / `Mangal 16pt`, `1.5` spacing, `PAGEREF` index).
3. **ONLYOFFICE DesktopEditors Integration (Word Processor Focus)**:
   - One-click **"Open in ONLYOFFICE"** launches `ONLYOFFICE DesktopEditors.exe` directly on generated `.docx` drafts.
   - Custom installable **Legal Drafter CHC** ONLYOFFICE Word Plugin (`onlyoffice-plugin/legal-drafter-chc`) lets you insert ID Cause Titles and draft Bail/Writ petitions from inside ONLYOFFICE.

---

## Folder Structure

```
LegalDrafterOCR/
├── backend/
│   ├── main.py                     # FastAPI + Socket.IO + native WebSocket server
│   ├── config.py                   # Offline paths & auto-detection (Tesseract, NAPS2, ONLYOFFICE, Ollama)
│   ├── database.py                 # SQLAlchemy SQLite schema (documents, legal_cases, mobile_sessions, audit_logs, settings)
│   ├── schemas.py                  # Pydantic request/response schemas
│   ├── ocr/
│   │   ├── preprocess.py           # OpenCV: perspective correction, auto-rotate, brightness, denoise, CLAHE, deskew, sharpen
│   │   ├── pdf_utils.py            # pypdf digital text check + pypdfium2 300-DPI rasterizer
│   │   ├── engine.py               # EasyOCR (en+hi) primary + Tesseract fallback
│   │   └── pipeline.py             # Unified OCR -> Extract -> Ollama -> SQLite pipeline
│   ├── extractors/
│   │   ├── classifier.py           # Aadhaar, PAN, DL, Voter ID, Passport, Ration Card, Bail Order, Impugned Order
│   │   ├── id_extractor.py         # Structured ID field extraction + PIN/District/State detection
│   │   ├── ollama_client.py        # Local Ollama (qwen3/llama3/mistral) JSON extractor & legal order drafter
│   │   └── legal_drafter.py        # Cause Title formatter, Bail & Writ order parser, CHC Rules 2007 checker
│   ├── services/
│   │   ├── qr_service.py           # Offline LAN IP detection + Session ID + QR SVG/PNG generator
│   │   ├── scanner_service.py      # NAPS2 (WIA/TWAIN) + Windows WIA scanner detection & capture
│   │   ├── watcher_service.py      # Watchdog continuous folder monitor
│   │   ├── exporter.py             # JSON, CSV, TXT export
│   │   ├── docx_builder.py         # Court-formatted Legal 8.5x14 .docx builder
│   │   └── onlyoffice_service.py   # Launch ONLYOFFICE DesktopEditors & install Lawyer Plugin
│   └── static/
│       ├── index.html              # Ready-to-run offline Desktop Web UI
│       └── mobile.html             # Android & iPhone QR scan capture page
├── frontend/                       # React + Vite + TailwindCSS + Socket.IO Client source
├── onlyoffice-plugin/
│   └── legal-drafter-chc/          # Installable ONLYOFFICE Word sidebar plugin
├── tests/
│   └── test_pipeline.py            # Automated end-to-end tests
├── requirements.txt
├── run.py                          # One-command launcher
└── README.md
```

---

## Quick Start (Windows — No Node.js Required)

1. **Install Python dependencies** (most are already installed in Python 3.11):
   ```powershell
   pip install -r requirements.txt
   ```
   The requirements constrain `chardet` to the version range supported by Requests. If that warning persists in an existing Python environment, run `python -m pip install "chardet>=3.0.2,<6"`.
2. **Optional local tools** (auto-detected if installed):
   - **Tesseract OCR** (`C:\Program Files\Tesseract-OCR\tesseract.exe`) — fallback OCR + auto-orientation.
   - **Ollama** (`http://127.0.0.1:11434`) — e.g. `ollama pull qwen3:4b` or `llama3` or `mistral` for AI cleaning & drafting.
   - **NAPS2** (`C:\Program Files\NAPS2\NAPS2.Console.exe`) — preferred TWAIN/WIA scanner integration (falls back to native Windows WIA if absent).
   - **ONLYOFFICE DesktopEditors** (`C:\Program Files\ONLYOFFICE\DesktopEditors\DesktopEditors.exe`) — for editing court `.docx` files.
3. **Run the server**:
   ```powershell
   python run.py
   ```
   Desktop opens `http://127.0.0.1:8000` and phones on the same Wi-Fi connect to `http://<YOUR-LAN-IP>:8000/mobile-upload/SESSION-XXXXXX`.

## Installing the ONLYOFFICE Lawyer Plugin
1. Open the **Settings** tab in `LegalDrafterOCR`.
2. Click **Install / Update ONLYOFFICE Lawyer Plugin** (copies `onlyoffice-plugin/legal-drafter-chc` into `%LOCALAPPDATA%\ONLYOFFICE\DesktopEditors\data\sdkjs-plugins\`).
3. Restart ONLYOFFICE DesktopEditors → **Plugins** tab → **Legal Drafter CHC**.

## Optional React + Vite Frontend Build
The ready-to-run UI is served from `backend/static/`. If Node.js (v18+) is installed and you wish to rebuild the React workspace, the build writes only to `backend/static/workspace/` and preserves the existing desktop and mobile pages:
```powershell
cd frontend
npm install
npm run build
```

## Unified desktop workspace

Start at `http://127.0.0.1:8000`. The app opens on the login screen; the first sign-in creates the local administrator and displays a one-time recovery code. After signing in, use the shared top navigation for **Dashboard**, **Library**, **OCR & Tools**, and (for administrators) **Admin**. The Dashboard summarizes OCR records and reads saved drafts from the same browser-based Legal Drafter Pro library. The Pro editor, ribbon, library, cases, comparison tools, and rule checks remain full-page, not embedded in an iframe.

The OCR upload, phone QR, and hardware scanner methods now sit together beside one Dynamic Auto-Fill form. Use **Move identified text to autofill** to extract fields from raw OCR text, then choose **Continue drafting** to save those fields and carry the selected template and cause title into OCR Drafting Tools. Saved Legal Cases also have **Continue in Legal Drafter**, which transfers the saved case particulars and text into a new editable Pro draft. Legal Drafter print and Word export use the Chhattisgarh Legal page size, 2-inch top/left and 1-inch bottom/right margins, 14-point Times New Roman, and 1.5 spacing. The print preview declares the selected paper size explicitly and shows the matching print-dialog settings; printer drivers can still override browser settings, so confirm the displayed paper size and use 100% scale with default margins and headers/footers off. Screen pagination is an editable browser preview, while final DOCX pagination is resolved by Word/ONLYOFFICE. A bottom progress indicator remains visible during upload, scanner, phone, and order OCR. Choose an existing Pro draft or a template to create a new draft; ID particulars and source-document links are passed into the editor. Batch uploads and selected folders can be attached to a chosen existing draft without running OCR; select **Start drafting** in Document History to process an attachment. Search and export are administrator tools. Settings remain in the OCR page.

The sign-in is a local browser convenience lock, not server/API authentication. Anyone with access to the same Windows account and browser profile can access local app data; use Windows account security and backups for protection. The frontend is prebuilt and bundled; Node.js is needed only if you choose to rebuild it.

Hindi ID particulars are normalized into English-script court fields locally, in the requested `Name, S/o/W/o/D/o ..., aged about ... years, R/o. (Residence of ...) Dist. ..., State (C.G.)` shape. When a configured local Ollama model is available, order extraction can also request Hindi-to-English translation. Verify transliterated names, addresses, OCR results, and generated legal text before filing.

## Running Automated Tests
```powershell
pytest -v
```
