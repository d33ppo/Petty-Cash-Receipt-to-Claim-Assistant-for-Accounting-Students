"""
hermes_bridge.py
Called by Hermes via terminal tool to run the full CV pipeline.
Usage: python hermes_bridge.py <image_path>
Returns: JSON with all extracted fields and CV processing details.

Output schema is intentionally identical for both receipt and voucher
documents (same top-level keys: cv_processing, extracted_fields,
field_confidence, missing_fields, readiness_score, readiness_label,
status, status_reasons, ai_notes, ai_checklist, ai_risk_flags,
annotated_image, document_type). pettycash_gateway.py's format_cv_report,
format_pair_check, and get_blocking_issues all read this single shape
regardless of document type -- an earlier version of this file returned a
different, smaller shape for vouchers ({document_type, voucher_amount,
ocr_text, quality_warnings, note}), which made every extracted_fields/
cv_processing lookup in the gateway's report formatter silently fall
through to "Not found" / 0.0 / "Unknown" defaults for any voucher.
"""
import sys
import json
from pathlib import Path

# Add project to path
PROJECT_DIR = Path(__file__).parent
sys.path.insert(0, str(PROJECT_DIR))

from config import load_settings
from processor import process_receipt_image
from extraction.status import compute_claim_status
from extraction.voucher import classify_document, extract_voucher_amount


def build_output(result, settings, doc_type: str, voucher_amount_override=None) -> dict:
    claim = result.claim
    quality = result.quality

    if voucher_amount_override is not None:
        claim.amount_myr = voucher_amount_override
        claim.confidence = "Medium"
        if "amount_myr" in claim.field_confidence:
            claim.field_confidence["amount_myr"] = "medium"

    status = compute_claim_status(claim, quality)

    cv_steps = {
        "blur_score": quality.blur_score if hasattr(quality, 'blur_score') else "checked",
        "brightness": quality.brightness if hasattr(quality, 'brightness') else "checked",
        "quality_label": quality.label,
        "quality_warnings": quality.warnings,
        "preprocessing": [
            "Grayscale conversion",
            "Resize to standard width",
            "CLAHE contrast enhancement",
            "Adaptive thresholding",
            "Denoising (fastNlMeans)"
        ],
        "ocr_engine": settings.ocr_engine,
        "text_regions_detected": len(result.ocr_boxes) if hasattr(result, 'ocr_boxes') else "extracted",
    }

    return {
        "cv_processing": cv_steps,
        "extracted_fields": {
            "merchant": claim.merchant,
            "date": claim.date,
            "amount_myr": claim.amount_myr,
            "amount_display": claim.amount_display(),
            "tax_myr": claim.tax_myr,
            "tax_display": claim.tax_display(),
            "payment_method": claim.payment_method,
            "receipt_no": claim.receipt_no,
            "category": claim.category,
            "description": claim.description,
            "confidence": claim.confidence,
        },
        "field_confidence": claim.field_confidence,
        "missing_fields": claim.missing_fields,
        "readiness_score": claim.readiness_score(quality.warnings),
        "readiness_label": claim.readiness_label(claim.readiness_score(quality.warnings)),
        "status": status.get("status", "Needs Review"),
        "status_reasons": status.get("reasons", []),
        "ai_notes": claim.notes[:5],
        "ai_checklist": claim.ai_review_checklist,
        "ai_risk_flags": claim.ai_risk_flags,
        "annotated_image": str(result.annotated_image_path) if result.annotated_image_path else None,
        "document_type": doc_type,
    }


def run_pipeline(image_path: str) -> dict:
    settings = load_settings()
    output_dir = PROJECT_DIR / "temp" / "hermes_output"
    output_dir.mkdir(parents=True, exist_ok=True)

    img = Path(image_path)
    if not img.exists():
        return {"error": f"Image not found: {image_path}"}

    # process_receipt_image already runs OCR + preprocessing + annotation
    # regardless of document type, so reuse it as the single CV pass for
    # both receipts and vouchers rather than running a second, differently
    # shaped pipeline for vouchers.
    try:
        result = process_receipt_image(img, output_dir, settings)
    except Exception as e:
        return {"error": str(e)}

    ocr_text = result.claim.ocr_text or ""
    doc_type = classify_document(ocr_text)

    if doc_type == "voucher":
        voucher_amount = extract_voucher_amount(ocr_text)
        return build_output(result, settings, "voucher", voucher_amount_override=voucher_amount)

    return build_output(result, settings, "receipt" if doc_type != "unknown" else "receipt")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(json.dumps({"error": "Usage: python hermes_bridge.py <image_path>"}))
        sys.exit(1)

    result = run_pipeline(sys.argv[1])
    sys.stdout.reconfigure(encoding='utf-8')
    print(json.dumps(result, indent=2, ensure_ascii=False))