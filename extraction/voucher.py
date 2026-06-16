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


def _keyword_hits(text: str, keywords: list[str]) -> list[str]:
    """Word/phrase-boundary match, so a short keyword like 'cash' does not
    fire as a substring of an unrelated longer phrase like 'petty cash'.
    Plain `kw in text` substring checks caused exactly that collision:
    every voucher mentions 'petty cash', which silently counted as a
    'cash' receipt-keyword hit and made real vouchers indistinguishable
    from receipts under a "zero receipt signal" rule."""
    hits = []
    for kw in keywords:
        pattern = r"(?<!\w)" + re.escape(kw) + r"(?!\w)"
        if re.search(pattern, text):
            hits.append(kw)
    return hits


def _signal_counts(ocr_text: str) -> tuple[int, int]:
    text = ocr_text.lower()
    receipt_hits = _keyword_hits(text, RECEIPT_KEYWORDS)
    voucher_hits = _keyword_hits(text, VOUCHER_KEYWORDS)
    # "cash" overlapping inside a voucher's "petty cash" phrase is the one
    # known collision; if voucher-specific phrases are present, don't let
    # a lone "cash" hit count against them.
    if "petty cash" in voucher_hits and "cash" in receipt_hits:
        receipt_hits.remove("cash")
    return len(receipt_hits), len(voucher_hits)


def looks_like_receipt_not_voucher(ocr_text: str) -> bool:
    """Conservative document-type check. Only returns True when there is a
    strong receipt signal and zero voucher signal, to avoid misclassifying
    a real voucher as a receipt."""
    receipt_hits, voucher_hits = _signal_counts(ocr_text)
    return receipt_hits > 0 and voucher_hits == 0


def looks_like_voucher_not_receipt(ocr_text: str) -> bool:
    """Mirror check for the opposite misroute: a voucher form sent down the
    default receipt path. Only returns True for a strong voucher signal and
    zero receipt signal, so a real receipt is never misclassified as a
    voucher by this check."""
    receipt_hits, voucher_hits = _signal_counts(ocr_text)
    return voucher_hits > 0 and receipt_hits == 0


def classify_document(ocr_text: str) -> str:
    """Return 'receipt', 'voucher', or 'unknown' based on keyword signal
    strength, independent of any session-state expectation flag."""
    receipt_hits, voucher_hits = _signal_counts(ocr_text)
    if receipt_hits > 0 and voucher_hits == 0:
        return "receipt"
    if voucher_hits > 0 and receipt_hits == 0:
        return "voucher"
    if voucher_hits > receipt_hits:
        return "voucher"
    if receipt_hits > voucher_hits:
        return "receipt"
    return "unknown"