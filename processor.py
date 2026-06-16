from __future__ import annotations

import json
from pathlib import Path
from typing import Optional
from uuid import uuid4

from config import Settings
from cv.annotate import annotate_ocr_regions
from cv.layout_check import check_signature_region
from cv.preprocess import load_image, preprocess_for_ocr, resize_large_image, save_image
from cv.quality import evaluate_quality
from extraction.llm_client import build_llm_client
from extraction.rule_based import extract_receipt_claim
from extraction.status import compute_claim_status
from extraction.voucher import extract_voucher_amount
from extraction.schema import ProcessedReceipt
from ocr.engine import get_ocr_engine


def process_receipt_image(
    image_path: str | Path,
    output_dir: str | Path,
    settings: Settings,
    fallback_ocr_text: Optional[str] = None,
    voucher_amount: Optional[float] = None,
) -> ProcessedReceipt:
    image_path = Path(image_path)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    original = load_image(image_path)
    resized = resize_large_image(original)
    quality = evaluate_quality(resized)
    signature_check = None
    signature_present = None
    if settings.signature_check_enabled:
        signature_check = check_signature_region(resized)
        signature_present = signature_check.get("signature_present")

    preprocessed = preprocess_for_ocr(original)
    stem = f"{image_path.stem}_{uuid4().hex[:8]}"
    preprocessed_path = save_image(output_dir / f"{stem}_preprocessed.png", preprocessed)

    ocr_engine = get_ocr_engine(settings.ocr_engine, tesseract_cmd=settings.tesseract_cmd)
    ocr_text, ocr_boxes, ocr_error = ocr_engine.extract(preprocessed_path)
    if not ocr_text.strip() and fallback_ocr_text:
        ocr_text = fallback_ocr_text
        ocr_error = None

    claim = extract_receipt_claim(ocr_text, source_file=image_path.name)
    claim.ocr_text = ocr_text
    if fallback_ocr_text and ocr_text == fallback_ocr_text:
        claim.notes.append("Demo fallback OCR text used because live OCR returned no text")
    if ocr_error:
        claim.notes.append(ocr_error)
    if not ocr_text.strip():
        claim.notes.append("OCR returned no text; try a clearer, flatter receipt photo")

    llm_client = build_llm_client(settings)
    claim = llm_client.refine_claim(ocr_text, claim)
    claim.missing_fields = sorted(set(claim.missing_fields))

    annotated_path = annotate_ocr_regions(image_path, ocr_boxes, output_dir / f"{stem}_annotated.png")
    result = ProcessedReceipt(
        claim=claim,
        quality=quality,
        original_image_path=str(image_path),
        annotated_image_path=annotated_path,
        preprocessed_image_path=preprocessed_path,
        status={
            **compute_claim_status(
                claim,
                quality,
                voucher_amount=voucher_amount,
                signature_present=signature_present,
            ),
            **(
                {"signature_check": signature_check}
                if signature_check is not None
                else {}
            ),
        },
    )

    with (output_dir / f"{stem}_result.json").open("w", encoding="utf-8") as file:
        json.dump(result.model_dump(), file, indent=2, ensure_ascii=False)

    return result

def process_voucher_image(
    image_path: str | Path,
    output_dir: str | Path,
    settings: Settings,
) -> dict:
    image_path = Path(image_path)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    original = load_image(image_path)
    resized = resize_large_image(original)
    quality = evaluate_quality(resized)
    preprocessed = preprocess_for_ocr(original)
    stem = f"{image_path.stem}_{uuid4().hex[:8]}_voucher"
    preprocessed_path = save_image(output_dir / f"{stem}_preprocessed.png", preprocessed)
    ocr_engine = get_ocr_engine(settings.ocr_engine, tesseract_cmd=settings.tesseract_cmd)
    ocr_text, _, ocr_error = ocr_engine.extract(preprocessed_path)
    voucher_amount = extract_voucher_amount(ocr_text) if ocr_text.strip() else None
    return {
        "voucher_amount": voucher_amount,
        "ocr_text": ocr_text,
        "ocr_error": ocr_error,
        "quality": quality,
    }