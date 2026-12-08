"""
OpenCV image preprocessing pipeline for scanned & mobile-photographed documents.
Implements:
  - Perspective correction (4-corner document warp)
  - Auto rotate (Tesseract OSD + EXIF handling)
  - Brightness correction
  - Noise reduction
  - Contrast enhancement (CLAHE)
  - Deskew
  - Sharpening
"""
from __future__ import annotations

import logging
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

from backend.config import find_tesseract

log = logging.getLogger("ldocr.preprocess")


def load_image_bgr(path: str | Path) -> np.ndarray:
    """Load an image file honoring EXIF orientation, returning BGR ndarray."""
    with Image.open(path) as pil_img:
        pil_img = ImageOps.exif_transpose(pil_img).convert("RGB")
        return np.array(pil_img)[:, :, ::-1].copy()


def to_gray(img: np.ndarray) -> np.ndarray:
    if len(img.shape) == 2:
        return img
    return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)


def _order_points(pts: np.ndarray) -> np.ndarray:
    rect = np.zeros((4, 2), dtype="float32")
    s = pts.sum(axis=1)
    rect[0] = pts[np.argmin(s)]  # top-left
    rect[2] = pts[np.argmax(s)]  # bottom-right
    diff = np.diff(pts, axis=1)
    rect[1] = pts[np.argmin(diff)]  # top-right
    rect[3] = pts[np.argmax(diff)]  # bottom-left
    return rect


def perspective_correction(img: np.ndarray) -> np.ndarray:
    """Detect a clear 4-corner document/card boundary and warp to a flat rectangle.
    Safely returns the original image if no clean quadrilateral covering > 20%
    of the frame is detected (e.g. flatbed scans or tightly cropped IDs)."""
    try:
        h, w = img.shape[:2]
        img_area = float(h * w)
        if img_area <= 0:
            return img

        scale = min(1.0, 900.0 / max(h, w))
        small = cv2.resize(img, (int(w * scale), int(h * scale))) if scale < 1.0 else img.copy()
        gray = to_gray(small)
        blurred = cv2.GaussianBlur(gray, (5, 5), 0)
        edged = cv2.Canny(blurred, 50, 150)
        edged = cv2.dilate(edged, np.ones((3, 3), np.uint8), iterations=1)

        contours, _ = cv2.findContours(edged, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        contours = sorted(contours, key=cv2.contourArea, reverse=True)[:5]

        small_area = float(small.shape[0] * small.shape[1])
        for c in contours:
            area = cv2.contourArea(c)
            if area < 0.25 * small_area or area > 0.96 * small_area:
                continue
            peri = cv2.arcLength(c, True)
            approx = cv2.approxPolyDP(c, 0.02 * peri, True)
            if len(approx) == 4 and cv2.isContourConvex(approx):
                pts = approx.reshape(4, 2).astype("float32") / scale
                rect = _order_points(pts)
                (tl, tr, br, bl) = rect
                width_a = np.linalg.norm(br - bl)
                width_b = np.linalg.norm(tr - tl)
                max_w = int(max(width_a, width_b))
                height_a = np.linalg.norm(tr - br)
                height_b = np.linalg.norm(tl - bl)
                max_h = int(max(height_a, height_b))
                if max_w < 100 or max_h < 100:
                    continue
                dst = np.array(
                    [[0, 0], [max_w - 1, 0], [max_w - 1, max_h - 1], [0, max_h - 1]],
                    dtype="float32",
                )
                M = cv2.getPerspectiveTransform(rect, dst)
                warped = cv2.warpPerspective(img, M, (max_w, max_h))
                log.debug("Applied perspective correction -> %dx%d", max_w, max_h)
                return warped
    except Exception as exc:
        log.debug("Perspective correction skipped: %s", exc)
    return img


def brightness_correction(img: np.ndarray, target_mean: float = 155.0) -> np.ndarray:
    """Normalize uneven or dark mobile lighting by shifting luminance safely."""
    try:
        if len(img.shape) == 2:
            mean = float(np.mean(img))
            if abs(mean - target_mean) < 25:
                return img
            gamma = np.clip(np.log(target_mean / 255.0) / np.log(max(mean, 15.0) / 255.0), 0.55, 1.8)
            table = np.array([((i / 255.0) ** gamma) * 255 for i in range(256)], dtype="uint8")
            return cv2.LUT(img, table)

        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        v = hsv[:, :, 2]
        mean = float(np.mean(v))
        if abs(mean - target_mean) < 25:
            return img
        gamma = np.clip(np.log(target_mean / 255.0) / np.log(max(mean, 15.0) / 255.0), 0.55, 1.8)
        table = np.array([((i / 255.0) ** gamma) * 255 for i in range(256)], dtype="uint8")
        hsv[:, :, 2] = cv2.LUT(v, table)
        return cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
    except Exception:
        return img


def denoise(img: np.ndarray) -> np.ndarray:
    """Reduce camera/scanner grain while preserving text strokes."""
    try:
        # Downscale huge mobile images slightly before fastNlMeans for speed
        h, w = img.shape[:2]
        if max(h, w) > 2600:
            scale = 2600.0 / max(h, w)
            img = cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
        if len(img.shape) == 3:
            return cv2.fastNlMeansDenoisingColored(img, None, 6, 6, 7, 21)
        return cv2.fastNlMeansDenoising(img, None, 6, 7, 21)
    except cv2.error:
        return img


def enhance_contrast(img: np.ndarray) -> np.ndarray:
    """Apply CLAHE contrast enhancement on luminance channel."""
    if len(img.shape) == 2:
        clahe = cv2.createCLAHE(clipLimit=2.4, tileGridSize=(8, 8))
        return clahe.apply(img)
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
    l_ch, a_ch, b_ch = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.4, tileGridSize=(8, 8))
    l_ch = clahe.apply(l_ch)
    return cv2.cvtColor(cv2.merge((l_ch, a_ch, b_ch)), cv2.COLOR_LAB2BGR)


def _rotation_angle(gray: np.ndarray) -> float:
    thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]
    coords = np.column_stack(np.where(thresh > 0))
    if coords.shape[0] < 80:
        return 0.0
    angle = cv2.minAreaRect(coords)[-1]
    if angle < -45:
        angle = -(90 + angle)
    else:
        angle = -angle
    if abs(angle) > 18:
        return 0.0
    return float(angle)


def deskew(img: np.ndarray) -> np.ndarray:
    gray = to_gray(img)
    angle = _rotation_angle(gray)
    if abs(angle) < 0.35:
        return img
    h, w = img.shape[:2]
    M = cv2.getRotationMatrix2D((w // 2, h // 2), angle, 1.0)
    return cv2.warpAffine(img, M, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def auto_rotate(img: np.ndarray) -> np.ndarray:
    """Detect 90/180/270 degree orientation using Tesseract OSD when available."""
    tess = find_tesseract()
    if not tess:
        return img
    try:
        import pytesseract
        pytesseract.pytesseract.tesseract_cmd = tess
        osd = pytesseract.image_to_osd(to_gray(img), output_type=pytesseract.Output.DICT)
        rot = int(osd.get("rotate", 0)) % 360
        conf = float(osd.get("orientation_conf", 0.0))
        if conf >= 1.5 and rot in (90, 180, 270):
            rot_map = {
                90: cv2.ROTATE_90_CLOCKWISE,
                180: cv2.ROTATE_180,
                270: cv2.ROTATE_90_COUNTERCLOCKWISE,
            }
            log.debug("Auto-rotated image by %d degrees (OSD conf=%.2f)", rot, conf)
            return cv2.rotate(img, rot_map[rot])
    except Exception:
        pass
    return img


def sharpen(img: np.ndarray) -> np.ndarray:
    """Unsharp mask sharpening for crisp character edges."""
    gaussian = cv2.GaussianBlur(img, (0, 0), sigmaX=1.2)
    return cv2.addWeighted(img, 1.35, gaussian, -0.35, 0)


def preprocess_for_ocr(img: np.ndarray, *, aggressive: bool = False) -> np.ndarray:
    """Complete OpenCV preprocessing pipeline:
    perspective correction -> auto rotate -> brightness correction ->
    denoise -> contrast enhancement -> deskew -> sharpen."""
    out = perspective_correction(img)
    out = auto_rotate(out)
    out = brightness_correction(out)
    out = denoise(out)
    out = enhance_contrast(out)
    out = deskew(out)
    out = sharpen(out)
    if aggressive:
        gray = to_gray(out)
        out = cv2.adaptiveThreshold(
            gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 11
        )
    return out
