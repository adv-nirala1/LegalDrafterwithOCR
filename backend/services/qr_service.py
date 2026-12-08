"""
Offline LAN QR code generator and mobile session helper.
Detects the desktop's active LAN IPv4 address (e.g. 192.168.1.10) without
requiring internet access and builds QR codes as inline SVG & base64 PNG.
"""
from __future__ import annotations

import base64
import io
import secrets
import socket

import qrcode
import qrcode.image.svg


def get_local_lan_ip() -> str:
    """Return the active LAN IPv4 address of this machine (offline-safe)."""
    candidates: list[str] = []
    # Method 1: UDP socket routing check (does not send any packet)
    for target in ("192.168.1.1", "10.0.0.1", "172.16.0.1"):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.settimeout(0.2)
            s.connect((target, 80))
            ip = s.getsockname()[0]
            s.close()
            if ip and not ip.startswith("127."):
                candidates.append(ip)
                break
        except OSError:
            pass

    if candidates:
        return candidates[0]

    # Method 2: Hostname resolution fallback
    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            ip = info[4][0]
            if ip and not ip.startswith("127.") and not ip.startswith("169.254."):
                return ip
    except OSError:
        pass

    return "127.0.0.1"


def generate_session_id() -> str:
    return f"SESSION-{secrets.randbelow(900000) + 100000}"


def build_mobile_upload_url(session_id: str, port: int = 8000, host_override: str | None = None) -> str:
    ip = host_override or get_local_lan_ip()
    return f"http://{ip}:{port}/mobile-upload/{session_id}"


def generate_qr_svg(url: str) -> str:
    qr = qrcode.QRCode(version=1, box_size=8, border=2)
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(image_factory=qrcode.image.svg.SvgPathImage)
    buf = io.BytesIO()
    img.save(buf)
    return buf.getvalue().decode("utf-8")


def generate_qr_png_base64(url: str) -> str:
    qr = qrcode.QRCode(version=1, box_size=8, border=2)
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
