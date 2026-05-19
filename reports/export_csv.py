from __future__ import annotations

from pathlib import Path

import pandas as pd

from extraction.schema import ProcessedReceipt, ReceiptClaim


CSV_COLUMNS = [
    "date",
    "merchant",
    "receipt_no",
    "description",
    "category",
    "amount_myr",
    "tax_myr",
    "payment_method",
    "confidence",
    "missing_fields",
    "notes",
    "source_file",
]


def claims_to_dataframe(receipts: list[ProcessedReceipt] | list[ReceiptClaim]) -> pd.DataFrame:
    rows = []
    for item in receipts:
        claim = item.claim if isinstance(item, ProcessedReceipt) else item
        rows.append(claim.csv_row())
    return pd.DataFrame(rows, columns=CSV_COLUMNS)


def export_claims_csv(receipts: list[ProcessedReceipt] | list[ReceiptClaim], output_path: str | Path) -> str:
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    dataframe = claims_to_dataframe(receipts)
    dataframe.to_csv(output_path, index=False)
    return str(output_path)

