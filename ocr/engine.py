from __future__ import annotations

from pathlib import Path

from extraction.schema import OCRBox


class OCREngine:
    def extract(self, image_path: str | Path) -> tuple[str, list[OCRBox], str | None]:
        raise NotImplementedError


class TesseractOCREngine(OCREngine):
    def __init__(self, tesseract_cmd: str | None = None) -> None:
        self.tesseract_cmd = tesseract_cmd or detect_tesseract_cmd()

    def extract(self, image_path: str | Path) -> tuple[str, list[OCRBox], str | None]:
        try:
            import pytesseract
            from pytesseract import Output
        except ImportError:
            return "", [], "pytesseract is not installed"

        if self.tesseract_cmd:
            pytesseract.pytesseract.tesseract_cmd = self.tesseract_cmd

        try:
            text = pytesseract.image_to_string(str(image_path), config="--psm 6")
            data = pytesseract.image_to_data(str(image_path), output_type=Output.DICT, config="--psm 6")
        except Exception as exc:
            return "", [], f"Tesseract OCR failed: {exc}"

        boxes: list[OCRBox] = []
        for index, raw_text in enumerate(data.get("text", [])):
            raw_conf = data.get("conf", ["-1"])[index]
            try:
                confidence = float(raw_conf)
            except (TypeError, ValueError):
                confidence = -1.0
            if not raw_text.strip():
                continue
            boxes.append(
                OCRBox(
                    text=raw_text,
                    confidence=confidence,
                    left=int(data["left"][index]),
                    top=int(data["top"][index]),
                    width=int(data["width"][index]),
                    height=int(data["height"][index]),
                )
            )
        return text.strip(), boxes, None


class EasyOCREngine(OCREngine):
    def extract(self, image_path: str | Path) -> tuple[str, list[OCRBox], str | None]:
        try:
            import easyocr
        except ImportError:
            return "", [], "easyocr is not installed"

        try:
            reader = easyocr.Reader(["en"], gpu=False)
            results = reader.readtext(str(image_path))
        except Exception as exc:
            return "", [], f"EasyOCR failed: {exc}"

        lines: list[str] = []
        boxes: list[OCRBox] = []
        for polygon, text, confidence in results:
            xs = [int(point[0]) for point in polygon]
            ys = [int(point[1]) for point in polygon]
            left, top = min(xs), min(ys)
            width, height = max(xs) - left, max(ys) - top
            lines.append(text)
            boxes.append(
                OCRBox(
                    text=text,
                    confidence=float(confidence) * 100,
                    left=left,
                    top=top,
                    width=width,
                    height=height,
                )
            )
        return "\n".join(lines).strip(), boxes, None


def detect_tesseract_cmd() -> str | None:
    common_paths = [
        Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
        Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
    ]
    for path in common_paths:
        if path.exists():
            return str(path)
    return None


def get_ocr_engine(preferred: str = "tesseract", tesseract_cmd: str | None = None) -> OCREngine:
    if preferred.lower() == "easyocr":
        return EasyOCREngine()
    return TesseractOCREngine(tesseract_cmd=tesseract_cmd)
