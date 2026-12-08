"""
Dual OCR engine:
  Primary: EasyOCR (English + Hindi)
  Fallback: Tesseract OCR (auto-detects installed eng / hin traineddata)
Supports engine preference ('auto', 'easyocr', 'tesseract').
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

import numpy as np

from backend.config import EASYOCR_CONFIDENCE_THRESHOLD, EASYOCR_LANGS, find_tesseract

log = logging.getLogger("ldocr.ocr.engine")


@dataclass
class OcrBox:
    text: str
    confidence: float
    box: list[tuple[int, int]]


@dataclass
class OcrResult:
    full_text: str
    boxes: list[OcrBox] = field(default_factory=list)
    engine_used: str = "easyocr"
    avg_confidence: float = 0.0
    used_gpu: bool = False


class OcrEngine:
    def __init__(self) -> None:
        self._easyocr_reader = None
        self._easyocr_gpu = False
        self._tesseract_cmd: str | None = None
        self._tesseract_checked = False
        self._tesseract_langs: str = "eng"

    def _get_easyocr_reader(self):
        if self._easyocr_reader is not None:
            return self._easyocr_reader
        import easyocr
        import torch

        use_gpu = False
        try:
            use_gpu = bool(torch.cuda.is_available())
        except Exception:
            use_gpu = False

        log.info("Initializing EasyOCR (gpu=%s, langs=%s)", use_gpu, EASYOCR_LANGS)
        self._easyocr_reader = easyocr.Reader(EASYOCR_LANGS, gpu=use_gpu, verbose=False)
        self._easyocr_gpu = use_gpu
        return self._easyocr_reader

    def _check_tesseract(self) -> bool:
        if self._tesseract_checked:
            return self._tesseract_cmd is not None
        self._tesseract_checked = True
        cmd = find_tesseract()
        if not cmd:
            log.warning("Tesseract binary not found; fallback unavailable.")
            return False
        self._tesseract_cmd = cmd
        try:
            import pytesseract

            pytesseract.pytesseract.tesseract_cmd = cmd
            langs = set(pytesseract.get_languages(config=""))
            if "hin" in langs and "eng" in langs:
                self._tesseract_langs = "eng+hin"
            elif "eng" in langs:
                self._tesseract_langs = "eng"
            elif langs:
                self._tesseract_langs = "+".join(sorted(langs)[:2])
        except Exception:
            self._tesseract_langs = "eng"
        log.info("Tesseract ready (%s, langs=%s)", cmd, self._tesseract_langs)
        return True

    def is_tesseract_available(self) -> bool:
        return self._check_tesseract()

    def run_easyocr(self, img: np.ndarray) -> OcrResult:
        reader = self._get_easyocr_reader()
        raw = reader.readtext(img)
        boxes: list[OcrBox] = []
        for poly, text, conf in raw:
            pts = [(int(x), int(y)) for x, y in poly]
            boxes.append(OcrBox(text=str(text), confidence=float(conf), box=pts))
        full_text = "\n".join(b.text for b in boxes)
        avg_conf = sum(b.confidence for b in boxes) / len(boxes) if boxes else 0.0
        return OcrResult(
            full_text=full_text,
            boxes=boxes,
            engine_used="easyocr",
            avg_confidence=avg_conf,
            used_gpu=self._easyocr_gpu,
        )

    def run_tesseract(self, img: np.ndarray) -> OcrResult:
        if not self._check_tesseract():
            raise RuntimeError("Tesseract is not installed on this system")
        import pytesseract
        from pytesseract import Output

        pytesseract.pytesseract.tesseract_cmd = self._tesseract_cmd
        data = pytesseract.image_to_data(
            img, lang=self._tesseract_langs, output_type=Output.DICT
        )
        boxes: list[OcrBox] = []
        lines: dict[tuple[int, int, int], list[str]] = {}
        n = len(data["text"])
        for i in range(n):
            text = (data["text"][i] or "").strip()
            if not text:
                continue
            try:
                conf = max(float(data["conf"][i]), 0.0) / 100.0
            except (TypeError, ValueError):
                conf = 0.0
            x, y, w, h = data["left"][i], data["top"][i], data["width"][i], data["height"][i]
            boxes.append(OcrBox(text=text, confidence=conf, box=[(x, y), (x + w, y), (x + w, y + h), (x, y + h)]))
            key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
            lines.setdefault(key, []).append(text)

        full_text = "\n".join(" ".join(words) for words in lines.values())
        avg_conf = sum(b.confidence for b in boxes) / len(boxes) if boxes else 0.0
        return OcrResult(
            full_text=full_text,
            boxes=boxes,
            engine_used=f"tesseract ({self._tesseract_langs})",
            avg_confidence=avg_conf,
            used_gpu=False,
        )

    def read(
        self,
        img: np.ndarray,
        aggressive_img: np.ndarray | None = None,
        preferred_engine: str = "auto",
    ) -> OcrResult:
        pref = (preferred_engine or "auto").lower().strip()
        if pref == "tesseract":
            tess_img = aggressive_img if aggressive_img is not None else img
            return self.run_tesseract(tess_img)

        result: OcrResult | None = None
        try:
            result = self.run_easyocr(img)
        except Exception as exc:
            log.warning("EasyOCR failed (%s); checking Tesseract fallback", exc)

        if pref == "easyocr" and result is not None:
            return result

        needs_fallback = result is None or (
            result.avg_confidence < EASYOCR_CONFIDENCE_THRESHOLD or len(result.full_text.strip()) < 12
        )
        if needs_fallback and self._check_tesseract():
            try:
                tess_img = aggressive_img if aggressive_img is not None else img
                tess_res = self.run_tesseract(tess_img)
                if result is None or tess_res.avg_confidence > result.avg_confidence or len(tess_res.full_text.strip()) > len(result.full_text.strip()) * 1.4:
                    return tess_res
            except Exception as exc:
                log.warning("Tesseract fallback failed: %s", exc)

        return result or OcrResult(full_text="", boxes=[], engine_used="none", avg_confidence=0.0)


_engine_singleton: OcrEngine | None = None


def get_engine() -> OcrEngine:
    global _engine_singleton
    if _engine_singleton is None:
        _engine_singleton = OcrEngine()
    return _engine_singleton
