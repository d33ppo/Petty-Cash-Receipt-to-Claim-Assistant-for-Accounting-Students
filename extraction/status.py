from __future__ import annotations

from typing import Any, Dict, Optional

from extraction.schema import ReceiptClaim, QualityReport


def compute_claim_status(
    claim: ReceiptClaim,
    quality: QualityReport,
    voucher_amount: Optional[float] = None,
    signature_present: Optional[bool] = None,
) -> Dict[str, Any]:
    """Compute a simple status dict for a processed claim.

    Returns {"status": "Ready to Submit" | "Needs Review", "reasons": list[str]}.
    Mark "Needs Review" if any of:
      - claim.missing_fields is non-empty
      - claim.confidence == "Low"
      - quality.warnings contains any quality flags
      - voucher_amount provided and differs from claim.amount_myr by > 0.01
            - signature_present is False
    """
    reasons: list[str] = []

    if claim.missing_fields:
        reasons.append("Missing fields: " + ", ".join(claim.missing_fields))

    if claim.confidence == "Low":
        reasons.append("Low overall confidence")

    quality_flags = ("blurry", "low light", "low contrast", "low resolution", "possibly cropped")
    found_flags = [w for w in quality.warnings if any(flag in w.lower() for flag in quality_flags)]
    if found_flags:
        reasons.append("Image quality warnings: " + ", ".join(found_flags))

    if voucher_amount is not None:
        if claim.amount_myr is None:
            reasons.append(
                f"Voucher amount RM{voucher_amount:.2f} does not match receipt amount (not detected)"
            )
        else:
            try:
                if abs(voucher_amount - claim.amount_myr) > 0.01:
                    reasons.append(
                        f"Voucher amount RM{voucher_amount:.2f} does not match receipt amount RM{claim.amount_myr:.2f}"
                    )
            except TypeError:
                reasons.append("Voucher amount mismatch due to invalid amount types")

    if signature_present is False:
        reasons.append("Signature area appears blank")

    status = "Needs Review" if reasons else "Ready to Submit"
    voucher_result = "Not checked"
    if voucher_amount is not None:
        if claim.amount_myr is not None and abs(voucher_amount - claim.amount_myr) <= 0.01:
            voucher_result = f"✓ Match — voucher RM{voucher_amount:.2f} = receipt RM{claim.amount_myr:.2f}"
        elif claim.amount_myr is not None:
            voucher_result = f"✗ Mismatch — voucher RM{voucher_amount:.2f} ≠ receipt RM{claim.amount_myr:.2f}"
        else:
            voucher_result = f"✗ Cannot verify — receipt amount not detected"
    return {"status": status, "reasons": reasons, "voucher_result": voucher_result}
