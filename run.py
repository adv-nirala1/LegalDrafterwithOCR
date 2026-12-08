"""
One-command launcher for LegalDrafterOCR.
Starts the FastAPI + Socket.IO server on 0.0.0.0:8000 (accessible from local PC
and phones on the same Wi-Fi LAN) and opens the web app in the default browser.
"""
from __future__ import annotations

import threading
import time
import webbrowser

import uvicorn

from backend.config import SERVER_HOST, SERVER_PORT
from backend.services.qr_service import get_local_lan_ip


def _open_browser():
    time.sleep(1.5)
    webbrowser.open(f"http://127.0.0.1:{SERVER_PORT}")


if __name__ == "__main__":
    lan_ip = get_local_lan_ip()
    print("=" * 64)
    print("  LegalDrafterOCR — Smart Document OCR, Auto-Fill & Legal Drafter")
    print(f"  Desktop URL : http://127.0.0.1:{SERVER_PORT}")
    print(f"  LAN / Phone : http://{lan_ip}:{SERVER_PORT}")
    print("=" * 64)
    threading.Thread(target=_open_browser, daemon=True).start()
    uvicorn.run("backend.main:app", host=SERVER_HOST, port=SERVER_PORT, reload=False)
