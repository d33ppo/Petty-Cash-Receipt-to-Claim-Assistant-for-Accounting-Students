from __future__ import annotations

from collections import defaultdict
from pathlib import Path

import matplotlib.pyplot as plt

from extraction.schema import ProcessedReceipt


def category_totals(receipts: list[ProcessedReceipt]) -> dict[str, float]:
    totals: dict[str, float] = defaultdict(float)
    for receipt in receipts:
        if receipt.claim.amount_myr is not None:
            totals[receipt.claim.category] += receipt.claim.amount_myr
    return dict(sorted(totals.items(), key=lambda item: item[1], reverse=True))


def generate_spending_chart(receipts: list[ProcessedReceipt], output_path: str | Path) -> str | None:
    totals = category_totals(receipts)
    if not totals:
        return None

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    categories = list(totals.keys())
    values = list(totals.values())

    plt.figure(figsize=(8, 4.8))
    bars = plt.bar(categories, values, color="#2D7D9A")
    plt.title("Petty Cash Spending by Category")
    plt.ylabel("Amount (RM)")
    plt.xticks(rotation=25, ha="right")
    plt.grid(axis="y", linestyle="--", alpha=0.35)

    for bar, value in zip(bars, values):
        plt.text(bar.get_x() + bar.get_width() / 2, bar.get_height(), f"RM {value:.2f}", ha="center", va="bottom")

    plt.tight_layout()
    plt.savefig(output_path, dpi=160)
    plt.close()
    return str(output_path)

