from __future__ import annotations

import re
from typing import Optional

from extraction.categorizer import categorize
from extraction.schema import ReceiptClaim


DATE_PATTERNS = [
    re.compile(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})\b"),
    re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b"),
]

MALAY_MONTHS = {
    "januari": "01",
    "februari": "02",
    "mac": "03",
    "april": "04",
    "mei": "05",
    "jun": "06",
    "julai": "07",
    "ogos": "08",
    "september": "09",
    "oktober": "10",
    "november": "11",
    "disember": "12",
}

TOTAL_KEYWORDS = ("total", "jumlah", "grand total", "amount", "jumlah rm", "total rm", "balance due")
TAX_KEYWORDS = ("sst", "service tax", "tax", "cukai")
PAYMENT_KEYWORDS = {
    "Tunai": ("tunai", "cash"),
    "Card": ("card", "visa", "mastercard", "debit", "credit"),
    "E-wallet": ("tng", "touch n go", "grabpay", "boost", "ewallet", "e-wallet"),
    "Online Transfer": ("transfer", "duitnow", "online banking"),
}
MERCHANT_SKIP = (
    "receipt",
    "resit",
    "invoice",
    "voucher",
    "tax invoice",
    "total",
    "jumlah",
    "date",
    "tarikh",
    "cash",
    "tunai",
    "tel",
    "phone",
)


def extract_receipt_claim(ocr_text: str, source_file: str = "") -> ReceiptClaim:
    cleaned = normalize_text(ocr_text)
    lines = [line.strip() for line in cleaned.splitlines() if line.strip()]

    claim = ReceiptClaim(source_file=source_file, ocr_text=ocr_text)
    claim.date = extract_date(cleaned) or "Needs review"
    claim.receipt_no = extract_receipt_no(cleaned) or "Needs review"
    claim.amount_myr, amount_note = extract_total_amount(lines)
    claim.tax_myr = extract_tax_amount(lines)
    claim.payment_method = extract_payment_method(cleaned) or "Needs review"
    claim.merchant = extract_merchant(lines) or "Needs review"
    claim.category, category_note = categorize(cleaned)
    claim.description = build_description(claim.merchant, claim.category, lines)

    if amount_note:
        claim.notes.append(amount_note)
    if category_note:
        claim.notes.append(category_note)

    claim.missing_fields = missing_fields(claim)
    claim.confidence = confidence_level(claim)
    claim.field_confidence = {
        field: "missing"
        if field in claim.missing_fields
        else "low"
        if claim.confidence == "Low"
        else "high"
        for field in ("date", "amount_myr", "merchant", "receipt_no", "payment_method", "category")
    }
    return claim


def normalize_text(text: str) -> str:
    text = text.replace("—", "-").replace("–", "-")
    return re.sub(r"[ \t]+", " ", text)


def extract_date(text: str) -> Optional[str]:
    for pattern in DATE_PATTERNS:
        match = pattern.search(text)
        if not match:
            continue
        parts = match.groups()
        if len(parts[0]) == 4:
            year, month, day = parts
        else:
            day, month, year = parts
        if len(year) == 2:
            year = "20" + year
        return f"{int(day):02d}/{int(month):02d}/{year}"

    month_names = "|".join(MALAY_MONTHS)
    match = re.search(rf"\b(\d{{1,2}})\s+({month_names})\s+(\d{{4}})\b", text, flags=re.IGNORECASE)
    if match:
        day, month_name, year = match.groups()
        return f"{int(day):02d}/{MALAY_MONTHS[month_name.lower()]}/{year}"
    return None


def extract_receipt_no(text: str) -> Optional[str]:
    patterns = [
        r"(?:no\.?\s*resit|receipt\s*no\.?|resit\s*no\.?|invoice\s*no\.?|voucher\s*no\.?)\s*[:#-]?\s*([A-Z0-9-]{3,})",
        r"\b(?:inv|rcpt|trx)\s*[:#-]?\s*([A-Z0-9-]{3,})",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            return match.group(1).strip()
    return None


def extract_total_amount(lines: list[str]) -> tuple[Optional[float], str]:
    keyword_candidates: list[float] = []
    all_candidates: list[float] = []

    for line in lines:
        lowered = line.lower()
        amounts = find_amounts(line)
        all_candidates.extend(amounts)
        if any(keyword in lowered for keyword in TOTAL_KEYWORDS):
            keyword_candidates.extend(amounts)

    if keyword_candidates:
        return max(keyword_candidates), "Amount selected from total/jumlah keyword line"
    if all_candidates:
        return max(all_candidates), "No total keyword found; selected largest visible amount for review"
    return None, "No RM amount detected"


def extract_tax_amount(lines: list[str]) -> Optional[float]:
    for line in lines:
        if any(keyword in line.lower() for keyword in TAX_KEYWORDS):
            amounts = find_amounts(line)
            if amounts:
                return max(amounts)
    return None


def find_amounts(text: str) -> list[float]:
    amounts: list[float] = []
    currency_pattern = re.compile(r"\b(?:RM|MYR)\s*([0-9]{1,4}(?:,[0-9]{3})*(?:\.[0-9]{1,2})?)\b", re.IGNORECASE)
    decimal_pattern = re.compile(r"(?<![\d/-])([0-9]{1,4}(?:,[0-9]{3})*\.[0-9]{2})(?![\d/-])")

    for pattern in (currency_pattern, decimal_pattern):
        for match in pattern.finditer(text):
            try:
                amounts.append(float(match.group(1).replace(",", "")))
            except ValueError:
                continue
    return amounts


def extract_payment_method(text: str) -> Optional[str]:
    lowered = text.lower()
    for label, keywords in PAYMENT_KEYWORDS.items():
        if any(keyword in lowered for keyword in keywords):
            return label
    return None


def extract_merchant(lines: list[str]) -> Optional[str]:
    for line in lines[:8]:
        lowered = line.lower()
        if any(token in lowered for token in MERCHANT_SKIP):
            continue
        if re.fullmatch(r"[\W\d_]+", line):
            continue
        if len(line) >= 3:
            return line[:80]
    return None


def build_description(merchant: str, category: str, lines: list[str]) -> str:
    if merchant != "Needs review":
        return f"{category} claim from {merchant}"
    for line in lines:
        if 4 <= len(line) <= 80:
            return line
    return "Needs review"


def missing_fields(claim: ReceiptClaim) -> list[str]:
    missing: list[str] = []
    checks = {
        "merchant/payee": claim.merchant,
        "receipt/voucher number": claim.receipt_no,
        "date": claim.date,
        "total amount": claim.amount_myr,
        "payment method": claim.payment_method,
        "description/purpose": claim.description,
    }
    for field, value in checks.items():
        if value is None or value == "Needs review":
            missing.append(field)
    return missing


def confidence_level(claim: ReceiptClaim) -> str:
    required_found = 0
    for value in (claim.merchant, claim.date, claim.amount_myr):
        if value is not None and value != "Needs review":
            required_found += 1
    if required_found == 3 and len(claim.missing_fields) <= 1:
        return "High"
    if required_found >= 2:
        return "Medium"
    return "Low"

