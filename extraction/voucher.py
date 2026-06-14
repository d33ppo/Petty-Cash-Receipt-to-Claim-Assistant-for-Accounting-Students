from __future__ import annotations

import re
from typing import Optional

AMOUNT_PATTERN = re.compile(r"RM\s*[:\-]?\s*([\d,]+\.\d{2})", re.IGNORECASE)
KEYWORD_PATTERN = re.compile(r"amount|claim|total", re.IGNORECASE)


def extract_voucher_amount(ocr_text: str) -> Optional[float]:
    """Extract the claimed amount from a petty cash voucher's OCR text.

    Looks for a line containing a keyword like 'amount', 'claim', or 'total'
    that also has an RM-prefixed number. Falls back to the first RM amount
    found anywhere in the text.
    """
    candidates: list[tuple[int, float]] = []
    for line in ocr_text.splitlines():
        match = AMOUNT_PATTERN.search(line)
        if match:
            value = float(match.group(1).replace(",", ""))
            priority = 1 if KEYWORD_PATTERN.search(line) else 0
            candidates.append((priority, value))
    if not candidates:
        return None
    keyworded = [v for p, v in candidates if p == 1]
    if keyworded:
        return keyworded[0]
    return candidates[0][1]

RECEIPT_KEYWORDS = ["subtotal", "sst", "receipt no", "thank you", "cash", "qty"]
VOUCHER_KEYWORDS = ["voucher", "approved by", "received by", "paid to", "claimant", "petty cash"]


def looks_like_receipt_not_voucher(ocr_text: str) -> bool:
    """Conservative document-type check. Only returns True when there is a
    strong receipt signal and zero voucher signal, to avoid misclassifying
    a real voucher as a receipt."""
    text = ocr_text.lower()
    receipt_hits = sum(1 for kw in RECEIPT_KEYWORDS if kw in text)
    voucher_hits = sum(1 for kw in VOUCHER_KEYWORDS if kw in text)
    return receipt_hits > 0 and voucher_hits == 0